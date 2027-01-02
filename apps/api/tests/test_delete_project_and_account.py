"""Deleting a project, a CI token and an account, with a row in every table that points at a project.

Foreign keys are enforced here: the shared in-memory database ignores them, which is how these deletions
broke unnoticed. With CRIPTENV_RUN_DB_INTEGRATION=1 (CI's e2e job) the same tests run on Postgres.
"""
import asyncio
import os
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from uuid import uuid4

import pyotp
import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import Base, get_db
from app.middleware import ci_auth
from app.middleware.auth import get_current_user
from app.middleware.second_factor import TWO_FACTOR_HEADER
from app.models.alert_delivery import AlertDelivery
from app.models.api_key import APIKey
from app.models.audit import AuditLog
from app.models.environment import Environment
from app.models.integration import Integration
from app.models.member import CISession, CIToken, ProjectInvite, ProjectMember
from app.models.notification import Notification
from app.models.project import Project
from app.models.secret_expiration import SecretExpiration, SecretRotation
from app.models.user import Session, User
from app.models.vault import SecretVersion, VaultBlob
from app.services import auth_service
from app.services.avatar_service import AvatarService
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


@pytest.fixture
def factory(enforced_factory):
    return enforced_factory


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


async def _leave(factory, project, user):
    async with factory() as db:
        await db.delete(await db.scalar(select(ProjectMember).where(
            ProjectMember.project_id == project.id, ProjectMember.user_id == user.id)))
        await db.commit()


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

    async def db_without_late_commit():
        # Production commits after the answer is sent, too late to trust the answer. Here only what the route
        # committed by itself survives.
        async with factory() as db:
            yield db
            await db.rollback()

    app.dependency_overrides[get_db] = db_without_late_commit  # the client fixture clears it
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
    await _leave(factory, world.shared, world.bia)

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
        await db.commit()
    await _leave(factory, world.others, world.ana)
    world.act_as(world.bia)
    bia_id = world.bia.id
    before = await world.rows(world.others)
    if fails == "database":
        # The very last thing it deletes: Mercado Pago must not have been called even by then.
        delete = AsyncSession.delete

        async def broken(self, instance):
            if isinstance(instance, User):
                raise RuntimeError("database")
            await delete(self, instance)
        monkeypatch.setattr(AsyncSession, "delete", broken)
        with pytest.raises(RuntimeError):
            await client.delete("/api/auth/me")
    else:
        mp.fail.add("cancel_preapproval")
        assert (await client.delete("/api/auth/me")).status_code == 502

    assert await world.rows(world.others) == before
    assert await world.exists(User, bia_id)
    assert mp.cancelled == [] and world.emails == []


@pytest.mark.parametrize("target", ["project", "account"])
async def test_with_2fa_on_deleting_asks_for_the_code(client, world, factory, target):
    secret = pyotp.random_base32()
    ana_id = world.ana.id
    async with factory() as db:
        ana = await db.get(User, ana_id)
        ana.two_factor_enabled, ana.two_factor_secret = True, secret.encode()
        await db.commit()
    world.act_as(ana)
    await _leave(factory, world.shared, world.bia)
    url = "/api/auth/me" if target == "account" else f"/api/v1/projects/{world.solo.id}"

    # Not even a CLI session is let through, as it is when pushing secrets.
    token = "cli-session-" + "x" * 40
    async with factory() as db:
        db.add(Session(id=uuid4(), user_id=ana_id, token=sha256(token.encode()).hexdigest(), client="cli", expires_at=SOON, last_accessed_at=NOW))
        await db.commit()
    client.headers["Authorization"] = f"Bearer {token}"
    refused = await client.delete(url)
    wrong = await client.delete(url, headers={TWO_FACTOR_HEADER: "abcdef"})
    assert [(r.status_code, r.json()["detail"]["code"]) for r in (refused, wrong)] == [
        (403, "TWO_FACTOR_REQUIRED"), (403, "TWO_FACTOR_INVALID")]
    assert await world.exists(User, ana_id) and await world.exists(Project, world.solo.id)

    response = await client.delete(url, headers={TWO_FACTOR_HEADER: pyotp.TOTP(secret).now()})
    assert response.status_code == (200 if target == "account" else 204), response.text
    assert not await world.exists(Project, world.solo.id)
    assert await world.exists(User, ana_id) is (target == "project")


async def test_a_second_try_does_not_stop_at_what_the_first_one_cancelled(client, world, factory, monkeypatch):
    enable_billing(monkeypatch)
    mp = FakeMercadoPago()
    monkeypatch.setattr(auth_service, "BillingService", lambda db: BillingService(db, mp=mp, email=FakeEmail()))
    subscription = make_subscription(world.ana, status="active", current_period_start=NOW, current_period_end=SOON)
    mp.preapprovals[subscription.provider_subscription_id] = {"status": "cancelled"}
    mp.fail.add("cancel_preapproval")
    async with factory() as db:
        db.add(subscription)
        await db.commit()
    await _leave(factory, world.shared, world.bia)

    response = await client.delete("/api/auth/me")

    assert response.status_code == 200, response.text


async def test_what_comes_after_the_account_is_gone_cannot_answer_that_it_is_not(client, world, factory, monkeypatch, caplog):
    async def storage_down(self, user_id):
        raise RuntimeError("storage")

    def mail_down(self, to):
        raise RuntimeError(f"no delivery to {to}")

    monkeypatch.setattr(AvatarService, "delete_avatar", storage_down)
    monkeypatch.setattr(EmailService, "send_account_deleted", mail_down)
    world.ana.avatar_url = "https://cdn.example.com/a.png"
    ana_id, ana_email = world.ana.id, world.ana.email
    await _leave(factory, world.shared, world.bia)

    response = await client.delete("/api/auth/me")

    assert response.status_code == 200, response.text
    assert not await world.exists(User, ana_id)
    told = [record.getMessage() for record in caplog.records if record.name == "app.routers.auth"]
    assert len(told) == 2 and not any(ana_email in line for line in told)


@pytest.mark.skipif(os.getenv("CRIPTENV_RUN_DB_INTEGRATION") != "1", reason="SQLite has no row locks")
@pytest.mark.parametrize("newcomer", ["member", "subscription"])
async def test_nothing_gets_in_while_the_account_is_being_deleted(client, world, factory, monkeypatch, newcomer):
    await _leave(factory, world.shared, world.bia)
    row = (
        ProjectMember(id=uuid4(), project_id=world.solo.id, user_id=world.bia.id, role="viewer")
        if newcomer == "member"
        else make_subscription(world.ana, status="active", current_period_start=NOW, current_period_end=SOON)
    )

    async def arrive():
        async with factory() as db:
            db.add(row)
            await db.commit()

    arriving = []
    delete_project = ProjectService.delete_project

    async def meanwhile(self, project_id):
        if not arriving:
            arriving.append(asyncio.create_task(arrive()))
            await asyncio.sleep(0.3)
            assert not arriving[0].done()  # waiting for the lock
        return await delete_project(self, project_id)

    monkeypatch.setattr(ProjectService, "delete_project", meanwhile)

    response = await client.delete("/api/auth/me")

    assert response.status_code == 200, response.text
    with pytest.raises(IntegrityError):
        await arriving[0]


@pytest.mark.skipif(os.getenv("CRIPTENV_RUN_DB_INTEGRATION") != "1", reason="Postgres only: the session's expiry is compared with a time zone")
async def test_revoking_a_ci_token_ends_the_sessions_it_opened(client, factory, monkeypatch):
    monkeypatch.setattr(ci_auth, "async_session_factory", factory)
    ana = make_user()
    raw = {name: f"ci_{uuid4().hex}" for name in ("leaked", "other")}
    async with factory() as db:
        db.add(ana)
        await db.flush()
        project = await _project(db, ana, "loja")
        tokens = {name: CIToken(id=uuid4(), project_id=project.id, name=name, token_hash=ci_auth.hash_token(value)) for name, value in raw.items()}
        db.add_all(tokens.values())
        await db.commit()
    app.dependency_overrides[get_current_user] = lambda: ana
    url = f"/api/v1/ci/secrets/list?project_id={project.id}&environment=development"

    async def login(name):
        session = (await client.post("/api/v1/auth/ci-login", json={"token": raw[name]})).json()["session_token"]
        return {"Authorization": f"Bearer {session}"}

    leaked, other = await login("leaked"), await login("other")
    assert (await client.get(url, headers=leaked)).status_code == 200
    assert (await client.post(f"/api/v1/projects/{project.id}/tokens/{tokens['leaked'].id}/revoke")).status_code == 204
    assert (await client.get(url, headers=leaked)).status_code == 401
    assert (await client.get(url, headers=other)).status_code == 200
