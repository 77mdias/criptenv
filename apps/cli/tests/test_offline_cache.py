"""The encrypted offline cache, against a real local HTTP server that goes down in different ways."""

import json
import hashlib
import os
import stat
import sys
import threading
import time
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from click.testing import CliRunner
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from criptenv import cache
from criptenv.api.client import CriptEnvClient
from criptenv.cli import main
from criptenv.crypto import build_project_vault_config, derive_master_key, derive_project_env_key, encrypt
from criptenv.crypto.utils import from_base64, to_base64
from criptenv.remote_vault import compute_remote_blob_checksum

PROJECT = "00000000-0000-4000-8000-000000000123"
ENV = "00000000-0000-4000-8000-0000000000aa"
PASSWORD = "vault-password-ficticia"
KEY = "cek_live_ficticia"
SECRET = "FICTICIO-valor-secreto"
HTML = b"<!doctype html><html><body>" + b"Error 1033 " * 200 + b"</body></html>"


class Server:
    """Just what `run` calls. `mode` decides how it answers."""

    def __init__(self):
        self.mode = "up"
        self.environment = {"id": ENV, "name": "production", "is_default": True}
        self.version = 1
        self.vault_config, _ = build_project_vault_config(PASSWORD)
        self.put({"APP_TOKEN": SECRET})
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                status, body = outer.answer(self.path)
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        # A client that gave up is part of these tests; its traceback would land in the captured stderr.
        self.httpd.handle_error = lambda request, client_address: None
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        threading.Thread(target=self.httpd.serve_forever, args=(0.01,), daemon=True).start()

    def put(self, secrets: dict[str, str]):
        key = derive_project_env_key(PASSWORD, self.vault_config, ENV)
        self.blobs = []
        for name, value in secrets.items():
            ciphertext, iv, tag, _ = encrypt(value.encode(), key)
            parts = [to_base64(iv), to_base64(ciphertext), to_base64(tag)]
            self.blobs.append({
                "key_id": name, "iv": parts[0], "ciphertext": parts[1], "auth_tag": parts[2], "version": 1,
                "checksum": compute_remote_blob_checksum(name, *parts), "environment_id": ENV,
            })

    def answer(self, path: str) -> tuple[int, bytes]:
        if self.mode == "hang":
            time.sleep(3)
        if self.mode == "tunnel-down":
            return 530, HTML
        if self.mode == "maintenance-page":
            return 200, HTML
        if isinstance(self.mode, tuple):
            return self.mode[0], json.dumps({"detail": self.mode[1]}).encode()
        if path.endswith("/environments"):
            body = {"environments": [self.environment]}
        elif path.endswith("/vault/resolved"):
            body = {"blobs": self.blobs, "version": self.version, "chain": []}
        else:
            body = {"id": PROJECT, "name": "Loja", "slug": "loja", "vault_config": self.vault_config}
        return 200, json.dumps(body).encode()


@pytest.fixture
def server():
    server = Server()
    yield server
    server.httpd.shutdown()
    server.httpd.server_close()


@pytest.fixture
def cli(server, mock_config_dir, tmp_path, monkeypatch):
    """Run the CLI in API-key mode; `cli.dir` is the cache directory."""
    monkeypatch.setattr("criptenv.session.CriptEnvClient", partial(CriptEnvClient, base_url=server.url))
    monkeypatch.setattr("criptenv.commands.run_diff._USE_EXEC", False)
    monkeypatch.setattr("criptenv.commands.import_export.RETRY_DELAY", 0)
    monkeypatch.setenv("CRIPTENV_API_KEY", KEY)
    monkeypatch.setenv("CRIPTENV_VAULT_PASSWORD", PASSWORD)
    monkeypatch.setenv("CRIPTENV_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("CRIPTENV_CACHE_MAX_AGE", raising=False)
    monkeypatch.delenv("CRIPTENV_CACHE_STALE", raising=False)
    out = tmp_path / "child.txt"
    child = f"import os, pathlib; pathlib.Path(r'{out}').write_text(os.environ.get('APP_TOKEN', '<none>'))"

    def invoke(*args):
        return CliRunner().invoke(main, list(args))

    def run(*flags):
        """(result, APP_TOKEN seen by the app, or None when it was not started)."""
        out.unlink(missing_ok=True)
        result = invoke("run", "-e", "production", "-p", PROJECT, *flags, "--", sys.executable, "-c", child)
        return result, out.read_text() if out.exists() else None

    invoke.run = run
    invoke.dir = tmp_path / "cache"
    return invoke


def cache_file(cli):
    (path,) = (cli.dir / "v1").glob("*.cache")
    return path


def rewrite_header(path, **changes):
    header_line, body = path.read_bytes().rstrip(b"\n").split(b"\n")
    header = {**json.loads(header_line), **changes}
    path.write_bytes(json.dumps(header, separators=(",", ":")).encode() + b"\n" + body + b"\n")


def age_cache(monkeypatch, seconds):
    real = time.time
    monkeypatch.setattr("criptenv.cache.time.time", lambda: real() + seconds)


DOWN = ["tunnel-down", "maintenance-page", (500, "Internal server error"), (503, "Database unavailable")]


@pytest.mark.parametrize("mode", DOWN, ids=str)
def test_start_with_the_server_down_uses_the_cache_and_says_so(server, cli, mode):
    first, value = cli.run()
    assert value == SECRET and "WARNING" not in first.output

    server.mode = mode
    result, value = cli.run()
    assert result.exit_code == 0 and value == SECRET
    assert "WARNING: using cached secrets from" in result.stderr
    assert "NOT reflected" in result.stderr
    assert SECRET not in result.output and "<html" not in result.output


def test_connection_refused_and_no_answer_use_the_cache(server, cli, monkeypatch):
    cli.run()
    monkeypatch.setattr("criptenv.commands.import_export.ONLINE_DEADLINE_WITH_CACHE", 0.5)
    server.mode = "hang"
    started = time.time()
    result, value = cli.run()
    assert value == SECRET and "did not answer within" in result.stderr
    assert time.time() - started < 2.5

    server.httpd.shutdown()
    server.httpd.server_close()
    result, value = cli.run()
    assert value == SECRET and "Could not reach" in result.stderr


def test_a_blip_is_retried_before_the_cache(server, cli):
    cli.run()
    server.put({"APP_TOKEN": "FICTICIO-novo"})
    answer, failures = server.answer, [1]
    server.answer = lambda path: (502, b"bad gateway") if failures and failures.pop() else answer(path)
    result, value = cli.run()
    assert value == "FICTICIO-novo" and "WARNING" not in result.output


@pytest.mark.parametrize("answer", [
    (401, "Invalid API key"), (403, "API key is restricted"), (404, "Environment not found"), (429, "Rate limit"),
], ids=str)
def test_a_refusal_never_falls_back(server, cli, answer):
    cli.run()
    server.mode = answer
    result, value = cli.run()
    assert result.exit_code == 1 and value is None
    assert cache_file(cli).exists()


@pytest.mark.parametrize("detail", ["API key has been revoked", "API key has expired"])
def test_a_revoked_or_expired_key_loses_its_cache(server, cli, detail):
    cli.run()
    server.mode = (401, detail)
    result, value = cli.run()
    assert result.exit_code == 1 and value is None and "was deleted" in result.stderr
    server.mode = "tunnel-down"
    assert cli.run()[1] is None


def test_down_without_a_cache_fails_with_the_reason(server, cli, monkeypatch):
    server.mode = "tunnel-down"
    result, value = cli.run()
    assert result.exit_code == 1 and value is None
    assert "is unavailable" in result.stderr and "There is no cache for environment 'production'" in result.stderr

    monkeypatch.delenv("CRIPTENV_CACHE_DIR")
    result, value = cli.run()
    assert result.exit_code == 1 and value is None and "CRIPTENV_CACHE_DIR is not set" in result.stderr


def test_nothing_is_written_without_a_cache_dir(cli, mock_config_dir, monkeypatch):
    monkeypatch.delenv("CRIPTENV_CACHE_DIR")
    assert cli.run()[1] == SECRET
    assert not cli.dir.exists() and list(mock_config_dir.iterdir()) == []


def test_too_old_fails_closed_unless_accepted_on_purpose(server, cli, monkeypatch):
    cli.run()
    server.mode = "tunnel-down"
    age_cache(monkeypatch, 73 * 3600)
    result, value = cli.run()
    assert result.exit_code == 1 and value is None
    assert "past the 3d 0h limit" in result.stderr and "CRIPTENV_CACHE_STALE=warn" in result.stderr

    monkeypatch.setenv("CRIPTENV_CACHE_STALE", "warn")
    result, value = cli.run()
    assert result.exit_code == 0 and value == SECRET and "past the 3d 0h limit" in result.stderr

    monkeypatch.delenv("CRIPTENV_CACHE_STALE")
    monkeypatch.setenv("CRIPTENV_CACHE_MAX_AGE", "7d")
    assert cli.run()[1] == SECRET


def test_a_cache_from_the_future_is_not_trusted(server, cli, monkeypatch):
    cli.run()
    server.mode = "tunnel-down"
    age_cache(monkeypatch, -3600)
    result, value = cli.run()
    assert value is None and "dated in the future" in result.stderr


def test_a_child_environment_past_its_ttl_is_refused(server, cli):
    server.environment["expires_at"] = "2020-01-01T00:00:00+00:00"
    cli.run()
    server.mode = "tunnel-down"
    result, value = cli.run()
    assert value is None and "expiry date" in result.stderr


def _truncate(path):
    path.write_bytes(path.read_bytes()[:-40])


def _flip_body_byte(path):
    header, body = path.read_bytes().rstrip(b"\n").split(b"\n")
    path.write_bytes(header + b"\n" + body[:30] + (b"A" if body[30:31] != b"A" else b"B") + body[31:] + b"\n")


@pytest.mark.parametrize("damage", [
    _truncate,
    _flip_body_byte,
    lambda path: rewrite_header(path, fetched_at=int(time.time()) + 60),  # rejuvenated
    lambda path: rewrite_header(path, vault_version=99),
    lambda path: rewrite_header(path, v=2),
    lambda path: rewrite_header(path, environment={"id": ENV}),
    lambda path: path.write_bytes(b""),
    lambda path: path.write_bytes(os.urandom(500)),
], ids=["truncated", "bit-flip", "date", "version", "format", "missing-field", "empty", "random"])
def test_a_damaged_cache_is_rejected_and_rebuilt_online(server, cli, damage):
    cli.run()
    damage(cache_file(cli))
    server.mode = "tunnel-down"
    result, value = cli.run()
    assert result.exit_code == 1 and value is None
    assert "The offline cache cannot be used either" in result.stderr
    assert SECRET not in result.output and "Traceback" not in result.output

    server.mode = "up"
    result, value = cli.run()
    assert value == SECRET and "WARNING" not in result.output
    server.mode = "tunnel-down"
    assert cli.run()[1] == SECRET


def test_server_back_up_refreshes_the_cache_and_the_warning_goes_away(server, cli):
    cli.run()
    server.mode = "tunnel-down"
    assert "WARNING" in cli.run()[0].stderr
    server.mode, server.version = "up", 2
    server.put({"APP_TOKEN": "FICTICIO-rotacionado"})
    result, value = cli.run()
    assert value == "FICTICIO-rotacionado" and "WARNING" not in result.output
    server.mode = "tunnel-down"
    result, value = cli.run()
    assert value == "FICTICIO-rotacionado" and "vault version 2" in result.stderr


def test_an_emptied_environment_drops_the_old_cache(server, cli):
    cli.run()
    server.put({})
    cli.run()
    assert list((cli.dir / "v1").iterdir()) == []
    server.mode = "tunnel-down"
    assert cli.run()[1] is None


def test_permissions_and_no_plaintext_on_disk(server, cli, mock_config_dir):
    cli.run()
    path = cache_file(cli)
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    content = path.read_bytes()
    for forbidden in (SECRET, "APP_TOKEN", PASSWORD, KEY):
        assert forbidden.encode() not in content
    assert list(mock_config_dir.iterdir()) == []
    assert [p.name for p in path.parent.iterdir()] == [path.name]  # no temporary left behind


def test_the_vault_password_alone_does_not_open_it(server, cli, monkeypatch):
    cli.run()
    server.mode = "tunnel-down"
    monkeypatch.setenv("CRIPTENV_API_KEY", "cek_live_outra")
    result, value = cli.run()
    assert value is None and "another API key or login" in result.stderr

    # Not only a check on the header: the key itself depends on the credential.
    (entry,), _ = cache.entries(cache.policy())
    with pytest.raises(cache.CacheError, match="rejected"):
        cache.open_entry(entry, password=PASSWORD, credential="cek_live_outra")

    monkeypatch.setenv("CRIPTENV_API_KEY", KEY)
    monkeypatch.setenv("CRIPTENV_VAULT_PASSWORD", "senha-errada")
    result, value = cli.run()
    assert value is None and "vault password is wrong or changed" in result.stderr


def test_an_interrupted_write_keeps_the_previous_cache(server, cli, monkeypatch):
    cli.run()
    before = cache_file(cli).read_bytes()
    server.put({"APP_TOKEN": "FICTICIO-novo"})
    monkeypatch.setattr("criptenv.cache.os.replace", lambda *a: (_ for _ in ()).throw(OSError(28, "No space left")))
    result, value = cli.run()
    assert result.exit_code == 0 and value == "FICTICIO-novo"  # the app starts anyway
    assert "Could not write the offline cache" in result.stderr
    assert cache_file(cli).read_bytes() == before
    assert cli("cache", "refresh", "-e", "production", "-p", PROJECT).exit_code == 1


def test_offline_and_online_flags(server, cli, monkeypatch):
    assert cli.run("--offline")[1] is None  # nothing cached yet
    cli.run()
    server.put({"APP_TOKEN": "FICTICIO-novo"})
    result, value = cli.run("--offline")
    assert value == SECRET and "--offline was given" in result.stderr

    server.mode = "tunnel-down"
    result, value = cli.run("--online")
    assert result.exit_code == 1 and value is None and "cached" not in result.stderr
    assert cli.run("--online", "--offline")[0].exit_code == 2

    monkeypatch.delenv("CRIPTENV_CACHE_DIR")
    assert "CRIPTENV_CACHE_DIR is not set" in cli.run("--offline")[0].stderr


def test_export_and_diff_do_not_fall_back_by_themselves(server, cli, tmp_path):
    cli.run()
    server.mode = "tunnel-down"
    assert cli("export", "-e", "production", "-p", PROJECT).exit_code == 1
    result = cli("export", "-e", "production", "-p", PROJECT, "--offline")
    assert result.stdout == f"APP_TOKEN={SECRET}\n" and "WARNING" in result.stderr
    env_file = tmp_path / "x.env"
    env_file.write_text("A=1\n")
    result = cli("diff", str(env_file), "-e", "production", "-p", PROJECT)
    assert result.exit_code == 1 and "unavailable" in result.stderr


def test_without_env_only_the_default_environment_answers(server, cli):
    server.environment["is_default"] = False
    server.environment["name"] = "staging"
    real = server.answer

    def answer(path):
        if path.endswith("/environments"):
            other = {"id": "other", "name": "production", "is_default": True}
            return 200, json.dumps({"environments": [server.environment, other]}).encode()
        return real(path)

    server.answer = answer
    assert cli("export", "-e", "staging", "-p", PROJECT).exit_code == 0
    # Online, no --env means production: the staging cache must not stand in for it.
    result = cli("export", "-p", PROJECT, "--offline")
    assert result.exit_code == 1 and "no cache for the default environment" in result.stderr
    assert cli("export", "-e", "staging", "-p", "loja", "--offline").exit_code == 0  # project slug


def test_cache_commands_show_state_without_names_or_values(server, cli, monkeypatch):
    assert "Nothing cached yet" in cli("cache", "status").output
    assert "1 secret(s)" in cli("cache", "refresh", "-e", "production", "-p", PROJECT).output
    result = cli("cache", "status")
    assert "Loja / production: ready" in result.output and "vault version 1" in result.output
    assert SECRET not in result.output and "APP_TOKEN" not in result.output

    age_cache(monkeypatch, 73 * 3600)
    assert "too old" in cli("cache", "status").output

    assert "Deleted 0" in cli("cache", "clear", "-e", "staging").output
    assert "Deleted 1" in cli("cache", "clear", "-e", "production").output
    assert "Nothing cached yet" in cli("cache", "status").output

    monkeypatch.delenv("CRIPTENV_CACHE_DIR")
    assert "CRIPTENV_CACHE_DIR is not set" in cli("cache", "status").output


def test_clear_also_removes_unusable_files(cli):
    cli.run()
    (cli.dir / "v1" / "broken.cache").write_bytes(b"x")
    (cli.dir / "v1" / ".tmp-crashed").write_bytes(b"x")
    assert "broken.cache: unusable" in cli("cache", "status").output
    cli("cache", "clear")
    assert list((cli.dir / "v1").iterdir()) == []


@pytest.mark.parametrize("name, value", [("MAX_AGE", "3 dias"), ("MAX_AGE", "0h"), ("STALE", "sim")])
def test_a_bad_setting_fails_while_the_server_is_still_up(cli, monkeypatch, name, value):
    monkeypatch.setenv(f"CRIPTENV_CACHE_{name}", value)
    result, started = cli.run()
    assert result.exit_code == 1 and started is None and f"CRIPTENV_CACHE_{name}" in result.output


def test_the_file_alone_does_not_help_to_guess_the_vault_password(server, cli):
    cli.run()
    header = json.loads(cache_file(cli).read_bytes().split(b"\n")[0])
    assert set(header["vault_config"]) == {"version", "kdf", "iterations", "salt"}


def test_the_token_hash_the_server_stores_does_not_replace_the_token(server):
    """HMAC shortens keys above 64 bytes to their SHA-256, and a session token has 86: used directly
    as the salt, whoever copied the server's database could stand in for the token."""
    token = "s" * 86
    config = server.vault_config
    master = derive_master_key(PASSWORD, from_base64(config["salt"]), config["iterations"])
    from_database = HKDF(
        algorithm=hashes.SHA256(), length=32, salt=hashlib.sha256(token.encode()).digest(),
        info=b"criptenv-cache-v1:" + ENV.encode(),
    ).derive(master)
    assert cache._key(PASSWORD, config, token, ENV) != from_database


def _unreadable(directory):
    directory.chmod(0o000)


def _symlink(directory):
    target = directory.parent / "elsewhere"
    directory.rename(target)
    directory.symlink_to(target)


def _write(name, content):
    return lambda directory: (directory / name).write_bytes(content)


@pytest.mark.skipif(os.name != "posix" or os.geteuid() == 0, reason="needs POSIX permissions and a normal user")
@pytest.mark.parametrize("break_it", [
    _unreadable,
    _symlink,
    _write("deep.cache", b"[" * 100_000 + b"\n\n"),
    lambda directory: os.mkfifo(directory / "pipe.cache"),
    lambda directory: rewrite_header(next(directory.glob("*.cache")), project={"id": ["x"]}),
    lambda directory: rewrite_header(next(directory.glob("*.cache")), vault_config={"salt": "", "iterations": 10**12}),
], ids=["unreadable", "symlink", "deep-json", "pipe", "wrong-type", "huge-iterations"])
def test_no_state_of_the_cache_stops_an_online_start(server, cli, break_it):
    cli.run()
    directory = cli.dir / "v1"
    break_it(directory)
    try:
        for command in (cli.run, lambda: (cli("cache", "status"), SECRET), lambda: (cli("doctor"), SECRET)):
            result, value = command()
            assert value == SECRET and (result.exception is None or isinstance(result.exception, SystemExit))
        server.mode = (401, "API key has been revoked")
        assert isinstance(cli.run()[0].exception, SystemExit)  # a clean error, not a traceback
    finally:
        if not directory.is_symlink():
            directory.chmod(0o700)


def test_a_symlinked_directory_is_never_cleared(cli):
    cli.run()
    _symlink(cli.dir / "v1")
    assert cli("cache", "clear").exit_code == 1
    assert len(list((cli.dir / "elsewhere").glob("*.cache"))) == 1


def test_an_old_cache_does_not_shorten_the_time_given_to_the_server(server, cli, monkeypatch):
    cli.run()
    age_cache(monkeypatch, 80 * 3600)
    monkeypatch.setattr("criptenv.commands.import_export.ONLINE_DEADLINE_WITH_CACHE", 0.01)
    result, value = cli.run()
    assert value == SECRET and "WARNING" not in result.output


def test_a_page_that_is_not_even_text_uses_the_cache(server, cli):
    cli.run()
    server.answer = lambda path: (200, "manutenção".encode("latin-1"))
    assert cli.run()[1] == SECRET


def test_a_dead_login_keeps_the_cache_of_another_server(server, cli, monkeypatch):
    cli.run()
    rewrite_header(cache_file(cli), api_url="https://outra-instancia.example")
    server.mode = (401, "API key has been revoked")
    assert "was deleted" not in cli.run()[0].output
    assert cache_file(cli).exists()


def test_an_empty_environment_needs_no_password(server, cli, monkeypatch):
    server.put({})
    server.vault_config = None
    monkeypatch.delenv("CRIPTENV_VAULT_PASSWORD")
    assert cli.run()[1] == "<none>"
    monkeypatch.delenv("CRIPTENV_CACHE_DIR")
    assert cli.run()[1] == "<none>"


@pytest.mark.parametrize("flag", ["--offline", "--online"])
def test_the_flags_of_the_app_are_left_alone(server, cli, tmp_path, monkeypatch, flag):
    monkeypatch.delenv("CRIPTENV_CACHE_DIR")
    out = tmp_path / "argv.txt"
    script = tmp_path / "app.py"
    script.write_text(f"import sys, pathlib; pathlib.Path({str(out)!r}).write_text(' '.join(sys.argv[1:]))")
    for separator in ([], ["--"]):
        out.unlink(missing_ok=True)
        result = cli("run", "-e", "production", "-p", PROJECT, *separator, sys.executable, str(script), "build", flag)
        assert result.exit_code == 0 and out.read_text() == f"build {flag}"
