"""Break-glass export, against the real `age` program (installed in CI)."""

import ast
import os
import pty
import shutil
import stat
import subprocess
import sys
from unittest.mock import patch

import pytest
from click.testing import CliRunner

from criptenv.cli import main

SECRETS = {
    "TOKEN": "FICTICIO-token",
    "TEXTO": "çã com 'aspas', \"duplas\", $HOME e # cerquilha",
    "CHAVE_PEM": "-----BEGIN-----\nlinha\\n literal\n-----END-----\n",
    "RETORNO": "a\rb",
    "VAZIO": "",
}
EXPORT = "criptenv.commands.emergency.export_entries_remote"

needs_age = pytest.mark.skipif(shutil.which("age") is None, reason="age is not installed")


@pytest.fixture
def key(tmp_path):
    path = tmp_path / "key.txt"
    subprocess.run(["age-keygen", "-o", str(path)], check=True, capture_output=True)
    public = subprocess.run(["age-keygen", "-y", str(path)], check=True, capture_output=True, text=True).stdout.strip()
    return str(path), public


def export(tmp_path, *args, answer="y\n", secrets=None):
    out = tmp_path / "production.env.age"
    with patch(EXPORT, return_value=secrets or SECRETS):
        result = CliRunner().invoke(main, ["emergency", "export", "-e", "production", "-o", str(out), *args], input=answer)
    return result, out


def run(tmp_path, *args):
    out = tmp_path / "child.txt"
    child = f"import os, pathlib; pathlib.Path(r'{out}').write_text(repr(dict(os.environ)))"
    with patch("criptenv.commands.run_diff._USE_EXEC", False):
        result = CliRunner().invoke(main, ["emergency", "run", *args, "--", sys.executable, "-c", child])
    # repr of a dict of strings, written by the child above
    return result, ast.literal_eval(out.read_text()) if out.exists() else None


@needs_age
def test_round_trip_with_a_key(tmp_path, key, monkeypatch):
    monkeypatch.setenv("CRIPTENV_VAULT_PASSWORD", "senha-ficticia")
    private, public = key
    result, out = export(tmp_path, "-r", public)
    assert result.exit_code == 0, result.output
    assert stat.S_IMODE(out.stat().st_mode) == 0o600
    assert b"FICTICIO" not in out.read_bytes() and b"TOKEN" not in out.read_bytes()
    assert "FICTICIO" not in result.output

    result, env = run(tmp_path, "-i", private, str(out))
    assert result.exit_code == 0 and "emergency file (CriptEnv emergency export: environment production" in result.output
    assert {name: env[name] for name in SECRETS} == SECRETS
    assert "CRIPTENV_VAULT_PASSWORD" not in env and "FICTICIO" not in result.output


@needs_age
def test_the_file_opens_with_age_alone(tmp_path, key):
    private, public = key
    _, out = export(tmp_path, "-r", public)
    plain = subprocess.run(["age", "-d", "-i", private, str(out)], check=True, capture_output=True, text=True).stdout
    assert "TOKEN=FICTICIO-token\n" in plain


@needs_age
def test_round_trip_with_a_passphrase_typed_on_the_terminal(tmp_path):
    """age reads the passphrase from the terminal itself, so this needs a real one."""
    out = tmp_path / "p.env.age"
    code = (
        "from unittest.mock import patch\nfrom criptenv.cli import main\n"
        f"with patch({EXPORT!r}, return_value={{'TOKEN': 'FICTICIO-token'}}):\n"
        f"    main(['emergency', 'export', '-e', 'production', '-o', {str(out)!r}])\n"
    )

    def on_terminal(argv, answers):
        pid, fd = pty.fork()
        if pid == 0:
            os.execv(argv[0], argv)
        screen = b""
        while True:
            try:
                data = os.read(fd, 4096)
            except OSError:  # Linux: the child closed the terminal
                break
            if not data:
                break
            screen += data
            if answers and answers[0][0] in screen:
                screen = b""
                os.write(fd, answers.pop(0)[1])
        return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])

    password = b"uma-senha-ficticia-bem-longa\n"
    assert on_terminal([sys.executable, "-c", code], [(b"Write it?", b"y\n"), (b"passphrase", password), (b"onfirm", password)]) == 0
    assert out.read_bytes().startswith(b"-----BEGIN AGE ENCRYPTED FILE-----")
    argv = [sys.executable, "-m", "criptenv.cli", "emergency", "run", str(out), "--", "sh", "-c", 'test "$TOKEN" = FICTICIO-token']
    assert on_terminal(argv, [(b"passphrase", password)]) == 0


@needs_age
def test_needs_an_explicit_yes_and_never_overwrites(tmp_path, key):
    for answer in ("n\n", ""):  # refused, and no terminal to ask
        result, out = export(tmp_path, "-r", key[1], answer=answer)
        assert result.exit_code == 1 and not out.exists()
    _, out = export(tmp_path, "-r", key[1])
    before = out.read_bytes()
    result, _ = export(tmp_path, "-r", key[1])
    assert result.exit_code == 1 and "already exists" in result.output and out.read_bytes() == before


@needs_age
def test_failures_leave_nothing_behind_and_start_nothing(tmp_path, key):
    result, out = export(tmp_path, "-r", "age1invalida")
    assert result.exit_code == 1 and not out.exists() and "Nothing was written" in result.output

    _, out = export(tmp_path, "-r", key[1])
    other = tmp_path / "other.txt"
    subprocess.run(["age-keygen", "-o", str(other)], check=True, capture_output=True)
    result, env = run(tmp_path, "-i", str(other), str(out))
    assert result.exit_code == 1 and env is None and "Nothing was started" in result.output

    out.write_bytes(out.read_bytes()[:-60])
    result, env = run(tmp_path, "-i", key[0], str(out))
    assert result.exit_code == 1 and env is None


@needs_age
def test_an_output_that_cannot_be_created_is_a_clean_error(tmp_path, key):
    folder = tmp_path / "locked"
    folder.mkdir(mode=0o500)
    for target in (tmp_path / "missing" / "x.age", folder / "x.age"):
        with patch(EXPORT, return_value=SECRETS):
            args = ["emergency", "export", "-e", "production", "-o", str(target), "-r", key[1]]
            result = CliRunner().invoke(main, args, input="y\n")
        if os.geteuid() != 0:  # root writes anywhere
            assert result.exit_code == 1 and isinstance(result.exception, SystemExit), result.output


@needs_age
def test_refuses_what_a_dotenv_cannot_hold(tmp_path, key):
    result, out = export(tmp_path, "-r", key[1], secrets={"#CHAVE": "FICTICIO"})
    assert result.exit_code == 1 and not out.exists() and "FICTICIO" not in result.output


@needs_age
def test_options_after_the_file_belong_to_the_app(tmp_path, key):
    _, file = export(tmp_path, "-r", key[1])
    out = tmp_path / "argv.txt"
    script = tmp_path / "app.py"
    script.write_text(f"import sys, pathlib; pathlib.Path({str(out)!r}).write_text(' '.join(sys.argv[1:]))")
    for separator in ([], ["--"]):
        out.unlink(missing_ok=True)
        with patch("criptenv.commands.run_diff._USE_EXEC", False):
            args = ["emergency", "run", "-i", key[0], str(file), *separator, sys.executable, str(script), "-i", "x", "--", "-y"]
            assert CliRunner().invoke(main, args).exit_code == 0
        assert out.read_text() == "-i x -- -y"
    assert CliRunner().invoke(main, ["emergency", "run", str(file), "--"]).exit_code == 2


def test_without_age_says_how_to_install_it(tmp_path, monkeypatch):
    monkeypatch.setattr("criptenv.commands.emergency.shutil.which", lambda name: None)
    result, out = export(tmp_path)
    assert result.exit_code == 1 and "apt install age" in result.output and not out.exists()
