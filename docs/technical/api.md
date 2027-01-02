# API Documentation — CriptEnv

## Overview

FastAPI backend providing REST API for the CriptEnv platform. The OpenAPI document at `/openapi.json` is the canonical endpoint contract; this page is the human-oriented overview.

---

## Base URLs

| Environment | URL |
|-------------|-----|
| Development | `http://localhost:8000` |
| Production | `https://criptenv-api.77mdevseven.tech` |

---

## Authentication

### Session Token (Default)

Session-based endpoints accept the HTTP-only `criptenv_session` cookie. CLI and non-browser clients may use the equivalent bearer credential:

```
Authorization: Bearer <session_token>
```

Session tokens are:
- Generated on login
- Stored in HTTP-only cookies
- JWT-like format (custom implementation)
- Configurable expiration (default: 30 days for sessions; access-token setting remains configurable)

### API Key

Public read endpoints also accept an API key as `Authorization: Bearer cek_...`. Scope and environment restrictions are enforced server-side.

### CI Token

For CI/CD pipelines, use CI tokens:

```
Authorization: Bearer ci_<token>
```

CI tokens are validated differently from session tokens and have their own permission scopes.

---

## Endpoints

### Auth Router (`/api/auth`)

**File:** `apps/api/app/routers/auth.py`

| Method | Path | Description | Auth |
|--------|------|-------------|------|
| POST | `/api/auth/signup` | Register new user | None |
| POST | `/api/auth/signin` | Login user | None |
| POST | `/api/auth/signout` | Logout user | Session |
| GET | `/api/auth/session` | Get current session | Session |
| GET | `/api/auth/sessions` | List all sessions | Session |
| DELETE | `/api/auth/sessions/{id}` | Revoke session | Session |

**Signup Request:**
```json
{
  "email": "user@example.com",
  "password": "securepassword123"
}
```

**Signup Response:**
```json
{
  "id": "uuid",
  "email": "user@example.com",
  "created_at": "2026-05-01T12:00:00Z"
}
```

**Signin Request:**
```json
{
  "email": "user@example.com",
  "password": "securepassword123"
}
```

**Signin Response:**
```json
{
  "id": "uuid",
  "email": "user@example.com"
}
```

---

### Projects Router (`/api/v1/projects`)

**File:** `apps/api/app/routers/projects.py`

| Method | Path | Description | Auth |
|--------|------|-------------|------|
| GET | `/api/v1/projects` | List user's projects | Session |
| POST | `/api/v1/projects` | Create project | Session |
| GET | `/api/v1/projects/{id}` | Get project | Session |
| PUT | `/api/v1/projects/{id}` | Update project | Session |
| DELETE | `/api/v1/projects/{id}` | Delete project (`X-2FA-Code` with 2FA on) | Session |
| POST | `/api/v1/projects/{id}/transfer` | Hand the project to a member: `{"member_id"}` (`X-2FA-Code` with 2FA on) | Session |

**List Projects Response:**
```json
{
  "projects": [
    {
      "id": "uuid",
      "name": "My Project",
      "created_at": "2026-05-01T12:00:00Z",
      "updated_at": "2026-05-01T12:00:00Z"
    }
  ],
  "total": 1
}
```

**Create Project Request:**
```json
{
  "name": "My New Project"
}
```

---

### Environments Router (`/api/v1/projects/{id}/environments`)

**File:** `apps/api/app/routers/environments.py`

| Method | Path | Description | Auth |
|--------|------|-------------|------|
| GET | `/api/v1/projects/{id}/environments` | List environments | Session |
| POST | `/api/v1/projects/{id}/environments` | Create environment | Session |
| GET | `/api/v1/projects/{id}/environments/{eid}` | Get environment | Session |
| PATCH | `/api/v1/projects/{id}/environments/{eid}` | Update environment | Session |
| DELETE | `/api/v1/projects/{id}/environments/{eid}` | Delete environment | Session |

**Create Environment Request:**
```json
{
  "name": "db-admin",
  "restricted": true
}
```

A project starts with `development`, `staging` and `production`. The owner's plan caps the total (Free 3, Pro 5, Max 7; `402` above it). A `restricted` environment is visible only to the owner and admins (`404` for the other roles) and to CI tokens and API keys created for it. The three initial environments and the default one cannot be restricted (`422`).

---

### Vault Router (`/api/v1/projects/{p_id}/environments/{e_id}/vault`)

**File:** `apps/api/app/routers/vault.py`

| Method | Path | Description | Auth |
|--------|------|-------------|------|
| GET | `/api/v1/projects/{p_id}/environments/{e_id}/vault` | Get all vault blobs | Session |
| POST | `/api/v1/projects/{p_id}/environments/{e_id}/vault` | Push secrets | Session |
| GET | `/api/v1/projects/{p_id}/environments/{e_id}/vault/{key}` | Get specific secret | Session |
| PUT | `/api/v1/projects/{p_id}/environments/{e_id}/vault/{key}` | Update secret | Session |
| DELETE | `/api/v1/projects/{p_id}/environments/{e_id}/vault/{key}` | Delete secret | Session |
| GET | `/api/v1/projects/{p_id}/environments/{e_id}/vault/{key}/versions` | Version history | Session |

**Push Secrets Request:**
```json
{
  "secrets": [
    {
      "key_id": "DATABASE_URL",
      "encrypted_value": "base64_encrypted_blob",
      "version": 1
    }
  ]
}
```

**Push Secrets Response:**
```json
{
  "pushed": 1,
  "version": 5
}
```

---

### Members Router (`/api/v1/projects/{id}/members`)

**File:** `apps/api/app/routers/members.py`

| Method | Path | Description | Auth |
|--------|------|-------------|------|
| GET | `/api/v1/projects/{id}/members` | List members | Session |
| POST | `/api/v1/projects/{id}/members` | Add member | Session |
| PUT | `/api/v1/projects/{id}/members/{mid}` | Update member role | Session |
| DELETE | `/api/v1/projects/{id}/members/{mid}` | Remove member | Session |

**Roles:** `owner`, `admin`, `member`, `viewer`

**Add Member Request:**
```json
{
  "email": "newmember@example.com",
  "role": "member"
}
```

---

### Invites Router (`/api/v1/projects/{id}/invites`)

**File:** `apps/api/app/routers/invites.py`

| Method | Path | Description | Auth |
|--------|------|-------------|------|
| GET | `/api/v1/projects/{id}/invites` | List pending invites | Session |
| POST | `/api/v1/projects/{id}/invites` | Create invite | Session |
| POST | `/api/v1/projects/{id}/invites/accept` | Accept invite | None (token in body) |
| DELETE | `/api/v1/projects/{id}/invites/{iid}` | Revoke invite | Session |

**Create Invite Request:**
```json
{
  "email": "invitee@example.com",
  "role": "member"
}
```

---

### Tokens Router (`/api/v1/projects/{id}/tokens`)

**File:** `apps/api/app/routers/tokens.py`

| Method | Path | Description | Auth |
|--------|------|-------------|------|
| GET | `/api/v1/projects/{id}/tokens` | List CI tokens | Session |
| POST | `/api/v1/projects/{id}/tokens` | Create CI token | Session |
| DELETE | `/api/v1/projects/{id}/tokens/{tid}` | Revoke CI token | Session |

**Create Token Request:**
```json
{
  "name": "GitHub Actions",
  "expires_at": "2027-01-01T00:00:00Z"
}
```

**Create Token Response:**
```json
{
  "id": "uuid",
  "name": "GitHub Actions",
  "token": "ci_xxxxxxxxxxxx",  // Only returned once!
  "prefix": "ci_xxxx",
  "expires_at": "2027-01-01T00:00:00Z"
}
```

---

### Audit Router (`/api/v1/projects/{id}/audit`)

**File:** `apps/api/app/routers/audit.py`

| Method | Path | Description | Auth |
|--------|------|-------------|------|
| GET | `/api/v1/projects/{id}/audit` | List audit logs | Session, or API key with `read:audit` and no environment scope |
| GET | `/api/v1/projects/{id}/audit/export` | Export logs | Session |

**Query Parameters:**
- `page` (int, default: 1)
- `per_page` (int, default: 20, max: 100)
- `action` (string, optional): Filter by action type
- `user_id` (uuid, optional): Filter by user
- `start_date` (datetime, optional): Filter from date
- `end_date` (datetime, optional): Filter to date

**Response:**
```json
{
  "logs": [
    {
      "id": "uuid",
      "action": "secret.create",
      "resource_type": "vault",
      "resource_id": "uuid",
      "user_id": "uuid",
      "ip_address": "192.168.1.1",
      "metadata": {"key": "DATABASE_URL"},
      "created_at": "2026-05-01T12:00:00Z"
    }
  ],
  "total": 100,
  "page": 1,
  "per_page": 20
}
```

---

### Rotation Router (Phase 3)

**File:** `apps/api/app/routers/rotation.py`

| Method | Path | Description | Auth |
|--------|------|-------------|------|
| POST | `/api/v1/projects/{p_id}/environments/{e_id}/secrets/{key}/rotate` | Rotate secret | Session (admin) or CI session (`write:secrets`) |
| GET | `/api/v1/projects/{p_id}/environments/{e_id}/secrets/{key}/rotation` | Get rotation status | Session |
| GET | `/api/v1/projects/{p_id}/secrets/expiring` | List expiring secrets | Session or CI session (`read:secrets`) |
| POST | `/api/v1/projects/{p_id}/environments/{e_id}/secrets/{key}/expiration` | Set expiration | Session (admin) |

**Auto-rotation.** The server never holds the vault password, so it cannot make a new value: `criptenv ci rotate`,
on a schedule of the customer's, does. It lists the expired secrets with policy `auto`, encrypts a random value for
each and calls `rotate`. A CI session must send `vault_proof`, as in a push, and only reaches the environments of its
scope and a secret that is due (`409 ROTATION_NOT_DUE` otherwise). `rotation_days` is filled when a future date is saved with policy `auto`; any rotation of that secret, by CI or
by a person, restarts the deadline that many days ahead. With any other policy the rotation only sets `rotated_at`.
An integration's `target_synced_at` says when each provider target last got a push: the job sends again when a value
it rotated is newer.

### Me Router (`/api/v1/me`)

**File:** `apps/api/app/routers/me.py` · aggregates in `apps/api/app/services/overview_service.py`

Read-only views across every project the signed-in user belongs to, for the web dashboard. Web session only (no API key, no CI token). Every response is filtered by membership; restricted environments are left out for roles below admin.

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/v1/me/overview` | Projects, environments (with `secret_count`, `stale_secret_count`), `member_count`, `manager_count` and the attention list |
| GET | `/api/v1/me/activity-stats?days=30` | Audit events per day (secret changes vs other) |
| GET | `/api/v1/me/audit` | Audit events of all the user's projects, newest first, paginated like the project audit |
| GET | `/api/v1/me/credentials` | CI tokens and API keys of the projects the user manages (owner/admin) |
| GET | `/api/v1/me/plan` | The user's plan, limits and usage |

**`GET /me/audit` query:** `project_id`, `action`, `auth_type` (`session` | `ci_session` | `api_key`; a log without `auth_type` counts as `session`), `actor_id`, `from`, `to` (ISO date-times), `page`, `per_page` (max 100). Each project keeps its own rules: the owner's plan window and the restricted environments the user's role does not reach. A `project_id` the user is not a member of returns an empty page.

**`GET /me/credentials` item:** `kind` (`ci_token` | `api_key`), `id`, `project_id`, `project_name`, `name`, `scopes`, `environment_scope`, `last_used_at`, `expires_at`, `revoked_at`, `created_at`, `status` (`active` | `expired` | `revoked`), `no_expiry` and `unused` (no use for 30 days). The two flags are only set while the credential still works. Hashes are never returned. Revoking uses the project routes (`POST .../tokens/{id}/revoke`, `DELETE .../api-keys/{id}`).

**`stale_secret_count`:** a vault push rewrites every blob of the environment, so this counts the secrets of an environment that got no push for 90 days or more.

### Support Router (`/api/v1/support`)

**Files:** `apps/api/app/routers/support.py`, `apps/api/app/support/` (knowledge base, docs search, chat loop)

Public support chat for the website, answered by Claude Haiku (`claude-haiku-5-5`, low effort; it matched Sonnet 5.5 on a live comparison of 8 questions at about 1/16 of the cost). No login.

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/v1/support/status` | `{"enabled": bool}`: true when `ANTHROPIC_API_KEY` is set |
| POST | `/api/v1/support/chat` | Answers the last question of the conversation, as Server-Sent Events |

**Request:** `{"messages": [{"role": "user"|"assistant", "content": str}], "locale": "pt-BR"|"en"|"es"}`. 1 to 40 messages, the last one from the user; a question has at most 1,000 characters, an answer 4,000. Only the last 10 messages go to the model. 503 when the chat is off.

**Response:** `text/event-stream` with `data:` lines: `{"type": "text", "text": ...}` while the answer is written, then `{"type": "done"}` or `{"type": "error", "code": "refusal"|"unavailable"}`.

**Limits:** 20 messages per hour per IP (`429 RATE_LIMIT_EXCEEDED`) and `SUPPORT_DAILY_LIMIT` messages per day for everyone (`429 SUPPORT_DAILY_LIMIT`, default 500).

**Knowledge:** `app/support/knowledge.md` goes in the system prompt with prompt caching; the model can call `search_docs` (up to 3 rounds) over a snapshot of the site's docs in `app/support/docs_index/`, rebuilt by `scripts/build_support_docs_index.py`. The conversation text is never stored or logged; only token counts are.

### Additional Routers

The versioned API also exposes authentication/OAuth, API keys, CI login/secrets, integrations, notifications, contributions/webhooks and health aliases. Use `/docs` in development or `/openapi.json` for the complete route list. Production may disable the interactive `/docs` page while retaining `/openapi.json`.

**Rotate Secret Request:**
```json
{
  "new_value": "<ciphertext-base64>",
  "iv": "<iv-base64>",
  "auth_tag": "<auth-tag-base64>",
  "expected_version": 12,
  "vault_proof": "<proof, CI sessions only>"
}
```

**Rotate Secret Response:**
```json
{
  "rotation_id": "0a1b2c3d-4e5f-4a6b-7c8d-9e0f1a2b3c4d",
  "secret_key": "JWT_SECRET",
  "rotated_at": "2026-05-01T12:00:00Z",
  "new_version": 6,
  "previous_version": 5
}
```

**Set Expiration Request:**
```json
{
  "secret_key": "DATABASE_URL",
  "expires_at": "2026-08-01T00:00:00Z",
  "rotation_policy": "notify",
  "notify_days_before": 30
}
```

---

### Project Alert Settings Router (Phase 3)

**File:** `apps/api/app/routers/alert_settings.py`

These endpoints require a human session and the project `owner` or `admin` role.
API keys and CI tokens cannot configure or test alert settings.

| Method | Path | Description | Auth |
|--------|------|-------------|------|
| GET | `/api/v1/projects/{project_id}/alert-settings` | Read safe alert settings and webhook preview | Session + owner/admin |
| PATCH | `/api/v1/projects/{project_id}/alert-settings` | Merge alert settings and optionally configure/remove webhook | Session + owner/admin |
| POST | `/api/v1/projects/{project_id}/alert-settings/test-webhook` | Send a stored-configuration synthetic webhook event | Session + owner/admin |

**Settings response:**
```json
{
  "enabled": true,
  "default_notify_days_before": 7,
  "channels": { "in_app": true, "email": false, "webhook": false },
  "webhook_configured": false,
  "webhook_url_preview": null
}
```

`PATCH` accepts optional `enabled`, `default_notify_days_before` (1-365), a complete
`channels` object (`in_app`, `email`, `webhook`) and `webhook_url`. Omitted values are
preserved; `webhook_url: null` explicitly removes the saved webhook. The complete URL
is write-only, encrypted at rest with the integration-config envelope, and never
returned in a project response, audit metadata, log or browser payload. Save and
delivery time both validate the URL and reject unsafe/private targets outside
development/tests.

Alerts go out once per deadline: one when the secret enters its lead time and one when it expires. Setting a new
date, also after a rotation, starts over. A secret that was deleted, or whose environment or project is archived,
is not announced. With policy `auto` there is no alert before, and the one for an expired secret waits 2 days: it
means the scheduled rotation did not run. The job runs when the scheduler starts and then every `SCHEDULER_INTERVAL_HOURS` (24 by default).

The channels are independent. In-app alerts go to the project owner and accepted
owner/admin members. Email additionally requires `email_verified=true`; developers and
viewers are excluded. Webhooks use the saved URL and the existing pinned, no-redirect
transport. A test event uses `payload_version: 1` and `test: true`; scheduled events
use the same canonical payload with `test: false`.

**Delivery semantics:** `alert_deliveries` is the source of truth for unique
`(expiration, event, channel, recipient)` work. Claims use a fencing token and a
shared maximum of three attempts; failed work is retried with sanitized errors, while
expired claims at the limit become terminal failures. In-app delivery is transactionally
idempotent. Email and webhook delivery are at-least-once across process crashes and
webhooks include a stable idempotency key. `last_notified_at` is compatibility metadata
and does not suppress pending work.

For a new secret expiration, omitted `notify_days_before` resolves from the project
default (7 by default). An explicit per-secret value always wins, and changing the
project default does not rewrite existing expiration records. Alert payloads contain
only project/environment identifiers and names, secret key identifier, expiration
metadata, `payload_version`, `test`, and an action link. They never contain secret
plaintext, ciphertext, IV, authentication tag, vault password, webhook URL or API
credentials.

---

## Error Responses

### 400 Bad Request

```json
{
  "detail": "Validation error",
  "errors": [
    {
      "field": "email",
      "message": "Invalid email format"
    }
  ]
}
```

### 401 Unauthorized

```json
{
  "detail": "Not authenticated"
}
```

### 403 Forbidden

```json
{
  "detail": "Not authorized to access this resource"
}
```

### 404 Not Found

```json
{
  "detail": "Resource not found"
}
```

### 429 Too Many Requests

```json
{
  "detail": "Rate limit exceeded"
}
```

---

## OpenAPI Documentation

When `DEBUG=true`, interactive API documentation is available:

- **Swagger UI**: `http://localhost:8000/docs`
- **ReDoc**: `http://localhost:8000/redoc`

---

**Document Version**: 1.2
**Last Updated**: 2026-09-19
