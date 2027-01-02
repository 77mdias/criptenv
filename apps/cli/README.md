# CriptEnv CLI

> Zero-Knowledge secret management for developers and teams.

**Website:** [criptenv.77mdevseven.tech](https://criptenv.77mdevseven.tech) · **Docs:** [criptenv.77mdevseven.tech/docs](https://criptenv.77mdevseven.tech/docs) · **Source:** [github.com/77mdias/criptenv](https://github.com/77mdias/criptenv)

CriptEnv CLI is the command-line interface for the [CriptEnv](https://criptenv.77mdevseven.tech) platform — an open-source alternative to Doppler and Infisical. Manage environment variables, API keys, and sensitive credentials with client-side AES-256-GCM encryption. The server stores only ciphertext; the exception is `integrations sync`, where values pass through the API on their way to the provider without being stored.

## Features

- **Zero-Knowledge Encryption** — Secrets are encrypted 100% client-side with AES-256-GCM before they reach the vault.
- **Remote Terminal** — Commands operate directly on the encrypted project vault in CriptEnv Cloud.
- **Lightweight Local Metadata** — `~/.criptenv/` stores session/config metadata, not a local secrets vault.
- **Team Sync** — Everyone reads and writes the same remote encrypted vault.
- **Secret Rotation** — Built-in commands to rotate and expire secrets.
- **CI/CD Friendly** — Native support for CI tokens, GitHub Actions, and cloud integrations.
- **Cloud Integrations** — Push or pull secrets with Vercel and Render, push to Cloudflare Workers.

## Installation

```bash
pip install criptenv
```

Requires Python **3.10+**.

### Single binary (no Python)

Linux x86_64 (glibc) builds are attached to each [GitHub Release](https://github.com/77mdias/criptenv/releases):

```bash
curl -fsSLo criptenv https://github.com/77mdias/criptenv/releases/latest/download/criptenv-linux-x86_64
chmod +x criptenv && sudo mv criptenv /usr/local/bin/
```

In Docker, copy it from the official image instead of installing Python (Debian/Ubuntu/`node:*-slim` bases; not Alpine):

```dockerfile
COPY --from=ghcr.io/77mdias/criptenv-cli:latest /usr/local/bin/criptenv /usr/local/bin/criptenv
```

### Containers and CI

- `CRIPTENV_API_KEY` authenticates read commands (`pull`, `get`, `list`, `export`, `run`) directly; no session is written to disk. API keys are read only: `set`, `push` and `delete` need a login or a CI token.
- `CRIPTENV_VAULT_PASSWORD` unlocks the vault. Without it and without a TTY, commands fail instead of waiting for a prompt.
- `criptenv run -- <cmd>` replaces itself with `<cmd>` (signals reach your app) and strips CriptEnv's own credentials from its environment.
- The single binary unpacks itself in `/tmp`. Docker mounts `tmpfs` as `noexec`, so with `/tmp` in tmpfs use `tmpfs: ["/tmp:exec"]` or install with pip.

### Starting while the server is down

Set `CRIPTENV_CACHE_DIR` to a persistent directory and the CLI keeps an encrypted copy of the last secrets it read. When the server does not answer or returns a 5xx, `criptenv run` starts the app with that copy and warns on stderr. When the server refuses the credential (401, 403, 404), the copy is never used.

| Variable | Default | |
|---|---|---|
| `CRIPTENV_CACHE_DIR` | (empty: off) | Persistent directory. In a container, a volume owned by the app's user |
| `CRIPTENV_CACHE_MAX_AGE` | `72h` | Older than this is refused |
| `CRIPTENV_CACHE_STALE` | `fail` | `warn` accepts an old copy, with a warning |

- The file opens only with the vault password **and** the API key (or session) that wrote it. Neither is stored.
- Secrets are read only at start, so run `criptenv cache refresh` every few hours next to a long-running app.
- **Trade-off:** a rotated secret or a revoked key stays usable on that host until it reaches the server or the limit passes. `criptenv cache clear` cuts it right away.

Compose example, messages and limits: [docs/features/offline-cache.md](https://github.com/77mdias/criptenv/blob/main/docs/features/offline-cache.md).

## Quick Start

```bash
# Log in to your CriptEnv account
criptenv login --email-address user@example.com

# Set a secret in the remote project vault
criptenv set DATABASE_URL=postgres://localhost/mydb

# List all secrets (names only — values never exposed)
criptenv list

# Get decrypted value
criptenv get DATABASE_URL

# Export latest remote secrets to a file
criptenv pull -p <project-id> --output .env.production

# Import a local .env file into the remote vault
criptenv push .env.production -p <project-id>
```

## Commands

### Core Commands

| Command | Description |
|---------|-------------|
| `init` | Prepare local CLI metadata and configuration |
| `login` | Authenticate with your CriptEnv account |
| `logout` | Clear local session |
| `set <key>=<value>` | Encrypt and store a secret in the remote vault |
| `get <key>` | Retrieve and decrypt a remote secret in memory |
| `list` | List remote secret keys (names only) |
| `delete <key>` | Remove a secret from the remote vault |
| `unset <key> --env <child>` | Hide an inherited secret in a child environment (the parent keeps it) |

### Sync & Projects

| Command | Description |
|---------|-------------|
| `push <file> -p <project-id>` | Import `.env` secrets into the remote vault |
| `pull -p <project-id> -o <file>` | Export remote secrets to a file |
| `projects` | List projects |
| `projects create` | Create a new cloud project |
| `env` | Manage project environments |
| `env create <name> --parent <env> [--ttl 7d]` | Child environment: inherits the parent, stores only overrides, optional expiry |
| `env show <env> --resolved [--show-values]` | Every key the environment resolves to and where it comes from (values masked) |
| `env diff <child>` | Key names of a child against its parent (never values) |

### Offline cache

| Command | Description |
|---------|-------------|
| `cache status` | Age, version, origin and state of what is cached (never names or values) |
| `cache refresh -e <env>` | Fetch and rewrite the cache, without running anything |
| `cache clear [-e <env>] [-p <project>]` | Delete it |
| `run --offline` / `run --online` | Only the cache / never the cache |

### Emergency copy

| Command | Description |
|---------|-------------|
| `emergency export -e <env> -o <file> [-r age1...]` | Write an environment to an [age](https://age-encryption.org)-encrypted file, after confirmation |
| `emergency run [-i <key>] <file> -- <cmd>` | Run a command with that file, without contacting the server |

Needs the `age` program. The file opens with `age -d` alone, never expires and is not revocable: rotate the secrets after using it. Procedure: [docs/features/emergency-export.md](https://github.com/77mdias/criptenv/blob/main/docs/features/emergency-export.md).

### Import / Export

| Command | Description |
|---------|-------------|
| `import <file>` | Import secrets from `.env` file into the remote vault |
| `export -o <file>` | Export remote secrets to `.env` or JSON |

### Secret Management

| Command | Description |
|---------|-------------|
| `rotate <key>` | Rotate a secret value |
| `secrets expire <key>` | Set secret expiration |
| `secrets alert <key>` | Configure alert timing |
| `rotation list` | List secrets pending rotation |

### CI / CD

| Command | Description |
|---------|-------------|
| `ci login` | Login with CI token |
| `ci logout` | Clear CI session |
| `ci secrets` | List secrets in CI context |
| `ci deploy --file <file>` | Import a file into the remote vault in CI context |
| `ci rotate --env <env>` | Rotate the secrets whose auto-rotation is due; run it daily |
| `ci tokens list` | List CI tokens |
| `ci tokens create` | Create CI token |
| `ci tokens revoke` | Revoke CI token |
| `api-keys list` | List API keys |
| `api-keys create -n <name> [-s read:secrets\|read:audit] [--env <env>]` | Create a read-only API key |
| `api-keys revoke` | Revoke API key |

### Integrations

| Command | Description |
|---------|-------------|
| `integrations list` | List cloud integrations |
| `integrations connect` | Connect a provider (vercel, render, cloudflare) |
| `integrations disconnect` | Disconnect a provider |
| `integrations validate` | Check an integration can reach its provider |
| `integrations sync` | Push (or `--direction pull`) an environment; `--target` picks the Vercel environment |

### Utilities

| Command | Description |
|---------|-------------|
| `doctor` | Check CLI health and connectivity |

## Security

Secrets are encrypted using a key derived from the project Vault password via PBKDF2-HMAC-SHA256 (100,000 iterations) and HKDF-SHA256. The CLI prompts for that password only when a command must decrypt or mutate secrets, or reads it from `CRIPTENV_VAULT_PASSWORD` for automation. The server only stores opaque encrypted blobs — it has no ability to decrypt your data.

## Development

```bash
cd apps/cli
pip install -e ".[dev]"
python -m pytest tests -q
```

**178 tests passing.**

## License

MIT License — see [LICENSE](../../LICENSE) for details.

---

Made with ❤️ by [Jean Carlos Moreira Dias](https://github.com/77mdias)
