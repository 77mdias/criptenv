"""The sessions list shows real logins, marks the current one, and revoking ends the access on the server."""
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import update

from app.models.user import User
from app.services.auth_service import AuthService
from main import app

pytestmark = pytest.mark.asyncio

CREDENTIALS = {"email": "ana@example.com", "password": "Passw0rd!"}


@pytest_asyncio.fixture
async def devices(client, factory):
    """Signs up once and returns two browsers logged in to the same account."""
    signup = await client.post("/api/auth/signup", json={**CREDENTIALS, "name": "Ana", "accept_terms": True})
    assert signup.status_code == 201, signup.text
    async with factory() as db:
        await db.execute(update(User).values(email_verified=True))
        await db.commit()
    browsers = []
    for agent in ("Firefox", "Chrome"):
        # https: the session cookie may be Secure.
        browser = AsyncClient(transport=ASGITransport(app=app), base_url="https://test", headers={"User-Agent": agent})
        assert (await browser.post("/api/auth/signin", json=CREDENTIALS)).status_code == 200
        browsers.append(browser)
    yield browsers
    for browser in browsers:
        await browser.aclose()


async def _sessions(browser):
    response = await browser.get("/api/auth/sessions")
    assert response.status_code == 200, response.text
    return response.json()


async def test_lists_each_login_once_with_the_current_one_marked(devices):
    firefox, chrome = devices
    sessions = await _sessions(firefox)

    # Signing up is not a login: it must not count as a connected device.
    assert sorted(s["user_agent"] for s in sessions) == ["Chrome", "Firefox"]
    assert [s["user_agent"] for s in sessions if s["current"]] == ["Firefox"]
    assert all(s["client"] == "web" and s["created_at"] and s["last_accessed_at"] for s in sessions)


async def test_revoking_another_session_ends_its_access(devices):
    firefox, chrome = devices
    other = next(s for s in await _sessions(firefox) if not s["current"])

    assert (await firefox.delete(f"/api/auth/sessions/{other['id']}")).status_code == 200
    assert (await chrome.get("/api/auth/session")).status_code == 401
    assert (await chrome.get("/api/v1/projects")).status_code == 401
    assert [s["current"] for s in await _sessions(firefox)] == [True]


async def test_revoke_all_keeps_only_the_current_session(devices):
    firefox, chrome = devices
    assert (await firefox.post("/api/auth/sessions/revoke-all")).json()["revoked"] == 1
    assert (await chrome.get("/api/auth/session")).status_code == 401
    assert (await firefox.get("/api/auth/session")).status_code == 200


async def test_signing_out_ends_the_current_session_on_the_server(devices):
    firefox, _chrome = devices
    token = firefox.cookies["session_token"]
    assert (await firefox.post("/api/auth/signout")).status_code == 200
    replay = await firefox.get("/api/auth/session", headers={"Authorization": f"Bearer {token}"})
    assert replay.status_code == 401


async def test_a_cli_session_is_identified_as_such(devices, factory):
    firefox, _chrome = devices
    async with factory() as db:
        user = await AuthService(db).authenticate_credentials(**CREDENTIALS)
        await AuthService(db).create_session(user.id, user_agent="python-httpx/0.27", client="cli")
        await db.commit()
    assert sorted(s["client"] for s in await _sessions(firefox)) == ["cli", "web", "web"]
