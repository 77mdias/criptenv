"""Deleting a project, a CI token and an account, with a row in every table that points at a project.

Foreign keys are enforced here: the shared in-memory database ignores them, which is how these deletions
broke unnoticed. With CRIPTENV_RUN_DB_INTEGRATION=1 (CI's e2e job) the same tests run on Postgres.
"""
import os
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import event, func, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.database import Base
from app.middleware.auth import get_current_user
from app.models.alert_delivery import AlertDelivery
from app.models.api_key import APIKey
from app.models.audit import AuditLog
from app.models.environment import Environment
from app.models.integration import Integration
from app.models.member import CISession, CIToken, ProjectInvite, ProjectMember
from app.models.notification import Notification
from app.models.project import Project
from app.models.secret_expiration import SecretExpiration, SecretRotation
from app.models.user import User
from app.models.vault import SecretVersion, VaultBlob
from app.services import auth_service
from app.services.billing_service import BillingService
from app.services.email_service import EmailService
from app.services.project_service import ProjectService
from main import app
from tests.billing_fakes import FakeEmail, FakeMercadoPago, enable_billing, make_subscription, make_user

pytestmark = pytest.mark.asyncio

NOW = datetime.now(timezone.utc)
SOON = NOW + timedelta(days=9)
# Every table with a column pointing at projects. A new one shows up here by itself.
PROJECT_TABLES = [
    table for table in Base.metadata.sorted_tables
    if any(key.column.table.name == "projects" for key in table.foreign_keys)
]


@pytest_asyncio.fixture
async def factory():
    if os.getenv("CRIPTENV_RUN_DB_INTEGRATION") == "1":
        from app.config import settings

        url = urlparse(settings.async_database_url)
        assert url.hostname in {"localhost", "127.0.0.1"} and "test" in url.path
        engine = create_async_engine(settings.async_database_url, poolclass=NullPool)
    else:
        pytest.importorskip("aiosqlite")
        engine = create_async_engine("sqlite+aiosqlite://")
        event.listen(engine.sync_engine, "connect", lambda raw, _: raw.execute("PRAGMA foreign_keys=ON"))
    async with engine.begin() as conn:
        if engine.dialect.name == "postgresql":
            await conn.execute(text('CREATE EXTENSION IF NOT EXISTS "citext"'))
            await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


async def _project(db, owner, name, *members):
    """A project with something in every table that points at it."""
    project = Project(id=uuid4(), owner_id=owner.id, name=name, slug=f"{name}-{uuid4().hex[:8]}", settings={})
    db.add(project)
    await db.flush()
    root = Environment(id=uuid4(), project_id=project.id, name="development")
    db.add(root)
    await db.flush()
    child = Environment(id=uuid4(), project_id=project.id, name="development/wt", parent_id=root.id)
    token = CIToken(id=uuid4(), project_id=project.id, name="deploy", token_hash=uuid4().hex, created_by=owner.id)
    expiration = SecretExpiration(
        id=uuid4(), project_id=project.id, environment_id=root.id, secret_key="K", expires_at=SOON)
    db.add_all([child, token, expiration])
    await db.flush()
    delivery = AlertDelivery(
        id=uuid4(), project_id=project.id, expiration_id=expiration.id, event="expiring", channel="in_app", recipient_key="k")
    envelope = dict(project_id=project.id, environment_id=root.id, key_id="K", iv="iv", ciphertext="enc", auth_tag="t")
    db.add_all([
        delivery,
        VaultBlob(id=uuid4(), checksum="c", version=1, **envelope),
        SecretVersion(id=uuid4(), version=1, replaced_by=owner.id, **envelope),
        SecretRotation(id=uuid4(), project_id=project.id, environment_id=child.id, secret_key="K", new_version=2, rotated_by=owner.id),
        CISession(id=uuid4(), project_id=project.id, ci_token_id=token.id, token_hash=uuid4().hex, expires_at=SOON),
        APIKey(id=uuid4(), project_id=project.id, user_id=owner.id, created_by=owner.id, name="k", prefix="cek_live_", key_hash=uuid4().hex),
        Integration(id=uuid4(), project_id=project.id, provider="vercel", name="v", config={}),
        AuditLog(id=uuid4(), project_id=project.id, user_id=owner.id, action="vault.pushed", resource_type="vault"),
        ProjectInvite(id=uuid4(), project_id=project.id, email="x@example.com", token=uuid4().hex, expires_at=SOON, invited_by=owner.id),
        ProjectMember(id=uuid4(), project_id=project.id, user_id=owner.id, role="owner", invited_by=owner.id),
        *(ProjectMember(id=uuid4(), project_id=project.id, user_id=m.id, role="developer", invited_by=owner.id) for m in members),
    ])
    await db.flush()
    db.add(Notification(id=uuid4(), user_id=owner.id, delivery_id=delivery.id, title="t", message="m"))
    return project


@pytest_asyncio.fixture
async def world(client, factory, monkeypatch):
    class World:
        pass

    w = World()
    w.ana, w.bia = make_user(), make_user()
    async with factory() as db:
        db.add_all([w.ana, w.bia])
        await db.flush()
        w.solo = await _project(db, w.ana, "solo")
        w.shared = await _project(db, w.ana, "shared", w.bia)
        w.others = await _project(db, w.bia, "others", w.ana)
        await db.commit()

    async def rows(project):
        async with factory() as db:
            return {
                table.name: await db.scalar(select(func.count()).select_from(table).where(table.c.project_id == project.id))
                for table in PROJECT_TABLES
            }

    async def exists(model, id):
        async with factory() as db:
            return await db.get(model, id) is not None

    w.rows, w.exists, w.emails = rows, exists, []
    w.act_as = lambda user: app.dependency_overrides.__setitem__(get_current_user, lambda: user)
    monkeypatch.setattr(EmailService, "send_account_deleted", lambda self, to: w.emails.append(to))
    w.act_as(w.ana)
    return w


async def test_deleting_a_project_leaves_nothing_behind_and_touches_no_other(client, world):
    before = await world.rows(world.solo)
    # If this fails, a new table points at projects: give it a row in _project().
    assert all(before.values()), before
    others = await world.rows(world.others)

    response = await client.delete(f"/api/v1/projects/{world.solo.id}")

    assert response.status_code == 204, response.text
    assert not any((await world.rows(world.solo)).values())
    assert not await world.exists(Project, world.solo.id)
    assert await world.rows(world.others) == others


async def test_deleting_a_ci_token_that_was_used_ends_its_sessions(client, world, factory):
    async with factory() as db:
        token_id = await db.scalar(select(CIToken.id).where(CIToken.project_id == world.solo.id))

    response = await client.delete(f"/api/v1/projects/{world.solo.id}/tokens/{token_id}")

    assert response.status_code == 204, response.text
    left = await world.rows(world.solo)
    assert (left["ci_tokens"], left["ci_sessions"]) == (0, 0)


async def test_an_account_that_owns_a_project_with_other_people_is_not_deleted(client, world, factory, monkeypatch):
    enable_billing(monkeypatch)
    mp = FakeMercadoPago()
    monkeypatch.setattr(auth_service, "BillingService", lambda db: BillingService(db, mp=mp, email=FakeEmail()))
    async with factory() as db:
        db.add(make_subscription(world.ana, status="active", current_period_start=NOW, current_period_end=SOON))
        await db.commit()
    before = await world.rows(world.solo), await world.rows(world.shared)

    response = await client.delete("/api/auth/me")

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "ACCOUNT_OWNS_SHARED_PROJECTS"
    # Only the one with somebody else in it, and only what is needed to go and solve it.
    assert detail["projects"] == [{"id": str(world.shared.id), "name": "shared"}]
    assert (await world.rows(world.solo), await world.rows(world.shared)) == before
    assert await world.exists(User, world.ana.id)
    assert mp.cancelled == [] and world.emails == []


async def test_without_other_people_the_account_goes_with_its_projects(client, world, factory):
    async with factory() as db:
        await db.delete(await db.scalar(select(ProjectMember).where(
            ProjectMember.project_id == world.shared.id, ProjectMember.user_id == world.bia.id)))
        await db.commit()

    response = await client.delete("/api/auth/me")

    assert response.status_code == 200, response.text
    for project in (world.solo, world.shared):
        assert not any((await world.rows(project)).values())
        assert not await world.exists(Project, project.id)
    assert not await world.exists(User, world.ana.id)
    assert world.emails == [world.ana.email]
    # Somebody else's project only loses the membership.
    others = await world.rows(world.others)
    assert others.pop("project_members") == 1 and all(others.values())
    assert await world.exists(User, world.bia.id)


@pytest.mark.parametrize("fails", ["database", "mercado pago"])
async def test_a_failure_keeps_both_the_account_and_the_subscription(client, world, factory, monkeypatch, fails):
    enable_billing(monkeypatch)
    mp = FakeMercadoPago()
    monkeypatch.setattr(auth_service, "BillingService", lambda db: BillingService(db, mp=mp, email=FakeEmail()))
    async with factory() as db:
        db.add(make_subscription(world.bia, status="active", current_period_start=NOW, current_period_end=SOON))
        for member in await db.scalars(select(ProjectMember).where(ProjectMember.user_id == world.ana.id)):
            if member.project_id == world.others.id:
                await db.delete(member)
        await db.commit()
    world.act_as(world.bia)
    bia_id = world.bia.id
    before = await world.rows(world.others)
    if fails == "database":
        async def broken(*_):
            raise RuntimeError("database")
        monkeypatch.setattr(ProjectService, "delete_project", broken)
        with pytest.raises(RuntimeError):
            await client.delete("/api/auth/me")
    else:
        mp.fail.add("cancel_preapproval")
        assert (await client.delete("/api/auth/me")).status_code == 502

    assert await world.rows(world.others) == before
    assert await world.exists(User, bia_id)
    assert mp.cancelled == [] and world.emails == []
