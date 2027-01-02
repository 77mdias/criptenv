"""Previous values of each secret, encrypted. Kept so a wrong save can be looked up.

The rules, all enforced here:
  - only a value that really changed is kept (same envelope = same value, nothing to keep);
  - the last KEEP per key and environment, up to MAX_SIZE per environment; older ones are dropped;
  - deleting a secret deletes its history: deleted means gone;
  - changing the vault password deletes the project's history, which the new password could not open and
    the old one, maybe leaked, still could;
  - opening a restricted environment to the team deletes its history: whoever opens it sees the current
    values, not the ones from when it was closed.
"""
from datetime import datetime, timezone
from typing import Iterable, Optional
from uuid import UUID, uuid4

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.models.vault import SecretVersion, VaultBlob

KEEP = 10
# Characters of envelope per environment. Values have no size limit, so without this the history would
# multiply by ten what an account can make the server store.
MAX_SIZE = 5_000_000


def envelope(iv: str, ciphertext: str, auth_tag: str) -> tuple[str, str, str]:
    return str(iv), str(ciphertext), str(auth_tag)


async def keep(db: AsyncSession, blobs: Iterable[VaultBlob], replaced_by: Optional[UUID]) -> None:
    """Archive these blobs, about to be replaced, and drop what goes past the limits."""
    blobs = list(blobs)
    if not blobs:
        return
    now = datetime.now(timezone.utc)
    db.add_all([
        SecretVersion(
            id=uuid4(), project_id=blob.project_id, environment_id=blob.environment_id, key_id=blob.key_id,
            iv=blob.iv, ciphertext=blob.ciphertext, auth_tag=blob.auth_tag, version=blob.version,
            replaced_at=now, replaced_by=replaced_by,
        )
        for blob in blobs
    ])
    await db.flush()
    newest_first = (SecretVersion.replaced_at.desc(), SecretVersion.version.desc(), SecretVersion.id)
    size = func.length(SecretVersion.iv) + func.length(SecretVersion.ciphertext) + func.length(SecretVersion.auth_tag)
    ranked = (
        select(
            SecretVersion.id,
            func.row_number().over(partition_by=SecretVersion.key_id, order_by=newest_first).label("position"),
            func.sum(size).over(order_by=newest_first).label("total"),
        )
        .where(SecretVersion.environment_id == blobs[0].environment_id)
        .subquery()
    )
    await db.execute(
        delete(SecretVersion)
        .where(SecretVersion.id.in_(
            select(ranked.c.id).where(or_(ranked.c.position > KEEP, ranked.c.total > MAX_SIZE))
        ))
        .execution_options(synchronize_session=False)
    )


async def before_push(
    db: AsyncSession, environment_id: UUID, pushed: list[dict], replaced_by: Optional[UUID]
) -> None:
    """A push replaces every blob of the environment: keep the ones whose value changes, forget the ones
    whose secret is deleted. Call it before the push touches the blobs."""
    after = {blob["key_id"]: envelope(blob["iv"], blob["ciphertext"], blob["auth_tag"]) for blob in pushed}
    current = list(await db.scalars(select(VaultBlob).where(VaultBlob.environment_id == environment_id)))
    await keep(
        db,
        [b for b in current if b.key_id in after and after[b.key_id] != envelope(b.iv, b.ciphertext, b.auth_tag)],
        replaced_by,
    )
    # By absence, not by what this push drops: nothing may be left of a key that is not there.
    await db.execute(
        delete(SecretVersion)
        .where(SecretVersion.environment_id == environment_id, SecretVersion.key_id.not_in(list(after)))
        .execution_options(synchronize_session=False)
    )


async def forget_project(db: AsyncSession, project_id: UUID) -> None:
    await db.execute(
        delete(SecretVersion)
        .where(SecretVersion.project_id == project_id)
        .execution_options(synchronize_session=False)
    )


async def forget_environment(db: AsyncSession, environment_id: UUID) -> None:
    await db.execute(
        delete(SecretVersion)
        .where(SecretVersion.environment_id == environment_id)
        .execution_options(synchronize_session=False)
    )


async def list_versions(db: AsyncSession, environment_id: UUID, key_id: str) -> list[tuple[SecretVersion, Optional[str]]]:
    """(version, name of who replaced it), newest first."""
    rows = await db.execute(
        select(SecretVersion, User.name)
        .outerjoin(User, User.id == SecretVersion.replaced_by)
        .where(SecretVersion.environment_id == environment_id, SecretVersion.key_id == key_id)
        .order_by(SecretVersion.replaced_at.desc(), SecretVersion.version.desc())
    )
    return [(version, name) for version, name in rows.all()]


async def get_version(
    db: AsyncSession, environment_id: UUID, key_id: str, version_id: UUID
) -> Optional[SecretVersion]:
    return await db.scalar(
        select(SecretVersion).where(
            SecretVersion.id == version_id,
            SecretVersion.environment_id == environment_id,
            SecretVersion.key_id == key_id,
        )
    )
