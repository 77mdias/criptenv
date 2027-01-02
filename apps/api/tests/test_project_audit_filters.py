"""GET /projects/{id}/audit by actor, origin and period. Filters narrow; they never widen the plan's window."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
import pytest_asyncio

from app.middleware.auth import AuthContext, get_current_auth_context
from app.models.audit import AuditLog
from app.models.member import ProjectMember
from app.models.project import Project
from app.models.user import User
from main import app

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)


@pytest_asyncio.fixture
async def audit(client, factory):
    ana, bo = (
        User(id=uuid4(), email=f"{n}@example.com", name=n, password_hash="", kdf_salt="s", email_verified=True, plan="free")
        for n in ("ana", "bo")
    )
    project = Project(id=uuid4(), owner_id=ana.id, name="auditoria-teste", slug="auditoria-teste", settings={})

    def log(action, user, days, auth_type="session"):
        return AuditLog(id=uuid4(), user_id=user.id if user else None, project_id=project.id, action=action,
                        resource_type="vault", meta={"auth_type": auth_type}, created_at=NOW - timedelta(days=days))

    async with factory() as db:
        db.add_all([
            ana, bo, project,
            ProjectMember(id=uuid4(), project_id=project.id, user_id=ana.id, role="owner"),
            log("secret.revealed", ana, 1), log("vault.pushed", bo, 3), log("vault.resolved_read", None, 2, "ci_session"),
            log("project.created", ana, 30),  # outside the Free plan's 7 days
        ])
        await db.commit()
    app.dependency_overrides[get_current_auth_context] = lambda: AuthContext(user=ana, auth_type="session")

    async def get(**params):
        response = await client.get(f"/api/v1/projects/{project.id}/audit", params=params)
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["total"] == len(body["logs"])
        return [entry["action"] for entry in body["logs"]]

    get.ana, get.bo = ana, bo
    yield get
    app.dependency_overrides.pop(get_current_auth_context, None)


async def test_filters_by_actor_and_by_origin(audit):
    assert await audit(actor_id=str(audit.bo.id)) == ["vault.pushed"]
    assert await audit(auth_type="ci_session") == ["vault.resolved_read"]
    assert await audit(actor_id=str(audit.ana.id), action="vault.pushed") == []


async def test_filters_by_period(audit):
    assert await audit(**{"from": (NOW - timedelta(days=2, hours=1)).isoformat()}) == ["secret.revealed", "vault.resolved_read"]
    assert await audit(to=(NOW - timedelta(days=2, hours=1)).isoformat()) == ["vault.pushed"]


async def test_an_older_period_does_not_reach_past_the_plans_window(audit):
    assert "project.created" not in await audit(**{"from": (NOW - timedelta(days=90)).isoformat()})
