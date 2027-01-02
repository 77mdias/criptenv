from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID, uuid4
import base64
import hashlib
import inspect
import os
import secrets

from sqlalchemy import select, update, delete
from sqlalchemy.ext.asyncio import AsyncSession
import bcrypt

from app.models.member import ProjectInvite, ProjectMember
from app.models.personal_vault import PersonalVault, PersonalVaultFolder, PersonalVaultItem
from app.models.project import Project
from app.models.subscription import Subscription, SubscriptionPayment
from app.services.billing_service import BillingService, billing_enabled
from app.services.project_service import ProjectService
from app.strategies.exceptions import AccountOwnsSharedProjects
from app.models.user import (
    User,
    Session,
    TwoFactorChallenge,
    TwoFactorTrustedDevice,
    PasswordResetToken,
    EmailVerificationToken,
)
from app.config import settings


class AuthService:
    # Wrong codes allowed per 2FA challenge before it is locked out.
    MAX_2FA_CHALLENGE_ATTEMPTS = 5

    def __init__(self, db: AsyncSession):
        self.db = db

    async def _scalar_one_or_none(self, result):
        value = result.scalar_one_or_none()
        if inspect.isawaitable(value):
            value = await value
        return value

    def generate_kdf_salt(self) -> str:
        return base64.b64encode(os.urandom(32)).decode("ascii")

    async def ensure_kdf_salt(self, user: User) -> User:
        if not user.kdf_salt:
            user.kdf_salt = self.generate_kdf_salt()
            await self.db.flush()
        return user

    def hash_password(self, password: str) -> str:
        return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        # An account created with Google, GitHub or Discord has no password: nothing matches it.
        return bool(hashed_password) and bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))

    def generate_session_token(self) -> str:
        return secrets.token_urlsafe(64)

    def generate_two_factor_token(self) -> str:
        return secrets.token_urlsafe(48)

    def hash_token(self, token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    async def create_user(
        self,
        email: str,
        password: str,
        name: str,
        terms_version: Optional[str] = None
    ) -> User:
        """Creates the account only. The session starts at the first login, after the email is verified."""
        existing = await self.db.execute(
            select(User).where(User.email == email)
        )
        if existing.scalar_one_or_none():
            raise ValueError("Email already registered")

        user = User(
            id=uuid4(),
            email=email,
            name=name,
            password_hash=self.hash_password(password),
            kdf_salt=self.generate_kdf_salt(),
            email_verified=False,
            two_factor_enabled=False,
            # Evidence of acceptance of the Terms/Privacy Policy: timestamp plus
            # the version in force at signup (audit trail).
            terms_accepted_at=datetime.now(timezone.utc) if terms_version else None,
            terms_version=terms_version,
        )
        self.db.add(user)
        await self.db.flush()

        return user

    async def authenticate_user(
        self,
        email: str,
        password: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> tuple[User, Session]:
        user = await self.authenticate_credentials(email=email, password=password)
        session = await self.create_session_for_login(user=user, ip_address=ip_address, user_agent=user_agent)
        return user, session

    async def authenticate_credentials(
        self,
        email: str,
        password: str,
    ) -> User:
        result = await self.db.execute(
            select(User).where(User.email == email)
        )
        user = result.scalar_one_or_none()

        if not user or not self.verify_password(password, user.password_hash):
            raise ValueError("Invalid email or password")

        await self.ensure_kdf_salt(user)
        return user

    async def create_session_for_login(
        self,
        user: User,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> Session:
        await self.db.execute(
            update(User)
            .where(User.id == user.id)
            .values(last_login_at=datetime.now(timezone.utc))
        )
        await self.db.flush()

        # Re-fetch to get updated last_login_at
        result2 = await self.db.execute(
            select(User).where(User.id == user.id)
        )
        user = result2.scalar_one()
        await self.ensure_kdf_salt(user)

        session = await self.create_session(user.id, ip_address, user_agent)

        return session

    async def create_session(
        self,
        user_id: UUID,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        client: str = "web",
    ) -> Session:
        token = self.generate_session_token()
        expires_at = datetime.now(timezone.utc) + timedelta(days=settings.SESSION_EXPIRE_DAYS)

        # Enforce max active sessions limit: remove oldest if at capacity
        max_active = getattr(settings, 'SESSION_MAX_ACTIVE', 5)
        active_sessions = await self.get_user_sessions(user_id)
        if len(active_sessions) >= max_active:
            # Sort by created_at ascending and delete the oldest ones
            sessions_to_remove = active_sessions[max_active - 1:]
            for old_session in sessions_to_remove:
                await self.db.delete(old_session)
            await self.db.flush()

        session = Session(
            id=uuid4(),
            user_id=user_id,
            # Only the digest is persisted, so a database leak cannot be replayed
            # as a live session. This matches how CI tokens, API keys and 2FA
            # challenges are already stored.
            token=self.hash_token(token),
            expires_at=expires_at,
            ip_address=ip_address,
            user_agent=user_agent,
            client=client,
        )
        self.db.add(session)
        await self.db.flush()

        # Not persisted: the raw token is handed to the caller once (to set the
        # session cookie or to return to the CLI) and is never stored.
        session.plaintext_token = token

        return session

    async def validate_session(self, token: str) -> Optional[User]:
        _, user = await self.resolve_session(token)
        return user

    async def resolve_session(self, token: str) -> tuple[Optional[Session], Optional[User]]:
        """Valid session and its user, or (None, None). Callers that care about the
        session's origin (web vs CLI) read `session.client`."""
        if len(token) < 32:
            return None, None

        now = datetime.now(timezone.utc)
        inactivity_threshold = now - timedelta(days=settings.SESSION_INACTIVITY_DAYS)

        result = await self.db.execute(
            select(Session).where(
                Session.token == self.hash_token(token),
                Session.expires_at > now,
                Session.last_accessed_at > inactivity_threshold
            )
        )
        session = await self._scalar_one_or_none(result)

        if not session:
            return None, None

        # Update last_accessed_at on every successful validation
        session.last_accessed_at = now
        await self.db.flush()

        user_result = await self.db.execute(
            select(User).where(User.id == session.user_id)
        )
        user = await self._scalar_one_or_none(user_result)
        if user:
            await self.ensure_kdf_salt(user)
        return (session, user) if user else (None, None)

    async def invalidate_session(self, token: str) -> bool:
        result = await self.db.execute(
            select(Session).where(Session.token == self.hash_token(token))
        )
        session = result.scalar_one_or_none()

        if not session:
            return False

        await self.db.delete(session)
        return True

    async def get_session_by_token(self, token: str) -> Optional[Session]:
        """Look up an active (non-expired) session by its plaintext token."""
        now = datetime.now(timezone.utc)
        result = await self.db.execute(
            select(Session).where(
                Session.token == self.hash_token(token),
                Session.expires_at > now,
            )
        )
        return result.scalar_one_or_none()

    async def revoke_session(self, user_id: UUID, session_id: UUID) -> bool:
        """Revoke a single session owned by the given user.

        Returns True when the session existed and was deleted.
        """
        result = await self.db.execute(
            select(Session).where(
                Session.id == session_id,
                Session.user_id == user_id,
            )
        )
        session = result.scalar_one_or_none()

        if not session:
            return False

        await self.db.delete(session)
        return True

    async def revoke_all_sessions(
        self, user_id: UUID, exclude_session_id: Optional[UUID] = None
    ) -> int:
        """Revoke every active session of a user, optionally keeping one.

        Returns the number of sessions revoked.
        """
        now = datetime.now(timezone.utc)
        query = select(Session).where(
            Session.user_id == user_id,
            Session.expires_at > now,
        )
        if exclude_session_id is not None:
            query = query.where(Session.id != exclude_session_id)

        result = await self.db.execute(query)
        sessions = list(result.scalars().all())
        for session in sessions:
            await self.db.delete(session)
        return len(sessions)

    async def get_user_by_id(self, user_id: UUID) -> Optional[User]:
        result = await self.db.execute(
            select(User).where(User.id == user_id)
        )
        return result.scalar_one_or_none()

    async def get_invite_by_token(self, token: str) -> Optional[ProjectInvite]:
        """Lookup a pending invite by its token."""
        result = await self.db.execute(
            select(ProjectInvite).where(
                ProjectInvite.token == token,
                ProjectInvite.accepted_at.is_(None),
                ProjectInvite.revoked_at.is_(None),
                ProjectInvite.expires_at > datetime.now(timezone.utc)
            )
        )
        return result.scalar_one_or_none()

    async def accept_invite_by_token(self, token: str, user: User) -> Optional[ProjectInvite]:
        """Accept an invite using its token."""
        from app.strategies.invite_transitions import AcceptInviteStrategy
        from app.strategies.exceptions import DomainError, PlanLimitReached

        invite = await self.get_invite_by_token(token)
        if not invite:
            return None

        try:
            invite = await AcceptInviteStrategy().execute(
                db=self.db,
                invite=invite,
                project_id=invite.project_id,
                current_user=user
            )
        except PlanLimitReached:
            # A full project is a 402 the invitee can act on, not an "invalid invite".
            raise
        except DomainError:
            return None

        return invite

    async def get_user_sessions(self, user_id: UUID) -> list[Session]:
        now = datetime.now(timezone.utc)
        inactivity_threshold = now - timedelta(days=settings.SESSION_INACTIVITY_DAYS)

        result = await self.db.execute(
            select(Session)
            .where(Session.user_id == user_id)
            .where(Session.expires_at > now)
            .where(Session.last_accessed_at > inactivity_threshold)
            .order_by(Session.created_at.desc())
        )
        return list(result.scalars().all())

    async def cleanup_inactive_sessions(self) -> int:
        """Delete all sessions that have exceeded inactivity or expiration thresholds.

        Returns:
            Number of sessions deleted.
        """
        now = datetime.now(timezone.utc)
        inactivity_threshold = now - timedelta(days=settings.SESSION_INACTIVITY_DAYS)

        result = await self.db.execute(
            delete(Session).where(
                (Session.expires_at <= now) | (Session.last_accessed_at <= inactivity_threshold)
            )
        )
        await self.db.flush()
        return result.rowcount

    # ─── Password Reset ──────────────────────────────────────────────────────

    @staticmethod
    def _hash_bearer_token(token: str) -> str:
        """Hash a bearer token (reset/verification) for storage.

        These tokens grant account access; persisting them in plaintext means
        a database leak equals account takeover. Same pattern as session
        digests (audit P1 #2, 2026-10).
        """
        import hashlib

        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    async def create_password_reset(self, email: str) -> Optional[PasswordResetToken]:
        """Create a password reset token for the given email."""
        result = await self.db.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()
        if not user:
            return None

        # Invalidate any existing unused tokens for this user
        await self.db.execute(
            update(PasswordResetToken)
            .where(PasswordResetToken.user_id == user.id)
            .where(PasswordResetToken.used_at.is_(None))
            .where(PasswordResetToken.expires_at > datetime.now(timezone.utc))
            .values(used_at=datetime.now(timezone.utc))
        )

        token = secrets.token_urlsafe(48)
        expires_at = datetime.now(timezone.utc) + timedelta(hours=1)

        reset = PasswordResetToken(
            id=uuid4(),
            user_id=user.id,
            token=self._hash_bearer_token(token),
            expires_at=expires_at,
        )
        # Plaintext is handed to the caller (router/email) once and never
        # persisted — same contract as Session.plaintext_token.
        reset.plaintext_token = token
        self.db.add(reset)
        await self.db.flush()
        return reset

    async def validate_reset_token(self, token: str) -> Optional[User]:
        """Validate a password reset token and return the associated user."""
        result = await self.db.execute(
            select(PasswordResetToken)
            .where(PasswordResetToken.token == self._hash_bearer_token(token))
            .where(PasswordResetToken.expires_at > datetime.now(timezone.utc))
            .where(PasswordResetToken.used_at.is_(None))
        )
        reset = result.scalar_one_or_none()
        if not reset:
            return None

        user_result = await self.db.execute(
            select(User).where(User.id == reset.user_id)
        )
        return user_result.scalar_one_or_none()

    async def reset_password(self, token: str, new_password: str) -> bool:
        """Reset password using a valid token."""
        user = await self.validate_reset_token(token)
        if not user:
            return False

        # Update password
        user.password_hash = self.hash_password(new_password)
        await self.db.flush()

        # Mark token as used
        await self.db.execute(
            update(PasswordResetToken)
            .where(PasswordResetToken.token == self._hash_bearer_token(token))
            .values(used_at=datetime.now(timezone.utc))
        )

        # Invalidate all user sessions for security
        await self.db.execute(
            delete(Session).where(Session.user_id == user.id)
        )
        await self.db.flush()
        return True

    async def change_password(self, user: User, current_password: str, new_password: str) -> bool:
        """Change password for an authenticated user."""
        if not self.verify_password(current_password, user.password_hash):
            return False

        user.password_hash = self.hash_password(new_password)
        await self.db.flush()

        # Invalidate all other sessions (keep current if possible, but for simplicity invalidate all)
        await self.db.execute(
            delete(Session).where(Session.user_id == user.id)
        )
        await self.db.flush()
        return True

    # ─── Profile Management ──────────────────────────────────────────────────

    async def update_profile(self, user: User, name: Optional[str] = None, email: Optional[str] = None) -> User:
        """Update user profile fields."""
        if name is not None:
            user.name = name
        if email is not None:
            # Check email uniqueness
            existing = await self.db.execute(
                select(User).where(User.email == email).where(User.id != user.id)
            )
            if existing.scalar_one_or_none():
                raise ValueError("Email already in use")
            user.email = email
            user.email_verified = False

        await self.db.flush()
        await self.db.refresh(user)
        return user

    async def update_avatar(self, user: User, avatar_url: Optional[str] = None) -> User:
        """Update user's avatar URL."""
        user.avatar_url = avatar_url
        await self.db.flush()
        await self.db.refresh(user)
        return user

    async def delete_account(self, user: User) -> bool:
        """Permanently delete user account and all associated data, the projects it owns included.

        Raises AccountOwnsSharedProjects when other people use one of them, and BillingProviderError when
        Mercado Pago cannot be reached. The caller rolls back: the account stays as it was.
        """
        # Locked, so no subscription starts and nobody joins a project while this runs.
        await self.db.execute(select(User.id).where(User.id == user.id).with_for_update())
        owned = list(await self.db.scalars(
            select(Project).where(Project.owner_id == user.id).order_by(Project.name).with_for_update()
        ))
        shared = set(await self.db.scalars(
            select(ProjectMember.project_id)
            .where(ProjectMember.project_id.in_([project.id for project in owned]), ProjectMember.user_id != user.id)
        ))
        if shared:
            raise AccountOwnsSharedProjects(
                [{"id": str(project.id), "name": project.name} for project in owned if project.id in shared]
            )

        billing = BillingService(self.db) if billing_enabled() else None
        charging = await billing.charging_ids(user) if billing else []
        for project in owned:
            await ProjectService(self.db).delete_project(project.id)
        subscriptions = select(Subscription.id).where(Subscription.user_id == user.id)
        await self.db.execute(delete(SubscriptionPayment).where(SubscriptionPayment.subscription_id.in_(subscriptions)))
        await self.db.execute(delete(Subscription).where(Subscription.user_id == user.id))
        # Delete all sessions
        await self.db.execute(delete(Session).where(Session.user_id == user.id))
        # Delete all password reset tokens
        await self.db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user.id))
        # Delete all email verification tokens
        await self.db.execute(delete(EmailVerificationToken).where(EmailVerificationToken.user_id == user.id))
        # Personal vault (cofre pessoal): explicit, so it never depends on DB-level CASCADE
        await self.db.execute(delete(PersonalVaultItem).where(PersonalVaultItem.user_id == user.id))
        await self.db.execute(delete(PersonalVaultFolder).where(PersonalVaultFolder.user_id == user.id))
        await self.db.execute(delete(PersonalVault).where(PersonalVault.user_id == user.id))
        # The user model has cascade deletes for OAuth accounts and memberships
        await self.db.delete(user)
        await self.db.flush()
        # Last, once the database accepted everything: this is the only step a rollback does not undo. A
        # subscription must not keep charging a deleted account, so a failure here keeps the account.
        if billing:
            await billing.stop_charging(charging)
        return True

    # ─── Two-Factor Authentication ───────────────────────────────────────────

    def _hash_backup_code(self, code: str) -> str:
        import hashlib
        return hashlib.sha256(code.encode("utf-8")).hexdigest()

    async def setup_2fa(self, user: User) -> tuple[str, list[str]]:
        """Generate and store a new 2FA secret for the user.

        Returns a tuple of (otpauth_uri, backup_codes).
        Backup codes are stored as SHA-256 hashes in the database.
        """
        import pyotp

        secret = pyotp.random_base32()
        user.two_factor_secret = secret.encode("utf-8")

        # Generate 10 backup codes (8 hex chars each)
        backup_codes = [secrets.token_hex(4).upper() for _ in range(10)]
        user.two_factor_backup_codes = [self._hash_backup_code(c) for c in backup_codes]

        await self.db.flush()

        # Build otpauth URI for QR code
        uri = pyotp.totp.TOTP(secret).provisioning_uri(
            name=user.email,
            issuer_name="CriptEnv"
        )
        return uri, backup_codes

    def _verify_totp_code(self, user: User, code: str) -> bool:
        import pyotp

        if not user.two_factor_secret:
            return False

        secret = user.two_factor_secret.decode("utf-8")
        totp = pyotp.TOTP(secret)
        return bool(totp.verify(code, valid_window=1))

    async def verify_and_enable_2fa(self, user: User, code: str) -> bool:
        """Verify a TOTP code and enable 2FA."""
        if not self._verify_totp_code(user, code):
            return False

        user.two_factor_enabled = True
        await self.db.flush()
        return True

    async def create_two_factor_challenge(
        self,
        user_id: UUID,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> tuple[str, TwoFactorChallenge]:
        token = self.generate_two_factor_token()
        challenge = TwoFactorChallenge(
            id=uuid4(),
            user_id=user_id,
            token_hash=self.hash_token(token),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.db.add(challenge)
        await self.db.flush()
        return token, challenge

    async def is_trusted_two_factor_device(
        self,
        user_id: UUID,
        device_token: Optional[str],
        user_agent: Optional[str] = None,
    ) -> bool:
        if not device_token:
            return False

        result = await self.db.execute(
            select(TwoFactorTrustedDevice).where(
                TwoFactorTrustedDevice.user_id == user_id,
                TwoFactorTrustedDevice.token_hash == self.hash_token(device_token),
                TwoFactorTrustedDevice.expires_at > datetime.now(timezone.utc),
                TwoFactorTrustedDevice.revoked_at.is_(None),
            )
        )
        device = await self._scalar_one_or_none(result)
        if not device:
            return False

        if device.user_agent != user_agent:
            return False

        device.last_used_at = datetime.now(timezone.utc)
        await self.db.flush()
        return True

    async def create_trusted_two_factor_device(
        self,
        user_id: UUID,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> tuple[str, TwoFactorTrustedDevice]:
        token = self.generate_two_factor_token()
        device = TwoFactorTrustedDevice(
            id=uuid4(),
            user_id=user_id,
            token_hash=self.hash_token(token),
            expires_at=datetime.now(timezone.utc) + timedelta(days=30),
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.db.add(device)
        await self.db.flush()
        return token, device

    async def complete_two_factor_challenge(
        self,
        challenge_token: str,
        code: str,
        remember_device: bool,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> tuple[User, Session, Optional[str]]:
        result = await self.db.execute(
            select(TwoFactorChallenge).where(
                TwoFactorChallenge.token_hash == self.hash_token(challenge_token),
                TwoFactorChallenge.expires_at > datetime.now(timezone.utc),
                TwoFactorChallenge.consumed_at.is_(None),
            )
        )
        challenge = await self._scalar_one_or_none(result)
        if not challenge:
            raise ValueError("Invalid or expired 2FA challenge")

        user = await self.get_user_by_id(challenge.user_id)
        if not user or not user.two_factor_enabled:
            raise ValueError("Invalid or expired 2FA challenge")

        # Per-challenge brute-force lockout: once the attempt budget is
        # spent the challenge is consumed and the user must start a new one
        # (audit P2 #11, 2026-10 — the IP rate limit alone allowed
        # distributed guessing within the 10-minute window).
        if (challenge.failed_attempts or 0) >= self.MAX_2FA_CHALLENGE_ATTEMPTS:
            challenge.consumed_at = datetime.now(timezone.utc)
            await self.db.flush()
            raise ValueError("Too many invalid attempts; start a new 2FA challenge")

        if not await self.verify_two_factor_code(user, code):
            challenge.failed_attempts = (challenge.failed_attempts or 0) + 1
            if challenge.failed_attempts >= self.MAX_2FA_CHALLENGE_ATTEMPTS:
                challenge.consumed_at = datetime.now(timezone.utc)
            await self.db.flush()
            raise ValueError("Invalid verification code")

        challenge.consumed_at = datetime.now(timezone.utc)
        session = await self.create_session_for_login(
            user=user,
            ip_address=ip_address,
            user_agent=user_agent,
        )

        trusted_token = None
        if remember_device:
            trusted_token, _device = await self.create_trusted_two_factor_device(
                user_id=user.id,
                ip_address=ip_address,
                user_agent=user_agent,
            )

        await self.db.flush()
        return user, session, trusted_token

    async def verify_two_factor_code(self, user: User, code: str) -> bool:
        """A code from the authenticator or, failing that, an unused backup code (spent on use)."""
        normalized_code = code.strip().replace(" ", "").upper()
        if self._verify_totp_code(user, normalized_code):
            return True
        return await self.verify_backup_code(user, normalized_code)

    async def verify_backup_code(self, user: User, code: str) -> bool:
        """Verify a backup code and remove it from the user's list."""
        if not user.two_factor_backup_codes:
            return False

        code_hash = self._hash_backup_code(code)
        if code_hash in user.two_factor_backup_codes:
            user.two_factor_backup_codes = [
                h for h in user.two_factor_backup_codes if h != code_hash
            ]
            await self.db.flush()
            return True
        return False

    async def disable_2fa(self, user: User) -> None:
        """Turn 2FA off. Who asked for it was checked by the route."""
        user.two_factor_enabled = False
        user.two_factor_secret = None
        user.two_factor_backup_codes = []
        await self.db.flush()

    # ─── Email Verification ──────────────────────────────────────────────────

    async def create_email_verification(self, email: str) -> Optional[EmailVerificationToken]:
        """Create an email verification token for the given email."""
        result = await self.db.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()
        if not user:
            return None

        # If already verified, no need to create token
        if user.email_verified:
            return None

        # Invalidate any existing unused tokens for this user
        await self.db.execute(
            update(EmailVerificationToken)
            .where(EmailVerificationToken.user_id == user.id)
            .where(EmailVerificationToken.used_at.is_(None))
            .where(EmailVerificationToken.expires_at > datetime.now(timezone.utc))
            .values(used_at=datetime.now(timezone.utc))
        )

        token = secrets.token_urlsafe(48)
        expires_at = datetime.now(timezone.utc) + timedelta(hours=24)

        verification = EmailVerificationToken(
            id=uuid4(),
            user_id=user.id,
            token=self._hash_bearer_token(token),
            expires_at=expires_at,
        )
        verification.plaintext_token = token
        self.db.add(verification)
        await self.db.flush()
        return verification

    async def verify_email(self, token: str) -> Optional[User]:
        """Verify an email using a valid token and return the associated user."""
        result = await self.db.execute(
            select(EmailVerificationToken)
            .where(EmailVerificationToken.token == self._hash_bearer_token(token))
            .where(EmailVerificationToken.expires_at > datetime.now(timezone.utc))
            .where(EmailVerificationToken.used_at.is_(None))
        )
        verification = result.scalar_one_or_none()
        if not verification:
            return None

        # Mark token as used
        verification.used_at = datetime.now(timezone.utc)

        # Mark user as verified
        user_result = await self.db.execute(
            select(User).where(User.id == verification.user_id)
        )
        user = user_result.scalar_one_or_none()
        if user:
            user.email_verified = True
            await self.db.flush()
        return user
