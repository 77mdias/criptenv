"""The expiration job end to end on a real database: who is told, where the link goes, and that it is told once.

Everything else about alerts is tested with a simulated database, which answered what no real one did: the
alerts never reached anybody. Postgres only, in CI's e2e job (CRIPTENV_RUN_DB_INTEGRATION=1).
"""
import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import delete, select, text

from app.config import settings
from app.jobs.expiration_check import ExpirationChecker, create_session_scoped_scheduler_job
from app.middleware.auth import get_current_user
from app.models.environment import Environment
from app.models.member import ProjectMember
from app.models.notification import Notification
from app.models.project import Project
from app.models.secret_expiration import SecretExpiration
from app.models.vault import VaultBlob
from app.services.alert_delivery_service import AlertDeliveryService
from app.services.email_service import EmailService
from app.services.notification_service import NotificationService
from app.services.rotation_service import RotationService
from main import app
from tests.billing_fakes import make_user

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(os.getenv("CRIPTENV_RUN_DB_INTEGRATION") != "1", reason="Postgres only"),
]


@pytest.fixture
def factory(enforced_factory):
    return enforced_factory


@pytest_asyncio.fixture
async def world(client, factory):
    class World:
        pass

    w = World()
    w.now = datetime.now(timezone.utc)
    w.ana, w.bia, w.caio, w.added = (make_user() for _ in range(4))
    w.project = Project(id=uuid4(), owner_id=w.ana.id, name="loja", slug="loja", settings={})
    w.env = Environment(id=uuid4(), project_id=w.project.id, name="development")
    w.old = Environment(id=uuid4(), project_id=w.project.id, name="old", archived=True)
    async with factory() as db:
        db.add_all([w.ana, w.bia, w.caio, w.added])
        await db.flush()
        db.add(w.project)
        await db.flush()
        db.add_all([w.env, w.old])
        for user, role, accepted in ((w.ana, "owner", w.now), (w.bia, "admin", w.now), (w.caio, "developer", w.now), (w.added, "admin", None)):
            db.add(ProjectMember(id=uuid4(), project_id=w.project.id, user_id=user.id, role=role, accepted_at=accepted))
        await db.commit()

    async def expires(key, days, env=None, stored=True):
        env = env or w.env
        async with factory() as db:
            if stored:
                db.add(VaultBlob(id=uuid4(), project_id=w.project.id, environment_id=env.id, key_id=key,
                                 iv="iv", ciphertext="enc", auth_tag="t", checksum="c", version=1))
            db.add(SecretExpiration(project_id=w.project.id, environment_id=env.id, secret_key=key,
                                    expires_at=w.now + timedelta(days=days), rotation_policy="notify", notify_days_before=7))
            await db.commit()

    async def told():
        """(who, event, key), for every notification."""
        names = {w.ana.id: "ana", w.bia.id: "bia", w.caio.id: "caio", w.added.id: "added"}
        async with factory() as db:
            rows = await db.scalars(select(Notification))
            return sorted((names[n.user_id], n.meta["event"], n.meta["secret_key"]) for n in rows)

    w.run = create_session_scoped_scheduler_job(factory)
    w.expires, w.told = expires, told
    app.dependency_overrides[get_current_user] = lambda: w.ana
    return w


async def test_the_owner_and_accepted_admins_are_told_once(world, factory):
    await world.expires("API_KEY", 3)
    await world.expires("LATER", 30)
    await world.run()
    await world.run()
    assert await world.told() == [("ana", "secret.expiring", "API_KEY"), ("bia", "secret.expiring", "API_KEY")]

    async with factory() as db:
        notification = await db.scalar(select(Notification).limit(1))
    # A page of the dashboard, with the name after the # like every link to a secret.
    assert notification.action_url == f"/projects/{world.project.id}/secrets?env={world.env.id}#key=API_KEY"
    assert (notification.meta["project_name"], notification.meta["environment_name"]) == ("loja", "development")


async def test_expiring_and_then_expired_are_two_alerts(world, factory):
    await world.expires("API_KEY", 3)
    await world.run()
    async with factory() as db:
        (await db.scalar(select(SecretExpiration))).expires_at = world.now - timedelta(minutes=1)
        await db.commit()
    await world.run()
    assert [event for who, event, _ in await world.told() if who == "ana"] == ["secret.expired", "secret.expiring"]


async def test_deleted_rotated_or_in_an_archived_environment_is_not_announced(world, factory):
    await world.expires("DELETED", 3, stored=False)
    await world.expires("ARCHIVED", 3, env=world.old)
    await world.expires("ROTATED", 3)
    async with factory() as db:
        (await db.scalar(select(SecretExpiration).where(SecretExpiration.secret_key == "ROTATED"))).rotated_at = world.now
        await db.commit()
    await world.expires("API_KEY", -1)
    await world.run()
    assert {key for _, _, key in await world.told()} == {"API_KEY"}


async def test_an_archived_project_is_not_announced(world, factory):
    await world.expires("API_KEY", 3)
    async with factory() as db:
        (await db.get(Project, world.project.id)).archived = True
        await db.commit()
    await world.run()
    assert await world.told() == []


async def test_one_that_fails_does_not_take_the_others_with_it(world, monkeypatch):
    for key in ("A", "B", "C"):
        await world.expires(key, 3)
    create = AlertDeliveryService.create_delivery
    failed = []

    async def first_one_fails(self, *args):
        if not failed:
            failed.append(args)
            raise RuntimeError("once")
        return await create(self, *args)

    monkeypatch.setattr(AlertDeliveryService, "create_delivery", first_one_fails)
    await world.run()
    assert len({key for _, _, key in await world.told()}) == 2
    await world.run()
    assert {key for _, _, key in await world.told()} == {"A", "B", "C"}


async def test_a_new_date_after_a_rotation_is_announced_again(client, world, factory):
    await world.expires("API_KEY", 3)
    await world.run()
    base = f"/api/v1/projects/{world.project.id}/environments/{world.env.id}/secrets/API_KEY"
    rotated = await client.post(f"{base}/rotate", json={"new_value": "enc2", "iv": "iv2", "auth_tag": "t2"})
    assert rotated.status_code == 200, rotated.text
    async with factory() as db:
        await db.execute(delete(Notification))
        await db.commit()
    await world.run()
    assert await world.told() == []

    deadline = {"secret_key": "API_KEY", "expires_at": (world.now + timedelta(days=5)).isoformat(), "rotation_policy": "notify", "notify_days_before": 7}
    assert (await client.post(f"{base}/expiration", json=deadline)).status_code == 201
    await world.run()
    assert await world.told() == [("ana", "secret.expiring", "API_KEY"), ("bia", "secret.expiring", "API_KEY")]
    # Saving the same date again is not a new deadline.
    assert (await client.post(f"{base}/expiration", json=deadline)).status_code == 201
    await world.run()
    assert len(await world.told()) == 2


async def test_by_email_only_to_a_verified_address_and_with_a_whole_link(world, factory, monkeypatch):
    sent = []
    monkeypatch.setattr(EmailService, "__init__", lambda self: setattr(self, "enabled", True))
    monkeypatch.setattr(EmailService, "send_alert", lambda self, to, html, text: sent.append((to, text)) or {"id": "1"})
    async with factory() as db:
        project = await db.get(Project, world.project.id)
        project.settings = {"alerts": {"channels": {"in_app": False, "email": True, "webhook": False}}}
        (await db.get(type(world.bia), world.bia.id)).email_verified = False
        await db.commit()
    await world.expires("API_KEY", 3)
    async with factory() as db:
        [result] = await ExpirationChecker(db).check_expirations()
    assert result.success and [to for to, _ in sent] == [world.ana.email]
    assert f"{settings.FRONTEND_URL.rstrip('/')}/projects/{world.project.id}/secrets?env=" in sent[0][1]


async def test_a_database_error_for_one_person_does_not_hold_the_others(world, monkeypatch, caplog):
    await world.expires("API_KEY", 3)
    create = NotificationService.create_notification
    failed = []

    async def first_one_breaks_the_transaction(self, **kwargs):
        if not failed:
            failed.append(kwargs)
            await self.db.execute(text("select 1 / 0"))
        return await create(self, **kwargs)

    monkeypatch.setattr(NotificationService, "create_notification", first_one_breaks_the_transaction)
    await world.run()
    assert len(await world.told()) == 1
    assert any("was not delivered" in record.getMessage() for record in caplog.records)
    # And it is tried again another day, not at the next restart.
    await world.run()
    assert len(await world.told()) == 1
    monkeypatch.setattr(AlertDeliveryService, "claim_delivery", _claim_tomorrow(AlertDeliveryService.claim_delivery))
    await world.run()
    assert [who for who, _, _ in await world.told()] == ["ana", "bia"]


def _claim_tomorrow(claim):
    async def tomorrow(self, delivery_id):
        return await claim(self, delivery_id, now=datetime.now(timezone.utc) + timedelta(days=1))

    return tomorrow


async def test_a_date_changed_while_the_job_runs_is_not_announced_with_the_old_one(world, factory, monkeypatch):
    await world.expires("API_KEY", 3)
    pending = RotationService.list_pending_rotations

    async def then_someone_changes_it(self):
        listed = await pending(self)
        async with factory() as db:
            (await db.scalar(select(SecretExpiration))).expires_at = world.now + timedelta(days=90)
            await db.commit()
        return listed

    monkeypatch.setattr(RotationService, "list_pending_rotations", then_someone_changes_it)
    await world.run()
    assert await world.told() == []


async def test_a_deadline_needs_a_secret_of_this_environment_and_goes_with_it(client, world, factory):
    url = f"/api/v1/projects/{world.project.id}/environments/{world.env.id}"
    deadline = {"secret_key": "X", "expires_at": (world.now + timedelta(days=5)).isoformat(), "rotation_policy": "notify", "notify_days_before": 7}
    assert (await client.post(f"{url}/secrets/TYPO/expiration", json=deadline)).status_code == 404

    def blob(key):
        return {"key_id": key, "iv": "iv", "ciphertext": "enc", "auth_tag": "t", "checksum": "c", "version": 1}

    async def deadlines():
        async with factory() as db:
            return sorted(await db.scalars(select(SecretExpiration.secret_key)))

    assert (await client.post(f"{url}/vault/push", json={"blobs": [blob("A"), blob("B")]})).status_code == 201
    for key in ("A", "B"):
        assert (await client.post(f"{url}/secrets/{key}/expiration", json=deadline)).status_code == 201
    assert (await client.post(f"{url}/vault/push", json={"blobs": [blob("A"), blob("C")]})).status_code == 201
    assert await deadlines() == ["A"]
