"""Previous values of a secret: kept encrypted, the last 10, gone with the secret and with the vault password."""
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import func, select

from app.middleware.auth import get_current_user
from app.models.audit import AuditLog
from app.models.environment import Environment
from app.models.member import ProjectMember
from app.models.project import Project
from app.models.user import User
from app.models.vault import SecretVersion, VaultBlob
from app.services import environment_inheritance, secret_versions
from app.services.project_service import ProjectService
from app.services.vault_service import compute_blob_checksum
from main import app

pytestmark = pytest.mark.asyncio


def _blob(key, value, iv="iv"):
    return {"key_id": key, "iv": iv, "ciphertext": f"enc:{value}", "auth_tag": "tag", "checksum": f"{key}:{value}:{iv}", "version": 1}


@pytest_asyncio.fixture
async def world(client, factory):
    ana, dan, eve = (
        User(id=uuid4(), email=f"{n}@example.com", name=n.title(), password_hash="", kdf_salt="s", email_verified=True)
        for n in ("ana", "dan", "eve")
    )
    project = Project(id=uuid4(), owner_id=ana.id, name="auditoria-teste", slug="auditoria-teste", settings={})
    dev = Environment(id=uuid4(), project_id=project.id, name="development", secrets_version=0)
    other = Environment(id=uuid4(), project_id=project.id, name="staging", secrets_version=0)
    ops = Environment(id=uuid4(), project_id=project.id, name="ops", restricted=True, secrets_version=0)
    async with factory() as db:
        db.add_all([ana, dan, eve, project, dev, other, ops,
                    ProjectMember(id=uuid4(), project_id=project.id, user_id=ana.id, role="owner"),
                    ProjectMember(id=uuid4(), project_id=project.id, user_id=dan.id, role="viewer")])
        await db.commit()

    class World:
        pass

    w = World()
    w.ana, w.dan, w.eve, w.project, w.dev, w.other, w.ops, w.factory = ana, dan, eve, project, dev, other, ops, factory
    w.act_as = lambda user: app.dependency_overrides.__setitem__(get_current_user, lambda: user)
    root = f"/api/v1/projects/{project.id}/environments"

    async def push(*blobs, env=dev):
        response = await client.post(f"{root}/{env.id}/vault/push", json={"blobs": list(blobs)})
        assert response.status_code == 201, response.text

    async def versions(key="API_KEY", env=dev):
        response = await client.get(f"{root}/{env.id}/secrets/{key}/versions")
        assert response.status_code == 200, response.text
        return response.json()

    async def read(version_id, key="API_KEY", env=dev):
        return await client.get(f"{root}/{env.id}/secrets/{key}/versions/{version_id}")

    async def count():
        async with factory() as db:
            return await db.scalar(select(func.count(SecretVersion.id)))

    w.root, w.push, w.versions, w.read, w.count = root, push, versions, read, count
    w.act_as(ana)
    return w


async def test_a_change_keeps_the_previous_value_encrypted_with_who_replaced_it(world):
    await world.push(_blob("API_KEY", "one"))
    assert (await world.versions())["items"] == []
    await world.push(_blob("API_KEY", "two"))

    listed = await world.versions()
    assert listed["keep"] == 10
    [item] = listed["items"]
    assert (item["version"], item["replaced_by_name"]) == (1, "Ana")
    # The list says what happened, never the value, not even encrypted.
    assert set(item) == {"id", "version", "replaced_at", "replaced_by_name"}

    body = (await world.read(item["id"])).json()
    assert (body["ciphertext"], body["iv"], body["auth_tag"]) == ("enc:one", "iv", "tag")


async def test_saving_another_secret_adds_nothing_to_the_history(world):
    await world.push(_blob("API_KEY", "one"), _blob("PORT", "80"))
    await world.push(_blob("API_KEY", "one"), _blob("PORT", "81"))
    assert (await world.versions("API_KEY"))["items"] == []
    assert len((await world.versions("PORT"))["items"]) == 1


async def test_only_the_last_ten_are_kept_per_secret(world):
    await world.push(_blob("API_KEY", "0"), _blob("PORT", "80"))
    await world.push(_blob("API_KEY", "0"), _blob("PORT", "81"))
    for n in range(1, 14):
        await world.push(_blob("API_KEY", str(n)), _blob("PORT", "81"))

    items = (await world.versions())["items"]
    assert len(items) == secret_versions.KEEP
    newest, oldest = (await world.read(items[0]["id"])).json(), (await world.read(items[-1]["id"])).json()
    assert (newest["ciphertext"], oldest["ciphertext"]) == ("enc:12", "enc:3")
    assert len((await world.versions("PORT"))["items"]) == 1


async def test_the_history_of_an_environment_has_a_total_size(world, monkeypatch):
    monkeypatch.setattr(secret_versions, "MAX_SIZE", 250)
    await world.push(_blob("BIG", "a" * 100), _blob("PORT", "80"))
    await world.push(_blob("BIG", "b" * 100), _blob("PORT", "81"))
    for value in "cde":
        await world.push(_blob("BIG", value * 100), _blob("PORT", "81"))
    # The newest stay, whatever the key: two big ones fit, and the small old one went with the third.
    assert [v["version"] for v in (await world.versions("BIG"))["items"]] == [4, 3]
    assert (await world.versions("PORT"))["items"] == []


async def test_opening_a_restricted_environment_deletes_what_it_held_while_closed(client, world):
    await world.push(_blob("API_KEY", "sensitive"), env=world.ops)
    await world.push(_blob("API_KEY", "harmless"), env=world.ops)
    url = f"{world.root}/{world.ops.id}"
    assert (await client.patch(url, json={"display_name": "Ops"})).status_code == 200
    assert await world.count() == 1
    assert (await client.patch(url, json={"restricted": False})).status_code == 200
    world.act_as(world.dan)
    assert (await world.versions(env=world.ops))["items"] == []
    assert await world.count() == 0


async def test_the_server_computes_the_checksum_and_compares_the_value_itself(client, world):
    # The first CLI sent sha256(value): kept, it would let whoever gets the database guess short values.
    await world.push({**_blob("PIN", "one"), "checksum": "sha256-of-the-value"})
    await world.push({**_blob("PIN", "two"), "checksum": "sha256-of-the-value"})
    async with world.factory() as db:
        blob = await db.scalar(select(VaultBlob).where(VaultBlob.key_id == "PIN"))
        assert blob.checksum == compute_blob_checksum("PIN", "iv", "enc:two", "tag")
        pushes = list(await db.scalars(select(AuditLog).where(AuditLog.action == "vault.pushed").order_by(AuditLog.created_at)))
    assert pushes[-1].meta["changes"] == {"updated": ["PIN"]}


async def test_rotating_keeps_the_previous_value(client, world):
    await world.push(_blob("API_KEY", "one"))
    response = await client.post(f"{world.root}/{world.dev.id}/secrets/API_KEY/rotate",
                                 json={"new_value": "enc:two", "iv": "iv2", "auth_tag": "tag2"})
    assert response.status_code == 200, response.text
    [item] = (await world.versions())["items"]
    assert (await world.read(item["id"])).json()["ciphertext"] == "enc:one"


async def test_deleting_a_secret_deletes_its_history(world):
    await world.push(_blob("API_KEY", "one"), _blob("PORT", "80"))
    await world.push(_blob("API_KEY", "two"), _blob("PORT", "81"))
    await world.push(_blob("PORT", "81"))
    assert (await world.versions())["items"] == []
    assert len((await world.versions("PORT"))["items"]) == 1
    await world.push()
    assert await world.count() == 0


async def test_changing_the_vault_password_deletes_the_projects_history(client, world, monkeypatch):
    await world.push(_blob("API_KEY", "one"))
    await world.push(_blob("API_KEY", "two"))
    monkeypatch.setattr(ProjectService, "verify_vault_proof", lambda *_: True)
    config = {"version": 1, "kdf": "PBKDF2-SHA256", "iterations": 100000, "salt": "s", "proof_salt": "p",
              "verifier_iv": "i", "verifier_ciphertext": "c", "verifier_auth_tag": "t"}
    response = await client.post(f"/api/v1/projects/{world.project.id}/vault/rekey", json={
        "current_vault_proof": "old", "new_vault_config": config, "new_vault_proof": "new",
        "environments": [{"environment_id": str(world.dev.id), "blobs": [_blob("API_KEY", "two-new-key")]}],
    })
    assert response.status_code == 200, response.text
    assert await world.count() == 0


async def test_deleting_an_environment_deletes_its_history(world):
    await world.push(_blob("API_KEY", "one"))
    await world.push(_blob("API_KEY", "two"))
    async with world.factory() as db:
        await environment_inheritance.hard_delete(db, await db.get(Environment, world.dev.id))
        await db.commit()
    assert await world.count() == 0


async def test_reading_a_version_is_recorded_without_the_value(world):
    await world.push(_blob("API_KEY", "one"))
    await world.push(_blob("API_KEY", "two"))
    [item] = (await world.versions())["items"]
    world.act_as(world.dan)
    assert (await world.read(item["id"])).status_code == 200

    async with world.factory() as db:
        log = await db.scalar(select(AuditLog).where(AuditLog.action == "secret.version_read"))
    assert (log.user_id, log.resource_id) == (world.dan.id, world.dev.id)
    assert log.meta == {"auth_type": "session", "environment_name": "development", "secret_key": "API_KEY", "version": 1}


async def test_a_version_is_only_reached_through_its_own_secret_and_by_who_sees_the_environment(client, world):
    await world.push(_blob("API_KEY", "one"), _blob("PORT", "80"), env=world.ops)
    await world.push(_blob("API_KEY", "two"), _blob("PORT", "80"), env=world.ops)
    [item] = (await world.versions(env=world.ops))["items"]
    assert (await world.read(item["id"], env=world.dev)).status_code == 404
    assert (await world.read(item["id"], key="PORT", env=world.ops)).status_code == 404

    for outsider in (world.dan, world.eve):  # a viewer does not see a restricted environment; eve is not a member
        world.act_as(outsider)
        assert (await world.read(item["id"], env=world.ops)).status_code == 404
        assert (await client.get(f"{world.root}/{world.ops.id}/secrets/API_KEY/versions")).status_code == 404
