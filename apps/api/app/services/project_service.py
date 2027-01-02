import re
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID, uuid4

import bcrypt
from fastapi import HTTPException
from sqlalchemy import delete, select, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.project import Project
from app.models.environment import Environment
from app.models.user import User
from app.services.environment_inheritance import is_gone
from app.services.plan_limits import PlanLimits
from app.models.member import CISession, ProjectMember
from app.models.secret_expiration import SecretExpiration, SecretRotation
from app.strategies.access import get_access_strategy
from app.strategies.exceptions import MemberNotAccepted

MAX_SLUG_LENGTH = 50
MIN_SLUG_LENGTH = 2
FALLBACK_SLUG = "project"


def _normalize_slug(value: str) -> str:
    slug = value.lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    slug = re.sub(r"-{2,}", "-", slug).strip("-")
    slug = slug[:MAX_SLUG_LENGTH].strip("-")
    return slug if len(slug) >= MIN_SLUG_LENGTH else FALLBACK_SLUG


def _slug_with_suffix(base_slug: str, counter: int) -> str:
    suffix = f"-{counter}"
    available = MAX_SLUG_LENGTH - len(suffix)
    trimmed_base = base_slug[:available].strip("-") or FALLBACK_SLUG[:available].strip("-")
    if len(trimmed_base) < MIN_SLUG_LENGTH:
        trimmed_base = FALLBACK_SLUG[:available]
    return f"{trimmed_base}{suffix}"


def _generate_slug(name: str) -> str:
    """Generate a URL-safe slug from a project name."""
    return _normalize_slug(name)


class ProjectService:
    def __init__(self, db: AsyncSession):
        self.db = db

    @staticmethod
    def _sanitize_settings(settings: Optional[dict]) -> dict:
        next_settings = dict(settings or {})
        next_settings.pop("vault", None)
        return next_settings

    @staticmethod
    def hash_vault_proof(vault_proof: str) -> str:
        return bcrypt.hashpw(vault_proof.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    @staticmethod
    def verify_vault_proof(project: Project, vault_proof: str | None) -> bool:
        if not vault_proof:
            return False

        vault_settings = (project.settings or {}).get("vault")
        if not isinstance(vault_settings, dict):
            return True

        proof_hash = vault_settings.get("proof_hash")
        if not proof_hash:
            return False

        return bcrypt.checkpw(vault_proof.encode("utf-8"), proof_hash.encode("utf-8"))

    @staticmethod
    def has_vault_config(project: Project) -> bool:
        vault_settings = (project.settings or {}).get("vault")
        return isinstance(vault_settings, dict) and vault_settings.get("version") == 1

    @classmethod
    def build_vault_settings(cls, vault_config, vault_proof: str) -> dict:
        config = vault_config.model_dump() if hasattr(vault_config, "model_dump") else dict(vault_config)
        config["proof_hash"] = cls.hash_vault_proof(vault_proof)
        return config

    async def create_project(
        self,
        owner_id: UUID,
        name: str,
        slug: Optional[str] = None,
        description: Optional[str] = None,
        encryption_key_id: Optional[str] = None,
        settings: Optional[dict] = None,
        vault_config=None,
        vault_proof: Optional[str] = None,
    ) -> Project:
        if vault_config is None or not vault_proof:
            raise ValueError("Project vault configuration is required")

        base_slug = _generate_slug(slug or name)
        slug = base_slug
        counter = 1

        while True:
            existing = await self.db.execute(
                select(Project).where(Project.slug == slug)
            )
            if not existing.scalar_one_or_none():
                break
            slug = _slug_with_suffix(base_slug, counter)
            counter += 1

        safe_settings = self._sanitize_settings(settings)
        safe_settings["vault"] = self.build_vault_settings(vault_config, vault_proof)

        project = Project(
            id=uuid4(),
            owner_id=owner_id,
            name=name,
            slug=slug,
            description=description,
            encryption_key_id=encryption_key_id,
            settings=safe_settings,
            archived=False
        )
        self.db.add(project)
        await self.db.flush()

        member = ProjectMember(
            id=uuid4(),
            project_id=project.id,
            user_id=owner_id,
            role="owner",
            invited_by=owner_id,
            accepted_at=datetime.now(timezone.utc),
        )
        self.db.add(member)

        default_env = Environment(
            id=uuid4(),
            project_id=project.id,
            name="production",
            display_name="Production",
            is_default=True,
            secrets_version=0
        )
        self.db.add(default_env)

        staging_env = Environment(
            id=uuid4(),
            project_id=project.id,
            name="staging",
            display_name="Staging",
            is_default=False,
            secrets_version=0
        )
        self.db.add(staging_env)

        dev_env = Environment(
            id=uuid4(),
            project_id=project.id,
            name="development",
            display_name="Development",
            is_default=False,
            secrets_version=0
        )
        self.db.add(dev_env)

        await self.db.flush()

        return project

    async def get_project(self, project_id: UUID) -> Optional[Project]:
        result = await self.db.execute(
            select(Project).where(Project.id == project_id)
        )
        return result.scalar_one_or_none()

    async def get_project_by_slug(self, slug: str) -> Optional[Project]:
        result = await self.db.execute(
            select(Project).where(Project.slug == slug)
        )
        return result.scalar_one_or_none()

    async def list_user_projects(
        self,
        user_id: UUID,
        include_archived: bool = False
    ) -> list[Project]:
        query = (
            select(Project)
            .join(ProjectMember, ProjectMember.project_id == Project.id)
            .where(ProjectMember.user_id == user_id)
        )

        if not include_archived:
            query = query.where(Project.archived == False)

        query = query.order_by(Project.updated_at.desc())

        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def list_user_projects_with_roles(
        self,
        user_id: UUID,
        include_archived: bool = False
    ) -> list[tuple[Project, str]]:
        query = (
            select(Project, ProjectMember.role)
            .join(ProjectMember, ProjectMember.project_id == Project.id)
            .where(ProjectMember.user_id == user_id)
        )

        if not include_archived:
            query = query.where(Project.archived == False)

        query = query.order_by(Project.updated_at.desc())

        result = await self.db.execute(query)
        return [(project, role) for project, role in result.all()]

    async def update_project(
        self,
        project_id: UUID,
        name: Optional[str] = None,
        description: Optional[str] = None,
        settings: Optional[dict] = None,
        archived: Optional[bool] = None
    ) -> Optional[Project]:
        project = await self.get_project(project_id)
        if not project:
            return None

        if name is not None:
            project.name = name
        if description is not None:
            project.description = description
        if settings is not None:
            current_settings = dict(project.settings or {})
            next_settings = self._sanitize_settings(settings)
            if "vault" in current_settings:
                next_settings["vault"] = current_settings["vault"]
            project.settings = next_settings
        if archived is not None:
            project.archived = archived

        await self.db.flush()
        await self.db.refresh(project)
        return project

    async def update_vault_settings(self, project_id: UUID, vault_config, vault_proof: str) -> Optional[Project]:
        project = await self.get_project(project_id)
        if not project:
            return None

        settings = dict(project.settings or {})
        settings["vault"] = self.build_vault_settings(vault_config, vault_proof)
        project.settings = settings
        await self.db.flush()
        await self.db.refresh(project)
        return project

    async def lock(self, project_id: UUID) -> None:
        """Hold the project until this request ends: who owns it, the roles in it and its end change one at a
        time. Call it before reading the caller's role, so what was read stays true."""
        await self.db.execute(select(Project.id).where(Project.id == project_id).with_for_update())

    async def delete_project(self, project_id: UUID) -> bool:
        # Locked: a row added to the project meanwhile (an audit entry, a member) would make the database refuse.
        project = await self.db.scalar(select(Project).where(Project.id == project_id).with_for_update())
        if not project:
            return False

        # Children point at their parent with ON DELETE RESTRICT, and the ORM does not order the
        # environments it cascades: unlink them first so the whole project goes in one statement order.
        await self.db.execute(
            update(Environment).where(Environment.project_id == project_id).values(parent_id=None)
            .execution_options(synchronize_session=False)
        )
        # These point at the project but are not mapped from it, so the ORM leaves them and the database refuses.
        for model in (SecretExpiration, SecretRotation, CISession):
            await self.db.execute(delete(model).where(model.project_id == project_id))
        await self.db.delete(project)
        await self.db.flush()
        return True

    async def transfer(self, project_id: UUID, owner_id: UUID, member_id: UUID) -> Optional[tuple[Project, User]]:
        """Make a member the owner; the previous owner stays as admin. Returns the project and its new owner,
        or None when the project is not `owner_id`'s any more or the member is not in it. Somebody who never
        accepted an invite is refused (MemberNotAccepted): a project cannot be pushed onto a stranger.

        The project then follows the new owner's plan. It takes one of their project slots, so a full plan
        refuses it (PlanLimitReached); what passes their other limits stays, as after a downgrade.
        """
        project = await self.db.scalar(
            select(Project).where(Project.id == project_id, Project.owner_id == owner_id).with_for_update()
        )
        member = await self.db.scalar(
            select(ProjectMember).where(
                ProjectMember.id == member_id, ProjectMember.project_id == project_id, ProjectMember.user_id != owner_id
            )
        )
        if project is None or member is None:
            return None
        if member.accepted_at is None:
            raise MemberNotAccepted()
        # Locked: two projects handed to the same person at once count one after the other. `key_share` lets
        # their own requests go on: each writes an audit entry that points at them, and would deadlock with this.
        new_owner = await self.db.scalar(select(User).where(User.id == member.user_id).with_for_update(key_share=True))
        if new_owner is None:
            return None  # they have just deleted their account
        await PlanLimits(self.db).check_projects(new_owner)

        await self.db.execute(
            update(ProjectMember)
            .where(ProjectMember.project_id == project_id, ProjectMember.user_id == owner_id)
            .values(role="admin", accepted_at=func.coalesce(ProjectMember.accepted_at, ProjectMember.created_at))
        )
        member.role = "owner"
        project.owner_id = new_owner.id
        await self.db.flush()
        await self.db.refresh(project)
        return project, new_owner

    async def active_environment_names(self, project_id: UUID) -> list[str]:
        result = await self.db.execute(
            select(Environment)
            .where(Environment.project_id == project_id, Environment.archived.is_(False))
            .order_by(Environment.name)
        )
        # An expired child is gone even before the cleanup job deletes it.
        return [env.name for env in result.scalars().all() if not is_gone(env)]

    async def validate_environment_scope(
        self, project_id: UUID, scope: Optional[str]
    ) -> Optional[str]:
        """Return the normalized scope, or raise 422 if it names no active environment.

        A credential scoped to a nonexistent environment authenticates but sees
        nothing, so reject it at creation instead of failing silently later.
        """
        scope = (scope or "").strip() or None
        if scope is None:
            return None
        names = await self.active_environment_names(project_id)
        if scope not in names:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Environment '{scope}' does not exist in this project. "
                    f"Valid environments: {', '.join(names) or '(none)'}"
                ),
            )
        return scope

    async def check_user_access(
        self,
        user_id: UUID,
        project_id: UUID,
        required_role: Optional[str] = None
    ) -> Optional[ProjectMember]:
        result = await self.db.execute(
            select(ProjectMember).where(
                ProjectMember.user_id == user_id,
                ProjectMember.project_id == project_id
            )
        )
        member = result.scalar_one_or_none()

        if not member:
            return None

        access_strategy = get_access_strategy(required_role)
        if not access_strategy.can_access(member.role):
            return None

        return member

    async def get_project_member_count(self, project_id: UUID) -> int:
        result = await self.db.execute(
            select(func.count(ProjectMember.id))
            .where(ProjectMember.project_id == project_id)
        )
        return result.scalar() or 0
