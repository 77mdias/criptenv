"""CI/CD Integration Commands for CriptEnv CLI.

Implements M3.3 CI Tokens Enhancement specification:
- ci-login: Login with CI token, save session locally
- ci-secrets: List available secrets for CI context
- ci-deploy: Import an env file into the remote vault
- ci-rotate: Rotate the secrets whose auto-rotation is due
- ci-tokens: Manage CI tokens (list, create, revoke)
"""

import asyncio
import os
import re
import secrets as secret_module
import time
from dataclasses import replace
from datetime import datetime
from typing import Optional

import click

from criptenv.api.client import CriptEnvAPIError, CriptEnvClient
from criptenv.auto_sync import auto_sync
from criptenv.commands._expiry import DEFAULT_DAYS, days_or_never, expiry_line
from criptenv.commands.import_export import _parse_env_file
from criptenv.commands.integrations import pick_integration
from criptenv.commands.secrets import _generate_secret_value
from criptenv.context import cli_context, resolve_project_id
from criptenv.remote_vault import RemoteVault, RemoteVaultState
from criptenv.session import get_or_create_auth_key
from criptenv.vault.models import CISession
from criptenv.vault import queries


# The dashboard shows this one in the person's language.
AUTO_ROTATION_REASON = "Automatic rotation"


# =============================================================================
# CI Session Management
# =============================================================================

class CISessionManager:
    """Manages encrypted CI session tokens in the local metadata database."""

    def __init__(self, storage_key: bytes, db):
        self.storage_key = storage_key
        self.db = db
        self.client = CriptEnvClient()
        self._current_session: Optional[CISession] = None

    def _encrypt_token(self, token: str) -> bytes:
        """Encrypt token with the local session storage key."""
        from criptenv.crypto import encrypt

        ciphertext, iv, auth_tag, _ = encrypt(token.encode("utf-8"), self.storage_key)
        return iv + ciphertext + auth_tag

    def _decrypt_token(self, encrypted: bytes) -> str:
        """Decrypt token from iv + ciphertext + auth_tag."""
        iv = encrypted[:12]
        ciphertext = encrypted[12:-16]
        auth_tag = encrypted[-16:]
        from criptenv.crypto import decrypt

        plaintext = decrypt(ciphertext, iv, auth_tag, self.storage_key)
        return plaintext.decode("utf-8")

    async def ci_login(self, ci_token: str, project_id: Optional[str] = None) -> dict:
        """
        Login with CI token and store encrypted session locally.

        Args:
            ci_token: CI token from project settings (starts with 'ci_')
            project_id: Optional project ID override

        Returns:
            Session info dict with project_id, scopes, expires_at
        """
        # Call API to validate token and get session
        response = await self.client.ci_login(ci_token, project_id)
        session_token = response["session_token"]
        project_id = response["project_id"]
        project_name = response.get("project_name", "Unknown")
        scopes = response.get("permissions", ["read:secrets"])
        expires_in = response.get("expires_in", 3600)
        environment_scope = response.get("environment_scope")

        token_encrypted = self._encrypt_token(session_token)

        ci_session = CISession(
            id=f"ci_{int(time.time())}",
            project_id=project_id,
            project_name=project_name,
            session_token_encrypted=token_encrypted,
            scopes=scopes,
            environment_scope=environment_scope,
            created_at=int(time.time()),
            expires_at=int(time.time()) + expires_in,
        )
        await queries.save_ci_session(self.db, ci_session)

        # Set token on client for subsequent requests
        self.client.set_token(session_token)
        self._current_session = ci_session

        return {
            "project_id": project_id,
            "project_name": project_name,
            "scopes": scopes,
            "environment_scope": environment_scope,
            "expires_in": expires_in,
        }

    async def get_active_session(self) -> Optional[CISession]:
        """Get the active (non-expired) CI session from local metadata."""
        if self._current_session and not self._current_session.is_expired:
            return self._current_session

        session = await queries.get_active_ci_session(self.db)
        self._current_session = session
        return session

    async def get_authenticated_client(self) -> Optional[CriptEnvClient]:
        """Get an API client with a valid CI session token."""
        session = await self.get_active_session()
        if not session:
            return None

        token = self._decrypt_token(session.session_token_encrypted)
        self.client.set_token(token)
        return self.client

    async def logout(self):
        """Logout and clear local CI session."""
        await queries.delete_ci_session(self.db, self._current_session.id)
        self.client.clear_token()
        self._current_session = None


def _ci_manager(db) -> CISessionManager:
    return CISessionManager(get_or_create_auth_key(), db)


# =============================================================================
# CLI Commands
# =============================================================================

@click.group()
def ci():
    """CI/CD integration commands for automated workflows.

    These commands allow CI/CD systems to authenticate with CriptEnv
    using tokens and perform secret operations without user interaction.

    For non-interactive secret writes, set CRIPTENV_VAULT_PASSWORD.
    """
    pass


@ci.command("login")
@click.option("--token", default=None, help="CI token from CriptEnv (starts with 'ci_'). Omit to be prompted securely (avoids shell history / ps exposure).")
@click.option("--project", help="Project ID (optional, uses default from token)")
def ci_login(token: str, project: Optional[str]):
    """Login with CI token and save session locally.

    This command authenticates with CriptEnv using a CI token (not your
    user credentials). The session is stored encrypted locally and can
    be used by subsequent ci-secrets and ci-deploy commands.

    Example:
        criptenv ci login --token ci_abc123xyz

    Security: prefer omitting --token and entering it at the hidden prompt —
    flag values are recorded in shell history and visible in `ps` output.
    """
    if not token:
        token = click.prompt("CI token", hide_input=True)
    with cli_context(require_master_key=False) as (db, _master_key, _):
        manager = _ci_manager(db)
        result = asyncio.run(manager.ci_login(token, project))

    click.echo(f"✓ Logged in to project: {result['project_name']} ({result['project_id']})")
    click.echo(f"  Scopes: {', '.join(result['scopes'])}")
    click.echo(f"  Session expires in: {result['expires_in']} seconds")


@ci.command("logout")
def ci_logout():
    """Logout from CI session and clear local credentials."""
    with cli_context(require_master_key=False) as (db, _master_key, _):
        manager = _ci_manager(db)
        session = asyncio.run(manager.get_active_session())

        if not session:
            click.echo("No active CI session found.")
            return

        asyncio.run(manager.logout())
        click.echo("✓ CI session logged out successfully.")


@ci.command("secrets")
@click.option("--env", "environment", required=True, help="Environment name (e.g., production, staging)")
def ci_secrets(environment: str):
    """List secret keys available in CI context.

    Shows key names and versions for the specified environment.
    Values are NOT shown for security reasons.

    Example:
        criptenv ci secrets --env production
    """
    with cli_context(require_master_key=False) as (db, _master_key, _):
        manager = _ci_manager(db)
        session = asyncio.run(manager.get_active_session())

        if not session:
            click.echo("Error: No active CI session. Run 'criptenv ci login --token <token>' first.", err=True)
            raise SystemExit(1)

        if session.environment_scope and session.environment_scope != environment:
            click.echo(f"Error: Token is restricted to environment '{session.environment_scope}'", err=True)
            raise SystemExit(1)

        client = asyncio.run(manager.get_authenticated_client())
        if not client:
            click.echo("Error: Invalid CI session. Run 'criptenv ci login --token <token>' again.", err=True)
            raise SystemExit(1)

        try:
            secrets_data = asyncio.run(client.list_ci_secrets_keys(session.project_id, environment))
            keys = secrets_data.get("keys", [])

            if not keys:
                click.echo(f"No secrets found in {environment} environment.")
                return

            click.echo(f"Secrets in {environment} (showing keys only for security):")
            click.echo(f"  Version: {secrets_data.get('version', 'unknown')}")
            click.echo(f"  Count: {len(keys)}")
            click.echo("")

            for item in keys:
                key_id = item.get("key_id", "unknown")
                version = item.get("version", 1)
                click.echo(f"  {key_id:<40} v{version}")

        except Exception as e:
            click.echo(f"Error fetching secrets: {e}", err=True)


def _writing_session(manager: CISessionManager, environment: str, action: str) -> CISession:
    """The active CI session, when it may write to this environment without anybody at the keyboard."""
    session = asyncio.run(manager.get_active_session())

    if not session:
        click.echo("Error: No active CI session. Run 'criptenv ci login --token <token>' first.", err=True)
        raise SystemExit(1)

    if session.environment_scope and session.environment_scope != environment:
        click.echo(
            f"Error: Token is restricted to environment '{session.environment_scope}'",
            err=True,
        )
        raise SystemExit(1)

    if not _has_scope(session, "write:secrets"):
        click.echo(f"Error: CI session requires write:secrets scope for {action}.", err=True)
        raise SystemExit(1)

    if "CRIPTENV_VAULT_PASSWORD" not in os.environ:
        click.echo(
            f"Error: ci {action} is non-interactive. Set CRIPTENV_VAULT_PASSWORD to encrypt secrets.",
            err=True,
        )
        raise SystemExit(1)
    return session


def _has_scope(session: CISession, scope: str) -> bool:
    return scope in session.scopes or "admin:project" in session.scopes


@ci.command("deploy")
@click.option("--env", "environment", required=True, help="Environment name")
@click.option("--file", "-f", "file_path", type=click.Path(exists=True), help="Env file to import into the remote vault")
@click.option("--provider", type=click.Choice(["vercel", "render", "cloudflare"]), help="Sync the environment to this provider after push")
@click.option("--target", default=None, help="Provider environment for --provider (Vercel: production, preview, development). Defaults to --env")
@click.option("--dry-run", is_flag=True, help="Show what would be deployed without actually deploying")
def ci_deploy(
    environment: str,
    file_path: Optional[str],
    provider: Optional[str],
    target: Optional[str],
    dry_run: bool,
):
    """Deploy an env file to CriptEnv cloud.

    Imports a local env file into the remote vault, then optionally syncs
    to connected providers.

    Example:
        criptenv ci deploy --env production --file .env.production --provider vercel
    """
    if not file_path:
        click.echo(
            "Error: ci deploy now imports a file into the remote vault. "
            "Use 'criptenv ci deploy --file <file> --env <environment>'.",
            err=True,
        )
        raise SystemExit(1)

    entries = _parse_env_file(file_path)
    if not entries:
        click.echo("No entries found in file.")
        return

    with cli_context(require_master_key=False) as (db, _master_key, _):
        manager = _ci_manager(db)
        session = _writing_session(manager, environment, "deploy")

        if dry_run:
            click.echo(f"[DRY RUN] Would deploy {len(entries)} secret(s) from {file_path} to {environment}")
            for key, _value in entries:
                click.echo(f"  - {key}")
            return

        client = asyncio.run(manager.get_authenticated_client())
        if not client:
            click.echo("Error: Invalid CI session. Run 'criptenv ci login --token <token>' again.", err=True)
            raise SystemExit(1)

        try:
            vault = RemoteVault(client, session.project_id)
            state = vault.load_ci_state(
                asyncio.run(client.get_ci_secrets(session.project_id, environment)),
                environment,
            )
            # /ci/secrets resolves through parent environments: only the environment's own blobs
            # are pushed back, or a child would get copies of everything it inherits.
            own = [blob for blob in state.blobs if blob.get("origin", "local") == "local"]
            by_key = {blob["key_id"]: blob for blob in own}

            for key, value in entries:
                by_key[key] = asyncio.run(vault.seal(key, value, state, by_key.get(key)))

            # Provider sync mirrors the whole environment, not only the deployed file.
            provider_secrets = {**asyncio.run(vault.decrypt_all(state)), **dict(entries)} if provider else {}
            result = asyncio.run(vault.push_state(replace(state, blobs=own, resolved=False), list(by_key.values())))
            version = result.get("version", "unknown")
            click.echo(f"✓ Deployment complete ({len(entries)} secret(s), version {version})")
        except click.ClickException as e:
            click.echo(f"Error: {e.message}", err=True)
            raise SystemExit(1)
        except Exception as e:
            click.echo(f"Error pushing secrets: {e}", err=True)
            raise SystemExit(1)

        if provider:
            if not _has_scope(session, "write:integrations"):
                click.echo(
                    "Error: --provider sync requires write:integrations scope.",
                    err=True,
                )
                raise SystemExit(1)

            click.echo(f"Syncing {len(provider_secrets)} secret(s) to {provider}...")
            try:
                provider_integration = pick_integration(
                    asyncio.run(client.list_integrations(session.project_id)), provider, None
                )
                sync = asyncio.run(client.sync_integration(
                    session.project_id,
                    provider_integration["id"],
                    direction="push",
                    environment=target or environment,
                    secrets=[{"key": key, "value": value} for key, value in provider_secrets.items()],
                ))
            except click.ClickException as e:
                click.echo(f"Error: {e.message}", err=True)
                raise SystemExit(1)
            except Exception as e:
                click.echo(f"Error syncing to {provider}: {e}", err=True)
                raise SystemExit(1)

            if not sync.get("success"):
                click.echo(f"Error syncing to {provider}: {sync.get('message') or 'unknown error'}", err=True)
                raise SystemExit(1)
            click.echo(f"✓ Sync to {provider} complete ({sync.get('synced_count', 0)} secret(s))")


def _next_value(current: str) -> str:
    """A random value to take the place of this one. Hex of 32 characters or more stays hex, with the same length:
    apps often check it."""
    if "://" in current or re.search(r"\s", current):
        raise click.ClickException("it holds a URL or a text, not a random value. Rotate it by hand, or change its policy.")
    if re.fullmatch(r"[0-9a-f]{32,}|[0-9A-F]{32,}", current):
        value = secret_module.token_hex(len(current))[:len(current)]
        return value.upper() if current.isupper() else value
    return _generate_secret_value()


def _left_behind(envelope: dict, state: RemoteVaultState, keys: set[str]) -> bool:
    """A connection of this environment last got its values before one of these changed: the send failed on an
    earlier day, or that run ended before it."""
    def when(text: str) -> datetime:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))

    changed = [when(blob["updated_at"]) for blob in state.blobs if blob["key_id"] in keys and blob.get("updated_at")]
    for item in envelope.get("integrations", []):
        target = (item.get("auto_sync_targets") or {}).get(state.environment.id)
        sent = target and ((item.get("target_synced_at") or {}).get(target) or item.get("last_sync_at"))
        if sent and changed and when(sent) < max(changed):
            return True
    return False


@ci.command("rotate")
@click.option("--env", "environment", required=True, help="Environment name")
@click.option("--dry-run", is_flag=True, help="Show what would be rotated, without changing anything")
def ci_rotate(environment: str, dry_run: bool):
    """Rotate the secrets whose auto-rotation is due. Run it on a schedule, once a day.

    Takes the secrets of this environment with the "auto" policy and a deadline in the past, replaces each
    value with a random one, and sends the result to the hosting connections with auto-sync. The deadline
    starts over. The previous values stay in the version history. What a hosting connection did not get on an
    earlier day is sent again.

    The server cannot do this by itself: it never holds the vault password.

    The CI token needs read:secrets and write:secrets, plus write:integrations to reach the hosting.

    \b
    Example:
        criptenv ci login --token "$CRIPTENV_TOKEN"
        criptenv ci rotate --env production
    """
    with cli_context(require_master_key=False) as (db, _master_key, _):
        manager = _ci_manager(db)
        session = _writing_session(manager, environment, "rotate")
        client = asyncio.run(manager.get_authenticated_client())
        vault = RemoteVault(client, session.project_id)

        def load():
            return vault.load_ci_state(asyncio.run(client.get_ci_secrets(session.project_id, environment)), environment)

        state = load()
        # An inherited value is rotated in the environment that holds it.
        own = {blob["key_id"]: blob for blob in state.blobs if blob.get("origin", "local") == "local"}
        # shortcut: 365 days is the most the API lists, so a longer cycle is rotated but not sent again.
        listed = asyncio.run(client.list_expiring(session.project_id, days=365, include_expired=True))
        auto = [
            item for item in listed.get("items", [])
            if item["environment_id"] == state.environment.id and item["secret_key"] in own
            and item["rotation_policy"] == "auto"
        ]
        due = sorted(item["secret_key"] for item in auto if item["is_expired"] and not item["rotated_at"])
        if not due:
            click.echo(f"Nothing to rotate in {environment}.")
        if dry_run and due:
            click.echo(f"[DRY RUN] Would rotate {len(due)} secret(s) in {environment}: {', '.join(due)}")
        if dry_run:
            return

        asyncio.run(vault.unlock())
        rotated, ok = 0, True
        for key in due:
            try:
                current = asyncio.run(vault.decrypt_blob(own[key], state.environment.id)).decode("utf-8")
                version = asyncio.run(vault.rotate(state, key, _next_value(current), AUTO_ROTATION_REASON))
            except Exception as e:  # noqa: BLE001 - one that fails must not hold the others
                ok = False
                click.echo(f"✗ {key}: {getattr(e, 'message', None) or e or type(e).__name__}", err=True)
                if isinstance(e, CriptEnvAPIError) and e.unavailable:
                    # The answer was lost, maybe after the server saved it: the hosting has to get what is there now.
                    rotated += 1
                    click.echo(f"  {key} may have been replaced already. Check its version history.", err=True)
            else:
                rotated += 1
                click.echo(f"✓ Rotated {key} (v{version})")

        if _has_scope(session, "write:integrations"):
            state = load()
            envelope = asyncio.run(client.integrations_envelope(session.project_id))
            if rotated or _left_behind(envelope, state, {item["secret_key"] for item in auto}):
                ok = asyncio.run(auto_sync(client, vault, session.project_id, environment, state=state)) and ok
        elif rotated:
            click.echo("Not sent to any hosting connection: the token has no write:integrations scope.")

    if not ok:
        raise SystemExit(1)


# =============================================================================
# CI Tokens Management Subgroup
# =============================================================================

@ci.group("tokens")
def ci_tokens():
    """Manage CI tokens for this project.

    Requires admin access to the project.
    """
    pass


@ci_tokens.command("list")
@click.option("--project", "-p", "project_id", default=None, help="Project ID")
@click.option("--include-revoked", is_flag=True, help="Include revoked tokens")
def ci_tokens_list(project_id: Optional[str], include_revoked: bool):
    """List CI tokens for the current project.

    Shows token name, scopes, environment restriction, last used,
    and creation date. The actual token value is never shown.

    Example:
        criptenv ci tokens list
    """
    with cli_context(require_auth=True) as (db, _master_key, client):
        resolved_project_id = resolve_project_id(db, project_id, client)

        try:
            response = asyncio.run(client.list_ci_tokens(resolved_project_id, include_revoked))
            tokens = response.get("tokens", response) if isinstance(response, dict) else response

            if not tokens:
                click.echo("No CI tokens found.")
                return

            click.echo(f"CI Tokens for project {resolved_project_id}:")
            click.echo("")

            for token in tokens:
                name = token.get("name", "Unknown")
                scopes = token.get("scopes", [])
                env_scope = token.get("environment_scope") or "all"
                last_used = token.get("last_used_at") or "never"
                revoked = token.get("revoked_at")

                status = "REVOKED" if revoked else "active"
                status_color = "red" if revoked else "green"

                click.echo(f"  {name}")
                click.echo(f"    Scopes: {', '.join(scopes)}")
                click.echo(f"    Environment: {env_scope}")
                click.echo(f"    Last used: {last_used}")
                click.echo(f"    Status: {status} ({status_color})")
                click.echo("")

        except Exception as e:
            click.echo(f"Error listing tokens: {e}", err=True)


@ci_tokens.command("create")
@click.option("--project", "-p", "project_id", default=None, help="Project ID")
@click.option("--name", required=True, help="Token name (e.g., 'GitHub Actions Deploy')")
@click.option("--scopes", default="read:secrets", help="Comma-separated scopes (default: read:secrets)")
@click.option("--environment", "environment_scope", help="Restrict to environment (e.g., production). Default: all environments that are not restricted")
@click.option("--expires-in", "expires_days", type=click.IntRange(min=1), default=None, help=f"Days until expiration (default: {DEFAULT_DAYS})")
@click.option("--no-expiry", is_flag=True, help="Create a token that never expires")
def ci_tokens_create(project_id: Optional[str], name: str, scopes: str, environment_scope: Optional[str], expires_days: Optional[int], no_expiry: bool):
    """Create a new CI token.

    Generates a new CI token with specified scopes. The token value
    is shown only ONCE at creation time - save it immediately!

    Example:
        criptenv ci tokens create --name "Deploy Bot" --scopes "read:secrets,write:secrets" --environment production
    """
    expires_days = days_or_never(expires_days, no_expiry)
    with cli_context(require_auth=True) as (db, _master_key, client):
        resolved_project_id = resolve_project_id(db, project_id, client)

        scope_list = [s.strip() for s in scopes.split(",")]

        try:
            result = asyncio.run(client.create_ci_token(
                project_id=resolved_project_id,
                name=name,
                scopes=scope_list,
                environment_scope=environment_scope,
                expires_days=expires_days,
            ))

            click.echo("✓ CI Token created successfully!")
            click.echo("")
            click.echo("  IMPORTANT: Save this token now! It will not be shown again.")
            click.echo("")
            click.echo(f"  Token: {result['token']}")
            click.echo(f"  Name: {result['token_info']['name']}")
            click.echo(f"  Scopes: {', '.join(result['token_info']['scopes'])}")
            if result['token_info'].get('environment_scope'):
                click.echo(f"  Environment: {result['token_info']['environment_scope']}")
            click.echo(expiry_line(result['token_info'].get('expires_at')))

        except Exception as e:
            click.echo(f"Error creating token: {e}", err=True)


@ci_tokens.command("revoke")
@click.argument("token_id")
@click.option("--project", "-p", "project_id", default=None, help="Project ID")
@click.option("--force", is_flag=True, help="Skip confirmation prompt")
def ci_tokens_revoke(token_id: str, project_id: Optional[str], force: bool):
    """Revoke a CI token.

    Revocation immediately invalidates the token. Any workflows
    using this token will fail.

    Example:
        criptenv ci tokens revoke 550e8400-e29b-41d4-a716-446655440000
    """
    with cli_context(require_auth=True) as (db, _master_key, client):
        resolved_project_id = resolve_project_id(db, project_id, client)

        if not force:
            if not click.confirm(f"Revoke token {token_id}? This cannot be undone."):
                click.echo("Aborted.")
                return

        try:
            asyncio.run(client.revoke_ci_token(resolved_project_id, token_id))
            click.echo("✓ Token revoked successfully.")

        except Exception as e:
            click.echo(f"Error revoking token: {e}", err=True)


# Export commands for registration
ci_group = ci
ci_login_command = ci_login
ci_logout_command = ci_logout
ci_secrets_command = ci_secrets
ci_deploy_command = ci_deploy
ci_tokens_group = ci_tokens
ci_tokens_list_command = ci_tokens_list
ci_tokens_create_command = ci_tokens_create
ci_tokens_revoke_command = ci_tokens_revoke
