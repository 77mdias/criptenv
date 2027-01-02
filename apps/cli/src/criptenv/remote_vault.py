"""Remote zero-knowledge vault helpers for CLI commands."""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from typing import Any

import click

from criptenv.api.client import CriptEnvAPIError
from criptenv.context import prompt_secret
from criptenv.crypto import (
    enforce_pbkdf2_floor,
    decrypt,
    derive_project_env_key,
    derive_vault_proof,
    encrypt,
    verify_project_vault_password,
)
from criptenv.crypto.utils import from_base64, to_base64


CHANGED_MEANWHILE = (
    "Remote vault changed while this command was running. "
    "Run the command again to apply it on the latest version."
)


def compute_remote_blob_checksum(
    key_id: str,
    iv: str,
    ciphertext: str,
    auth_tag: str,
) -> str:
    """Compute the canonical remote vault checksum used by the web app."""
    return hashlib.sha256(
        f"{key_id}:{iv}:{ciphertext}:{auth_tag}".encode("utf-8")
    ).hexdigest()


def verify_remote_blob_checksum(blob: dict[str, Any], plaintext: bytes) -> None:
    """Accept canonical remote checksums and legacy plaintext checksums."""
    expected = blob.get("checksum")
    if not expected:
        return

    canonical = compute_remote_blob_checksum(
        blob["key_id"],
        blob["iv"],
        blob["ciphertext"],
        blob["auth_tag"],
    )
    if expected == canonical:
        return

    legacy_plaintext = hashlib.sha256(plaintext).hexdigest()
    if expected == legacy_plaintext:
        return

    raise ValueError("Checksum mismatch - data may be corrupted")


def get_vault_password() -> str:
    """Read the project vault password from env or an interactive prompt."""
    password = os.getenv("CRIPTENV_VAULT_PASSWORD")
    if password:
        return password
    return prompt_secret("Vault password: ", "CRIPTENV_VAULT_PASSWORD")


@dataclass
class RemoteEnvironment:
    id: str
    name: str
    is_default: bool = False
    # Set on a child environment: it stores only overrides and reads through this parent.
    parent_id: str | None = None
    expires_at: str | None = None
    # What a command without --env resolves to.
    implicit: bool = False

    @classmethod
    def from_api(cls, env: dict[str, Any], implicit: bool = False) -> "RemoteEnvironment":
        return cls(
            id=env["id"],
            name=env.get("name", env["id"]),
            is_default=bool(env.get("is_default")),
            parent_id=env.get("parent_id"),
            expires_at=env.get("expires_at"),
            implicit=implicit,
        )


@dataclass
class RemoteVaultState:
    project_id: str
    environment: RemoteEnvironment
    blobs: list[dict[str, Any]]
    version: int
    # Inherited keys a child hides. Sent back on push for a child only.
    unset_keys: list[str] = field(default_factory=list)
    # True when `blobs` is the resolved view (read-only: never push it back).
    resolved: bool = False
    # Resolved view only: [this environment, its parent, ...] by name.
    chain: list[str] = field(default_factory=list)


class RemoteVault:
    """Read, decrypt, mutate, and write project vault blobs remotely."""

    def __init__(self, client, project_id: str):
        self.client = client
        self.project_id = project_id
        self._project: dict[str, Any] | None = None
        self._vault_config: dict[str, Any] | None = None
        self._vault_password: str | None = None
        self._env_keys: dict[str, bytes] = {}

    async def get_project(self) -> dict[str, Any]:
        if self._project is None:
            self._project = await self.client.get_project(self.project_id)
        return self._project

    async def get_vault_config(self) -> dict[str, Any]:
        if self._vault_config is None:
            project = await self.get_project()
            vault_config = project.get("vault_config")
            if not vault_config:
                raise click.ClickException(
                    "Project does not have vault password configuration."
                )
            self._vault_config = vault_config
        return self._vault_config

    async def unlock(self) -> tuple[dict[str, Any], str]:
        vault_config = await self.get_vault_config()
        if self._vault_password is None:
            password = get_vault_password()
            if not verify_project_vault_password(password, vault_config):
                raise click.ClickException("Invalid vault password.")
            self._vault_password = password
        return vault_config, self._vault_password

    async def vault_proof(self) -> str:
        vault_config, password = await self.unlock()
        return derive_vault_proof(
            password,
            vault_config["proof_salt"],
            enforce_pbkdf2_floor(vault_config),
        )

    async def environment_key(self, environment_id: str) -> bytes:
        if environment_id not in self._env_keys:
            vault_config, password = await self.unlock()
            self._env_keys[environment_id] = derive_project_env_key(password, vault_config, environment_id)
        return self._env_keys[environment_id]

    async def resolve_environment(
        self, env_name_or_id: str | None
    ) -> RemoteEnvironment:
        response = await self.client.list_environments(self.project_id)
        if isinstance(response, dict):
            environments = response.get("environments", [])
        elif isinstance(response, list):
            environments = response
        else:
            environments = []
        key_scope = response.get("api_key_environment_scope") if isinstance(response, dict) else None

        if key_scope and not environments:
            raise click.ClickException(
                f"This API key is restricted to environment '{key_scope}', which does not exist "
                f"in project '{self.project_id}'. Revoke it and create a new key with a valid --env."
            )
        if key_scope and env_name_or_id and env_name_or_id not in {e.get("id") for e in environments} | {key_scope}:
            raise click.ClickException(
                f"This API key is restricted to environment '{key_scope}' "
                f"and cannot access '{env_name_or_id}'."
            )

        default_env = next((env for env in environments if env.get("is_default")), None)
        production_env = next((env for env in environments if env.get("name") == "production"), None)
        implicit = default_env or production_env or (environments[0] if environments else None)

        if env_name_or_id:
            for env in environments:
                if env.get("id") == env_name_or_id or env.get("name") == env_name_or_id:
                    return RemoteEnvironment.from_api(env, implicit=env is implicit)
            raise click.ClickException(
                f"Environment '{env_name_or_id}' not found in project '{self.project_id}'. "
                f"Run 'criptenv env list --project {self.project_id}' to see available environments."
            )

        if implicit and implicit.get("id"):
            return RemoteEnvironment.from_api(implicit, implicit=True)

        raise click.ClickException(
            f"No environments found in project '{self.project_id}'. "
            f"Run 'criptenv env create production --project {self.project_id}' first."
        )

    async def load_state(self, env_name_or_id: str | None) -> RemoteVaultState:
        environment = await self.resolve_environment(env_name_or_id)
        result = await self.client.pull_vault(self.project_id, environment.id)
        return RemoteVaultState(
            project_id=self.project_id,
            environment=environment,
            blobs=list(result.get("blobs", [])),
            version=int(result.get("version", 0)),
            unset_keys=list(result.get("unset_keys") or []),
        )

    async def load_resolved(self, env_name_or_id: str | None) -> RemoteVaultState:
        """What the environment resolves to through its parents (what `run` injects). Read-only:
        each blob carries `origin` (local/inherited) and `source_environment_name`."""
        environment = await self.resolve_environment(env_name_or_id)
        result = await self.client.resolved_vault(self.project_id, environment.id)
        return RemoteVaultState(
            project_id=self.project_id,
            environment=environment,
            blobs=list(result.get("blobs", [])),
            version=int(result.get("version", 0)),
            unset_keys=list(result.get("unset_keys") or []),
            resolved=True,
            chain=[step.get("name", "") for step in result.get("chain", [])],
        )

    def load_ci_state(self, ci_secrets: dict[str, Any], env_name: str) -> RemoteVaultState:
        """Build state from a GET /ci/secrets response.

        CI sessions cannot call the project, environments or vault/pull routes,
        but /ci/secrets returns everything they would: blobs, version,
        environment id and the public vault config.
        """
        vault_config = ci_secrets.get("vault_config")
        if not vault_config:
            raise click.ClickException(
                "Project does not have vault password configuration."
            )
        self._vault_config = vault_config
        return RemoteVaultState(
            project_id=self.project_id,
            environment=RemoteEnvironment(id=ci_secrets["environment_id"], name=env_name),
            blobs=list(ci_secrets.get("blobs", [])),
            version=int(ci_secrets.get("version", 0)),
            resolved=True,
        )

    def load_cached_state(self, header: dict[str, Any], blobs: list[dict[str, Any]], password: str) -> RemoteVaultState:
        """Build state from an offline cache entry already authenticated with `password`."""
        self._vault_config = header["vault_config"]
        self._vault_password = password
        environment = header["environment"]
        return RemoteVaultState(
            project_id=self.project_id,
            environment=RemoteEnvironment(id=environment["id"], name=environment["name"]),
            blobs=blobs,
            version=int(header["vault_version"]),
            resolved=True,
        )

    async def decrypt_blob(self, blob: dict[str, Any], environment_id: str) -> bytes:
        env_key = await self.environment_key(environment_id)
        plaintext = decrypt(
            from_base64(blob["ciphertext"]),
            from_base64(blob["iv"]),
            from_base64(blob["auth_tag"]),
            env_key,
        )
        verify_remote_blob_checksum(blob, plaintext)
        return plaintext

    async def encrypt_blob(
        self,
        key_id: str,
        plaintext: bytes,
        environment_id: str,
        version: int,
    ) -> dict[str, Any]:
        env_key = await self.environment_key(environment_id)
        ciphertext, iv, auth_tag, _checksum = encrypt(plaintext, env_key)
        iv_b64 = to_base64(iv)
        ciphertext_b64 = to_base64(ciphertext)
        auth_tag_b64 = to_base64(auth_tag)
        return {
            "key_id": key_id,
            "iv": iv_b64,
            "ciphertext": ciphertext_b64,
            "auth_tag": auth_tag_b64,
            "version": version,
            "checksum": compute_remote_blob_checksum(
                key_id,
                iv_b64,
                ciphertext_b64,
                auth_tag_b64,
            ),
        }

    async def seal(
        self, key_id: str, value: str, state: RemoteVaultState, existing: dict[str, Any] | None
    ) -> dict[str, Any]:
        """The blob to push for this value. One that did not change goes back as it came: encrypted again it
        would look new, and repeated deploys would push the real previous values out of the server's history."""
        plaintext = value.encode("utf-8")
        if existing:
            try:
                if await self.decrypt_blob(existing, state.environment.id) == plaintext:
                    return dict(existing)
            except ValueError:
                pass  # Corrupted: the new value replaces it.
        version = int((existing or {}).get("version", state.version)) + 1
        return await self.encrypt_blob(key_id, plaintext, state.environment.id, version)

    def push_shape(self, blob: dict[str, Any]) -> dict[str, Any]:
        return {
            "key_id": blob["key_id"],
            "iv": blob["iv"],
            "ciphertext": blob["ciphertext"],
            "auth_tag": blob["auth_tag"],
            "version": int(blob.get("version", 1)),
            "checksum": blob["checksum"],
            # Omitted: the server keeps the kind this key already had (config when new).
            **({"kind": blob["kind"]} if blob.get("kind") else {}),
        }

    async def rotate(self, state: RemoteVaultState, key_id: str, value: str, reason: str) -> int:
        """Replace one value through the server's rotation route, which also records it and settles its deadline.
        Returns the secret's new version."""
        blob = await self.encrypt_blob(key_id, value.encode("utf-8"), state.environment.id, state.version)
        try:
            result = await self.client.rotate_secret(
                self.project_id,
                state.environment.id,
                key_id,
                new_value=blob["ciphertext"],
                iv=blob["iv"],
                auth_tag=blob["auth_tag"],
                reason=reason,
                expected_version=state.version,
                vault_proof=await self.vault_proof(),
            )
        except CriptEnvAPIError as exc:
            if exc.status_code == 409:
                raise click.ClickException(CHANGED_MEANWHILE) from exc
            raise
        state.version += 1
        return int(result["new_version"])

    async def push_state(
        self,
        state: RemoteVaultState,
        blobs: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if state.resolved:
            # A resolved view holds the parents' blobs: pushing it would copy them into the child.
            raise click.ClickException("Internal error: refusing to push a resolved (inherited) view.")
        try:
            return await self.client.push_vault(
                self.project_id,
                state.environment.id,
                [self.push_shape(blob) for blob in blobs],
                vault_proof=await self.vault_proof(),
                expected_version=state.version,
                # Children only: a root environment push stays exactly as before.
                **({"unset_keys": state.unset_keys} if state.environment.parent_id else {}),
            )
        except CriptEnvAPIError as exc:
            if exc.status_code == 409:
                raise click.ClickException(CHANGED_MEANWHILE) from exc
            raise

    async def decrypt_all(self, state: RemoteVaultState) -> dict[str, str]:
        entries: dict[str, str] = {}
        for blob in state.blobs:
            # An inherited blob is encrypted with the key of the environment holding it.
            plaintext = await self.decrypt_blob(blob, blob.get("environment_id") or state.environment.id)
            entries[blob["key_id"]] = plaintext.decode("utf-8")
        return entries
