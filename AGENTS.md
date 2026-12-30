# AGENTS.md — CriptEnv

> This file is intended for AI coding agents. It describes the project architecture, conventions, and workflows you need to know before modifying any code.

---

## Project Overview

**CriptEnv** is an open-source Zero-Knowledge secret management platform — an alternative to Doppler and Infisical. It allows developers and teams to securely manage environment variables, API keys, and sensitive credentials.

### Core Value Proposition
- **Zero-Knowledge Encryption**: Secrets are encrypted 100% client-side with AES-256-GCM. The server stores only ciphertext. Exception: provider sync (`integrations sync`) relays plaintext values through the API, in memory, never stored. Do not write "the server never sees plaintext".
- **CLI-First**: Natural terminal workflow (`criptenv set`, `get`, `push`, `pull`, etc.)
- **Web Dashboard**: Visual interface for non-technical team members
- **Team Sync**: Secure sharing without plaintext exposure
- **Audit Logs**: Complete trail of all operations

### License
MIT License

---

## Monorepo Structure

The repository is organized as a monorepo with three applications and one package. There is no formal monorepo tooling (no pnpm-workspace, turbo, or nx). Orchestration is managed via a root `Makefile`.

```
├── apps/
│   ├── api/          # FastAPI backend (Python)
│   ├── cli/          # Python CLI application
│   └── web/          # TypeScript/Next.js frontend (Vinext)
├── packages/
│   └── github-action/  # TypeScript GitHub Action
├── docs/             # Documentation
├── plans/            # Implementation plans
├── specs/            # Technical specifications
├── Makefile          # Build orchestration
└── AGENTS.md         # This file
```

---

## Technology Stack

### Backend (`apps/api`) — Python 3.11+
| Component | Technology | Purpose |
|-----------|------------|---------|
| Framework | FastAPI 0.115+ | REST API with async support |
| ORM | SQLAlchemy 2.0+ (async) | Database abstraction |
| Driver | asyncpg 0.30+ | Async PostgreSQL driver |
| Validation | Pydantic 2.0+ | Request/response schemas |
| Settings | pydantic-settings | Environment configuration |
| Auth | python-jose + passlib | JWT-like tokens, password hashing |
| Scheduler | APScheduler 3.10+ | Background jobs |
| HTTP Client | httpx 0.27+ | Webhooks and API calls |
| Server | uvicorn | ASGI server |

### CLI (`apps/cli`) — Python 3.10+
| Component | Technology | Purpose |
|-----------|------------|---------|
| Framework | Click 8.1+ | CLI commands |
| Encryption | cryptography 42+ | AES-256-GCM, PBKDF2HMAC, HKDF |
| HTTP Client | httpx 0.27+ | Async API client |
| Local DB | aiosqlite 0.20+ | SQLite vault |
| Build | hatchling | Python build backend |

### Frontend (`apps/web`) — TypeScript
| Component | Technology | Purpose |
|-----------|------------|---------|
| Framework | Vinext 0.0.45 (Next.js 16.2.4 reimplementation) | Full-stack React |
| Runtime | React 19.2.5 | UI library |
| Styling | Tailwind CSS v4 | Utility-first CSS |
| Components | Radix UI 1.0+ | Accessible primitives |
| Forms | react-hook-form 7.74+ | Form handling |
| Validation | Zod 4.3+ | Schema validation |
| Client State | Zustand 5.0+ | UI/crypto/project stores |
| Server State | @tanstack/react-query 5.100+ | API data caching |
| Build | Vite 8.0+ | Bundler |
| Animation | Framer Motion, GSAP, Three.js | Marketing and UI effects |
| Deployment | Cloudflare Pages + Workers | Edge deployment |

### GitHub Action (`packages/github-action`)
| Component | Technology | Purpose |
|-----------|------------|---------|
| Runtime | Node.js 20 | GitHub Action runtime |
| Language | TypeScript | Action implementation |
| Bundling | ncc | Self-contained distribution |

### Database
- **PostgreSQL 14+** as the primary data store
- **Alembic** for database migrations (configured in `apps/api/alembic.ini`)
- Connection pool: size 2, max overflow 5, prepared statements disabled

---

## Build, Run and Test Commands

All common commands are exposed through the root `Makefile`.

```bash
# Show all available commands
make help

# Install dependencies for all apps
make install        # Runs web-install + api-install + cli-install

# Development servers
make web-dev        # Start Vinext dev server (port 3000)
make api-dev        # Start FastAPI dev server with uvicorn --reload (port 8000)

# Testing
make test           # Run api-test + cli-test
make api-test       # Run API pytest suite
make cli-test       # Run CLI pytest suite

# Linting / Checks
make lint           # Run frontend ESLint + Python ruff (api-lint, cli-lint)
make check          # Run web-check-vinext + web-build + api-test + cli-test
make web-check-vinext   # Vinext compatibility scan
make web-build      # Build frontend with Vinext

# Deployment
make web-deploy     # Deploy frontend to Cloudflare Workers (requires Wrangler auth)
```

### App-specific commands

**Backend:**
```bash
cd apps/api
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
python -m pytest tests -q
```

**CLI:**
```bash
cd apps/cli
pip install -e ".[dev]"
python -m pytest tests -q
```

**Frontend:**
```bash
cd apps/web
npm install
npm run dev           # Vinext dev server
npm run build         # Production build
npm run lint          # ESLint
npm run check:vinext  # Compatibility scan
npm run deploy        # Cloudflare deployment
```

**GitHub Action:**
```bash
cd packages/github-action
npm install
npm run build         # ncc build src/index.ts -> dist/index.js
```

---

## Code Organization

### Backend (`apps/api`)
- `main.py` — FastAPI app entry point. Registers routers, middleware, lifespan (scheduler + DB)
- `app/routers/` — FastAPI route handlers (auth, projects, environments, vault, members, invites, tokens, audit, rotation, integrations, v1)
- `app/services/` — Business logic layer (auth, project, vault, rotation, audit, webhook, integration, api_key)
- `app/models/` — SQLAlchemy ORM models (user, project, environment, vault, member, audit, api_key, integration, secret_expiration)
- `app/schemas/` — Pydantic request/response schemas
- `app/middleware/` — CORS, auth, rate limiting, API versioning, CI auth, background jobs
- `app/strategies/` — Strategy pattern implementations (access control, audit filters, invite transitions, vault push, integrations)
- `tests/` — pytest suite (~20 modules)

### CLI (`apps/cli`)
- `src/criptenv/cli.py` — Click entry point, registers all commands
- `src/criptenv/commands/` — Command implementations: `init`, `login`, `secrets` (set/get/list/delete/rotate), `sync` (push/pull), `run` (inject secrets into a subprocess), `diff` (drift vs remote vault), `environments`, `projects`, `doctor`, `import_export`, `ci`
- `src/criptenv/crypto/` — AES-256-GCM encryption, PBKDF2/HKDF key derivation
- `src/criptenv/vault/` — Local SQLite persistence (models, queries, database)
- `src/criptenv/api/` — HTTP client wrappers (`CriptEnvClient` via httpx)
- `tests/` — pytest suite (6 modules)

### Frontend (`apps/web`)
- `src/app/` — Next.js App Router with route groups:
  - `(auth)/` — login, signup, forgot-password
  - `(dashboard)/` — dashboard, projects, secrets, audit, members, settings, account, integrations
  - `(marketing)/` — landing page
- `src/components/ui/` — Radix UI primitive components
- `src/components/shared/` — Domain-specific components (secrets-table, audit-timeline, etc.)
- `src/components/layout/` — Shell, sidebar, nav, footer
- `src/components/marketing/` — Hero, features, pricing carousel
- `src/lib/api/` — API client facade and modules (auth, projects, env, vault, members, audit, ci-tokens)
- `src/stores/` — Zustand stores: `auth.ts`, `crypto.ts`, `ui.ts`
- `src/hooks/` — Custom React hooks (`use-auth.ts`, `use-theme.ts`)
- `worker/index.ts` — Cloudflare Worker entry point

### GitHub Action (`packages/github-action`)
- `src/index.ts` — Main action logic (CI login -> fetch secrets -> export as env vars)
- `dist/index.js` — Compiled bundle (referenced by `action.yml`)

---

## Development Conventions

### Git Workflow
- **Branch naming**: `feature/short-description`, `bugfix/issue-number`, `hotfix/security-vuln-fix`, `chore/dependency-update`, `docs/api-reference`
- **Conventional Commits**:
  - Types: `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`, `security`
  - Format: `type(scope): subject` — e.g., `feat(cli): add import command for .env files`
- **PR Process**: Fill template -> pass CI -> 2 approvals -> squash & merge

### Python Conventions (Backend + CLI)
- **Type hints everywhere**
- **Async throughout** the backend
- **Service Layer**: All DB mutations go through service classes, never directly in routers
- **Dependency Injection**: `get_db()` handles session management (auto-commit/rollback)
- **Strategy Pattern**: Complex flows use strategies in `app/strategies/`
- **Context managers** in CLI: `cli_context()` and `local_vault()` for resource management
- Clear feedback in CLI: green=success, red=error, yellow=warning
- Confirmation prompts for destructive actions

### TypeScript / Frontend Conventions
- **Route groups**: `(auth)`, `(dashboard)`, `(marketing)` organize layouts without affecting URL
- **State separation**: Zustand for client state, React Query for server state
- **Crypto store is NOT persisted** — keys never go to localStorage
- **Theme**: Dark mode default; `criptenv-theme` key in localStorage
- Path alias: `@/*` maps to `./src/*`

### Cloudflare Workers SSR Constraints (CRITICAL)
The frontend runs on Cloudflare Workers, which prohibits asynchronous I/O, timers, and random value generation in the **global scope** during SSR. This includes `setTimeout`, `fetch`, `Math.random`, and any library that uses them at module initialization.

**Rules:**
1. **GSAP and animation libraries** — NEVER import directly in a page/component that renders during SSR. Always use `next/dynamic` with `ssr: false`:
   ```tsx
   const MyAnimation = dynamic(
     () => import("@/components/marketing/my-animation").then((mod) => mod.MyAnimation),
     { ssr: false }
   )
   ```
2. **Any library that calls `setTimeout`/`setInterval` at import time** — Same treatment as GSAP. Use dynamic import with `ssr: false`.
3. **Client-only code** — Wrap browser-only APIs inside `useEffect` or `typeof window !== 'undefined'` checks. Never call them at module top-level.
4. **Canvas, WebGL, Three.js** — Always `ssr: false`. These depend on `document`/`window` which don't exist in the Worker.
5. **If a page throws `Disallowed operation called within global scope`** — The offending import is being evaluated during SSR. Find it and convert to dynamic import with `ssr: false`.

### Database Conventions
- **Tables**: `snake_case`, plural (`users`, `projects`, `vault_blobs`)
- **Columns**: `snake_case` (`created_at`, `user_id`)
- **Indexes**: `idx_<table>_<column>`
- **UUIDs**: `uuid-ossp` with optional resource prefix (`usr_xxx`, `prj_xxx`, `env_xxx`)
- **Timestamps**: `timestamptz` with auto-update triggers

---

## Testing Strategy

| Layer | Framework | Minimum Coverage | Location |
|-------|-----------|-----------------|----------|
| Crypto functions | pytest | 100% | `apps/cli/tests/test_crypto.py` |
| API endpoints | pytest | 90% | `apps/api/tests/` |
| CLI commands | pytest | 85% | `apps/cli/tests/` |
| UI components | vitest | 70% | `apps/web/src/components/shared/__tests__/` (minimal) |

**CI/CD**: GitHub Actions workflows exist in `.github/workflows/`: `ci.yml` (Python ruff lint, exactly-one Alembic head, api/cli/web tests + web lint + build on PRs and pushes to main), `e2e.yml` (Cypress), `security.yml` (Gitleaks, CodeQL, pip-audit, npm audit, Trivy), `docker-build.yml` and `deploy-backend.yml` (Docker image build/publish). Dependabot is configured. Install API dev tooling with `pip install -r apps/api/requirements-dev.txt` (includes ruff and aiosqlite for the non-mocked regression tests). Note: the E2E and Docker workflows only gate merges if branch protection marks them as required checks — configure that in the repository settings.

Ruff config lives in `ruff.toml` (`F` + `E9`: undefined names, unused imports/vars, syntax errors). Keep it green — the F823 rule caught a real `UnboundLocalError` in `integrations connect`.

### Running tests
- Backend: `cd apps/api && python -m pytest tests -q`
- CLI: `cd apps/cli && python -m pytest tests -q`
- Frontend: `npm run test:unit` (Jest, ~26 suites under `src/**/__tests__/`); E2E via `npm run test:e2e` (Cypress).

---

## Security Considerations

### Zero-Knowledge Architecture
Secrets are encrypted client-side before reaching the server:
```
User Password
    |
    v
PBKDF2HMAC-SHA256 (100,000 iterations) -> Master Key
    |
    v
HKDF-SHA256 -> Per-Environment Key
    |
    v
AES-256-GCM -> Encrypted Blob -> Server (stores only ciphertext)
```

### Authentication Layers
| Token Type | Storage | Purpose |
|------------|---------|---------|
| Session Token | HTTP-only cookie | Web dashboard |
| API Key (`cek_` prefix) | Database hash | Public API |
| CI Token (`ci_` prefix) | Database hash | CI/CD pipelines |

### Known Security Issues (Phase 2 Review — P0)

**Resolved** (verified in code and covered by regression tests):

- **CR-01** Session token exposed in response body — resolved. `AuthResponse`
  carries only `user` + `session`; the token is delivered solely via the HTTP-only
  `session_token` cookie. The CLI reads it from `Set-Cookie`
  (`apps/cli/src/criptenv/api/client.py`).
  Regression tests: `apps/api/tests/test_auth_routes.py`
  (`test_signin_sets_cookie_without_returning_session_token`,
  `test_get_sessions_hides_session_tokens`).
- **CR-02** Token stored in localStorage — resolved. `useAuthStore` has no
  `persist` middleware; the session is re-validated from the cookie on load.

> Note: the stale `testsprite_tests/` suite (which asserted the pre-fix
> behaviour of `session_token` in the login response body) was removed in the
> 2026-10 audit Sprint 3; it is superseded by `apps/api/tests/`, `apps/cli/tests/`
> and the web Jest suites, all of which run in CI.

Additional fixes from the follow-up audit (`hotfix/security-vuln-fix`):

- **P0** API key management required no project access check (cross-tenant BOLA).
- **P0** The CLI browser login accepted an arbitrary `callback_url` and exchanged
  the authorization code without PKCE (account takeover chain).
- **P1** Integration `sync`/`validate` were reachable across projects.
- **P1** Password-reset tokens were echoed in the response body outside local dev.
- **P1** The Mercado Pago webhook failed open when its secret was unconfigured.
- **P1** Auth endpoints used the anonymous rate limit (100/min, not the documented
  5/min) and were keyed on an untrusted client address; API-key buckets collided.
- **P1** Secret rotation wrote a non-existent `vault_blob.encrypted_value` (the new
  ciphertext was never persisted) and the web client sent plaintext instead.
- **P2** Session tokens were stored in plaintext; invite tokens were disclosed to
  viewers and written to the audit log; the device flow leaked the `device_code`
  in a browser URL and its poll minted a new session on every call.
- **P2** `DEBUG` defaulted to `True`; CORS accepted a wildcard with credentials;
  `/openapi.json` was always public; the OAuth callback leaked exception text; the
  auth pages had an open redirect; the dev compose had a hardcoded DB password on
  an exposed port; `.gitleaks.toml` replaced the default ruleset with zero rules.
- **P3** The CLI created `~/.criptenv` (0755) and `vault.db` (0644), readable by
  other local users.

See `plans/security-p1-remediation.md` for the full status and the deployment
follow-up (credential rotation, git history purge, proxy/rate-limit configuration).

> Operational notes: session tokens are now stored as digests, so shipping this
> **invalidates existing sessions** (one-time forced re-login). `DEBUG` must be
> `false` (or unset) in production and `CORS_ORIGINS` must not contain `*` — both
> now fail fast at startup.

### Agent Rules for Security
- Never commit secrets, `.env` files, or credential files
- The `crypto` store must never be persisted to localStorage
- Do not weaken encryption parameters (iterations, key sizes)
- Verify no plaintext secrets in logs or error messages

---

## Environment Variables

### Backend (`apps/api/.env`)
```bash
DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/db
ASYNC_DATABASE_URL=postgresql://user:pass@host:5432/db  # Without asyncpg prefix
SECRET_KEY=your-secret-key-min-32-chars
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
DEBUG=true
CORS_ORIGINS=http://localhost:3000
SCHEDULER_ENABLED=true
SCHEDULER_INTERVAL_HOURS=24
```

### Frontend (`apps/web/.env.local`)
```bash
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_COOKIE_NAME=criptenv_session
```

### CLI
The CLI stores its local vault at `~/.criptenv/vault.db` (SQLite) and configuration in the same directory.

---

## Deployment

| Component | Platform | Notes |
|-----------|----------|-------|
| Frontend | Cloudflare Pages + Workers | Built with Vinext, deployed via `vinext deploy` |
| Backend | Docker on VPS behind Cloudflare Tunnel | `apps/api/Dockerfile` + `deploy/vps/docker-compose.yml`; image published via `.github/workflows/deploy-backend.yml` |
| Database | PostgreSQL 15 (VPS compose) | Migrations applied automatically by the API container entrypoint (`scripts/migrate.py`: blank DB → schema from models + `alembic stamp head`; otherwise `alembic upgrade head`) |
| CLI | PyPI (`criptenv`) | Tag `cli-vX.Y.Z` (matching `apps/cli/pyproject.toml`) triggers `.github/workflows/release-cli.yml` (Trusted Publishing) |
| GitHub Action | GitHub Marketplace | Bundled with `ncc` |

Containerization: multi-stage `Dockerfile`s exist for `apps/api` and `apps/web`, with compose files for dev (`docker-compose.dev.yml`), e2e (`docker-compose.e2e.yml`), production (`docker-compose.yml`) and the VPS (`deploy/vps/`). See `docs/development/docker.md`.

---

## Mandatory Agent Checklist

**Before writing any code, you MUST:**

1. Read `README.md` for project overview
2. Read `docs/project/current-state.md` to understand what's implemented
3. Read `docs/tasks/current-task.md` to know the current focus
4. Check related files in the codebase before modifying
5. Run existing tests before and after changes

### Core Rules
- **Never break existing tests**
- **Document decisions** in `docs/project/decisions.md` using format `## DEC-XXX — [Title]`
- **Update documentation** after changes: `docs/development/CHANGELOG.md`, relevant feature docs, task history
- **Don't duplicate files** — check existing structures first
- **Stay on task** — don't refactor unrelated code or implement out-of-scope features
- **Mark inferred information clearly** with "(inferred)" or "(inferred from code)"
- **Report what you did** at the end of every session with a summary, test results, issues found, and next steps

### Common Patterns

**Adding a new CLI command:**
1. Create command file in `apps/cli/src/criptenv/commands/`
2. Import in `apps/cli/src/criptenv/cli.py`
3. Add to `__all__` in commands `__init__.py`
4. Write tests in `apps/cli/tests/`

**Adding a new API endpoint:**
1. Add to router in `apps/api/app/routers/`
2. Add service method in `apps/api/app/services/`
3. Add schema in `apps/api/app/schemas/`
4. Write tests in `apps/api/tests/`

**Adding a new frontend page:**
1. Create in `apps/web/src/app/(dashboard)/` or appropriate route group
2. Add navigation link in sidebar/top-nav
3. Add any needed API calls in `apps/web/src/lib/api/`

---

## Phase Status

| Phase | Status | Description |
|-------|--------|-------------|
| Phase 1 (CLI MVP) | Complete | 14 commands, AES-256-GCM, local vault, 93+ tests |
| Phase 2 (Web UI) | Complete | Dashboard, auth, CRUD, audit logs, team management |
| Phase 3 (CI/CD) | In Progress | GitHub Action done, secret rotation done, cloud integrations (Vercel/Railway/Render) pending, public API pending |
| Phase 4 (Enterprise) | Planned | SSO/SAML, SCIM, self-hosted |

---

**Document Version**: 1.3  
**Last Updated**: 2026-10 (audit 2026-10 Sprints 1–3: CI/Docker sections corrected, ruff + migrations gates documented, CLI run/diff)
