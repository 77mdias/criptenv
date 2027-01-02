"""Rotation Service for M3.5 Secret Alerts

Service layer for secret rotation operations, expiration management, and audit logging.

GRASP Patterns:
- Information Expert: Handles all rotation logic
- Pure Fabrication: Service class for business logic
- Protected Variations: Encapsulates rotation policy changes
"""

from datetime import datetime, timezone, timedelta
from typing import Optional, List, Tuple
from uuid import UUID

from sqlalchemy import delete, select, and_, or_, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.alert_delivery import AlertDelivery
from app.models.secret_expiration import SecretExpiration, SecretRotation
from app.models.vault import VaultBlob
from app.models.project import Project
from app.models.environment import Environment
from app.models.user import User
from app.strategies.exceptions import RotationNotDue, VaultConflict
from app.services import secret_versions
from app.services.alert_settings_service import AlertSettingsService
from app.services.vault_service import compute_blob_checksum
from app.schemas.secret_expiration import (
    ExpirationCreate,
    ExpirationUpdate,
    RotationRequest,
    RotationStatus,
    RotationHistoryItem,
)


# An auto-rotated secret is only announced when it stays expired this long: the scheduled job did not run.
AUTO_ROTATION_GRACE = timedelta(days=2)


def _rotation_days(policy: str, expires_at: datetime) -> Optional[int]:
    """Policy auto: how long each new value lasts. A deadline already in the past rotates once and does not repeat."""
    left = expires_at - datetime.now(timezone.utc)
    return max(1, round(left / timedelta(days=1))) if policy == "auto" and left > timedelta(0) else None


class RotationService:
    """Service for managing secret rotation and expiration.
    
    GRASP Information Expert: Contains all rotation business logic
    """
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def create_expiration(
        self,
        project_id: UUID,
        environment_id: UUID,
        payload: ExpirationCreate
    ) -> SecretExpiration:
        """Create a new secret expiration record.
        
        Args:
            project_id: Project UUID
            environment_id: Environment UUID
            payload: Expiration configuration
            
        Returns:
            Created SecretExpiration record
        """
        notify_days_before = payload.notify_days_before
        if notify_days_before is None:
            result = await self.db.execute(select(Project).where(Project.id == project_id))
            project = result.scalar_one_or_none()
            if project is None:
                raise ValueError("Project not found")
            notify_days_before = AlertSettingsService().get(project).default_notify_days_before

        expiration = SecretExpiration(
            project_id=project_id,
            environment_id=environment_id,
            secret_key=payload.secret_key,
            expires_at=payload.expires_at,
            rotation_policy=payload.rotation_policy,
            notify_days_before=notify_days_before,
            rotation_days=_rotation_days(payload.rotation_policy, payload.expires_at),
        )
        
        # Transaction boundary belongs to the caller (get_db commits at the
        # end of the request; scheduler jobs commit per unit). Committing here
        # would persist the mutation before the audit-log write, leaving an
        # operation without a trail if the later write fails (audit P2 #8).
        self.db.add(expiration)
        await self.db.flush()
        await self.db.refresh(expiration)
        
        return expiration
    
    async def get_expiration(
        self,
        project_id: UUID,
        environment_id: UUID,
        secret_key: str,
        lock: bool = False,
    ) -> Optional[SecretExpiration]:
        """Get expiration record for a specific secret. `lock`: nobody changes it until this transaction ends."""
        query = select(SecretExpiration).where(
            and_(
                SecretExpiration.project_id == project_id,
                SecretExpiration.environment_id == environment_id,
                SecretExpiration.secret_key == secret_key
            )
        )
        result = await self.db.execute(query.with_for_update() if lock else query)
        return result.scalar_one_or_none()
    
    async def secret_exists(self, environment_id: UUID, secret_key: str) -> bool:
        """Whether the environment itself holds it; an inherited one belongs to the environment above."""
        return await self.db.scalar(
            select(VaultBlob.id).where(VaultBlob.environment_id == environment_id, VaultBlob.key_id == secret_key)
        ) is not None

    async def update_expiration(
        self,
        project_id: UUID,
        environment_id: UUID,
        secret_key: str,
        payload: ExpirationUpdate
    ) -> Optional[SecretExpiration]:
        """Update an existing expiration record."""
        expiration = await self.get_expiration(project_id, environment_id, secret_key)
        if not expiration:
            return None
        
        if payload.expires_at is not None:
            if expiration.rotated_at or payload.expires_at != expiration.expires_at:
                # A new deadline. Alerts go out once per deadline, and not at all for a rotated secret:
                # without this, the second date of a secret would never be announced.
                expiration.rotated_at = expiration.last_notified_at = None
                await self.db.execute(delete(AlertDelivery).where(AlertDelivery.expiration_id == expiration.id))
            expiration.expires_at = payload.expires_at
        if payload.rotation_policy is not None:
            expiration.rotation_policy = payload.rotation_policy
        if payload.expires_at is not None:
            expiration.rotation_days = _rotation_days(expiration.rotation_policy, payload.expires_at)
        if payload.notify_days_before is not None:
            expiration.notify_days_before = payload.notify_days_before
        
        await self.db.flush()
        await self.db.refresh(expiration)
        
        return expiration
    
    async def list_expirations(
        self,
        project_id: UUID,
        environment_id: Optional[UUID] = None,
        include_expired: bool = True
    ) -> Tuple[List[SecretExpiration], int]:
        """List expirations for a project.
        
        Args:
            project_id: Project UUID
            environment_id: Optional environment filter
            include_expired: Whether to include expired secrets
            
        Returns:
            Tuple of (expirations list, total count)
        """
        conditions = [SecretExpiration.project_id == project_id]
        
        if environment_id:
            conditions.append(SecretExpiration.environment_id == environment_id)
        
        if not include_expired:
            conditions.append(
                or_(
                    SecretExpiration.expires_at > datetime.now(timezone.utc),
                    SecretExpiration.rotated_at.isnot(None)
                )
            )
        
        query = select(SecretExpiration).where(and_(*conditions))
        result = await self.db.execute(query)
        expirations = result.scalars().all()
        
        return list(expirations), len(expirations)
    
    async def list_pending_rotations(self) -> List[SecretExpiration]:
        """List secrets that need rotation notification.
        
        Returns:
            List of SecretExpiration records needing attention
        """
        now = datetime.now(timezone.utc)

        # The per-row lead time cannot be represented by a single fixed cutoff.
        # Fetch the bounded range allowed by the schema, then apply each record's
        # policy and lead time without consulting legacy notification metadata.
        result = await self.db.execute(
            select(SecretExpiration)
            .join(Environment, Environment.id == SecretExpiration.environment_id)
            .join(Project, Project.id == SecretExpiration.project_id)
            .where(
                and_(
                    SecretExpiration.rotated_at.is_(None),
                    SecretExpiration.expires_at <= now + timedelta(days=365),
                    SecretExpiration.of_existing_secret(),
                    Environment.archived.is_not(True),
                    Project.archived.is_not(True),
                )
            )
        )
        candidates = list(result.scalars().all())
        pending = []
        for expiration in candidates:
            if expiration.rotation_policy == "notify":
                lead_time = expiration.notify_days_before or 0
                if expiration.expires_at <= now + timedelta(days=lead_time):
                    pending.append(expiration)
            elif expiration.rotation_policy == "auto":
                if expiration.expires_at + AUTO_ROTATION_GRACE <= now:
                    pending.append(expiration)
            elif expiration.rotation_policy == "manual":
                if expiration.expires_at <= now:
                    pending.append(expiration)
        return pending
    
    async def mark_notified(self, expiration_id: UUID) -> None:
        """Mark an expiration record as notified (caller owns the commit)."""
        result = await self.db.execute(
            select(SecretExpiration).where(SecretExpiration.id == expiration_id)
        )
        expiration = result.scalar_one_or_none()

        if expiration:
            expiration.last_notified_at = datetime.now(timezone.utc)
            await self.db.flush()
    
    async def rotate_secret(
        self,
        project_id: UUID,
        environment_id: UUID,
        secret_key: str,
        payload: RotationRequest,
        user_id: Optional[UUID] = None,
        only_if_due: bool = False,
    ) -> Tuple[SecretRotation, int]:
        """Rotate a secret with new encrypted value.
        
        Args:
            project_id: Project UUID
            environment_id: Environment UUID
            secret_key: Secret key identifier
            payload: Rotation request with new encrypted value
            user_id: User performing the rotation (for audit)
            only_if_due: Refuse unless the policy is auto and the deadline passed
            
        Returns:
            Tuple of (rotation record, new version number)
        """
        # The environment first: a rotation that lands between this read and the claim below makes the claim
        # fail. Read after the blob, it would pass, and that rotation's value would be lost from the history.
        env_result = await self.db.execute(
            select(Environment).where(Environment.id == environment_id)
        )
        environment = env_result.scalar_one_or_none()
        if not environment:
            raise ValueError("Environment not found")

        # Get current vault blob
        result = await self.db.execute(
            select(VaultBlob).where(
                and_(
                    VaultBlob.project_id == project_id,
                    VaultBlob.environment_id == environment_id,
                    VaultBlob.key_id == secret_key
                )
            )
        )
        vault_blob = result.scalar_one_or_none()
        
        if not vault_blob:
            raise ValueError(f"Secret {secret_key} not found in vault")

        # Bump the environment vault version atomically so clients that cache
        # by version (GET /vault/version) detect the rotation, and so a
        # concurrent push/rotate cannot silently interleave (audit P1 #4,
        # 2026-10). With `expected_version` this is full optimistic
        # concurrency; without it, it still bumps under the version guard of
        # the currently observed value.
        observed_version = environment.secrets_version
        guard = payload.expected_version if payload.expected_version is not None else observed_version
        claim = await self.db.execute(
            update(Environment)
            .where(
                Environment.id == environment_id,
                Environment.secrets_version == guard,
            )
            .values(secrets_version=Environment.secrets_version + 1)
            .execution_options(synchronize_session=False)
        )
        if claim.rowcount == 0:
            await self.db.refresh(environment)
            raise VaultConflict(
                current_version=environment.secrets_version,
                expected_version=payload.expected_version if payload.expected_version is not None else observed_version,
            )

        expiration = await self.get_expiration(project_id, environment_id, secret_key, lock=True)
        is_auto = expiration is not None and expiration.rotation_policy == "auto"
        if only_if_due and not (is_auto and expiration.needs_rotation):
            raise RotationNotDue()

        previous_version = vault_blob.version
        await secret_versions.keep(self.db, [vault_blob], user_id)

        # Update vault blob with the new encrypted value. `ciphertext` is the
        # column that actually persists the secret; assigning a non-column (as
        # `encrypted_value` did) silently leaves the old ciphertext in place while
        # changing the IV and auth tag, producing an undecryptable blob.
        vault_blob.ciphertext = payload.new_value
        vault_blob.iv = payload.iv
        vault_blob.auth_tag = payload.auth_tag
        # Keep the integrity digest consistent with the new envelope. The server
        # derives it from metadata only, so no plaintext is involved.
        vault_blob.checksum = compute_blob_checksum(
            secret_key, payload.iv, payload.new_value, payload.auth_tag
        )
        vault_blob.version = previous_version + 1 if previous_version else 1
        
        # Create rotation record
        rotation = SecretRotation(
            project_id=project_id,
            environment_id=environment_id,
            secret_key=secret_key,
            previous_version=previous_version,
            new_version=vault_blob.version,
            rotated_by=user_id,
            reason=payload.reason
        )
        self.db.add(rotation)
        
        if is_auto and expiration.rotation_days:
            restarted = datetime.now(timezone.utc) + timedelta(days=expiration.rotation_days)
            await self.update_expiration(project_id, environment_id, secret_key, ExpirationUpdate(expires_at=restarted))
        elif expiration:
            expiration.rotated_at = datetime.now(timezone.utc)
        
        await self.db.flush()
        await self.db.refresh(rotation)
        
        return rotation, vault_blob.version
    
    async def get_rotation_status(
        self,
        project_id: UUID,
        environment_id: UUID,
        secret_key: str
    ) -> Optional[RotationStatus]:
        """Get rotation status for a secret."""
        # Get expiration record
        expiration = await self.get_expiration(project_id, environment_id, secret_key)
        
        # Get vault blob for version
        result = await self.db.execute(
            select(VaultBlob).where(
                and_(
                    VaultBlob.project_id == project_id,
                    VaultBlob.environment_id == environment_id,
                    VaultBlob.key_id == secret_key
                )
            )
        )
        vault_blob = result.scalar_one_or_none()
        
        if not vault_blob:
            return None
        
        status = RotationStatus(
            secret_key=secret_key,
            current_version=vault_blob.version or 1,
            expires_at=expiration.expires_at if expiration else None,
            rotation_policy=expiration.rotation_policy if expiration else "manual",
            rotated_at=expiration.rotated_at if expiration else None,
            last_notified_at=expiration.last_notified_at if expiration else None,
        )
        
        if expiration:
            status.is_expired = expiration.is_expired
            status.days_until_expiration = expiration.days_until_expiration
            status.needs_rotation = expiration.needs_rotation
        
        return status
    
    async def get_rotation_history(
        self,
        project_id: UUID,
        environment_id: UUID,
        secret_key: str
    ) -> List[RotationHistoryItem]:
        """Get rotation history for a secret."""
        result = await self.db.execute(
            select(SecretRotation, User.name).outerjoin(User, User.id == SecretRotation.rotated_by).where(
                and_(
                    SecretRotation.project_id == project_id,
                    SecretRotation.environment_id == environment_id,
                    SecretRotation.secret_key == secret_key
                )
            ).order_by(SecretRotation.rotated_at.desc())
        )
        
        return [
            RotationHistoryItem(
                id=r.id,
                secret_key=r.secret_key,
                previous_version=r.previous_version,
                new_version=r.new_version,
                rotated_by=r.rotated_by,
                rotated_by_name=name,
                rotated_at=r.rotated_at,
                reason=r.reason
            )
            for r, name in result.all()
        ]
    
    async def delete_expiration(
        self,
        project_id: UUID,
        environment_id: UUID,
        secret_key: str
    ) -> bool:
        """Delete an expiration record."""
        expiration = await self.get_expiration(project_id, environment_id, secret_key)
        
        if not expiration:
            return False
        
        await self.db.delete(expiration)
        await self.db.flush()
        
        return True
