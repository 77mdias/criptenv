"""Deleting a project or the account asks for the 2FA code when the server does, and only then."""
import json

import httpx
import pytest
from click.testing import CliRunner

from criptenv.api.client import CriptEnvClient
from criptenv.cli import main
from tests.conftest import remote_cli_context_for


@pytest.fixture
def server(monkeypatch):
    """A server with 2FA on that accepts 123456. `calls` keeps the code each request carried."""
    calls = []

    def answer(request):
        code = request.headers.get("X-2FA-Code")
        calls.append((request.url.path, code))
        if code == "123456":
            return httpx.Response(200, json={"message": "Account deleted successfully."})
        name = "TWO_FACTOR_INVALID" if code else "TWO_FACTOR_REQUIRED"
        return httpx.Response(403, content=json.dumps({"detail": {"code": name, "message": f"{name} text"}}))

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(**{**kw, "transport": httpx.MockTransport(answer)}))
    context = remote_cli_context_for(CriptEnvClient(base_url="http://test"))
    monkeypatch.setattr("criptenv.commands.projects.cli_context", context)
    monkeypatch.setattr("criptenv.commands.auth.cli_context", context)
    return calls


def test_the_code_is_asked_for_and_sent(server):
    result = CliRunner().invoke(main, ["projects", "delete", "p1", "--force"], input="123456\n")
    assert result.exit_code == 0, result.output
    assert server == [("/api/v1/projects/p1", None), ("/api/v1/projects/p1", "123456")]


def test_a_wrong_code_deletes_nothing_and_says_so(server):
    result = CliRunner().invoke(main, ["projects", "delete", "p1", "--force"], input="000000\n")
    assert result.exit_code == 1
    assert "TWO_FACTOR_INVALID text" in result.output and "Deleted" not in result.output


def test_deleting_the_account_asks_for_the_code_and_forgets_the_local_session(server, monkeypatch):
    forgotten = []

    async def delete_all_sessions(db):
        forgotten.append(db)

    monkeypatch.setattr("criptenv.vault.queries.delete_all_sessions", delete_all_sessions)
    result = CliRunner().invoke(main, ["profile", "delete", "--force"], input="123456\n")
    assert result.exit_code == 0, result.output
    assert "Account deleted successfully." in result.output
    assert server == [("/api/auth/me", None), ("/api/auth/me", "123456")] and len(forgotten) == 1


def test_changing_the_email_asks_for_the_password_and_the_code(server, monkeypatch):
    bodies = []
    request = CriptEnvClient._request

    async def recorded(self, *args, **kwargs):
        bodies.append(kwargs["json"])
        return await request(self, *args, **kwargs)

    monkeypatch.setattr(CriptEnvClient, "_request", recorded)
    monkeypatch.setattr("getpass.getpass", lambda prompt: "minha-senha")
    result = CliRunner().invoke(main, ["profile", "update", "--email", "new@example.com"], input="123456\n")
    assert result.exit_code == 0, result.output
    assert server == [("/api/auth/me", None), ("/api/auth/me", "123456")]
    assert bodies == [{"email": "new@example.com", "password": "minha-senha"}] * 2


@pytest.mark.parametrize("command", ["disable", "setup"])
@pytest.mark.parametrize("typed, sent", [("minha-senha", "minha-senha"), ("", None)])
def test_2fa_on_and_off_send_the_password_if_there_is_one_and_the_code(server, monkeypatch, command, typed, sent):
    bodies = []
    request = CriptEnvClient._request

    async def recorded(self, *args, **kwargs):
        bodies.append(kwargs["json"])
        return await request(self, *args, **kwargs)

    monkeypatch.setattr(CriptEnvClient, "_request", recorded)
    monkeypatch.setattr("getpass.getpass", lambda prompt: typed)
    result = CliRunner().invoke(main, ["2fa", command], input="123456\n")
    assert result.exit_code == 0, result.output
    assert server == [(f"/api/auth/2fa/{command}", None), (f"/api/auth/2fa/{command}", "123456")]
    assert bodies == [{"password": sent}] * 2
