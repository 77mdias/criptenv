"""Handing a project to one of its members: who can, what changes, and what refuses it."""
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
from app.models.user import User
from app.services.email_service import EmailService
from main import app
from tests.billing_fakes import make_user

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def world(client, factory, monkeypatch):
    class World:
        pass

    w = World()
    w.ana, w.bia, w.caio, w.eve = (make_user() for _ in range(4))
    w.project = Project(id=uuid4(), owner_id=w.ana.id, name="<b>loja</b>", slug="loja", settings={})
    w.members = {
        user.id: ProjectMember(id=uuid4(), project_id=w.project.id, user_id=user.id, role=role)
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
            await db.rollback()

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


async def test_with_2fa_on_it_asks_for_the_code(world, factory):
    secret = pyotp.random_base32()
    async with factory() as db:
        ana = await db.get(User, world.ana.id)
        ana.two_factor_enabled, ana.two_factor_secret = True, secret.encode()
        await db.commit()
    world.act_as(ana)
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
