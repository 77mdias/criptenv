"""`emergency` commands: a break-glass copy of an environment that opens without CriptEnv.

The file is a dotenv encrypted in the age format (https://age-encryption.org/v1) by the `age`
program: no cryptography of our own, and `age -d` opens it on any machine. The plaintext only
goes through pipes.
"""

import os
import shutil
import subprocess
from datetime import datetime, timezone

import click

from criptenv.commands.import_export import _format_entries, _parse_env_text, export_entries_remote
from criptenv.commands.run_diff import exec_with_secrets


def _age() -> str:
    path = shutil.which("age")
    if not path:
        raise click.ClickException(
            "This command needs the `age` program (apt install age, dnf install age, brew install age): "
            "https://age-encryption.org"
        )
    return path


@click.group("emergency")
def emergency_group():
    """Break-glass copies of an environment, encrypted with age.

    For when the server is gone and there is no offline cache. The file opens
    with `age -d` alone, without CriptEnv.
    """


@emergency_group.command("export")
@click.option("--env", "-e", "env_name", required=True, help="Environment name or ID")
@click.option("--project", "-p", default=None, help="Project name or ID")
@click.option("--output", "-o", required=True, type=click.Path(dir_okay=False), help="New file, e.g. production.env.age")
@click.option(
    "--recipient", "-r", "recipients", multiple=True,
    help="Encrypt to this age public key (age1...); repeat for more. Without it, age asks for a passphrase",
)
@click.option("--offline", is_flag=True, help="Read only the encrypted offline cache (CRIPTENV_CACHE_DIR)")
def emergency_export(env_name: str, project: str | None, output: str, recipients: tuple[str, ...], offline: bool):
    """Write an environment to an encrypted file, after confirmation.

    Without --recipient, age asks for a passphrase; press Enter at its prompt
    to get a strong one generated for you.

    \b
    Examples:
        criptenv emergency export -e production -o production.env.age
        criptenv emergency export -e production -o production.env.age -r age1...
    """
    age = _age()
    if os.path.lexists(output):
        raise click.ClickException(f"{output} already exists. Choose another name.")
    if not os.path.isdir(os.path.dirname(output) or "."):
        raise click.ClickException(f"The directory of {output} does not exist.")

    entries = export_entries_remote(env_name, project, offline=offline)
    if not entries:
        raise click.ClickException("This environment has no secrets to export.")

    created = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    content = f"# CriptEnv emergency export: environment {env_name}, {created}\n{_format_entries(entries, 'env')}"
    if dict(_parse_env_text(content)) != entries:
        raise click.ClickException("A key or value in this environment does not survive the .env format. Nothing was written.")

    click.echo(
        f"This writes the {len(entries)} secret(s) of '{env_name}' to {output}, encrypted.\n"
        "  - Whoever has the file and its passphrase or private key reads everything, without CriptEnv.\n"
        "  - It never expires, and revoking a key in CriptEnv does not affect it.\n"
        "  - Do not send it by e-mail or chat. Rotate these secrets after using it.",
        err=True,
    )
    click.confirm("Write it?", abort=True, err=True)

    command = [age, "--encrypt", "--armor"]
    if recipients:
        command += [arg for recipient in recipients for arg in ("--recipient", recipient)]
    else:
        command.append("--passphrase")  # asked by age on the terminal: it never goes through this process
    try:
        fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except OSError as exc:
        raise click.ClickException(f"Could not create {output}: {exc.strerror}.") from exc
    try:
        with os.fdopen(fd, "wb") as file:
            subprocess.run(command, input=content.encode(), stdout=file, check=True)
    except BaseException as exc:
        os.unlink(output)
        if isinstance(exc, subprocess.CalledProcessError):
            raise click.ClickException("age did not encrypt the file. Nothing was written.") from exc
        raise
    identity = "-i <private key file> " if recipients else ""
    click.echo(f"✓ Wrote {output}. Test it now: age -d {identity}{output} | grep -c =", err=True)


# Options only before FILE: whatever comes after it belongs to the app, with or without `--`.
@emergency_group.command("run", context_settings={"allow_interspersed_args": False})
@click.argument("file", type=click.Path(exists=True, dir_okay=False))
@click.argument("command", nargs=-1, required=True, type=click.UNPROCESSED)
@click.option(
    "--identity", "-i", type=click.Path(exists=True, dir_okay=False),
    help="age private key file. Without it, age asks for the passphrase",
)
def emergency_run(file: str, command: tuple[str, ...], identity: str | None):
    """Run a command with the secrets of an emergency file. Never contacts the server.

    \b
    Examples:
        criptenv emergency run production.env.age -- node server.js
        criptenv emergency run -i key.txt production.env.age -- docker compose up -d
    """
    if command[0] == "--":
        command = command[1:]
    if not command:
        raise click.UsageError("Missing command. Usage: criptenv emergency run FILE -- <command>")
    decrypt = [_age(), "--decrypt", *(["--identity", identity] if identity else []), file]
    try:
        content = subprocess.run(decrypt, stdout=subprocess.PIPE, check=True).stdout.decode()
    except subprocess.CalledProcessError as exc:
        raise click.ClickException(f"age could not open {file}. Nothing was started.") from exc

    entries = dict(_parse_env_text(content))
    if not entries:
        raise click.ClickException(f"There are no variables in {file}. Nothing was started.")
    origin = content.split("\n", 1)[0].lstrip("# ") if content.startswith("# CriptEnv") else file
    click.echo(
        click.style(
            f"WARNING: using an emergency file ({origin}).\n"
            "  It may be outdated. Rotate these secrets when the emergency is over.",
            fg="yellow",
        ),
        err=True,
    )
    exec_with_secrets(command, entries)
