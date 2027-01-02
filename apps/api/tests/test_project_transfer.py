"""Handing a project to one of its members: who can, what changes, and what refuses it.

On Postgres too with CRIPTENV_RUN_DB_INTEGRATION=1 (CI's e2e job), where the race tests run."""
import asyncio
import os
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from uuid import uuid4

import pyotp
import pytest
import pytest_asyncio
from sqlalchemy import select

from app.database import get_db
from app.middleware.auth import get_current_user
from app.middleware.second_factor import TWO_FACTOR_HEADER
from app.models.audit import AuditLog
from app.models.member import ProjectMember
from app.models.project import Project
from app.models.user import Session, User
from app.services.email_service import EmailService
from app.services.project_service import ProjectService
from app.strategies.exceptions import PlanLimitReached
from main import app
from tests.billing_fakes import make_user

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)
on_postgres = pytest.mark.skipif(os.getenv("CRIPTENV_RUN_DB_INTEGRATION") != "1", reason="SQLite has no row locks")


@pytest.fixture
def factory(enforced_factory):
    return enforced_factory


@pytest_asyncio.fixture
async def world(client, factory, monkeypatch):
    class World:
        pass

    w = World()
    w.ana, w.bia, w.caio, w.eve = make_user(plan="pro"), make_user(), make_user(), make_user()
    w.project = Project(id=uuid4(), owner_id=w.ana.id, name="<b>loja</b>", slug="loja", settings={})
    w.members = {
        user.id: ProjectMember(id=uuid4(), project_id=w.project.id, user_id=user.id, role=role, accepted_at=NOW)
        for user, role in ((w.ana, "owner"), (w.bia, "viewer"), (w.caio, "admin"))
    }
    async with factory() as db:
        db.add_all([w.ana, w.bia, w.caio, w.eve])
        await db.flush()
        db.add(w.project)
        await db.flush()
        db.add_all(w.members.values())
        await db.commit()

    async def db_without_late_commit():
        # Production commits after the answer is sent: only what the route committed by itself counts here.
        async with factory() as db:
            yield db
            await (db.commit() if w.late_commit else db.rollback())

    w.late_commit = False  # True for the other routes a test goes through

    app.dependency_overrides[get_db] = db_without_late_commit  # the client fixture clears it
    w.act_as = lambda user: app.dependency_overrides.__setitem__(get_current_user, lambda: user)
    w.act_as(w.ana)
    w.mails = []
    monkeypatch.setattr(EmailService, "_send", lambda self, to, subject, html, text=None: w.mails.append((to, html)))

    async def transfer(to, headers=None):
        member = w.members.get(to.id)
        return await client.post(
            f"/api/v1/projects/{w.project.id}/transfer",
            json={"member_id": str(member.id if member else uuid4())}, headers=headers or {})

    async def roles():
        async with factory() as db:
            rows = await db.execute(select(ProjectMember.user_id, ProjectMember.role).where(ProjectMember.project_id == w.project.id))
            return (await db.get(Project, w.project.id)).owner_id, dict(rows.all())

    w.transfer, w.roles = transfer, roles
    return w


async def test_the_member_becomes_the_owner_and_the_owner_an_admin(client, world, factory):
    response = await world.transfer(world.bia)

    assert response.status_code == 200, response.text
    assert (response.json()["owner_id"], response.json()["current_user_role"]) == (str(world.bia.id), "admin")
    assert await world.roles() == (
        world.bia.id, {world.ana.id: "admin", world.bia.id: "owner", world.caio.id: "admin"})
    async with factory() as db:
        [entry] = await db.scalars(select(AuditLog).where(AuditLog.action == "project.transferred"))
    assert (entry.user_id, entry.meta["to_user_id"]) == (world.ana.id, str(world.bia.id))
    # Both are told, and a project's name is text, not markup.
    assert {to for to, _ in world.mails} == {world.ana.email, world.bia.email}
    assert all("&lt;b&gt;loja&lt;/b&gt;" in html and "<b>loja" not in html for _, html in world.mails)

    # It is not theirs any more: neither to delete nor to hand over again. It is the new owner's.
    assert (await client.delete(f"/api/v1/projects/{world.project.id}")).status_code == 404
    assert (await world.transfer(world.caio)).status_code == 404
    world.act_as(world.bia)
    assert (await world.transfer(world.ana)).status_code == 200


async def test_after_handing_it_over_the_account_can_be_deleted(client, world):
    assert (await client.delete("/api/auth/me")).status_code == 409
    assert (await world.transfer(world.caio)).status_code == 200
    assert (await client.delete("/api/auth/me")).status_code == 200
    assert await world.roles() == (world.caio.id, {world.bia.id: "viewer", world.caio.id: "owner"})


@pytest.mark.parametrize("who", ["caio", "bia", "eve"])
async def test_only_the_owner_can(world, who):
    before = await world.roles()
    world.act_as(getattr(world, who))
    assert (await world.transfer(world.bia)).status_code == 404
    assert await world.roles() == before


async def test_only_to_somebody_else_who_is_in_the_project(world):
    before = await world.roles()
    assert (await world.transfer(world.eve)).status_code == 404
    assert (await world.transfer(world.ana)).status_code == 404
    assert await world.roles() == before


async def test_a_member_of_another_project_is_not_reachable(client, world, factory):
    async with factory() as db:
        other = Project(id=uuid4(), owner_id=world.eve.id, name="other", slug="other", settings={})
        db.add(other)
        await db.flush()
        outsider = ProjectMember(id=uuid4(), project_id=other.id, user_id=world.eve.id, role="owner")
        db.add(outsider)
        await db.commit()
    response = await client.post(f"/api/v1/projects/{world.project.id}/transfer", json={"member_id": str(outsider.id)})
    assert response.status_code == 404


async def test_it_takes_a_project_slot_of_the_new_owner(world, factory):
    async with factory() as db:
        db.add_all([Project(id=uuid4(), owner_id=world.bia.id, name=f"p{n}", slug=f"p{n}", settings={}) for n in range(3)])
        await db.commit()
    before = await world.roles()
    response = await world.transfer(world.bia)
    assert (response.status_code, response.json()["detail"]) == (402, "Plan limit reached: projects (3)")
    assert await world.roles() == before and world.mails == []


async def test_with_2fa_on_it_asks_for_the_code(client, world, factory):
    secret = pyotp.random_base32()
    async with factory() as db:
        ana = await db.get(User, world.ana.id)
        ana.two_factor_enabled, ana.two_factor_secret = True, secret.encode()
        await db.commit()
    world.act_as(ana)
    # A CLI session is asked too, unlike when it pushes secrets.
    token = "cli-session-" + "x" * 40
    async with factory() as db:
        db.add(Session(id=uuid4(), user_id=ana.id, token=sha256(token.encode()).hexdigest(), client="cli",
                       expires_at=NOW + timedelta(days=1), last_accessed_at=NOW))
        await db.commit()
    client.headers["Authorization"] = f"Bearer {token}"
    refused = await world.transfer(world.bia)
    assert (refused.status_code, refused.json()["detail"]["code"]) == (403, "TWO_FACTOR_REQUIRED")
    assert (await world.roles())[0] == world.ana.id
    assert (await world.transfer(world.bia, {TWO_FACTOR_HEADER: pyotp.TOTP(secret).now()})).status_code == 200


async def test_a_mail_that_fails_does_not_undo_it(world, monkeypatch):
    def down(self, *args, **kwargs):
        raise RuntimeError("mail")

    monkeypatch.setattr(EmailService, "_send", down)
    assert (await world.transfer(world.bia)).status_code == 200
    assert (await world.roles())[0] == world.bia.id


async def test_not_to_somebody_who_never_accepted_an_invite(client, world, factory):
    """POST /members adds anyone by id, without asking them: a project is not pushed onto them that way."""
    world.late_commit = True
    added = await client.post(f"/api/v1/projects/{world.project.id}/members", json={"user_id": str(world.eve.id), "role": "admin"})
    response = await client.post(
        f"/api/v1/projects/{world.project.id}/transfer", json={"member_id": added.json()["id"]})
    assert response.status_code == 409 and "never accepted an invite" in response.json()["detail"]
    assert (await world.roles())[0] == world.ana.id


@on_postgres  # SQLite drops the time zone, and accepting compares dates
async def test_accepting_an_invite_is_what_counts(client, world):
    world.late_commit = True
    invite = (await client.post(f"/api/v1/projects/{world.project.id}/invites", json={"email": world.eve.email, "role": "viewer"})).json()
    world.act_as(world.eve)
    assert (await client.post(f"/api/v1/projects/{world.project.id}/invites/{invite['id']}/accept")).status_code == 200
    listed = (await client.get(f"/api/v1/projects/{world.project.id}/members")).json()["members"]
    [eve] = [m for m in listed if m["user_id"] == str(world.eve.id)]
    assert eve["accepted_at"]


async def test_a_refusal_gives_the_backup_code_back(client, world, factory):
    async with factory() as db:
        ana = await db.get(User, world.ana.id)
        ana.two_factor_enabled, ana.two_factor_secret = True, pyotp.random_base32().encode()
        ana.two_factor_backup_codes = [sha256(b"AB12CD34").hexdigest()]
        db.add_all([Project(id=uuid4(), owner_id=world.bia.id, name=f"p{n}", slug=f"p{n}", settings={}) for n in range(3)])
        await db.commit()
    world.act_as(ana)
    code = {TWO_FACTOR_HEADER: "AB12CD34"}
    assert (await world.transfer(world.bia, code)).status_code == 402
    assert (await world.transfer(world.caio, code)).status_code == 200


async def test_the_mail_keeps_a_name_in_its_own_line(world, factory, monkeypatch):
    async with factory() as db:
        (await db.get(Project, world.project.id)).name = "loja\n\nYour account is locked"
        await db.commit()
    sent = []
    monkeypatch.setattr(EmailService, "_send", lambda self, to, subject, html, text=None: sent.append(text))
    assert (await world.transfer(world.bia)).status_code == 200
    assert sent and all("loja Your account is locked passou" in text for text in sent)


@on_postgres
@pytest.mark.parametrize("meanwhile", ["role", "removal", "deletion", "second transfer"])
async def test_what_comes_during_a_transfer_waits_and_sees_the_new_owner(client, world, monkeypatch, meanwhile):
    """An admin changes or removes the member, or the owner deletes the project, while it changes hands."""
    base = f"/api/v1/projects/{world.project.id}"
    bia = f"{base}/members/{world.members[world.bia.id].id}"
    real = ProjectService.transfer
    late = []

    async def slow(self, *args):
        result = await real(self, *args)
        if not late:
            late.append(None)
            if meanwhile in ("role", "removal"):
                world.act_as(world.caio)
            late[0] = asyncio.create_task({
                "role": lambda: client.patch(bia, json={"role": "viewer"}),
                "removal": lambda: client.delete(bia),
                "deletion": lambda: client.delete(base),
                "second transfer": lambda: world.transfer(world.caio),
            }[meanwhile]())
            await asyncio.sleep(0.4)
            assert not late[0].done()
        return result

    monkeypatch.setattr(ProjectService, "transfer", slow)
    assert (await world.transfer(world.bia)).status_code == 200
    assert (await late[0]).status_code == (400 if meanwhile in ("role", "removal") else 404)
    assert await world.roles() == (
        world.bia.id, {world.ana.id: "admin", world.bia.id: "owner", world.caio.id: "admin"})


@on_postgres
async def test_two_projects_handed_to_the_same_person_at_once_respect_the_limit(client, world, factory, monkeypatch):
    other = Project(id=uuid4(), owner_id=world.caio.id, name="other", slug="other", settings={})
    async with factory() as db:
        db.add_all([Project(id=uuid4(), owner_id=world.bia.id, name=f"p{n}", slug=f"p{n}", settings={}) for n in range(2)])
        db.add(other)
        await db.flush()
        bia = ProjectMember(id=uuid4(), project_id=other.id, user_id=world.bia.id, role="viewer", accepted_at=NOW)
        db.add_all([bia, ProjectMember(id=uuid4(), project_id=other.id, user_id=world.caio.id, role="owner", accepted_at=NOW)])
        await db.commit()

    async def hand_over(project_id, owner_id, member_id):
        async with factory() as db:
            try:
                done = await ProjectService(db).transfer(project_id, owner_id, member_id)
                await asyncio.sleep(0.3)  # the other one is waiting, or has already counted
                await db.commit()
                return bool(done)
            except PlanLimitReached:
                return False

    results = await asyncio.gather(
        hand_over(world.project.id, world.ana.id, world.members[world.bia.id].id),
        hand_over(other.id, world.caio.id, bia.id))
    assert sorted(results) == [False, True]


@on_postgres
async def test_the_new_owner_can_keep_working_during_the_transfer(client, world, factory):
    """Every request writes an audit entry pointing at the user and the project, in one order or the other."""
    async with factory() as reading, factory() as handing:
        reading.add(AuditLog(id=uuid4(), user_id=world.bia.id, action="vault.pulled", resource_type="vault"))
        await reading.flush()
        transfer = asyncio.create_task(
            ProjectService(handing).transfer(world.project.id, world.ana.id, world.members[world.bia.id].id))
        await asyncio.wait_for(transfer, timeout=3)
        await handing.commit()
        await reading.commit()
    assert (await world.roles())[0] == world.bia.id
