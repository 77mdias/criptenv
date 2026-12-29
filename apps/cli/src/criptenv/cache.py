"""Encrypted last-known-good copy of an environment, for starts while the server is down.

Off unless CRIPTENV_CACHE_DIR is set. One file per project, environment and credential, in
<dir>/v1: a readable header line, then the body (the vault blobs) sealed with AES-256-GCM. The
header is the authenticated data, so changing the fetch date breaks the file.

The key comes from the vault password AND the credential that fetched the secrets. Neither is
stored: a copy of the file plus the vault password opens nothing without that API key or session.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import stat
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import click
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from criptenv.config import IV_LENGTH, KEY_LENGTH, parse_duration
from criptenv.crypto import derive_master_key, enforce_pbkdf2_floor
from criptenv.crypto.utils import from_base64

FORMAT = "criptenv-cache"
FORMAT_VERSION = 1
# A weekend. The age counts from the last fetch: `criptenv cache refresh` keeps it low.
DEFAULT_MAX_AGE = "72h"
CLOCK_SKEW = 300
# Far above any real vault: a forged header must not keep the start busy for hours.
MAX_PBKDF2_ITERATIONS = 10_000_000


class CacheError(click.ClickException):
    """The cache cannot be used. The message says why, never with a secret name or value."""


@dataclass(frozen=True)
class Policy:
    directory: Path
    max_age: int
    allow_stale: bool


@dataclass(frozen=True)
class Entry:
    path: Path
    header: dict[str, Any]
    header_line: bytes
    body: bytes

    @property
    def age(self) -> int:
        return int(time.time()) - int(self.header["fetched_at"])

    @property
    def environment(self) -> dict[str, Any]:
        return self.header["environment"]

    @property
    def environment_gone(self) -> bool:
        """A child environment past its TTL: the server would answer 404 for it."""
        expires_at = self.environment.get("expires_at")
        if not expires_at:
            return False
        moment = datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        return moment <= datetime.now(timezone.utc)

    def is_stale(self, max_age: int) -> bool:
        # A date in the future means a wrong clock: the real age is unknown.
        return self.age > max_age or self.age < -CLOCK_SKEW

    def describe(self) -> str:
        when = datetime.fromtimestamp(self.header["fetched_at"], timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        return f"{when} ({format_age(self.age)} old, vault version {self.header['vault_version']})"


def policy() -> Policy | None:
    """The configured policy, or None when the cache is off. A bad value stops the command now, not in an outage."""
    directory = os.getenv("CRIPTENV_CACHE_DIR")
    if not directory:
        return None
    try:
        max_age = parse_duration(os.getenv("CRIPTENV_CACHE_MAX_AGE") or DEFAULT_MAX_AGE)
    except ValueError as exc:
        raise CacheError(f"CRIPTENV_CACHE_MAX_AGE: {exc}") from exc
    stale = os.getenv("CRIPTENV_CACHE_STALE") or "fail"
    if stale not in ("fail", "warn"):
        raise CacheError("CRIPTENV_CACHE_STALE must be 'fail' or 'warn'.")
    # Own subdirectory: it can be locked down without touching the permissions of the one given.
    return Policy(Path(directory).expanduser() / f"v{FORMAT_VERSION}", max_age, stale == "warn")


def format_age(seconds: int) -> str:
    minutes = abs(seconds) // 60
    days, hours, minutes = minutes // 1440, minutes // 60 % 24, minutes % 60
    text = f"{days}d {hours}h" if days else f"{hours}h {minutes}m" if hours else f"{minutes}m"
    return f"-{text}" if seconds < 0 else text


def credential_id(credential: str) -> str:
    """Tells which credential wrote a file, without helping to open it."""
    return hashlib.sha256(b"criptenv-cache-id\0" + credential.encode()).hexdigest()[:16]


def _key(password: str, vault_config: dict[str, Any], credential: str, environment_id: str) -> bytes:
    master = derive_master_key(password, from_base64(vault_config["salt"]), enforce_pbkdf2_floor(vault_config))
    return HKDF(
        algorithm=hashes.SHA256(),
        length=KEY_LENGTH,
        # Hashed with a prefix of our own: HMAC would shorten a long session token to its plain SHA-256,
        # which is what the server stores.
        salt=hashlib.sha256(b"criptenv-cache-key\0" + credential.encode()).digest(),
        info=b"criptenv-cache-v1:" + environment_id.encode(),
    ).derive(master)


def save(
    policy: Policy,
    *,
    api_url: str,
    credential: str,
    password: str,
    project: dict[str, Any],
    environment: dict[str, Any],
    vault_version: int,
    blobs: list[dict[str, Any]],
) -> Path:
    """Write the cache in one step: a reader sees the old file or the new one, never half of it."""
    header = {
        "format": FORMAT,
        "v": FORMAT_VERSION,
        "api_url": api_url,
        "project": {key: project.get(key) for key in ("id", "name", "slug")},
        "environment": environment,
        "vault_version": vault_version,
        "fetched_at": int(time.time()),
        "credential": credential_id(credential),
        # Only what the key derivation needs. Never the verifier: with it, a copy of this file would be
        # enough to try vault passwords offline, without the credential.
        "vault_config": {key: project["vault_config"].get(key) for key in ("version", "kdf", "iterations", "salt")},
    }
    header_line = json.dumps(header, separators=(",", ":")).encode()
    iv = os.urandom(IV_LENGTH)
    key = _key(password, project["vault_config"], credential, environment["id"])
    body = iv + AESGCM(key).encrypt(iv, json.dumps({"blobs": blobs}).encode(), header_line)

    # Hashed name: the IDs come from the server and must not choose the path.
    identity = "\n".join((api_url, header["project"]["id"], environment["id"], header["credential"]))
    path = policy.directory / f"{hashlib.sha256(identity.encode()).hexdigest()[:32]}.cache"

    _prepare_directory(policy.directory)
    fd, temporary = tempfile.mkstemp(prefix=".tmp-", dir=policy.directory)  # created 0600
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(header_line + b"\n" + base64.b64encode(body) + b"\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return path


def _prepare_directory(directory: Path) -> None:
    """Create it, or check the one that is there: in a shared place somebody else may have made it first."""
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    _refuse_symlink(directory)
    if os.name == "posix":
        if directory.stat().st_uid != os.geteuid():
            raise CacheError(f"{directory} belongs to another user.")
        directory.chmod(0o700)


def _refuse_symlink(directory: Path) -> None:
    if directory.is_symlink():
        raise CacheError(f"{directory} is a symbolic link.")


def _read(path: Path) -> Entry:
    """Parse a file. Raises CacheError; nothing in the entry is trusted until `open_entry`."""
    try:
        if not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError("not a regular file")  # reading a pipe would wait forever
        header_line, body = path.read_bytes().rstrip(b"\n").split(b"\n")
        header = json.loads(header_line)
        if header["format"] != FORMAT:
            raise ValueError("not a cache file")
        if header["v"] != FORMAT_VERSION:
            raise CacheError(f"it uses cache format {header['v']!r}, and this CLI reads {FORMAT_VERSION}")
        entry = Entry(path, header, header_line, base64.b64decode(body, validate=True))
        # Check every field used later, so a damaged header fails here and not half way.
        entry.describe(), entry.environment_gone
        texts = (
            header["api_url"], header["credential"], header["project"]["id"], header["vault_config"]["salt"],
            entry.environment["id"], entry.environment["name"],
        )
        if not all(isinstance(text, str) for text in texts):
            raise ValueError("unexpected type")
        if not 0 < int(header["vault_config"]["iterations"]) <= MAX_PBKDF2_ITERATIONS:
            raise ValueError("unexpected iterations")
        return entry
    except OSError as exc:
        raise CacheError(f"it cannot be read ({exc.strerror})") from exc
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError) as exc:
        raise CacheError("it is damaged") from exc


def entries(policy: Policy) -> tuple[list[Entry], list[tuple[Path, str]]]:
    """Every readable entry, and the files that are not, with the reason."""
    good: list[Entry] = []
    bad: list[tuple[Path, str]] = []
    try:
        _refuse_symlink(policy.directory)
        paths = sorted(path for path in policy.directory.iterdir() if path.suffix == ".cache")
    except FileNotFoundError:
        return good, bad
    except OSError as exc:
        raise CacheError(f"{policy.directory} cannot be read ({exc.strerror}).") from exc
    for path in paths:
        try:
            good.append(_read(path))
        except CacheError as exc:
            bad.append((path, exc.message))
    return good, bad


def matches(entry: Entry, project_ref: str | None, env_ref: str | None) -> bool:
    if project_ref and project_ref not in entry.header["project"].values():
        return False
    return not env_ref or env_ref in (entry.environment["id"], entry.environment["name"])


def find(policy: Policy, *, api_url: str, credential: str, project_ref: str, env_ref: str | None) -> Entry:
    """The entry this command would have fetched. Raises CacheError saying why there is none."""
    good, bad = entries(policy)
    found = [
        entry for entry in good
        if entry.header["api_url"] == api_url
        and matches(entry, project_ref, env_ref)
        # Without --env, only the environment the server picks in that case.
        and (env_ref or entry.environment.get("implicit"))
    ]
    mine = [entry for entry in found if entry.header["credential"] == credential_id(credential)]
    if len({entry.header["project"]["id"] for entry in mine}) > 1:
        raise CacheError(f"More than one cached project is named '{project_ref}'. Use the project ID instead.")
    if mine:
        return max(mine, key=lambda entry: entry.header["fetched_at"])

    target = f"environment '{env_ref}'" if env_ref else "the default environment"
    if found:
        raise CacheError(f"The cache for {target} was written with another API key or login, and only that one opens it.")
    message = f"There is no cache for {target} of project '{project_ref}' in {policy.directory}."
    if bad:
        message += " Unusable files: " + "; ".join(f"{path.name}: {reason}" for path, reason in bad) + "."
    raise CacheError(message)


def open_entry(entry: Entry, *, password: str, credential: str) -> list[dict[str, Any]]:
    """Authenticate the whole file and return its (still encrypted) vault blobs."""
    try:
        key = _key(password, entry.header["vault_config"], credential, entry.environment["id"])
        payload = AESGCM(key).decrypt(entry.body[:IV_LENGTH], entry.body[IV_LENGTH:], entry.header_line)
        return json.loads(payload)["blobs"]
    except (InvalidTag, ValueError, KeyError) as exc:
        raise CacheError(
            f"The cache was rejected: the vault password is wrong or changed since, or {entry.path.name} "
            "is damaged or was altered. It is rewritten on the next start with the server up."
        ) from exc


def check_usable(entry: Entry, policy: Policy) -> str | None:
    """Apply the age policy. Returns the extra warning when an old cache is accepted on purpose."""
    if entry.environment_gone:
        raise CacheError(f"The cached environment '{entry.environment['name']}' reached its expiry date.")
    if not entry.is_stale(policy.max_age):
        return None
    limit = format_age(policy.max_age)
    if entry.age < 0:
        problem = f"The cache is dated in the future ({entry.describe()}); check this machine's clock."
    else:
        problem = f"The cache is from {entry.describe()}, past the {limit} limit."
    if policy.allow_stale:
        return f"{problem} Accepted because CRIPTENV_CACHE_STALE=warn."
    raise CacheError(
        f"{problem} Nothing was started. To accept an old cache on purpose, set CRIPTENV_CACHE_STALE=warn."
    )


def clear(policy: Policy, project_ref: str | None = None, env_ref: str | None = None) -> int:
    """Delete the matching entries; without filters, also the unusable files and unfinished writes."""
    if project_ref or env_ref:
        paths = [entry.path for entry in entries(policy)[0] if matches(entry, project_ref, env_ref)]
    else:
        _refuse_symlink(policy.directory)
        paths = [*policy.directory.glob("*.cache"), *policy.directory.glob(".tmp-*")]
    for path in paths:
        path.unlink(missing_ok=True)
    return len(paths)


def forget(policy: Policy, *, api_url: str, credential: str, environment_id: str | None = None) -> int:
    """Delete what this credential cached from this server, or only one environment of it."""
    paths = [
        entry.path for entry in entries(policy)[0]
        if entry.header["credential"] == credential_id(credential)
        and entry.header["api_url"] == api_url
        and environment_id in (None, entry.environment["id"])
    ]
    for path in paths:
        path.unlink(missing_ok=True)
    return len(paths)
