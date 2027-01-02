"""Auto-rotation from a CI session: what it may list and replace, and the deadline that restarts.

Postgres only, in CI's e2e job (CRIPTENV_RUN_DB_INTEGRATION=1): deadlines are compared with time zones.
"""
import asyncio
import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.middleware import ci_auth
from app.middleware.auth import get_current_user
from app.middleware.ci_auth import hash_token
from app.models.alert_delivery import AlertDelivery
from app.models.audit import AuditLog
from app.models.environment import Environment
from app.models.member import CIToken, ProjectMember
from app.models.project import Project
from app.models.secret_expiration import SecretExpiration, SecretRotation
from app.models.vault import VaultBlob
from app.services.project_service import ProjectService
from app.services.rotation_service import RotationService
from main import app
from tests.billing_fakes import make_user

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(os.getenv("CRIPTENV_RUN_DB_INTEGRATION") != "1", reason="Postgres only"),
]

PROOF = "proof-of-the-vault-password"
NEW = {"new_value": "enc2", "iv": "iv2", "auth_tag": "t2", "vault_proof": PROOF}


@pytest.fixture
def factory(enforced_factory):
    return enforced_factory


@pytest_asyncio.fixture
async def world(client, factory, monkeypatch):
    class World:
        pass

    monkeypatch.setattr(ci_auth, "async_session_factory", factory)
    w = World()
    w.now = datetime.now(timezone.utc)
    w.ana = make_user()
    vault = {"version": 1, "proof_hash": ProjectService.hash_vault_proof(PROOF)}
    w.project = Project(id=uuid4(), owner_id=w.ana.id, name="loja", slug="loja", settings={"vault": vault})
    w.prod, w.dev = (Environment(id=uuid4(), project_id=w.project.id, name=name) for name in ("production", "development"))
    w.hidden = Environment(id=uuid4(), project_id=w.project.id, name="cofre", restricted=True)
    async with factory() as db:
        db.add(w.ana)
        await db.flush()
        db.add(w.project)
        await db.flush()
        db.add_all([w.prod, w.dev, w.hidden])
        db.add(ProjectMember(id=uuid4(), project_id=w.project.id, user_id=w.ana.id, role="owner", accepted_at=w.now))
        await db.flush()
        for env in (w.prod, w.dev, w.hidden):
            db.add(VaultBlob(id=uuid4(), project_id=w.project.id, environment_id=env.id, key_id="JWT_SECRET",
                             iv="iv", ciphertext="enc", auth_tag="t", checksum="c", version=1))
        await db.commit()

    async def login(scopes, environment=None):
        raw = f"ci_{uuid4().hex}"
        async with factory() as db:
            db.add(CIToken(project_id=w.project.id, name="cron", token_hash=hash_token(raw), scopes=scopes, environment_scope=environment))
            await db.commit()
        answer = await client.post("/api/v1/auth/ci-login", json={"token": raw})
        return {"Authorization": f"Bearer {answer.json()['session_token']}"}

    async def deadline(env, policy="auto", expired_for=timedelta(hours=1), rotation_days=30):
        async with factory() as db:
            db.add(SecretExpiration(project_id=w.project.id, environment_id=env.id, secret_key="JWT_SECRET", rotation_policy=policy,
                                    expires_at=w.now - expired_for, rotation_days=rotation_days))
            await db.commit()

    w.login, w.deadline = login, deadline
    w.url = lambda env: f"/api/v1/projects/{w.project.id}/environments/{env.id}/secrets/JWT_SECRET"
    w.expiring = f"/api/v1/projects/{w.project.id}/secrets/expiring?include_expired=true&days=1"
    return w


async def test_a_rotation_by_ci_is_recorded_and_restarts_the_deadline(client, world, factory):
    await world.deadline(world.prod)
    ci = await world.login(["read:secrets", "write:secrets"], "production")
    [due] = (await client.get(world.expiring, headers=ci)).json()["items"]
    assert (due["secret_key"], due["rotation_policy"], due["is_expired"], due["rotated_at"]) == ("JWT_SECRET", "auto", True, None)
    async with factory() as db:
        db.add(AlertDelivery(project_id=world.project.id, expiration_id=due["id"], event="secret.expired", channel="in_app",
                             recipient_key="ana", status="delivered"))
        await db.commit()

    rotated = await client.post(f"{world.url(world.prod)}/rotate", json={**NEW, "expected_version": 0}, headers=ci)
    assert rotated.status_code == 200, rotated.text
    assert (await client.get(world.expiring, headers=ci)).json()["items"] == []
    async with factory() as db:
        deadline = await db.scalar(select(SecretExpiration))
        assert abs(deadline.expires_at - world.now - timedelta(days=30)) < timedelta(minutes=5)
        assert deadline.rotated_at is None and deadline.rotation_days == 30
        # The next one is announced too, should nobody rotate it.
        assert await db.scalar(select(AlertDelivery)) is None
        assert (await db.scalar(select(SecretRotation))).rotated_by is None
        log = await db.scalar(select(AuditLog).where(AuditLog.action == "secret.rotated"))
        assert log.user_id is None and log.meta["auth_type"] == "ci_session" and log.meta["ci_token_id"]
    # Somebody saved in between: refused, like a push.
    stale = await client.post(f"{world.url(world.prod)}/rotate", json={**NEW, "expected_version": 0}, headers=ci)
    assert stale.status_code == 409


async def test_what_a_ci_session_cannot_rotate(client, world, factory):
    for env in (world.prod, world.dev, world.hidden):
        await world.deadline(env)
    reader = await world.login(["read:secrets"])
    writer = await world.login(["read:secrets", "write:secrets"])
    dev_only = await world.login(["read:secrets", "write:secrets"], "development")
    prod, hidden = (f"{world.url(env)}/rotate" for env in (world.prod, world.hidden))

    assert (await client.post(prod, json=NEW, headers=reader)).status_code == 403
    assert (await client.post(prod, json=NEW, headers=dev_only)).status_code == 403
    assert (await client.post(hidden, json=NEW, headers=writer)).status_code == 404
    # The token without the vault password does not replace anything.
    assert (await client.post(prod, json={**NEW, "vault_proof": "guess"}, headers=writer)).status_code == 403
    assert (await client.post(prod, json={k: v for k, v in NEW.items() if k != "vault_proof"}, headers=writer)).status_code == 403
    async with factory() as db:
        assert set(await db.scalars(select(VaultBlob.ciphertext))) == {"enc"}

    async def sees(headers):
        return {item["environment_id"] for item in (await client.get(world.expiring, headers=headers)).json()["items"]}

    assert await sees(dev_only) == {str(world.dev.id)}
    assert await sees(writer) == {str(world.prod.id), str(world.dev.id)}
    assert (await client.get(world.expiring, headers=await world.login(["write:integrations"]))).status_code == 403


@pytest.mark.parametrize("policy, expired_for", [("auto", timedelta(days=-3)), ("notify", timedelta(hours=1)), ("manual", timedelta(hours=1)), (None, None)])
async def test_ci_only_rotates_what_is_due(client, world, factory, policy, expired_for):
    if policy:
        await world.deadline(world.prod, policy, expired_for)
    ci = await world.login(["read:secrets", "write:secrets"])
    refused = await client.post(f"{world.url(world.prod)}/rotate", json=NEW, headers=ci)
    assert (refused.status_code, refused.json()["detail"]["code"]) == (409, "ROTATION_NOT_DUE")
    async with factory() as db:
        assert set(await db.scalars(select(VaultBlob.ciphertext))) == {"enc"}
        assert set(await db.scalars(select(Environment.secrets_version))) == {0}


async def test_a_policy_changed_after_the_job_listed_it_wins(client, world, factory):
    """The person's change is not committed yet when the job asks: the job waits for it, and then refuses."""
    await world.deadline(world.prod)
    ci = await world.login(["read:secrets", "write:secrets"])
    async with factory() as db:
        deadline = await db.scalar(select(SecretExpiration).with_for_update())
        deadline.rotation_policy, deadline.expires_at, deadline.rotation_days = "notify", world.now + timedelta(days=90), None
        await db.flush()
        job = asyncio.create_task(client.post(f"{world.url(world.prod)}/rotate", json=NEW, headers=ci))
        done, _ = await asyncio.wait({job}, timeout=1)
        assert not done
        await db.commit()
    assert (await job).status_code == 409
    async with factory() as db:
        deadline = await db.scalar(select(SecretExpiration))
        assert (deadline.rotation_policy, deadline.expires_at) == ("notify", world.now + timedelta(days=90))


async def test_a_name_with_a_slash_can_be_rotated(client, world, factory):
    app.dependency_overrides[get_current_user] = lambda: world.ana
    async with factory() as db:
        (await db.scalar(select(VaultBlob).where(VaultBlob.environment_id == world.prod.id))).key_id = "db/PASS"
        await db.commit()
    url = f"/api/v1/projects/{world.project.id}/environments/{world.prod.id}/secrets/db%2FPASS/rotate"
    assert (await client.post(url, json=NEW)).json()["secret_key"] == "db/PASS"


async def test_the_days_come_from_the_deadline_and_only_for_auto(client, world, factory):
    app.dependency_overrides[get_current_user] = lambda: world.ana
    url = f"{world.url(world.prod)}/expiration"

    async def set_to(policy, days):
        body = {"secret_key": "JWT_SECRET", "expires_at": (datetime.now(timezone.utc) + timedelta(days=days)).isoformat(), "rotation_policy": policy}
        return (await client.post(url, json=body)).json()["rotation_days"]

    assert [await set_to("auto", 90), await set_to("auto", 7), await set_to("notify", 7), await set_to("auto", -1)] == [90, 7, None, None]
    # A person rotating by hand restarts it as well.
    assert await set_to("auto", 45) == 45
    assert (await client.post(f"{world.url(world.prod)}/rotate", json=NEW)).status_code == 200
    async with factory() as db:
        assert (await db.scalar(select(SecretExpiration))).rotated_at is None


@pytest.mark.parametrize("policy, expired_for, told", [
    ("auto", timedelta(hours=30), False),
    ("auto", timedelta(hours=49), True),
    ("manual", timedelta(hours=1), True),
])
async def test_auto_is_only_announced_when_the_rotation_did_not_happen(world, factory, policy, expired_for, told):
    await world.deadline(world.prod, policy, expired_for)
    async with factory() as db:
        assert bool(await RotationService(db).list_pending_rotations()) is told
