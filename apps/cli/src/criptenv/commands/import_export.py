"""Import/export commands for .env files."""

import asyncio
import json
import os
import re

import click

from criptenv import cache
from criptenv.api.client import CriptEnvAPIError
from criptenv.auto_sync import auto_sync
from criptenv.context import cli_context, run_async, resolve_project_id, resolve_project_id_async
from criptenv.remote_vault import RemoteVault, RemoteVaultState, get_vault_password

# Seconds for the whole online read, retry included. Shorter when a cache can take over.
ONLINE_DEADLINE = 30.0
ONLINE_DEADLINE_WITH_CACHE = 10.0
RETRY_DELAY = 1.0

CACHE_OFF = (
    "The offline cache is off: CRIPTENV_CACHE_DIR is not set. Point it to a persistent directory "
    "so the app can start while the server is down."
)
# Final answers of the API about a credential (api_key_auth.py, auth.py): what it cached goes too.
_DEAD_CREDENTIAL = {"API key has been revoked", "API key has expired", "Invalid or expired session"}


def _write_secret_file(path: str, content: str) -> None:
    """Write plaintext secrets with owner-only permissions (0600).

    The vault database is 0600; exported plaintext must not be more
    permissive (audit P1, 2026-10).
    """
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(content)
    os.chmod(path, 0o600)

def import_entries_remote(
    entries: list[tuple[str, str]],
    env_name: str | None,
    project: str | None,
    overwrite: bool,
) -> tuple[int, int]:
    """Import parsed key/value entries into the remote project vault."""
    with cli_context(require_auth=True) as (db, _master_key, client):
        resolved_project_id = resolve_project_id(db, project, client)
        vault = RemoteVault(client, resolved_project_id)
        imported, skipped = import_entries_into_vault(vault, entries, env_name, overwrite)
        if imported:
            run_async(auto_sync(client, vault, resolved_project_id, env_name))
        return imported, skipped


def import_entries_into_vault(
    vault: RemoteVault,
    entries: list[tuple[str, str]],
    env_name: str | None,
    overwrite: bool,
) -> tuple[int, int]:
    """Encrypt entries client-side and push them to an already-open remote vault."""
    state = run_async(vault.load_state(env_name))
    by_key = {blob["key_id"]: blob for blob in state.blobs}
    imported = 0
    skipped = 0

    for key, value in entries:
        existing = by_key.get(key)
        if existing and not overwrite:
            click.echo(f"  Skipped {key} (already exists, use --overwrite)")
            skipped += 1
            continue

        version = int(existing.get("version", state.version)) + 1 if existing else state.version + 1
        by_key[key] = run_async(
            vault.encrypt_blob(
                key,
                value.encode("utf-8"),
                state.environment.id,
                version,
            )
        )
        imported += 1

    if imported:
        run_async(vault.push_state(state, list(by_key.values())))

    return imported, skipped


def export_entries_remote(
    env_name: str | None,
    project: str | None,
    *,
    fallback: bool = False,
    offline: bool = False,
    require_cache: bool = False,
) -> dict[str, str]:
    """Export remote project vault entries as plaintext key/value pairs.

    With CRIPTENV_CACHE_DIR set, every successful read also rewrites the encrypted cache.
    ``fallback`` reads that cache when the server is unavailable (never when it refuses the
    request), ``offline`` reads only the cache, ``require_cache`` fails if it cannot be written.
    """
    policy = cache.policy()
    if policy is None and (offline or require_cache):
        raise click.ClickException(CACHE_OFF)

    with cli_context(require_auth=True) as (db, _master_key, client):

        def cached_entry() -> cache.Entry:
            return cache.find(
                policy,
                api_url=client.base_url,
                credential=client.session_token,
                project_ref=run_async(resolve_project_id_async(db, project)),
                env_ref=env_name,
            )

        if offline:
            return _entries_from_cache(client, policy, cached_entry(), "--offline was given.")

        deadline = ONLINE_DEADLINE
        if fallback and policy:
            try:
                cache.check_usable(cached_entry(), policy)
                deadline = ONLINE_DEADLINE_WITH_CACHE
            except Exception:
                pass  # Nothing usable: give the server all the time. A bad cache never stops an online start.

        try:
            vault, state = run_async(_fetch_resolved(db, client, env_name, project, deadline))
        except CriptEnvAPIError as exc:
            if policy and exc.server_detail in _DEAD_CREDENTIAL:
                _forget_dead_credential(client, policy)
            if not exc.unavailable or not fallback:
                raise
            if policy is None:
                raise click.ClickException(f"{exc.message}\n{CACHE_OFF}") from exc
            try:
                return _entries_from_cache(client, policy, cached_entry(), exc.message)
            except cache.CacheError as cache_exc:
                raise click.ClickException(
                    f"{exc.message}\nThe offline cache cannot be used either. {cache_exc.message}"
                ) from cache_exc

        entries = run_async(vault.decrypt_all(state))
        if policy:
            _save_cache(client, policy, vault, state, required=require_cache)
        return entries


async def _fetch_resolved(
    db, client, env_name: str | None, project: str | None, deadline: float
) -> tuple[RemoteVault, RemoteVaultState]:
    """Everything needed to decrypt an environment, within ``deadline`` seconds in total."""

    async def fetch():
        try:
            vault = RemoteVault(client, await resolve_project_id_async(db, project, client))
            # Resolved: a child environment exports what it inherits too (what `run` injects).
            state = await vault.load_resolved(env_name)
            if state.blobs:
                await vault.get_vault_config()
            return vault, state
        except ValueError as exc:  # not JSON, or not even text
            raise CriptEnvAPIError(502, f"{client.base_url} did not answer like a CriptEnv server.") from exc

    async def fetch_twice():
        try:
            return await fetch()
        except CriptEnvAPIError as exc:
            if not exc.unavailable:
                raise
        # One retry: an API restarting for a deploy is back in a moment.
        await asyncio.sleep(RETRY_DELAY)
        return await fetch()

    try:
        return await asyncio.wait_for(fetch_twice(), deadline)
    except asyncio.TimeoutError as exc:
        raise CriptEnvAPIError(0, f"{client.base_url} did not answer within {deadline:.0f} seconds.") from exc


def _entries_from_cache(client, policy: cache.Policy, entry: cache.Entry, reason: str) -> dict[str, str]:
    accepted_old = cache.check_usable(entry, policy)
    password = get_vault_password()
    blobs = cache.open_entry(entry, password=password, credential=client.session_token)
    vault = RemoteVault(client, entry.header["project"]["id"])
    entries = run_async(vault.decrypt_all(vault.load_cached_state(entry.header, blobs, password)))

    lines = [
        f"WARNING: using cached secrets from {entry.describe()}.",
        f"  Why: {reason}",
        "  Secrets rotated or revoked since then are NOT reflected.",
    ]
    if accepted_old:
        lines.append(f"  {accepted_old}")
    click.echo(click.style("\n".join(lines), fg="yellow"), err=True)
    return entries


def _forget_dead_credential(client, policy: cache.Policy) -> None:
    try:
        deleted = cache.forget(policy, api_url=client.base_url, credential=client.session_token)
    except (cache.CacheError, OSError) as exc:
        reason = exc.message if isinstance(exc, cache.CacheError) else exc.strerror
        click.echo(f"WARNING: the offline cache written with this credential could not be deleted: {reason}", err=True)
        return
    if deleted:
        click.echo("The offline cache written with this credential was deleted.", err=True)


def _save_cache(client, policy: cache.Policy, vault: RemoteVault, state: RemoteVaultState, required: bool) -> None:
    """Only after everything was decrypted: what is cached is known to be good."""

    async def write():
        if not state.blobs:
            # Nothing to seal, and no password needed to run: just do not keep the secrets it had before.
            cache.forget(
                policy, api_url=client.base_url, credential=client.session_token, environment_id=state.environment.id
            )
            return
        _config, password = await vault.unlock()
        environment = state.environment
        cache.save(
            policy,
            api_url=client.base_url,
            credential=client.session_token,
            password=password,
            project=await vault.get_project(),
            environment={
                "id": environment.id,
                "name": environment.name,
                "implicit": environment.implicit,
                "expires_at": environment.expires_at,
            },
            vault_version=state.version,
            blobs=state.blobs,
        )

    try:
        run_async(write())
    except (cache.CacheError, OSError) as exc:
        reason = exc.message if isinstance(exc, cache.CacheError) else f"{policy.directory}: {exc.strerror}."
        message = f"Could not write the offline cache. {reason}"
        if required:
            raise click.ClickException(message) from exc
        # The app has its secrets: a full disk must not stop it, but nobody should count on the cache.
        click.echo(
            click.style(f"WARNING: {message} The next start will not survive a server outage.", fg="yellow"), err=True
        )


def _format_entries(entries: dict[str, str], fmt: str) -> str:
    if fmt == "json":
        return json.dumps(entries, indent=2)
    return "".join(f"{key}={_quote_env_value(value)}\n" for key, value in entries.items())


_SAFE_ENV_VALUE = re.compile(r"[A-Za-z0-9_./:@%+,=-]*")


def _quote_env_value(value: str) -> str:
    """Quote a value so dotenv parsers (and _parse_env_file) read it back unchanged."""
    if _SAFE_ENV_VALUE.fullmatch(value):
        return value
    if "'" not in value and "\n" not in value:
        return f"'{value}'"  # single quotes: literal, no escapes or interpolation
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


@click.command("import")
@click.argument("file", type=click.Path(exists=True))
@click.option("--env", "-e", "env_name", default=None, help="Target environment name or ID")
@click.option("--project", "-p", default=None, help="Project name or ID")
@click.option("--overwrite", is_flag=True, help="Overwrite existing secrets")
def import_command(file: str, env_name: str | None, project: str | None, overwrite: bool):
    """Import secrets from a .env file.

    Each line in the .env file is parsed as KEY=VALUE.
    Lines starting with # are treated as comments.

    \b
    Examples:
        criptenv import .env
        criptenv import .env.production -e production
        criptenv import secrets.env --overwrite
    """
    # Parse .env file
    entries = _parse_env_file(file)
    if not entries:
        click.echo("No entries found in file.")
        return

    click.echo(f"Found {len(entries)} entry(ies) in {file}")

    try:
        imported, skipped = import_entries_remote(entries, env_name, project, overwrite)
    except click.ClickException as e:
        click.echo(f"Error: {e.message}", err=True)
        raise SystemExit(1)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        raise SystemExit(1)

    click.echo(f"✓ Imported {imported} secret(s)")
    if skipped:
        click.echo(f"  Skipped {skipped} (already exists)")


@click.command("export")
@click.option("--env", "-e", "env_name", default=None, help="Source environment name or ID")
@click.option("--project", "-p", default=None, help="Project name or ID")
@click.option("--output", "-o", default=None, help="Output file (default: stdout)")
@click.option("--format", "fmt", type=click.Choice(["env", "json"]), default="env",
              help="Output format")
@click.option("--offline", is_flag=True, help="Read only the encrypted offline cache (CRIPTENV_CACHE_DIR)")
def export_command(env_name: str | None, project: str | None, output: str | None, fmt: str, offline: bool):
    """Export secrets to .env format.

    Values are decrypted locally before export.
    WARNING: Exported files contain plaintext secrets!

    \b
    Examples:
        criptenv export
        criptenv export -e staging -o .env.staging
        criptenv export --format json -o secrets.json
    """
    try:
        entries = export_entries_remote(env_name, project, offline=offline)
    except click.ClickException as e:
        click.echo(f"Error: {e.message}", err=True)
        raise SystemExit(1)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        raise SystemExit(1)

    if not entries:
        # stderr: stdout stays parseable (empty JSON object / empty env file)
        click.echo("No secrets to export.", err=True)

    content = _format_entries(entries, fmt)

    # Write output
    if output:
        _write_secret_file(output, content)
        click.echo(f"✓ Exported {len(entries)} secret(s) to {output}", err=True)
    else:
        click.echo(content, nl=False)


def _parse_env_file(filepath: str) -> list[tuple[str, str]]:
    """Parse a .env file and return list of (key, value) tuples."""
    # Try different encodings
    for encoding in ["utf-8", "latin-1"]:
        try:
            # newline="": a carriage return inside a quoted value is part of the value.
            with open(filepath, "r", encoding=encoding, newline="") as f:
                text = f.read()
                # A file with no other line ending uses the carriage return itself (old Mac).
                return _parse_env_text(text if "\n" in text else text.replace("\r", "\n"))
        except UnicodeDecodeError:
            continue
    return []


def _parse_env_text(text: str) -> list[tuple[str, str]]:
    """Parse the contents of a .env file and return list of (key, value) tuples."""
    entries = []
    for line in text.split("\n"):
        line = line.strip()

        # Skip empty lines and comments
        if not line or line.startswith("#"):
            continue

        # Parse KEY=VALUE
        if "=" in line:
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip()

            # Remove surrounding quotes
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
                quote, value = value[0], value[1:-1]
                if quote == '"':
                    value = _unescape_double_quoted(value)

            if key:
                entries.append((key, value))
    return entries


def _unescape_double_quoted(value: str) -> str:
    """Reverse the escapes _quote_env_value writes inside double quotes."""
    return re.sub(r"\\(.)", lambda m: "\n" if m.group(1) == "n" else m.group(1), value)
