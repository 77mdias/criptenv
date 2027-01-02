"""POST .../vault/access-events: reveal, copy, unlock, lock and wrong password leave a trail, never a value."""
import json
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.database import get_db
from app.middleware.auth import get_current_user
from app.models.audit import AuditLog
from app.models.environment import Environment
from app.models.member import ProjectMember
from app.models.project import Project
from app.models.user import User
from app.models.vault import VaultBlob
from main import app

pytestmark = pytest.mark.asyncio


def _user(name):
    return User(id=uuid4(), email=f"{name}@example.com", name=name, password_hash="", kdf_salt="s", email_verified=True)


def _blob(project, env, key):
    return VaultBlob(id=uuid4(), project_id=project.id, environment_id=env.id, key_id=key,
                     iv=b"i", ciphertext=b"c", auth_tag=b"t", version=1, checksum="x")


@pytest_asyncio.fixture
async def world(factory):
    ana, dan, eve = _user("ana"), _user("dan"), _user("eve")
    project = Project(id=uuid4(), owner_id=ana.id, name="auditoria-teste", slug="auditoria-teste", settings={})
    dev = Environment(id=uuid4(), project_id=project.id, name="development")
    child = Environment(id=uuid4(), project_id=project.id, name="development/wt-x", parent_id=dev.id)
    ops = Environment(id=uuid4(), project_id=project.id, name="ops", restricted=True)
    async with factory() as db:
        db.add_all([ana, dan, eve, project, dev, child, ops, _blob(project, dev, "API_KEY"),
                    ProjectMember(id=uuid4(), project_id=project.id, user_id=ana.id, role="owner"),
                    ProjectMember(id=uuid4(), project_id=project.id, user_id=dan.id, role="viewer")])
        await db.commit()

    class World:
        pass

    w = World()
    w.ana, w.dan, w.eve, w.project, w.dev, w.child, w.ops = ana, dan, eve, project, dev, child, ops
    w.url = lambda env: f"/api/v1/projects/{project.id}/environments/{env.id}/vault/access-events"
    w.act_as = lambda user: app.dependency_overrides.__setitem__(get_current_user, lambda: user)

    async def logs():
        async with factory() as db:
            return list(await db.scalars(select(AuditLog).order_by(AuditLog.created_at)))

    w.logs = logs
    return w


async def test_each_action_is_recorded_with_actor_environment_key_and_device(client, world):
    world.act_as(world.dan)
    for body in (
        {"action": "vault.unlock_failed"}, {"action": "vault.unlocked"},
        {"action": "secret.revealed", "secret_key": "API_KEY"}, {"action": "secret.copied", "secret_key": "API_KEY"},
        {"action": "vault.exported"}, {"action": "vault.locked"},
    ):
        response = await client.post(world.url(world.dev), json=body, headers={"User-Agent": "Firefox"})
        assert response.status_code == 204, response.text

    logs = await world.logs()
    assert {log.action for log in logs} == {
        "vault.unlock_failed", "vault.unlocked", "secret.revealed", "secret.copied", "vault.exported", "vault.locked",
    }
    revealed = next(log for log in logs if log.action == "secret.revealed")
    assert (revealed.user_id, revealed.project_id, revealed.resource_id) == (world.dan.id, world.project.id, world.dev.id)
    assert revealed.meta == {
        "auth_type": "session", "reported_by": "client", "environment_name": "development", "secret_key": "API_KEY",
    }
    assert revealed.user_agent == "Firefox" and revealed.ip_address and revealed.created_at


@pytest.mark.parametrize("body", [
    {"action": "secret.revealed", "secret_key": "API_KEY", "value": "plaintext-canary"},
    {"action": "secret.revealed"},
    {"action": "vault.unlocked", "secret_key": "API_KEY"},
    {"action": "vault.unlock_failed", "password": "plaintext-canary"},
    {"action": "project.deleted"},
])
async def test_anything_but_an_action_and_a_key_name_is_refused(client, world, body):
    world.act_as(world.ana)
    assert (await client.post(world.url(world.dev), json=body)).status_code == 422
    assert await world.logs() == []


async def test_a_name_that_is_not_a_key_is_never_stored(client, world):
    world.act_as(world.ana)
    response = await client.post(world.url(world.dev), json={"action": "secret.copied", "secret_key": "plaintext-canary"})
    assert response.status_code == 404
    assert "plaintext-canary" not in response.text + json.dumps([log.meta for log in await world.logs()])


async def test_an_inherited_key_is_recorded_on_the_child(client, world):
    world.act_as(world.ana)
    response = await client.post(world.url(world.child), json={"action": "secret.revealed", "secret_key": "API_KEY"})
    assert response.status_code == 204
    assert (await world.logs())[0].resource_id == world.child.id


async def test_outsiders_and_members_without_the_restricted_environment_get_404(client, world):
    world.act_as(world.eve)
    assert (await client.post(world.url(world.dev), json={"action": "vault.unlocked"})).status_code == 404
    world.act_as(world.dan)
    assert (await client.post(world.url(world.ops), json={"action": "vault.unlocked"})).status_code == 404
    assert await world.logs() == []


async def test_the_event_is_stored_before_the_answer_releases_the_value(client, world, factory):
    """FastAPI runs get_db's commit after sending the response: without its own, a failed commit would
    leave a value on screen and no trail. Here get_db never commits."""
    async def no_commit():
        async with factory() as db:
            yield db

    world.act_as(world.ana)
    previous = app.dependency_overrides[get_db]
    app.dependency_overrides[get_db] = no_commit
    try:
        response = await client.post(world.url(world.dev), json={"action": "secret.revealed", "secret_key": "API_KEY"})
    finally:
        app.dependency_overrides[get_db] = previous
    assert response.status_code == 204
    assert [log.action for log in await world.logs()] == ["secret.revealed"]
