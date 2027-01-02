"""`criptenv ci rotate`: what is due gets a new random value, and nothing else is touched.

Real client-side crypto against the stateful fake client; the CI session is simulated.
"""
import asyncio
from types import SimpleNamespace

import pytest
from click.testing import CliRunner

from criptenv.api.client import CriptEnvAPIError
from criptenv.cli import main
from criptenv.commands import ci as ci_module
from criptenv.remote_vault import RemoteVault
from tests.conftest import RemoteVaultFakeClient

HEX = "0123456789abcdef" * 4
ALL = ["read:secrets", "write:secrets", "write:integrations"]


class PipelineClient(RemoteVaultFakeClient):
    """Only what a CI session may call."""

    def __init__(self):
        super().__init__()
        self.deadlines, self.sent, self.sync_ok, self.lose_answer, self.synced = [], [], True, False, {}
        self.clock = 0

    def _now(self):
        self.clock += 1
        return f"2027-01-02T03:00:{self.clock:02d}Z"

    async def rotate_secret(self, project_id, env_id, key, **kwargs):
        """Like the server: the deadline starts over along with the value."""
        answer = await super().rotate_secret(project_id, env_id, key, **kwargs)
        next(blob for blob in self.blobs if blob["key_id"] == key)["updated_at"] = self._now()
        next(item for item in self.deadlines if item["secret_key"] == key)["is_expired"] = False
        if self.lose_answer:
            raise CriptEnvAPIError(0, "No answer from the server")
        return answer

    async def _forbidden(self, *_a, **_k):
        raise AssertionError("a CI session cannot call this route")

    get_project = list_environments = pull_vault = resolved_vault = push_vault = _forbidden

    async def get_ci_secrets(self, project_id, environment):
        return {"blobs": [dict(blob) for blob in self.blobs], "version": self.version,
                "environment_id": self.environment_id, "vault_config": self.vault_config}

    async def list_expiring(self, project_id, days=30, include_expired=False):
        assert include_expired
        return {"items": self.deadlines}

    async def integrations_envelope(self, project_id):
        return {"features": ["auto_sync"], "integrations": [
            {"id": "int_1", "provider": "vercel", "name": "Site", "auto_sync_targets": {self.environment_id: "preview"},
             "target_synced_at": dict(self.synced), "last_sync_at": "2027-01-02T23:00:00Z"}]}

    async def sync_integration(self, project_id, integration_id, **kwargs):
        self.sent.append({item["key"]: item["value"] for item in kwargs["secrets"]})
        if self.sync_ok:
            self.synced[kwargs["environment"]] = self._now()
        return {"success": self.sync_ok, "message": "refused"}

    def vault(self):
        vault = RemoteVault(self, "prj_1")
        vault.load_ci_state({"environment_id": self.environment_id, "vault_config": self.vault_config}, "production")
        return vault

    def store(self, key, value, **deadline):
        blob = asyncio.run(self.vault().encrypt_blob(key, value.encode(), deadline.pop("holder", self.environment_id), 1))
        self.blobs.append({**blob, "environment_id": self.environment_id, "origin": deadline.pop("origin", "local")})
        if deadline.pop("no_deadline", False):
            return
        self.deadlines.append({"secret_key": key, "environment_id": self.environment_id, "rotation_policy": "auto",
                               "is_expired": True, "rotated_at": None, **deadline})

    def values(self):
        vault = self.vault()
        return {b["key_id"]: asyncio.run(vault.decrypt_blob(b, self.environment_id)).decode() for b in self.blobs}


@pytest.fixture
def client(mock_config_dir, monkeypatch):
    monkeypatch.setenv("CRIPTENV_VAULT_PASSWORD", "vault-password-123")
    return PipelineClient()


@pytest.fixture
def rotate(client, monkeypatch):
    def invoke(*args, scopes=ALL, environment_scope=None):
        async def session():
            return SimpleNamespace(project_id="prj_1", environment_scope=environment_scope, scopes=scopes)

        async def authenticated():
            return client

        manager = SimpleNamespace(get_active_session=session, get_authenticated_client=authenticated)
        monkeypatch.setattr(ci_module, "_ci_manager", lambda db: manager)
        return CliRunner().invoke(main, ["ci", "rotate", "--env", "production", *args])

    return invoke


def test_only_what_is_due_changes_and_the_hosting_gets_the_new_values(client, rotate):
    client.store("JWT_SECRET", HEX)
    client.store("SESSION_KEY", "old")
    client.store("LATER", "keep", is_expired=False)
    client.store("TELL_ME", "keep", rotation_policy="notify")
    client.store("DONE", "keep", rotated_at="2027-01-01T00:00:00Z")
    client.store("INHERITED", "keep", origin="inherited")
    client.store("ELSEWHERE", "keep", environment_id="env_dev")
    client.store("PLAIN", "keep", no_deadline=True)

    dry = rotate("--dry-run")
    assert dry.exit_code == 0 and "JWT_SECRET, SESSION_KEY" in dry.output and "keep" not in dry.output
    assert client.version == 0

    result = rotate()
    assert result.exit_code == 0, result.output
    values = client.values()
    assert {key for key, value in values.items() if value == "keep"} == {"LATER", "TELL_ME", "DONE", "INHERITED", "ELSEWHERE", "PLAIN"}
    # Hex stays hex, with the same length.
    assert values["JWT_SECRET"] != HEX and len(values["JWT_SECRET"]) == 64 and int(values["JWT_SECRET"], 16)
    assert len(values["SESSION_KEY"]) == 44
    assert client.sent == [values]
    assert values["JWT_SECRET"] not in result.output and values["SESSION_KEY"] not in result.output


@pytest.mark.parametrize("value", ["postgres://user:pass@db/app", "-----BEGIN KEY-----\nabc\n-----END KEY-----"])
def test_a_url_or_a_text_is_left_alone_and_the_job_fails(client, rotate, value):
    client.store("A_URL", value)
    client.store("JWT_SECRET", HEX)
    result = rotate()
    assert result.exit_code == 1 and "✗ A_URL" in result.output and value not in result.output
    assert client.values()["A_URL"] == value and client.values()["JWT_SECRET"] != HEX


@pytest.mark.parametrize("fault, said", [("sync_ok", "Could not send to Site"), ("lose_answer", "may have been replaced already")])
def test_what_the_hosting_did_not_get_is_sent_the_next_day_and_only_once(client, rotate, fault, said):
    client.store("JWT_SECRET", HEX)
    client.synced = {"preview": "2027-01-01T00:00:00Z"}
    setattr(client, fault, fault == "lose_answer")
    client.sync_ok = False
    first = rotate()
    assert first.exit_code == 1 and said in first.output
    after = client.values()
    assert after["JWT_SECRET"] != HEX

    client.sync_ok, client.lose_answer, client.sent = True, False, []
    second = rotate()
    assert second.exit_code == 0, second.output
    assert "Nothing to rotate" in second.output and client.sent == [after] and client.values() == after
    assert rotate().exit_code == 0 and len(client.sent) == 1


def test_upper_case_and_odd_hex_keep_their_shape(client, rotate):
    client.store("UPPER", HEX.upper())
    client.store("ODD", HEX[:33])
    assert rotate().exit_code == 0
    values = client.values()
    assert values["UPPER"] != HEX.upper() and values["UPPER"].isupper() and len(values["UPPER"]) == 64
    assert values["ODD"] != HEX[:33] and len(values["ODD"]) == 33 and int(values["ODD"], 16)


def test_without_the_hosting_scope_it_rotates_and_says_so(client, rotate):
    client.store("JWT_SECRET", HEX)
    result = rotate(scopes=ALL[:2])
    assert result.exit_code == 0 and "Not sent to any hosting" in result.output and client.sent == []


@pytest.mark.parametrize("session, said", [
    ({"scopes": ["read:secrets"]}, "write:secrets"),
    ({"environment_scope": "staging"}, "restricted to environment 'staging'"),
])
def test_a_session_that_cannot_write_here_stops_first(client, rotate, session, said):
    client.store("JWT_SECRET", HEX)
    result = rotate(**session)
    assert result.exit_code == 1 and said in result.output and client.version == 0


def test_the_wrong_vault_password_changes_nothing(client, rotate, monkeypatch):
    client.store("JWT_SECRET", HEX)
    monkeypatch.setenv("CRIPTENV_VAULT_PASSWORD", "another-password")
    result = rotate()
    assert result.exit_code == 1 and "Invalid vault password" in result.output and client.version == 0


def test_nothing_due(client, rotate):
    result = rotate()
    assert result.exit_code == 0 and "Nothing to rotate in production" in result.output
