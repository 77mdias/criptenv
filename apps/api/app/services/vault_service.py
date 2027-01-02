import hashlib
from typing import Optional
from uuid import UUID

from sqlalchemy import delete, select, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.vault import VaultBlob
from app.models.environment import Environment
from app.models.secret_expiration import SecretExpiration
from app.services import secret_versions
from app.services.environment_inheritance import is_gone
from app.strategies.exceptions import VaultConflict
from app.strategies.vault_push import ReplaceAllVaultBlobsStrategy, VaultPushStrategy


def compute_blob_checksum(key_id: str, iv: str, ciphertext: str, auth_tag: str) -> str:
    """Return the canonical remote vault digest for a blob envelope.

    This is the convention used by the web client (`encryptVault`) and by
    `apps/cli/src/criptenv/remote_vault.py`:
    ``sha256(f"{key_id}:{iv}:{ciphertext}:{auth_tag}")``. It is derived from the
    envelope metadata alone, so the server can (re)compute it without ever
    seeing plaintext — which keeps the zero-knowledge guarantee intact.
    """
    return hashlib.sha256(
        f"{key_id}:{iv}:{ciphertext}:{auth_tag}".encode("utf-8")
    ).hexdigest()


class VaultService:
    def __init__(self, db: AsyncSession, push_strategy: VaultPushStrategy | None = None):
        self.db = db
        self.push_strategy = push_strategy or ReplaceAllVaultBlobsStrategy()

    async def _get_active_environment(self, project_id: UUID, environment_id: UUID) -> Environment:
        env_result = await self.db.execute(
            select(Environment).where(
                Environment.id == environment_id,
                Environment.project_id == project_id,
            )
        )
        environment = env_result.scalar_one_or_none()

        if is_gone(environment):
            raise ValueError("Environment not found")

        return environment

    async def _claim_next_version(
        self,
        environment: Environment,
        expected_version: Optional[int] = None,
    ) -> int:
        """Atomically claim the next vault version (optimistic concurrency).

        A read-then-write check is racy: two concurrent pushes with the same
        ``expected_version`` would both pass and one write would be lost
        silently. This bumps the version with a single conditional
        ``UPDATE ... WHERE secrets_version = <expected>``, so exactly one
        concurrent writer can win (audit P1 #3, 2026-10).
        """
        observed = environment.secrets_version
        guard = expected_version if expected_version is not None else observed

        result = await self.db.execute(
            update(Environment)
            .where(
                Environment.id == environment.id,
                Environment.secrets_version == guard,
            )
            .values(secrets_version=Environment.secrets_version + 1)
            .execution_options(synchronize_session=False)
        )

        if result.rowcount == 0:
            # Another writer bumped the version between our read and this
            # UPDATE — report the live version to the loser.
            await self.db.refresh(environment)
            raise ConflictError(
                current_version=environment.secrets_version,
                expected_version=expected_version if expected_version is not None else observed,
            )

        return guard + 1

    async def push_blobs(
        self,
        project_id: UUID,
        environment_id: UUID,
        blobs: list[dict],
        expected_version: Optional[int] = None,
        unset_keys: Optional[list[str]] = None,
        replaced_by: Optional[UUID] = None,
        keep_history: bool = True,
    ) -> tuple[list[VaultBlob], bool]:
        """Replace the environment's own blobs. `unset_keys` (children only) replaces the inherited keys it
        hides; None keeps the current ones. A key pushed with a value is never unset at the same time.
        Values that change go to the history, under `replaced_by`; a re-encryption (rekey) passes
        `keep_history=False`, since the old envelopes cannot be opened with the new password."""
        # Ours, never the client's: the first CLI sent the hash of the value itself as the checksum, and a value
        # that did not change is sent back as it came.
        blobs = [
            {**blob, "checksum": compute_blob_checksum(blob["key_id"], blob["iv"], blob["ciphertext"], blob["auth_tag"])}
            for blob in blobs
        ]
        environment = await self._get_active_environment(project_id, environment_id)
        if unset_keys and getattr(environment, "parent_id", None) is None:
            raise UnsetOnRootEnvironment()

        if expected_version is not None and environment.secrets_version != expected_version:
            raise ConflictError(
                current_version=environment.secrets_version,
                expected_version=expected_version
            )

        # Atomic OCC claim — concurrent pushes with the same expected_version
        # cannot both proceed (see _claim_next_version).
        new_version = await self._claim_next_version(environment, expected_version)

        if keep_history:
            await secret_versions.before_push(self.db, environment_id, blobs, replaced_by)
        created_blobs = await self.push_strategy.push(
            db=self.db,
            project_id=project_id,
            environment_id=environment_id,
            blobs=blobs,
            version=new_version
        )

        # Deleted means gone, its deadline too: one created later with the same name would inherit it.
        await self.db.execute(
            delete(SecretExpiration)
            .where(
                SecretExpiration.environment_id == environment_id,
                SecretExpiration.secret_key.not_in([blob["key_id"] for blob in blobs]),
            )
            .execution_options(synchronize_session=False)
        )

        environment.secrets_version = new_version
        pushed = {blob["key_id"] for blob in blobs}
        hidden = (getattr(environment, "unset_keys", None) or []) if unset_keys is None else unset_keys
        environment.unset_keys = sorted(set(hidden) - pushed)
        await self.db.flush()

        # Refresh blobs to load server-generated columns
        for blob in created_blobs:
            await self.db.refresh(blob)

        return created_blobs, False

    async def describe_push(
        self,
        project_id: UUID,
        environment_id: UUID,
        blobs: list[dict],
        unset_keys: Optional[list[str]] = None,
    ) -> dict[str, list[str]]:
        """Key names a push adds, updates (new ciphertext), removes, unsets and un-unsets. For the audit
        log: names only, never a value."""
        environment = await self._get_active_environment(project_id, environment_id)
        rows = await self.db.execute(
            select(VaultBlob.key_id, VaultBlob.iv, VaultBlob.ciphertext, VaultBlob.auth_tag)
            .where(VaultBlob.environment_id == environment_id)
        )
        # The envelope, not the checksum: that one is whatever the client says it is.
        before = {key: secret_versions.envelope(*sealed) for key, *sealed in rows.all()}
        after = {b["key_id"]: secret_versions.envelope(b["iv"], b["ciphertext"], b["auth_tag"]) for b in blobs}
        old_unset = set(environment.unset_keys or [])
        new_unset = (old_unset if unset_keys is None else set(unset_keys)) - set(after)
        changes = {
            "added": sorted(set(after) - set(before)),
            "updated": sorted(k for k in set(after) & set(before) if after[k] != before[k]),
            "removed": sorted(set(before) - set(after)),
            "unset": sorted(new_unset - old_unset),
            "restored": sorted(old_unset - new_unset),
        }
        return {name: keys for name, keys in changes.items() if keys}

    async def removes_keys(
        self,
        project_id: UUID,
        environment_id: UUID,
        pushed_key_ids: set[str],
        expected_version: Optional[int] = None,
    ) -> bool:
        """Whether a push with these key ids would drop a secret the environment has now.

        A push that is stale anyway drops nothing: push_blobs refuses it with a conflict.
        """
        environment = await self._get_active_environment(project_id, environment_id)
        if expected_version is not None and environment.secrets_version != expected_version:
            return False

        result = await self.db.execute(
            select(VaultBlob.key_id).where(
                VaultBlob.environment_id == environment_id,
                VaultBlob.project_id == project_id,
            )
        )
        return any(key_id not in pushed_key_ids for key_id in result.scalars().all())

    async def pull_blobs(
        self,
        project_id: UUID,
        environment_id: UUID
    ) -> tuple[list[VaultBlob], int]:
        environment = await self._get_active_environment(project_id, environment_id)

        result = await self.db.execute(
            select(VaultBlob)
            .where(
                VaultBlob.environment_id == environment_id,
                VaultBlob.project_id == project_id
            )
            .order_by(VaultBlob.created_at)
        )
        blobs = list(result.scalars().all())

        return blobs, environment.secrets_version

    async def get_blob_count(self, project_id: UUID, environment_id: UUID) -> int:
        await self._get_active_environment(project_id, environment_id)

        result = await self.db.execute(
            select(func.count(VaultBlob.id))
            .where(
                VaultBlob.environment_id == environment_id,
                VaultBlob.project_id == project_id,
            )
        )
        return result.scalar() or 0

    async def get_unset_keys(self, project_id: UUID, environment_id: UUID) -> list[str]:
        environment = await self._get_active_environment(project_id, environment_id)
        return list(environment.unset_keys or [])

    async def get_environment_version(self, project_id: UUID, environment_id: UUID) -> int:
        environment = await self._get_active_environment(project_id, environment_id)
        return environment.secrets_version


ConflictError = VaultConflict


class UnsetOnRootEnvironment(ValueError):
    """Only a child environment can hide inherited keys: a root one has nothing to inherit."""

    def __init__(self):
        super().__init__("Only a child environment can unset inherited keys")
