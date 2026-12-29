# Technical Decisions — CriptEnv

A record of significant architectural and technical decisions.

---

## DEC-058 — Project Alert Channel Delivery Manager

**Date:** 2026-09-19
**Status:** Accepted; implementation/documentation verified locally; release validation incomplete
**Context:** Delivery persistence now needs channel-specific fan-out without weakening the zero-knowledge boundary or duplicating notifications during retries.

**Decision:** Resolve the project owner plus accepted owner/admin members once per user, apply `email_verified` only to email recipients, and use the canonical `AlertPayload` for all channel payloads. In-app deliveries create `Notification` rows with the delivery ID in the same transaction; email uses the synchronous Resend adapter through `asyncio.to_thread`; webhook sends use the existing pinned/sanitized transport with one provider attempt per delivery claim and the delivery ID as the stable idempotency key.

**Consequences:** Developers/viewers are excluded from expiration alerts. Missing or disabled Resend configuration is a failed delivery rather than a production success. External channels remain at-least-once across crashes, while delivery errors retain only sanitized categories. Browser E2E remains environment-blocked when the Resend fixture uses an `example.com` recipient.

---

## DEC-057 — Project Alert Settings and Delivery Boundary

**Date:** 2026-09-18
**Status:** ✅ Accepted; implementation verified locally
**Context:** Expiration policies existed per secret, but project owners/admins had no way to configure notification channels. The existing scheduler was webhook-only and did not provide safe persistence, owner/admin fan-out or channel-specific idempotency.

**Decision:** Store non-secret alert preferences under `projects.settings.alerts`, encrypt the webhook URL with the existing integration-config envelope, expose dedicated owner/admin alert-settings endpoints, and use a separate delivery table for retry/idempotency state. The eventual feature targets owners/admins through in-app, verified-email and webhook channels; it never receives or emits secret plaintext/ciphertext.

**Consequences:** General project responses must omit alert settings. Webhook URLs require DNS/IP validation and connection pinning. External delivery is at-least-once across crash recovery; in-app delivery is transactionally idempotent. Per-secret `notify_days_before` remains authoritative; the project default applies only when a new expiration omits that field. Browser E2E and production-provider paths remain environment-dependent.

---

## DEC-056 — Source of Truth for System and Deployment Documentation

**Date:** 2026-09-18
**Status:** ✅ Accepted
**Context:** Several documents still described the former Supabase/Render deployment, old test counts, unimplemented features, or VPS scripts that are not present in the repository.

**Decision:** Treat manifests, source code, Compose files, environment examples, migrations and reproducible local commands as the source of truth. Current-status documents must include a verification date and distinguish implemented behavior, configuration-dependent behavior, historical claims and backlog items.

**Rationale:** This prevents operational instructions from pointing to missing scripts and avoids presenting provider names or old plans as shipped functionality.

**Consequences:** Documentation updates must follow code/config changes. Production smoke-test checkboxes remain unchecked unless executed during the current verification window. Historical changelog entries are preserved, but stale current-state claims are corrected.

---

## DEC-053 — Project RBAC for Settings, Secrets, and Invites

**Date:** 2026-05-29
**Status:** ✅ Accepted
**Context:**
Project-level actions were too permissive for developers: settings links were visible to every member, developers could write vault blobs through the web session, and invite revocation kept stale invite links in the database/UI.

**Decision:**
Restrict project settings and all human-session secret writes to `owner` and `admin`. Developers can still read/use project secrets and can invite only `developer` or `viewer` roles. Developers may revoke only their own pending invites; revocation now hard-deletes the invite and associated invite notifications. CI sessions with explicit `write:secrets` scope keep programmatic vault write access.

**Rationale:**
- Settings, vault writes, rotation, and expiration changes are administrative actions.
- Developers still need collaboration flow without being able to grant admin access.
- Hard-deleting revoked invites removes dead links from both persistence and UI.

**Consequences:**
- Positive: Least-privilege defaults for project administration and secret mutation.
- Positive: Cleaner invite UI with no revoked stale links.
- Neutral: Developer write workflows now require an admin or scoped CI credential.

---

## DEC-054 — Existing-User Scope for Invite Notifications

**Date:** 2026-05-29
**Status:** ✅ Accepted
**Context:**
Invite delivery now has two channels: email for every invite and in-app notifications for users who already exist. Supporting app notifications for emails without accounts would require a pending-by-email notification/outbox model and account-claim flow.

**Decision:**
Keep in-app invite notifications scoped to existing users only. Normalize invite emails before duplicate checks, email send, and existing-user lookup so registered users receive the notification reliably. Users without accounts continue to receive the invitation link by email only.

**Rationale:**
- The notification table is intentionally user-scoped by `user_id`.
- The current product need is to make existing users see invites inside the app without adding a new pending-notification lifecycle.
- Email remains the correct delivery channel for recipients who cannot yet access the app.

**Consequences:**
- Positive: Reliable invite notifications for registered users with no schema/API expansion.
- Neutral: A future pending-by-email flow can be added as a separate feature.
- Negative: Recipients without accounts still depend on email until they sign up and accept from the link.

---

## DEC-055 — In-App Notification System

**Date:** 2026-05-28
**Status:** ✅ Accepted
**Context:**
Project invites were only delivered via email. Users with active accounts had no way to see pending invites within the web app, and the notification bell in the top navigation was purely decorative.

**Decision:**
Build a lightweight in-app notification system:
- PostgreSQL `notifications` table with `user_id`, `type`, `title`, `message`, `read_at`, `action_url`, and `meta` JSONB.
- FastAPI router under `/api/v1/notifications` with list, unread-count, mark-read, and mark-all-read endpoints.
- Notification creation hooked into the invite flow: when an invite is sent to an email that matches an existing user, a notification is created automatically.
- Frontend `NotificationBell` component with Radix-free dropdown, Zustand store, 30-second polling for unread count, and optimistic mark-as-read.

**Rationale:**
- Users check the app more frequently than email; in-app notifications reduce invite acceptance friction.
- A simple table-based approach avoids the complexity of WebSockets or SSE for this use case.
- Polling every 30s is sufficient for invite notifications and keeps the architecture simple.

**Consequences:**
- Positive: Faster invite response, bell icon is now functional, consistent UX between email and in-app.
- Neutral: Future alert types (secret expiration, etc.) can reuse the same notification infrastructure.
- Negative: 30-second polling adds minor request overhead; can be upgraded to WebSockets later if needed.

---

## Format

Each decision follows this structure:

```md
## DEC-XXX — [Title]

**Date:** YYYY-MM-DD
**Status:** Accepted / Under Review / Reverted
**Context:**
[Problem being addressed]

**Decision:**
[What was decided]

**Rationale:**
[Why this makes sense]

**Consequences:**
[Positive and negative impacts]
```

---

## DEC-001 — AES-256-GCM Encryption

**Date:** 2024 (Phase 1)
**Status:** ✅ Accepted
**Context:**
Need to encrypt secrets client-side with Zero-Knowledge guarantee. Server must never see plain-text secrets.

**Decision:**
Use AES-256-GCM for symmetric encryption with:
- PBKDF2HMAC-SHA256 (100,000 iterations) for master key derivation
- HKDF-SHA256 for per-environment key derivation
- Unique IV/nonce per encryption operation

**Rationale:**
- AES-256-GCM is industry standard (NIST approved)
- 100k PBKDF2 iterations provides strong protection against brute-force
- HKDF per-environment ensures compromise of one env doesn't affect others
- GCM mode provides authenticated encryption (confidentiality + integrity)

**Consequences:**
- ✅ Strong security guarantee
- ✅ Zero-knowledge architecture maintained
- ✅ Key derivation is slow (~300ms) but acceptable for infrequent operations
- ❌ Mobile browsers may experience slower key derivation

---

## DEC-002 — SQLite for Local Vault

**Date:** 2024 (Phase 1)
**Status:** ✅ Accepted
**Context:**
CLI needs offline access to secrets. Need a local storage format that supports encryption and works cross-platform.

**Decision:**
Use SQLite database at `~/.criptenv/vault.db` with `aiosqlite` for async operations.

**Rationale:**
- SQLite is zero-configuration, cross-platform, reliable
- Single file makes backup/restore simple
- `aiosqlite` provides async interface matching CLI's async needs
- Encryption applied at application level (not at DB level)

**Consequences:**
- ✅ Works offline
- ✅ Simple backup (copy single file)
- ✅ No server dependency for CLI usage
- ❌ Local machine is the trust boundary
- ❌ Master password is the only protection if device is compromised

---

## DEC-003 — Strategy Pattern for Complex Flows

**Date:** 2024 (Phase 1 API)
**Status:** ✅ Accepted
**Context:**
Complex business flows (vault access, invite state transitions, audit filtering) require different behaviors based on context. Hard-coding if/else chains would be messy and hard to test.

**Decision:**
Implement Strategy pattern in `apps/api/app/strategies/`:
- `access.py` — Vault access control strategies
- `invite_transitions.py` — Invite state machine
- `vault_push.py` — Vault push behavior
- `audit_filters.py` — Audit log filtering

**Rationale:**
- Each strategy is testable in isolation
- New strategies can be added without modifying existing code
- Open/Closed Principle satisfied
- Follows existing patterns in codebase

**Consequences:**
- ✅ Extensible for new providers/integrations
- ✅ Testable individual strategies
- ✅ Clear separation of concerns
- ❌ More files to navigate
- ❌ Need to document which strategy applies when

---

## DEC-004 — Service Layer for Business Logic

**Date:** 2024 (Phase 1 API)
**Status:** ✅ Accepted
**Context:**
Routers should not contain business logic. Direct database access from route handlers makes testing difficult and mixes concerns.

**Decision:**
All database mutations go through service classes in `apps/api/app/services/`:
- `auth_service.py` — Authentication logic
- `project_service.py` — Project operations
- `vault_service.py` — Secret vault operations
- `audit_service.py` — Audit logging

**Rationale:**
- Routers handle HTTP, services handle business logic
- Services can be tested without HTTP layer
- Easier to implement transactions across multiple operations
- Clear dependency injection path for database sessions

**Consequences:**
- ✅ Testable business logic
- ✅ Reusable across routers
- ✅ Transaction management in one place
- ❌ Extra layer of indirection
- ❌ Need to keep services and routers in sync

---

## DEC-005 — Session-Based Auth (Not JWT in Browser)

**Date:** 2024 (Phase 2)
**Status:** ⚠️ Under Review
**Context:**
Web dashboard needs authentication. Options: JWT stored in localStorage, HTTP-only cookies, BetterAuth.

**Decision:**
Custom session-based auth with tokens stored in HTTP-only cookies. NOT using BetterAuth as originally planned.

**Rationale:**
- HTTP-only cookies prevent XSS token theft
- Server-side session validation allows revocation
- Custom implementation gives full control
- Matches CLI's session management pattern

**Consequences:**
- ✅ More secure than localStorage JWT
- ✅ Server can revoke sessions
- ✅ Works across tabs/windows
- ❌ Requires CSRF protection
- ❌ Session management is more complex

**Related Issue**: CR-02 (Token in localStorage) from Phase 2 review indicates current implementation may have issues.

---

## DEC-006 — Vinext (Next.js 16) for Frontend

**Date:** 2024 (Phase 2)
**Status:** ✅ Accepted
**Context:**
Need a React framework compatible with Cloudflare Pages + Workers runtime.

**Decision:**
Use Vinext (Vite-based Next.js reimplementation) targeting Cloudflare edge deployment.

**Rationale:**
- Cloudflare Pages + Workers has specific runtime requirements
- Vinext provides Next.js compatibility with Vite speed
- Edge deployment for global low-latency
- Wrangler config already in place (`apps/web/wrangler.jsonc`)

**Consequences:**
- ✅ Fast builds with Vite
- ✅ Cloudflare edge deployment ready
- ✅ Next.js compatibility
- ❌ Vinext is newer than Next.js (less community support)
- ❌ Some Next.js patterns may not work identically

---

## DEC-007 — Zustand + React Query State Management

**Date:** 2024 (Phase 2)
**Status:** ✅ Accepted
**Context:**
Frontend needs clear state boundaries between client state and server state.

**Decision:**
- **Zustand**: `useUIStore`, `useProjectStore`, `useCryptoStore` for client state
- **React Query**: All server state (projects, secrets, audit logs)

**Rationale:**
- Zustand is simpler than Redux, less boilerplate
- React Query handles caching, refetching, loading states automatically
- Clear separation: UI state vs data state
- Crypto store specifically NOT persisted (keys never go to localStorage)

**Consequences:**
- ✅ Minimal boilerplate
- ✅ Automatic server state sync
- ✅ Encryption keys in memory only
- ❌ Two state libraries to learn
- ❌ Need to avoid mixing responsibilities

---

## DEC-008 — APScheduler for Background Jobs

## DEC-009 — OAuth URLs Must Never Fallback to Localhost

**Date:** 2026-05-04
**Status:** ✅ Accepted
**Context:**
The production OAuth entry flow redirected users to `http://localhost:8000` when the frontend button did not receive a public API URL. This created a production-only auth failure even when provider-side redirect URLs were configured correctly.

**Decision:**
Centralize the frontend API base URL resolution and remove any hardcoded `localhost` fallback from OAuth redirects. When no public API URL is configured, the web app now falls back to a relative path instead of assuming a local backend origin.

**Rationale:**
- Prevents production redirects to developer-only origins
- Keeps OAuth initiation aligned with the rest of the web API client
- Makes missing environment configuration fail safely instead of silently targeting localhost

**Consequences:**
- ✅ Production OAuth links no longer hardcode localhost
- ✅ API URL resolution is now shared instead of duplicated
- ❌ Deployments without a public API URL must still provide same-origin API routing or a proper env value

## DEC-010 — Cloudflare Worker Proxies Production API Traffic

**Date:** 2026-05-04
**Status:** ✅ Accepted
**Context:**
Cloudflare runtime secrets are available to the worker, but `NEXT_PUBLIC_*` values are not guaranteed to be embedded into the browser bundle when configured only as secrets. This caused production requests to hit the worker's own `/api/*` paths and return 404.

**Decision:**
Use the Cloudflare worker as a same-origin bridge for `/api/*` requests. The worker forwards requests to the backend API using runtime env bindings and adds forwarded host/protocol headers so the backend can generate correct public OAuth callback URLs.

**Rationale:**
- Removes production dependence on client-side env injection for core API connectivity
- Keeps same-origin browser requests viable on Cloudflare
- Allows OAuth cookies and redirects to align with the worker domain when proxied

**Consequences:**
- ✅ Production frontend works even if the API URL exists only as a worker secret
- ✅ Same-origin API requests avoid browser-side cross-origin complexity
- ❌ The worker must have `API_URL` or `NEXT_PUBLIC_API_URL` configured at runtime

**Date:** 2026-04 (Phase 3)
**Status:** ✅ Accepted
**Context:**
Need background job for checking secret expirations and triggering notifications.

**Decision:**
Use APScheduler with FastAPI lifespan integration:
- `SchedulerManager` singleton pattern
- Starts/stops with FastAPI app
- Configurable via `SCHEDULER_ENABLED` and `SCHEDULER_INTERVAL_HOURS`

**Rationale:**
- APScheduler is mature, well-documented
- Lifespan integration ensures proper startup/shutdown
- Singleton prevents duplicate schedulers
- Configurable without code changes

**Consequences:**
- ✅ Runs periodic tasks reliably
- ✅ Proper lifecycle management
- ✅ Easy configuration
- ❌ Single process only (no distributed scheduling)
- ❌ No persistence of job state (in-memory)

---

## DEC-011 — Phase 3 Integration Strategy

**Date:** 2026-04 (Phase 3)
**Status:** ✅ Accepted
**Context:**
Phase 3 requires multiple cloud provider integrations (Vercel, Railway, Render). Each has different APIs.

**Decision:**
Use Strategy pattern with `IntegrationProvider` interface:
- Base interface in `apps/api/app/strategies/integrations/base.py`
- Provider implementations: `vercel.py`, `railway.py`, `render.py`
- `IntegrationService` selects appropriate strategy

**Rationale:**
- Same pattern already used in codebase (vault_push, invite_transitions)
- Easy to add new providers
- Testable in isolation
- Common interface for CLI and API to consume

**Consequences:**
- ✅ Extensible for new providers
- ✅ Consistent API across integrations
- ✅ Testable strategies
- ❌ More files to maintain
- ❌ Provider APIs may change (need strategy updates)

---

## DEC-012 — Cookie-Only Web Sessions and Persisted CI Sessions

**Date:** 2026-05-03
**Status:** ✅ Accepted
**Context:**
Phase 2 security review identified CR-01 (session token in auth response body) and CR-02 (token in browser storage). Phase 3 CI auth also accepted any `ci_s_` token by format only.

**Decision:**
- Web signup/signin responses return only user and session metadata; the session secret is delivered only via HTTP-only cookie.
- CLI login extracts the same session token from `Set-Cookie` and stores it encrypted in the local vault.
- CI login persists hashed temporary `ci_s_` sessions in `ci_sessions`; CI secret endpoints validate persisted session, scope, expiration, project, and environment.

**Rationale:**
- Removes bearer token exposure from browser-readable JSON.
- Preserves CLI bearer-token workflow without weakening web auth.
- Prevents forged CI session tokens from accessing vault blobs.

**Consequences:**
- ✅ Resolves CR-01/CR-02 for web auth.
- ✅ CI sessions can be expired server-side.
- ✅ `ci_sessions` can be applied and tracked with Alembic via `make db-upgrade`.
- ⚠️ CLI depends on API clients preserving response cookies.

---

## DEC-013 — Project-Scoped Vault Passwords

**Date:** 2026-05-05
**Status:** ✅ Accepted
**Context:**
The Web vault unlock flow previously derived a temporary browser key from the user's account KDF salt, which meant project secrets were not bound to a project-specific password. Teams need a project vault password that can be shared intentionally, changed by admins/owners, and never recoverable by the server.

**Decision:**
- Require `vault_config` and `vault_proof` when creating projects.
- Store only vault metadata and a bcrypt hash of the proof in `projects.settings.vault`; never store or return the password or `proof_hash`.
- Derive project vault keys client-side with PBKDF2-SHA256 and per-environment HKDF.
- Validate vault passwords locally with an AES-GCM verifier before decrypting blobs.
- Require `vault_proof` for vault writes and rekey operations.
- Treat forgotten vault passwords as unrecoverable zero-knowledge loss; users must create/import into a new project from an external source or an already unlocked session.

**Rationale:**
- Keeps the server zero-knowledge while enforcing project-level write authorization.
- Lets teams share a project vault password without sharing account passwords.
- Allows admins/owners to rotate the vault password by re-encrypting blobs client-side.

**Consequences:**
- ✅ Project secrets are bound to a project-specific password.
- ✅ API responses no longer expose vault proof material.
- ✅ CLI/Web use the same crypto contract.
- ❌ Forgotten vault passwords cannot be recovered.
- ⚠️ Existing projects without `vault_config` require a migration/import flow before v1 vault behavior.

---

## DEC-014 — Docs Navbar Brand Alignment

**Date:** 2026-05-05
**Status:** ✅ Accepted
**Context:**
The `/docs` navbar should visually align with the AbacatePay documentation reference while preserving CriptEnv's black/white theme system and the existing documentation information architecture.

**Decision:**
- Use `apps/web/public/images/logocriptenv.png` directly for the docs brand mark, rendered monochrome with theme-aware CSS filters.
- Keep the brand and a new visible `Início` nav item linked to `/`.
- Use a two-row docs header with one separator between the brand/search/action row and the docs tab row, plus one lower boundary under the tabs.
- Preserve existing docs sections and search modal behavior, adding click-to-open search from the navbar.

**Rationale:**
- Reuses the existing brand asset without creating duplicate logo files.
- Makes the landing page route discoverable from docs.
- Keeps docs navigation visually close to the requested reference without importing AbacatePay's green accent.

**Consequences:**
- ✅ Docs navbar better matches the requested reference.
- ✅ Theme switching keeps the logo black in light mode and white in dark mode.
- ✅ Search remains keyboard-accessible and gains mouse/touch activation.
- ✅ The full logo image, including its embedded wordmark, remains visible without an extra text label beside it.

---

## DEC-015 — Floating Bar Documentation Entry

**Date:** 2026-05-05
**Status:** ✅ Accepted
**Context:**
The landing page floating-bar did not expose the documentation route, and the `/docs` welcome page did not share that quick navigation affordance.

**Decision:**
- Add a final, visually separated `Docs` item to the floating-bar that links to `/docs`.
- Keep existing landing section items as smooth-scroll anchors when their target exists.
- When a section target is missing on the current route, navigate to the landing page with the matching hash, such as `/#how-it-works`.
- Render the floating-bar only on the `/docs` welcome page, not on docs subroutes with sidebar/TOC.

**Rationale:**
- Makes documentation discoverable from the landing navigation without changing the main marketing sections.
- Keeps section navigation reliable when the floating-bar is rendered from `/docs`.
- Avoids visual overlap with the documentation sidebar and table of contents on nested docs pages.
- Lets the floating-bar remain useful when rendered from `/docs` by navigating missing section anchors back to landing hashes.

**Consequences:**
- ✅ Landing users can reach documentation from the floating-bar.
- ✅ `/docs` shows the same quick navigation surface and can jump back to landing sections.
- ✅ Docs subroutes keep their existing reading layout uncluttered.

---

## DEC-016 — VPS Docker Backend Deployment

**Date:** 2026-05-06
**Status:** ✅ Superseded by DEC-022
**Context:**
The API was prepared for Render Free Tier hosting, but the project now has an available 8GB VPS. Render cold starts and single-process assumptions are no longer the preferred production path, while the frontend remains on Cloudflare Pages and the database remains Supabase.

**Decision:**
- Host the FastAPI backend on the VPS with Docker Compose.
- Expose the API through DuckDNS + Nginx Proxy Manager + Let's Encrypt at `https://criptenv.duckdns.org`.
- Keep Cloudflare Pages as the web host and configure the Worker runtime `API_URL` to proxy `/api/*` to the VPS API.
- Use Redis for rate-limit counters so multiple Gunicorn/Uvicorn workers share limits.
- Run APScheduler in a dedicated one-worker scheduler service and keep it disabled in public API workers.
- Keep Render/Railway deployment files as legacy rollback references; do not remove RenderProvider because it is a user-facing integration provider.

**Rationale:**
- VPS hosting removes Render Free Tier cold starts and gives stable capacity without adding monthly hosting cost.
- DuckDNS provides a stable public hostname without buying a domain.
- Nginx Proxy Manager keeps TLS and proxy management simple for a small VPS deployment.
- Same-origin Cloudflare Worker proxy preserves HTTP-only cookie behavior for the dashboard.
- Redis-backed rate limiting prevents per-worker in-memory counters from diverging.

**Consequences:**
- ✅ API can run multiple workers with shared operational counters.
- ✅ Frontend can remain on Cloudflare Pages without owning a custom domain.
- ✅ Supabase stays the managed production database.
- ✅ Smoke tests are validated through DuckDNS and the Workers frontend health proxy.
- ❌ The VPS now needs OS patching, firewall management, backups for proxy config, and container monitoring.
- ⚠️ DuckDNS availability becomes part of production availability.

---

## DEC-017 — Integration Config At-Rest Encryption

**Date:** 2026-05-06
**Status:** ✅ Accepted
**Context:**
Cloud provider integrations store operational API tokens and provider IDs in `integrations.config`. Keeping that JSONB config as plaintext would expose provider tokens if the production database is inspected or leaked.

**Decision:**
- Encrypt the full provider config JSON before storing it in `integrations.config`.
- Use AES-256-GCM with a versioned JSONB envelope and HKDF-SHA256 key derivation.
- Derive the encryption key from a dedicated `INTEGRATION_CONFIG_SECRET`, not from `SECRET_KEY`.
- Keep the public API contract unchanged: create requests still accept `config`, and list/get responses still omit it.
- Accept legacy plaintext configs temporarily and re-encrypt them on migration or first service access.

**Rationale:**
- Separates auth token signing from integration-token encryption and enables independent rotation later.
- Protects all current and future provider-specific config fields without per-provider branching.
- Keeps provider strategies simple: they still receive normal decrypted `dict` config from `IntegrationService`.

**Consequences:**
- ✅ Vercel/Render tokens are encrypted at rest.
- ✅ RailwayProvider can be added without introducing new plaintext token storage.
- ✅ Existing plaintext rows have a migration path.
- ❌ Production deploys must configure and preserve `INTEGRATION_CONFIG_SECRET`; losing it makes encrypted integration configs unrecoverable.

---

## DEC-018 — Frontend Test Suite With Isolated E2E Database

**Date:** 2026-05-07
**Status:** ✅ Accepted
**Context:**
The web app had only orphaned component tests and no runnable frontend test workflow. Critical auth, project, vault, and secret flows needed automated coverage without using production or Supabase data.

**Decision:**
- Use Jest with React Testing Library for unit and user-interaction tests.
- Use Cypress for browser E2E against a real local Vinext + FastAPI + PostgreSQL test stack.
- Keep local `.env.test` files ignored and commit only `.env.test.example` templates with disposable credentials.
- Run E2E database reset tooling only against local database URLs whose database name includes `test`.

**Rationale:**
- Jest/RTL keeps component and form behavior fast and deterministic.
- Cypress catches regressions across routing, cookies, API calls, client-side crypto, and vault interactions.
- An isolated PostgreSQL database validates realistic backend behavior without risking production data.

**Consequences:**
- ✅ Frontend changes can be verified with `make web-test`.
- ✅ E2E tests cover the real cookie/session and zero-knowledge vault browser flow.
- ✅ Test env defaults are safe to commit and easy to recreate locally.
- ❌ E2E requires Docker and local API dependencies to be available.

---

## DEC-019 — Blocking Test, Security, and Build Gates

**Date:** 2026-05-08
**Status:** ✅ Accepted
**Context:**
CriptEnv had strong local API/CLI test suites and a new frontend E2E stack, but no pull-request gates for tests, lint, security scans, Docker builds, or the packaged GitHub Action bundle. Several regressions were still able to live in the workspace: stale frontend GET cache after mutations, duplicate `/api/v1/api/v1` routes, missing GitHub Action tests, and lint debt in docs pages.

**Decision:**
- Add blocking GitHub Actions for CI, Cypress E2E, security scans, and Docker image builds.
- Keep E2E on an isolated local PostgreSQL service and upload Cypress screenshots on failure.
- Add a backend database integration test that is opt-in locally and enabled in the E2E workflow.
- Treat the GitHub Action package as a release artifact: lint, test, typecheck, build, and verify `dist/` is committed.
- Use Dependabot for npm, pip, and GitHub Actions updates.

**Rationale:**
- Security-sensitive secret-management code needs automated checks before merge, not only local manual runs.
- The web dashboard depends on browser cookies, client crypto, API cache behavior, and a real backend; unit tests alone do not catch those integration risks.
- The GitHub Action marketplace entry references `dist/index.js`, so source and bundle must stay in sync.

**Consequences:**
- ✅ PRs now have repeatable gates for API, CLI, Web, GitHub Action, E2E, security, and Docker builds.
- ✅ Stale cache and duplicate route regressions are covered by automated tests.
- ✅ The scheduler now opens a fresh DB session per background execution.
- ❌ Contributors need Docker available for E2E runs.
- ⚠️ Security dependency audits may require periodic triage when upstream advisories appear.

---

## DEC-020 — Public Pix Contributions With Light Status Sync

**Date:** 2026-05-08
**Status:** ✅ Accepted
**Context:**
CriptEnv needs a low-friction contribution flow from the marketing site. Requiring dashboard login would add unnecessary friction for open-source supporters, while Mercado Pago webhooks can be delayed or unavailable in local/sandbox environments.

**Decision:**
- Make `/contribute` public and allow anonymous `POST /api/v1/contributions/pix` creation.
- Keep Mercado Pago Pix as the only payment method for this contribution flow.
- Treat Mercado Pago webhook verification as the primary source of payment truth.
- Let the frontend poll local contribution status every 5 seconds and perform light provider sync after 10 seconds, then at most every 30 seconds.
- Store only minimal payer metadata; no vault data, secrets, or zero-knowledge material participate in this flow.

**Rationale:**
- Public Pix keeps support friction low for visitors arriving from the landing pricing CTA.
- Webhooks remain authoritative, but light sync improves feedback when webhooks are delayed.
- The contribution flow is operationally separate from encrypted secret management and does not weaken the zero-knowledge boundary.

**Consequences:**
- ✅ Visitors can contribute without creating an account.
- ✅ The UI can recover from delayed webhook delivery without aggressive Mercado Pago polling.
- ✅ Payment status is visible in the browser through QR, pending, paid, expired, and error states.
- ❌ Anonymous payment creation must remain protected by amount validation and rate limiting.
- ⚠️ Provider availability can still surface as a visible Pix creation error.

---

## DEC-021 — Explicit DuckDNS IPv4 Updates

**Date:** 2026-05-10
**Status:** ✅ Superseded by DEC-022
**Context:**
The VPS API, Nginx Proxy Manager, and local container health checks were healthy, but public requests to `https://criptenv.duckdns.org` timed out because the DuckDNS A record drifted away from the VPS public IPv4. A manual DuckDNS update from the VPS restored the connection. The previous updater sent `ip=` empty, relying on DuckDNS to infer the address from the request source, which is fragile when NAT, tunnels, proxies, or a second updater are involved.

**Decision:**
- Make the VPS DuckDNS updater detect the VPS public IPv4 with `https://api4.ipify.org`.
- Send the detected IPv4 explicitly in the DuckDNS `ip=` parameter.
- Add `DUCKDNS_FORCE_IP` as an optional static override for VPSes with fixed public IPv4 addresses.
- Document a drift runbook that compares `curl -4 https://api.ipify.org` with `dig +short criptenv.duckdns.org`.

**Rationale:**
- Explicit updates remove ambiguity about which source address DuckDNS should store.
- A static override supports providers with stable public IPs and avoids runtime detection dependencies.
- The runbook distinguishes application health from public DNS/network drift quickly.

**Consequences:**
- ✅ DuckDNS updates should converge on the actual VPS IPv4 instead of an inferred source IP.
- ✅ Future outages can be diagnosed by comparing the VPS public IPv4 and DuckDNS A record first.
- ✅ Competing updaters become easier to detect because the record will flip away from the expected VPS IP.
- ⚠️ If the VPS public IP changes and `DUCKDNS_FORCE_IP` is set, the override must be updated manually.
- ⚠️ If `api4.ipify.org` is unreachable and no override is set, the updater will skip that cycle instead of publishing an unknown address.

---

## DEC-022 — Custom Production Domains Through Cloudflare Tunnel

**Date:** 2026-05-10
**Status:** ✅ Accepted
**Context:**
DuckDNS became unstable for the production API because the shared account token could not be rotated and another updater appeared to overwrite the `criptenv` record. CriptEnv now has the `77mdevseven.tech` domain available in Cloudflare, which can provide both custom frontend DNS and an outbound tunnel to the VPS API without exposing VPS ports directly.

**Decision:**
- Use `https://criptenv.77mdevseven.tech` as the production frontend domain.
- Use `https://criptenv-api.77mdevseven.tech` as the production backend API domain.
- Route the backend through Cloudflare Tunnel to the internal Docker service `http://api:8000`.
- Keep frontend browser requests same-origin through `/api/*`; set Cloudflare Pages runtime `API_URL=https://criptenv-api.77mdevseven.tech` and keep `NEXT_PUBLIC_API_URL` empty.
- Configure backend `FRONTEND_URL` and `CORS_ORIGINS` to `https://criptenv.77mdevseven.tech`.

**Rationale:**
- Cloudflare-managed DNS and tunnel remove DuckDNS token drift from the production path.
- The VPS no longer needs public inbound `80/443` for the API.
- Custom domains make OAuth redirects, webhooks, and CLI configuration stable and brand-aligned.

**Consequences:**
- ✅ Production no longer depends on DuckDNS for API availability.
- ✅ Backend CORS and OAuth redirects point at the custom frontend origin.
- ✅ The API can remain private behind an outbound tunnel.
- ❌ Cloudflare Tunnel availability becomes part of production availability.
- ⚠️ Cloudflare tunnel token must be protected and rotated if exposed.

---

## DEC-023 — Landing Security Scrollytelling

**Date:** 2026-05-11
**Status:** ✅ Accepted
**Context:**
The marketing landing security section was a static image-and-list block. It did not explain the core security model in enough detail for visitors evaluating a zero-knowledge secrets product, and it did not use the existing GSAP/Three.js frontend capabilities already present in the web app.

**Decision:**
- Replace the static Security section with a desktop scrollytelling sequence covering AES-GCM, zero-knowledge, client-side-only crypto, and open-source auditability.
- Use GSAP ScrollTrigger for desktop pinning, progress, and snap points.
- Use a lightweight dynamically loaded React Three Fiber scene only on desktop when reduced motion is not requested.
- Render a static stacked mobile narrative with the same content and images, without scroll locking or canvas loading.

**Rationale:**
- Security-sensitive claims need a guided explanation instead of short marketing bullets.
- Pinning and snapping make the section feel intentional while keeping the rest of the landing scroll normal after the final topic.
- Mobile and reduced-motion users should retain normal page control and readable content.

**Consequences:**
- ✅ The landing now explains security claims in a more detailed and inspectable flow.
- ✅ Desktop gets a cinematic interaction without introducing new dependencies.
- ✅ Mobile and reduced-motion modes avoid scroll traps and WebGL cost.
- ⚠️ The section now depends on GSAP ScrollTrigger behavior and needs visual QA when layout changes nearby.

---

## DEC-024 — Problem to Vault Vault Ceremony

**Date:** 2026-05-11
**Status:** ✅ Accepted
**Context:**
The “Problem to Vault” landing fold showed the transformation from scattered secrets to a vault, but the vault was visually secondary and the encryption boundary was not explicit enough. The page already uses GSAP and React Three Fiber elsewhere, so this fold needed a lighter, more editorial interaction that reinforces the zero-knowledge promise without adding another WebGL scene.

**Decision:**
- Replace the inline “Problem to Vault” block with a dedicated `ProblemToVaultSection` component.
- Make the encrypted vault the dominant visual endpoint, with scattered `.env` fragments feeding a three-step path: `plain env`, `AES-GCM local seal`, and `encrypted vault`.
- Use GSAP ScrollTrigger only for local entrance choreography: fragments appear, the seal path lights up, the vault closes, and proof badges enter.
- Keep React Three Fiber out of this fold and rely on static HTML/CSS for reduced-motion users.
- Surface concise proof points in the fold: `server sees: ciphertext`, `plaintext: never`, and `audit hash: chained`.

**Rationale:**
- The visual hierarchy now matches the product promise: plaintext is temporary, the encrypted vault is the durable source of truth.
- GSAP provides enough motion to explain the transformation without increasing WebGL cost on a landing page that already has 3D sections.
- Explicit proof points make the zero-knowledge boundary easier to understand at a glance.

**Consequences:**
- ✅ The fold feels more professional and vault-centered.
- ✅ Visitors see the local encryption path before the later deeper security scrollytelling section.
- ✅ No new frontend dependencies are introduced.
- ⚠️ The section now has component-local GSAP behavior that should be checked when nearby landing layout changes.

---

## DEC-025 — Redis-Backed CLI Auth State

**Date:** 2026-05-12
**Status:** ✅ Accepted
**Context:**
Browser-based CLI login creates a short-lived `state` during `/api/auth/cli/initiate` and consumes it during `/api/auth/cli/authorize`. Production runs Gunicorn with multiple Uvicorn workers, so in-memory state can be created in one worker and consumed by another, causing intermittent `Invalid or expired state` errors.

**Decision:**
- Store CLI auth state, auth codes, and device flow codes in Redis when `REDIS_URL` is configured.
- Keep the in-memory store as the local development fallback when Redis is unavailable or unset.
- Use explicit TTL keys: `cli_auth:state:{state}` and `cli_auth:code:{auth_code}` for 300 seconds, and `cli_auth:device:{device_code}` for 600 seconds.
- Default the CLI API URL to `https://criptenv-api.77mdevseven.tech`, with `CRIPTENV_API_URL` retained as the development override.

**Rationale:**
- Redis is already part of the production VPS stack for shared operational state.
- A shared TTL store lets public API workers scale without breaking browser-based CLI login.
- The CLI should work against production by default for end users while preserving local development ergonomics.

**Consequences:**
- ✅ `criptenv login` works consistently with multiple API workers.
- ✅ Device flow authorization also survives worker hops.
- ✅ Local development remains simple without requiring Redis.
- ⚠️ Production CLI auth now depends on Redis availability, matching existing rate-limit infrastructure.

---

## Pending Decisions

### DEC-059 — API Key vs CI Token Separation

**Status:** Under Review
**Context:**
Phase 3 has two types of tokens: API keys (for public API) and CI tokens (for CI/CD). Should they be separate models?

**Options:**
1. Separate models (`APIKey` and `CIToken`)
2. Unified token model with `type` field

**Recommended:** Separate models for clearer purpose and different permission scopes.

---

## DEC-026 — Wave 1 Alignment Fixes: Rotation Router Registration & CLI Rekey

**Status:** Approved
**Date:** 2026-05-13
**Context:**
Gap analysis between API, WEB, and CLI revealed two critical P0 issues:
1. The `rotation.py` router (M3.5 Secret Rotation & Alerts) existed in the codebase but was never imported or registered in `main.py`, making all rotation/expiring endpoints return 404.
2. The CLI `projects rekey` command called `client.rekey_project()` with an empty body, while the API expected `ProjectVaultRekeyRequest` (current_vault_proof, new_vault_config, new_vault_proof, environments), causing 422 Unprocessable Entity.

**Decision:**
- Register `rotation_router` and `expiring_router` in `main.py` and `app/routers/__init__.py`.
- Rewrite the CLI `projects rekey` command to perform the full client-side re-encryption flow: prompt for current and new vault passwords, verify the current password, pull all environment vaults, decrypt each blob with the old key, re-encrypt with the new key, compute web-compatible checksums, and send the complete payload to the API.

**Consequences:**
- ✅ M3.5 Secret Rotation endpoints are now accessible.
- ✅ CLI `projects rekey` now works correctly and is consistent with the WEB implementation.
- ⚠️ The CLI rekey command now requires interactive password prompts and performs client-side crypto for all environments (slower but zero-knowledge).
- ✅ Test suite updated to cover the new rekey flow.

---

## DEC-027 — Wave 2: User Account Management (Auth, Profile, 2FA, Email)

**Status:** Approved
**Date:** 2026-05-13
**Context:**
Gap analysis identified that the API had no endpoints for forgot/reset password, change password, update profile, delete account, or 2FA management. The WEB had a forgot-password page with no API connection, and the account page was read-only. The CLI had no commands for any of these features.

**Decision:**
- **Email Provider**: Use Resend (resend.com) for transactional emails. From address: `admin@77mdevseven.tech`.
- **Forgot/Reset Password**: API generates cryptographically secure tokens (secrets.token_urlsafe) stored in a new `password_reset_tokens` table with 1-hour expiration. Email sent via Resend with a frontend reset URL.
- **Change Password**: API verifies current password with bcrypt, hashes new password, invalidates all sessions.
- **Update Profile**: API allows updating name and email (with uniqueness check). Email verification reset on email change.
- **Delete Account**: API hard-deletes user and cascades related data (sessions, reset tokens, OAuth accounts, memberships, owned projects).
- **2FA/TOTP**: Uses `pyotp` library. Setup generates a TOTP secret URI for QR code display. Verification requires one valid code. Disabling requires password confirmation.
- **WEB**: Forgot-password page now calls API. New reset-password page handles token validation. Account page now supports profile editing, password change, 2FA setup/verify/disable, and account deletion with confirmation.
- **CLI**: New `auth`, `profile`, and `2fa` command groups mirror all API capabilities.

**Consequences:**
- ✅ Full user account lifecycle now supported across API, WEB, and CLI.
- ✅ Zero-knowledge architecture maintained (password changes invalidate sessions, no plaintext storage).
- ✅ Resend integration is optional — if `RESEND_API_KEY` is not set, emails return mock responses for local development.
- ⚠️ 2FA backup codes are generated but not stored server-side (displayed once during setup). Users must save them.
- ⚠️ Delete account cascades and deletes owned projects. This is intentional for GDPR-style right-to-erasure.

---

## DEC-028 — Wave 3 Alignment: API Keys, Rotation UI, Invites, OAuth Accounts

**Status:** Approved
**Date:** 2026-05-13
**Context:**
Gap analysis revealed that several API endpoints existed but had no corresponding WEB UI:
1. API Keys (M3.4) — API and CLI existed, WEB had nothing.
2. Secret Rotation — API endpoints were registered in Wave 1, but WEB only displayed expiration badges without allowing configuration.
3. Accept Invite — API endpoint existed but WEB had no page to accept invites via email token.
4. OAuth Accounts — API endpoints for listing/unlinking existed but WEB account page didn't show them.

**Decision:**
- **API Keys UI**: Created `ApiKeysPanel` component (mirroring `CITokensPanel`) with create (scopes selection, env restriction, expiration), list, and revoke. Added to project settings page.
- **Secret Rotation UI**: Expanded `rotationApi` with `rotateSecret`, `setExpiration`, `deleteExpiration`, `getRotationHistory`. Added rotation and expiration buttons to `SecretRow`. Created `ExpirationModal` for configuring expiration (days, policy, notify days). Updated `SecretsTable` to pass new callbacks. Added `handleRotateSecret` in secrets page that generates a new random value and calls the rotation API.
- **Accept Invite**: Created new API endpoints `GET /api/auth/invites/lookup` and `POST /api/auth/invites/accept` that work with invite tokens (not just invite IDs). Created WEB page `/invites/accept?token=xxx` that shows invite info and allows acceptance.
- **OAuth Accounts**: Added `listOAuthAccounts` and `unlinkOAuthAccount` to WEB auth API. Added "Connected Accounts" section to `/account` page with unlink capability.
- **Types**: Added `APIKey`, `RotationResponse`, `RotationHistoryResponse`, `ExpirationResponse` to `client.ts`.

**Consequences:**
- ✅ WEB now covers all major API features for API Keys and Secret Rotation.
- ✅ Invite acceptance flow works end-to-end via email token links.
- ✅ OAuth account management is visible and actionable in the WEB UI.
- ⚠️ `SecretRow` test file has pre-existing TypeScript issues (unrelated to changes).

---

## DEC-029 — Waves 4 & 5: CLI Completeness, Railway Stub, Audit Export, Docs Polish

**Status:** Approved
**Date:** 2026-05-13
**Context:**
Remaining gaps from the alignment analysis were lower priority but needed for full coherence:
1. CLI client was missing 8 methods that the API already exposed.
2. Railway provider was a stub in both CLI and API.
3. WEB audit page only exported JSON, not CSV.
4. AGENTS.md referenced a non-existent `project.ts` store.
5. API Keys router registration was indirect via v1_router (intentional, but documented).

**Decision:**
- **CLI Client (GAP-12)**: Added all 8 missing methods: `list_ci_secrets_keys`, `delete_ci_token`, `get_integration`, `delete_expiration`, `get_api_key`, `update_api_key`, `list_oauth_accounts`, `unlink_oauth_account`.
- **Railway Stub (GAP-13)**: Removed `railway` from CLI `Click.Choice` options for `integrations connect` and `integrations sync`. Updated test to assert that `railway` is rejected as an invalid choice (exit code 2). Railway remains in the API registry but without an implemented provider — this is documented and acceptable until the provider API becomes available.
- **Audit Export CSV (GAP-14)**: Added `exportCsv()` function to the WEB audit page that generates RFC-4180 compliant CSV with proper escaping. Added "Export CSV" button alongside existing "Export JSON".
- **AGENTS.md (GAP-15)**: Removed reference to non-existent `src/stores/project.ts`.
- **Router Registration (GAP-16)**: After testing, reverted the move of `api_keys_router` from `v1.py` back to `v1.py` because the router uses a relative prefix (`/projects/...`) and depends on the `/api/v1` prefix from `v1_router`. The indirect registration is intentional and correct.

**Consequences:**
- ✅ CLI client now covers all API endpoints comprehensively.
- ✅ Railway no longer appears as a valid option in CLI until implemented.
- ✅ Audit export supports both JSON and CSV formats.
- ✅ Documentation is accurate regarding existing files.
- ✅ All test suites pass (API: 365 passed, CLI: 173 passed).

---

## DEC-030 — Professional Auth Screens Layout

**Status:** Approved
**Date:** 2026-05-13
**Context:**
The login, signup, and forgot-password screens were functional but visually generic. Login/signup used a narrow centered stack, OAuth providers appeared as heavy full-width buttons, and forgot-password rendered its own full-screen card inside the auth layout, creating an inconsistent composition.

**Decision:**
- Use a shared split auth layout: desktop shows a product/security panel plus a refined form surface; mobile shows a compact branded header and the same form surface.
- Render OAuth providers as a compact three-column row for GitHub, Google, and Discord while preserving the existing `/api/auth/oauth/{provider}` redirect flow.
- Keep field labels, submit button names, validation behavior, and the login forgot-password link accessible for current tests and user workflows.

**Consequences:**
- ✅ Auth screens feel more polished and better aligned with the zero-knowledge product promise.
- ✅ The forgot-password request and sent states now match login/signup visually.
- ✅ No API, schema, route, or dependency changes are required.
- ⚠️ Future auth pages should reuse the shared auth layout instead of adding nested full-screen wrappers.

---

## DEC-031 — Pipeline Compatibility for Invite Type Hints and React Effects

**Status:** Approved
**Date:** 2026-05-13
**Context:**
CI reported API collection failures with `NameError: name 'ProjectInvite' is not defined` and WEB lint failures from `react-hooks/set-state-in-effect`. Local Python 3.14 defers annotation evaluation, but the pipeline can run with Python versions that evaluate annotations eagerly during import.

**Decision:**
- Import `ProjectInvite` at module scope in `AuthService` instead of relying on function-local imports after annotations have already been evaluated.
- Keep the WEB components' existing local state pattern, but schedule initial async fetch/invalid-token state transitions from `useEffect` via `window.setTimeout(..., 0)`, matching the existing `CITokensPanel` pattern.
- Remove unused imports/types flagged by ESLint.

**Consequences:**
- ✅ API test collection is compatible with eager annotation evaluation.
- ✅ WEB lint passes without replacing the current local state implementation.
- ⚠️ Future React data-loading work should consider a shared query/cache pattern to avoid repeating effect scheduling logic.

---

## DEC-032 — Email Verification Required for Dashboard Access

**Status:** Approved
**Date:** 2026-05-13
**Context:**
User accounts could be created and immediately used without confirming ownership of the email address. This creates risks: password-reset emails could be sent to unowned addresses, invite flows assume valid emails, and audit logs benefit from verified identities.

**Decision:**
- Require email verification before any authenticated session is created or any protected resource is accessed.
- Reuse the existing `email_verified` boolean on `User` and follow the same token pattern as `PasswordResetToken` (`EmailVerificationToken`, 24-hour expiry, single-use).
- On signup: create the user but do NOT create a session or set cookies. Send the verification email immediately.
- On signin: if `email_verified` is `False`, return `403 Forbidden` and automatically resend the verification email.
- In middleware (`get_current_user`): reject requests from users with `email_verified = False` with `403 Forbidden`.
- OAuth users remain exempt because providers already verify emails; they are created with `email_verified = True`.
- Frontend: add `/verify-email` (token handler) and `/verify-email/sent` (confirmation + resend form) inside the shared auth layout. Update login to detect `403` and offer a resend button. Update account page to show a resend button when unverified.

**Consequences:**
- ✅ Only verified email owners can access secrets, projects, and audit data.
- ✅ Password-reset and invite flows become more trustworthy.
- ✅ Existing unverified users with active sessions will be blocked on their next request; this is acceptable for a pre-release product.
- ⚠️ Future work may add rate-limiting on `/send-verification` to prevent abuse.

---

## DEC-033 — CLI Auth Sessions Separated from Local Secrets Vault

**Status:** Approved
**Date:** 2026-05-14
**Context:**
The CLI reused the local secrets vault master password to encrypt API session tokens. As a result, API-only commands such as `projects list`, `env list`, `audit`, `members`, `integrations`, and `status` prompted for the vault password even though they do not decrypt `.env` secrets. `criptenv doctor` also checked `/docs`, which can return 404 in production even when the API is healthy.

**Decision:**
- Add a local `~/.criptenv/auth.key` file, mode `0600`, used only to encrypt CLI auth/session tokens.
- Keep the master password requirement for local secret encryption/decryption and sync flows that convert between local secrets and project vault ciphertext.
- Make authenticated API context use `auth.key` by default and require the master key only when explicitly requested.
- Support one-time migration of legacy sessions encrypted with the vault master key.
- Change `doctor` API connectivity check from `/docs` to the stable `/health` endpoint.

**Consequences:**
- ✅ API-only CLI commands no longer unlock the local secrets vault.
- ✅ Project vault passwords remain required for project secret access and rekey/push/pull flows.
- ✅ Existing legacy sessions can be migrated without forcing immediate logout.
- ⚠️ `auth.key` is a local machine credential and should be protected with filesystem permissions; future hardening can integrate OS keychain storage.

---

## DEC-034 — CLI Sync Resolves Project Environments Remotely

**Status:** Approved
**Date:** 2026-05-14
**Context:**
`criptenv env list --project <id>` correctly listed environments from the API, but `criptenv pull -e production --project <id>` resolved `production` only against the local SQLite environment cache. Fresh CLI installs or projects created in the WEB dashboard therefore failed with a false `Environment 'production' not found` even though the remote project contained that environment.

**Decision:**
- Make `pull` and `push` resolve the environment through `client.list_environments(project_id)`.
- When the remote environments are fetched, cache their IDs/names locally so later local commands can reference the same environment IDs.
- If `--env` is omitted, use the remote default environment first, then `production`, then the first environment as a final fallback.
- Keep local master password behavior unchanged for now: sync still re-encrypts secrets into the local SQLite vault, so local secret storage still needs the local vault key.

**Consequences:**
- ✅ `criptenv pull -e production -p <project-id>` works for environments that exist remotely but are not cached locally yet.
- ✅ `criptenv pull -p <project-id>` follows the project's remote default environment instead of the local `default` placeholder.
- ✅ Local cache becomes aligned with project environment IDs after sync.
- ⚠️ The CLI still has two password concepts during sync: project vault password for shared cloud secrets and local master password for local encrypted storage. This remains a UX/design follow-up.

---

## DEC-035 — CLI Remote Terminal

**Status:** Approved
**Date:** 2026-05-14
**Context:**
The CLI still behaved like a local encrypted vault that occasionally synchronized with the server. That created two confusing password concepts: a local master password and a project Vault password. It also caused broken flows where remote environments existed but local cache state did not match the project, making commands such as `pull -e production -p <project-id>` fail even when the web dashboard and `env list` showed the environment.

**Decision:**
- Make the CLI a remote terminal for the project vault. Core secret commands operate directly on remote encrypted blobs.
- Keep zero-knowledge behavior: the API receives only ciphertext; the CLI decrypts and re-encrypts in memory using the project Vault password.
- Remove the local master password from the main CLI path. `init` only prepares local metadata/configuration; auth sessions use `~/.criptenv/auth.key`.
- Introduce a `RemoteVault` CLI layer for project/environment resolution, vault config loading, Vault password prompt/env handling, pull/decrypt/mutate/encrypt/push, and stale-write errors.
- Redefine `push FILE` as remote import and `pull --output FILE` as remote export. Bare `push`/`pull` fail with explicit guidance.
- Add optimistic write protection with `expected_version` on vault push; stale writes return `409 Conflict`.

**Consequences:**
- ✅ CLI behavior now matches the web app: one remote project vault, always synchronized.
- ✅ Secret commands no longer ask for a local master password.
- ✅ `CRIPTENV_VAULT_PASSWORD` is the single automation password for secret decrypt/mutate flows.
- ✅ Concurrent edits are protected by version conflict detection.
- ⚠️ The legacy SQLite vault code remains for metadata, sessions, compatibility, and historical tests, but it is no longer the main secrets storage model.

---

**Document Version**: 2.8
**Last Updated**: 2026-09-18

---

## DEC-036 — Pix contribution UX timeout and mobile overflow hardening

**Status:** Approved
**Date:** 2026-05-21
**Context:**
The `/contribute` flow allowed very long Pix wait windows and mobile users could hit horizontal scroll, reducing trust and usability during payment.

**Decision:**
- Cap the visible Pix payment window to **2 minutes** in the QR panel.
- Add a visual countdown progress bar that decreases with time remaining.
- Harden `/contribute` layout for narrow screens (`overflow-x-clip`, reduced mobile paddings/text sizing, `min-w-0` on grid items).

**Consequences:**
- ✅ Mobile experience avoids horizontal scrolling in common viewport sizes.
- ✅ Users get clearer urgency and feedback while waiting for Pix confirmation.
- ⚠️ The UI cap is client-side visibility behavior and does not alter provider expiration semantics returned by the backend.

---

## DEC-037 — Explicit pyasn1 Security Floor for API Audits

**Status:** Approved
**Date:** 2026-05-23
**Context:**
The Security workflow failed during `pip-audit -r apps/api/requirements.txt` because the requirements graph could resolve `pyasn1 0.4.8`, which is affected by CVE-2026-30922. `pyasn1` is used transitively by the API auth stack through `python-jose`.

**Decision:**
Add `pyasn1>=0.6.3` directly to `apps/api/requirements.txt` and document it in the project tech stack as a security floor for the transitive auth dependency.

**Consequences:**
- ✅ The dependency audit cannot select the vulnerable `pyasn1 0.4.8` release.
- ✅ The auth implementation stays on the existing `python-jose[cryptography]` path.
- ⚠️ Future auth dependency updates should keep direct security floors when advisories affect transitive packages.

---

## DEC-038 — Pix Contribution Thank-You Emails

**Status:** Approved
**Date:** 2026-05-23
**Context:**
The public `/contribute` Pix flow collected optional payer name/email but did not acknowledge successful supporters after Mercado Pago confirmed payment. The contribution flow is operationally separate from zero-knowledge vault data, so it can use existing transactional email infrastructure without exposing secrets.

**Decision:**
- Send a bilingual Portuguese/English thank-you email when a contribution reaches `PAID`.
- Send only when `payer_email` is present; the public contribution form remains optional for name and email.
- Track `thank_you_email_sent_at` and `thank_you_email_error` on `contributions` to avoid duplicate successful sends and preserve failure diagnostics.
- Treat email as best-effort: failures are logged and stored but never block payment status reconciliation.
- Reuse the existing Resend-backed `EmailService` and local dev mock behavior when `RESEND_API_KEY` is not configured.

**Consequences:**
- ✅ Contributors who provide email receive a warmer confirmation after payment.
- ✅ Webhook retries, manual sync, and paid-status lookups do not duplicate successful emails.
- ✅ Payment confirmation remains reliable even if Resend is unavailable.
- ⚠️ Concurrent workers could still race before `thank_you_email_sent_at` is flushed; if this becomes visible in production, move thank-you delivery to a queued/outbox worker with a uniqueness constraint.

---

## DEC-039 — Strict 2-Minute Visible Pix Contribution Window

**Status:** Approved
**Date:** 2026-05-23
**Context:**
The `/contribute` QR panel already mentioned a 2-minute Pix window, but the countdown still depended on Mercado Pago's `expires_at`. Because Checkout API Pix defaults to 24 hours and only allows `date_of_expiration` between 30 minutes and 30 days, the UI could display a longer-than-intended payment window.

**Decision:**
- Enforce a client-side visible Pix deadline at `createdAt + 2 minutes`, capped earlier if the provider expiration is sooner.
- Drive the countdown and progress bar from the local visible deadline instead of the provider-only expiration.
- Hide QR/copy-paste details after the visible window expires.
- Keep backend `PAID` status ahead of the local timeout so confirmed payments remain visible.
- Do not change Mercado Pago `date_of_expiration` to 2 minutes because that is below the provider-supported minimum.

**Consequences:**
- ✅ Visitors see a true `02:00` countdown and a clearer urgency signal.
- ✅ The app's UX policy is independent from the provider's longer Pix validity.
- ✅ Late status reconciliation can still show confirmed payments.
- ⚠️ Mercado Pago may technically keep the Pix payment valid beyond the app's visible window; app behavior intentionally asks users to generate a new Pix after 2 minutes.

---

## DEC-040 — Landing Pricing Trust Section

**Status:** Approved
**Date:** 2026-05-25
**Context:**
The landing pricing section used a GSAP-powered carousel for `Contribute`, `Open Source`, and future hosted-plan messaging. The result felt visually disconnected from the rest of the landing, hid pricing context behind rotation, and added unnecessary motion/timer behavior for a trust-sensitive commercial section.

**Decision:**
- Replace the carousel with a static trust-focused pricing section.
- Make `/contribute` the primary CTA with `R$ 5+` Pix support, while keeping `/signup` visible as the free open-source adoption path.
- Present credibility proof points directly in the section: MIT, zero plaintext, self-hostable, and transparent roadmap.
- Keep the implementation static and Tailwind-first, with no pricing-specific GSAP, autoplay, timers, or browser-only module behavior.

**Consequences:**
- ✅ Pricing is easier to scan and better aligned with the landing's technical trust narrative.
- ✅ The contribution path is more prominent without implying that CriptEnv requires a paid plan.
- ✅ Removing pricing autoplay reduces motion and Cloudflare Workers SSR risk.
- ⚠️ The section is less visually playful than the carousel; future experiments should preserve direct access to both contribution and free-start CTAs.

---

## DEC-041 — Landing How It Works Remote Vault Narrative

**Status:** Approved
**Date:** 2026-05-26
**Context:**
The landing `How It Works` section still described an older CLI mental model centered on `criptenv init`, bare `push`, and bare `pull`. After the CLI Remote Terminal work, the main flow is a remote project vault: the CLI authenticates, prompts for the project Vault password only when secret access is needed, decrypts in memory, and sends versioned ciphertext to the API.

**Decision:**
- Reframe `How It Works` around the real remote-vault journey: `login`, `projects create`, `set`, and explicit file export/CI usage.
- Show the operational path as `CLI local -> ciphertext -> API vault -> web + CI`, making it clear that the server coordinates encrypted blobs instead of seeing plaintext.
- Add short trust proof points directly in the section: Vault password never sent, API sees ciphertext/metadata, and concurrent edits use version protection.
- Update adjacent landing copy so the feature cards, hero terminal, and CTA terminal no longer imply a local secrets vault as the primary product model.

**Consequences:**
- ✅ Customer-facing onboarding now matches the current CLI, web, and CI behavior.
- ✅ The section explains how the product works without duplicating the deeper security scrollytelling section.
- ✅ The design remains static/Tailwind-first and does not add new Cloudflare Workers SSR risk.
- ⚠️ Future CLI semantics changes must be reflected in this section quickly because it now teaches the canonical first-use flow.

---

## DEC-042 — Landing Final CTA Professional Close

**Status:** Approved
**Date:** 2026-05-26
**Context:**
The final landing CTA still used a simple split of headline, two buttons, and a small gray terminal block. After the pricing and `How It Works` redesigns, the closing section felt less polished than the rest of the landing and did not reinforce the remote-vault trust story at the point of conversion.

**Decision:**
- Rebuild the final CTA as a secure launch panel that combines concise product copy, signup/GitHub actions, trust proof points, and a remote-vault terminal state.
- Keep `/signup` as the primary CTA and GitHub as the secondary CTA.
- Treat the existing background image as subtle atmosphere behind a controlled overlay instead of leaving it as the dominant visual.
- Reuse the landing's existing Tailwind, button, icon, terminal, border, and backdrop-blur language without adding new dependencies or browser-only behavior.

**Consequences:**
- ✅ The final conversion moment now matches the professionalism and density of the updated landing sections.
- ✅ The closing copy reinforces zero plaintext, free start, and open-source trust without introducing new claims.
- ✅ The implementation stays static and compatible with Cloudflare Workers SSR constraints.
- ⚠️ Future CTA experiments should preserve the signup/GitHub hierarchy unless pricing or onboarding strategy changes.

---

## DEC-043 — Remote Vault Checksum Canonicalization

**Status:** Approved
**Date:** 2026-05-26
**Context:**
The Web dashboard stored remote vault blob checksums as `sha256(key:iv:ciphertext:authTag)`, while the CLI validated remote blob checksums as `sha256(plaintext)`. This made secrets created in the Web dashboard decrypt successfully at the AES-GCM layer but fail the CLI's additional checksum check with `Checksum mismatch`.

**Decision:**
- Treat `sha256(key:iv:ciphertext:authTag)` as the canonical checksum for remote vault blobs.
- Keep AES-GCM authentication as the primary cryptographic integrity guarantee.
- Make the CLI accept both canonical remote checksums and legacy plaintext checksums when reading existing blobs.
- Make all new CLI remote vault writes, including `projects rekey`, emit the canonical Web-compatible checksum.
- Send `expected_version` from the Web dashboard when pushing vault changes so browser writes use the same optimistic concurrency guard as CLI writes.

**Consequences:**
- ✅ Secrets created or edited in the Web dashboard can be pulled/exported by the CLI.
- ✅ Secrets created or edited by the CLI keep the checksum shape expected by the Web/API model.
- ✅ Existing legacy CLI blobs remain readable without a database migration.
- ⚠️ The plaintext checksum path remains only as backward compatibility and should not be used for new remote vault writes.

---

## DEC-044 — Supabase Storage URL Base for Avatar Uploads

**Status:** Approved
**Date:** 2026-05-27
**Context:**
Avatar uploads failed with Supabase Storage returning `PGRST125 Invalid path specified in request URL`. The API built Storage URLs by appending `/storage/v1/object/...` to `SUPABASE_URL`, but production had been configured with a REST API URL ending in `/rest/v1`, producing an invalid Storage request path.

**Decision:**
- Treat `SUPABASE_URL` as the Supabase project base URL only, for example `https://your-project.supabase.co`.
- Reject configured URLs that include `/rest/v1`, `/storage/v1`, query strings, or fragments with a clear `503` configuration error.
- Use the server-side `SUPABASE_SERVICE_KEY` for both `Authorization` and `apikey` on avatar Storage requests.
- Keep avatar uploads server-side and independent of bucket policies or anon-key configuration.

**Consequences:**
- ✅ Misconfigured deployments fail clearly before making invalid Storage calls.
- ✅ Storage path errors are reported as upstream failures instead of being mislabeled as missing buckets.
- ✅ Service-role credentials stay server-only and are no longer logged in avatar upload diagnostics.
- ⚠️ Operators must ensure VPS/API `.env` files use the project base URL, not a REST or Storage endpoint URL.

---

## DEC-045 — Real 2FA with QR Code and Persisted Backup Codes

**Status:** Approved
**Date:** 2026-05-27
**Context:**
The account security page already showed a 2FA setup flow, but the QR code was a static icon (not scannable) and backup codes were generated in the router without being persisted to the database. If the user lost the codes shown during setup, recovery was impossible.

**Decision:**
- Use `qrcode.react` on the frontend to render a real scannable QR code from the `otpauth://` URI returned by the backend.
- Store backup code hashes (SHA-256) in a new `two_factor_backup_codes` JSONB column on the `users` table.
- Generate 10 backup codes during 2FA setup (up from 8) and persist their hashes immediately.
- Clear backup codes when 2FA is disabled.
- Add a `verify_backup_code` service method for future use during login recovery flows.

**Consequences:**
- ✅ Users can scan the QR code with any authenticator app (Google Authenticator, Authy, etc.).
- ✅ Backup codes are recoverable by the backend for future login-with-backup-code flows.
- ✅ Backup codes are stored as hashes, not plaintext, limiting exposure if the database is compromised.
- ⚠️ The login flow still does not enforce 2FA challenge yet; this will be addressed in a separate auth-hardening task.

---

## DEC-046 — Secrets Page Feature Module Refactor

**Status:** Approved
**Date:** 2026-05-27
**Context:**
The project secrets page mixed route rendering, API loading, browser-only cryptography, vault mutations, modal state, and presentation in one large client component. This made the zero-knowledge flow harder to audit and increased the amount of code forced into the route component.

**Decision:**
Keep `/projects/[id]/secrets/page.tsx` as a thin server wrapper and move the interactive dashboard behavior into a feature-local client module with a dedicated hook, vault crypto helpers, and focused presentation components.

**Consequences:**
- ✅ Secrets page responsibilities are split into smaller, auditable modules.
- ✅ Zero-knowledge behavior remains browser-only and unchanged.
- ✅ Vault checksum sorting and version propagation have focused unit coverage.
- ⚠️ The dashboard layout still uses a client auth shell, so broader RSC gains require a separate auth/layout refactor.

---

## DEC-047 — Enforced 2FA Login Challenges and Trusted Devices

**Status:** Approved
**Date:** 2026-05-28
**Context:**
TOTP setup, QR code rendering, and backup-code persistence existed, but login still issued sessions immediately for users with 2FA enabled. This meant 2FA was configurable but not enforced during interactive authentication.

**Decision:**
- Require a short-lived server-side 2FA challenge before issuing a session for email/password and OAuth logins when `two_factor_enabled=true`.
- Store challenge and trusted-device tokens only as SHA-256 hashes in the database.
- Use HTTP-only cookies for the pending challenge and remembered device; never store 2FA trust state in localStorage.
- Let users remember a browser/device for a fixed 30 days by setting a trusted-device cookie and matching record.
- Keep API keys and CI tokens outside this interactive challenge flow.

**Consequences:**
- ✅ Enabled 2FA now blocks session creation until a valid TOTP or backup code is supplied.
- ✅ Remembered devices avoid repeated 2FA prompts without exposing tokens to JavaScript.
- ✅ OAuth and browser-based CLI authorization inherit the same enforcement.
- ⚠️ Trusted devices are browser-cookie based; clearing cookies or changing browsers requires 2FA again.

---

## DEC-048 — Least-Privilege Programmatic Credential Alignment

**Status:** Approved
**Date:** 2026-05-28
**Context:**
The CLI moved from a mostly local vault workflow to the same remote API/web platform model used by the dashboard. That left ambiguous boundaries between human sessions, API Keys, CI Tokens, and temporary CI sessions.

**Decision:**
- Keep CI Token and API Key management behind normal human sessions.
- Preserve credential metadata in backend auth context so API Keys and CI sessions can enforce scopes and environment restrictions.
- Treat API Keys as public API read credentials for now, using `Authorization: Bearer cek_...`.
- Treat CI Tokens as automation credentials: `ci_...` creates a temporary `ci_s_...` session, which may read, write vault blobs, or sync integrations only when its scopes allow it.
- Keep GitHub Action ciphertext export compatible, while adding optional runner-local decryption via `vault-password`.

**Consequences:**
- ✅ CI pipelines can perform remote vault deploys without gaining token-management authority.
- ✅ API Keys no longer behave like generic user sessions for vault reads.
- ✅ Environment-restricted credentials are enforced consistently in backend reads/writes.
- ✅ GitHub Action plaintext export is possible without weakening zero-knowledge server guarantees.
- ⚠️ Public API write/admin scopes remain reserved until corresponding endpoints are intentionally exposed.

---

## DEC-049 — Guarded Blank PostgreSQL Reset for VPS Deploys

**Status:** Approved
**Date:** 2026-05-29
**Context:**
When recreating a PostgreSQL container on the VPS, changing `DB_PASSWORD` in `.env` does not update an existing Docker volume because the official Postgres image applies `POSTGRES_PASSWORD` only during first initialization. This can leave API containers restarting with `InvalidPasswordError` even when the visible `.env` appears correct.

**Decision:**
- Provide a dedicated `deploy/vps/reset-postgres-new-db.sh` script for cases where the VPS database can be discarded.
- Require an explicit `--yes` flag before deleting the Compose PostgreSQL volume.
- Validate that `DATABASE_URL` exactly matches `DB_USER`, `DB_PASSWORD`, `DB_NAME`, and the Compose service host `postgres`.
- Require an alphanumeric password for this reset flow to avoid URL parsing mistakes.
- Bootstrap the current SQLAlchemy schema and stamp Alembic `head` after recreating the empty database, because the existing migration history starts after the original core tables.
- Verify a real `psql` login and the API `/health` endpoint after recreating the database.

**Consequences:**
- ✅ Operators get a repeatable recovery path for blank VPS databases with fewer manual Docker mistakes.
- ✅ The script refuses inconsistent `.env` credentials before deleting the volume.
- ✅ Empty VPS databases no longer fail on the first post-baseline Alembic migration referencing core tables.
- ✅ The API connects through the Docker service name `postgres`, matching the Compose network.
- ⚠️ This flow is destructive and must not be used for a database with data that needs preservation.

---

## DEC-050 — Cloudflare R2 for Avatar Object Storage

**Status:** Approved
**Date:** 2026-05-29
**Context:**
The production database moved from Supabase PostgreSQL to local VPS PostgreSQL. Keeping Supabase active only for avatar Storage would leave an unnecessary external dependency.

**Decision:**
- Add `AVATAR_STORAGE_BACKEND=r2` for Cloudflare R2 avatar uploads.
- Use R2's S3-compatible API with server-side AWS SigV4 request signing via `httpx`.
- Keep the existing Supabase Storage path behind `AVATAR_STORAGE_BACKEND=supabase` as a rollback option.
- Store public avatar URLs using `R2_PUBLIC_URL`, preferably a Cloudflare custom domain attached to the bucket.

**Consequences:**
- ✅ Avatar uploads no longer require an active Supabase project when R2 is configured.
- ✅ No browser-side R2 credentials are needed; uploads remain server-side.
- ✅ Existing frontend avatar flows keep using `/api/auth/me/avatar`.
- ⚠️ Operators must configure public bucket access or a custom R2 domain before uploaded avatars can render publicly.

## DEC-051 — Mobile-Safe Notifications and Admin Bulk Secret Actions

**Status:** Approved
**Date:** 2026-05-30
**Context:**
The notification menu is currently rendered as a desktop-width dropdown anchored to the bell, which can break on narrow mobile dashboard layouts. The secrets table also supports only per-row deletion, forcing admins/owners to repeat destructive actions and leaving no select-all workflow for environment-scoped cleanup.

**Decision:**
- Treat the notification menu as a viewport-safe fixed sheet/popover on mobile while keeping the existing anchored dropdown behavior on larger screens.
- Scope bulk secret selection to the active environment and store selected items by secret key, not object identity.
- Expose row checkboxes, select-all, clear-selection, and bulk delete only when `canWriteProjectSecrets(current_user_role)` is true (`owner`/`admin`).
- Implement bulk deletion by filtering selected keys from the decrypted in-memory vault and pushing the encrypted vault once.
- Use the existing app confirmation dialog for destructive bulk actions; do not use native browser confirmations.

**Consequences:**
- ✅ Mobile users get a notification panel that is not clipped by desktop dropdown sizing or ancestor layout constraints.
- ✅ Admins/owners can clean up multiple secrets efficiently while keeping selection limited to the current environment.
- ✅ Developers/viewers keep the same read-only experience without destructive selection controls.
- ✅ The zero-knowledge model remains intact because plaintext handling stays client-side and the server still receives only encrypted vault blobs.
- ⚠️ The bulk delete UX must carefully clear selection on environment changes, vault lock, and post-delete refreshes to avoid stale selections.

---

## DEC-052 — Digest-at-Rest Session Tokens and Fail-Fast Security Config

**Date:** 2026-09-21
**Context:** The follow-up security audit found opaque session tokens persisted in
plaintext (`sessions.token`) while CI tokens, API keys and 2FA challenges were
already stored as SHA-256 digests, so read access to the database was sufficient
to hijack any active session. It also found `DEBUG` defaulting to `True`
(cookie without `Secure`, public `/docs`) and an unvalidated `CORS_ORIGINS` that
would have combined a wildcard with `allow_credentials=True`.

**Decision:**
1. `sessions.token` stores the SHA-256 digest; the raw token is exposed to the
   caller exactly once through a non-persisted `plaintext_token` attribute used to
   set the cookie / OAuth redirect / CLI response. `validate_session` and
   `invalidate_session` look up by digest.
2. No Alembic migration: the digest reuses the existing unique, indexed column.
   The trade-off is that **pre-existing sessions stop validating**, forcing a
   one-time re-login for everyone.
3. `DEBUG` defaults to `False`, and startup raises when `APP_ENV` is a production
   alias with `DEBUG` enabled.
4. `CORS_ORIGINS` containing `*` raises at startup, because the API always sets
   `allow_credentials=True`.

**Alternatives considered:**
- Adding a `token_hash` column with a migration plus a dual-lookup transition
  window. Rejected: it keeps raw tokens readable for old rows and adds schema
  churn for no security gain once re-login is accepted.
- Encrypting the token at rest instead of hashing. Rejected: the server never
  needs to recover the raw token, so a one-way digest is strictly safer.

**Consequences:**
- ✅ A database leak no longer yields usable session tokens.
- ✅ Misconfiguration that weakens transport security or opens CORS fails at boot
  instead of silently degrading production.
- ⚠️ Shipping the change logs every user out once.
- ⚠️ The server can no longer display an existing session's token, which no
  endpoint did anyway.

## DEC-053 — Landing pt-BR Canônica, OG Dedicada e Headers de Segurança no Worker

**Date:** 2026-09-22 · **Status:** Accepted

**Context:** A auditoria da landing (`docs/audits/landing-seo-ux-a11y-audit-2026-09-22.md`) deixou pendências que exigiam decisão: idioma canônico do marketing (title/description em inglês sobre conteúdo pt-BR), imagem OG dedicada 1200×630, headers HTTP (Security 65), skip-link, scroll suave, `color-scheme` e contraste WCAG de `--text-tertiary`/`--text-muted`.

**Decision:**
1. pt-BR é o idioma canônico do marketing (decisão do mantenedor); title, meta description, OG e JSON-LD alinhados ao `lang="pt-BR"`. A logo continua servida para feeds que exigem quadrado, mas OG/Twitter usam `og-cover.png` (1200×630) e `summary_large_image`.
2. Security headers (CSP, HSTS, nosniff, DENY, referrer-policy, permissions-policy) aplicados no `worker/index.ts` sobre toda resposta (app e proxy `/api/`). CSP mantém `unsafe-inline` em `script-src`/`style-src` porque o bootstrap de tema e o JSON-LD são inline; ainda entrega `frame-ancestors 'none'`, `object-src 'none'`, `base-uri` e `form-action`.
3. Tokens de texto em `globals.css` escurecidos ao mínimo WCAG AA com hierarquia preservada: claro `#6b6b6b`/`#767676`, escuro α `0.6`/`0.52`.

**Alternatives considered:**
- Inglês canônico com conteúdo pt-BR. Rejeitado: mantém a inconsistência apontada pelo audit; traduzir toda a landing ficou fora de escopo.
- CSP com nonces/`strict-dynamic`. Rejeitado nesta rodada: exige instrumentar o vinext/SSR; `unsafe-inline` em script já era o estado de fato sem CSP.
- SSR imediato das seções animadas. Rejeitado pelo mantenedor: refactor dedicado (GSAP importa plugin no escopo do módulo).

**Consequences:**
- ✅ Social/Content/E-E-A-T e A11y avançam sem mudar o design perceptível.
- ✅ Headers só aparecem após deploy (o dev server não passa pelo Worker) — validar com `curl -I` em produção.
- ⚠️ `--text-muted`/`--text-tertiary` ficam ligeiramente mais escuros (labels mais legíveis; scrollbar acompanha).

## DEC-054 — Landing Server-Rendered with Runtime-Imported GSAP

**Date:** 2026-09-22 · **Status:** Accepted · **Branch:** `feature/landing-ssr-animated-sections`

**Context:** The audit's pending P1 item assumed only the three `ssr:false` sections (ProblemToVault, Scrollytelling, PlatformPreview) lacked server HTML. Verification with a production build showed something worse: because `page.tsx` itself was `"use client"`, vinext served the entire landing as an empty shell (~21 KB) — even the static sections had zero indexable HTML, on dev and in production. Additionally, the security headers added in DEC-053 broke local image loading because `vinext dev/start` execute the Worker, and CSP `upgrade-insecure-requests` upgraded the image optimizer's http redirects.

**Decision:**
1. `page.tsx` becomes a Server Component. Three.js stays behind `ssr:false` via a dedicated client wrapper (`hero-scene-lazy.tsx`) — the only supported form of `ssr:false` per vinext docs. `LandingMotion` remains a client component and receives all copy as server children, which are server-rendered.
2. GSAP/ScrollTrigger are never imported at module scope of SSR-rendered components anymore. Both animated sections import them with runtime `await import()` inside `useEffect` and drive animations through `gsap.context`/`ScrollTrigger.create`. This satisfies the Workers global-scope constraint while the section markup stays in the server HTML.
3. Media-query state uses `useSyncExternalStore` (server snapshot `false`) so hydration matches and the preference updates reactively.
4. `PlatformPreviewSection` drops `useTheme` entirely: theme image variants are swapped with CSS (`dark:hidden`/`hidden dark:block`) and default lazy loading, making the section a pure server component (browsers skip hidden lazy images, so only the active theme's variant is fetched).
5. Worker security headers apply only to `https:` requests, keeping local http dev immune to `upgrade-insecure-requests`.

**Alternatives considered:**
- SSR shell + client island rendering all visuals (text inside `ssr:false` dynamic). Rejected: children of an `ssr:false` island do not appear in the server HTML.
- Mocking media queries with useState/useEffect (previous pattern). Replaced: React's `set-state-in-effect` rule flags it, and `useSyncExternalStore` is the idiomatic subscription.

**Consequences:**
- ✅ Landing HTML goes from ~21 KB shell to ~215 KB fully indexed content (Content/E-E-A-T impact).
- ✅ Animations, pin/scrub scrollytelling and theme swaps verified pixel-equivalent via Playwright before/after (light, dark, mobile).
- ✅ Local dev images no longer break (https-gated headers).
- ⚠️ Sections are visible in HTML before hydration; entrance animations still start post-mount (same flicker profile as before, but with a meaningful first paint instead of a blank shell).
- ⚠️ Both theme image variants exist in the DOM for the preview section; non-active variants are skipped by lazy loading in Chromium/Firefox (Safari may fetch both).

## DEC-055 — Branded Error Pages em Três Níveis (Worker, Render, 404)

**Date:** 2026-09-23 · **Status:** Accepted · **Plan:** `plans/error-pages.md`

**Context:** após o incidente Error 1101 (corrigido em `25fc291`), a página exibida ao usuário foi a padrão da Cloudflare — sem marca, sem orientação, sem Ray ID utilizável. Falhas acontecem em três níveis distintos (crash do Worker, erro de render do React, rota inexistente) e nenhum tinha tratamento brandado.

**Decision:**
1. **Nível A (Worker crash):** a página de emergência NÃO é um componente React — é HTML estático gerado por `worker/error-page.ts` (zero imports de runtime do app), servido com 503 + `Retry-After: 60` + `x-emergency-fallback: 1`. Dark-first com `prefers-color-scheme`, accent `#ff4500`, cores hardcoded (cópias hex de `globals.css`), Ray ID do header `cf-ray`, zero JS. O `worker/index.ts` envolve a delegação ao vinext em try/catch; o renderer tem fallback de texto puro que nunca lança.
2. **Nível B (erro de render):** `error.tsx` raiz e `(dashboard)/error.tsx` com copy zero-knowledge diferenciada. Esta versão do Next usa `retry()` (não `reset()`) — assinatura confirmada na doc local. `global-error.tsx` com documento próprio (`<html>/<body>`) importando `globals.css` e replicando o bootstrap de tema inline do layout raiz.
3. **Nível C (404):** `not-found.tsx` Server Component estático dentro do layout marketing, com card de terminal CLI (`$ criptenv get …`) — temático do produto. `not_found_handling: "none"` mantido (delega ao app).

**Alternatives consideradas:**
- Página de emergência como rota Next dedicada. Rejeitado: se o Worker crashou, o bundle do app é exatamente o que falhou.
- Status 500 no fallback. Rejeitado: herdaria semânticas de retry indevidas; 503 comunica "volte já já" (decisão do plano §4).
- Cloudflare Custom Error Pages por zona. Descartado no plano: pago e não se aplica a Workers.

**Consequences:**
- ✅ Os três níveis de falha agora têm tela brandada, validada com build de produção no `wrangler dev` (503 com headers corretos + Ray ID; error boundary com retry funcional; 404 brandado).
- ✅ `x-emergency-fallback: 1` permite medir em monitoramento quantas respostas vieram do emergência.
- ⚠️ O fallback NÃO protege contra throw na avaliação de módulo (caso original do 1101): a prevenção real continua sendo o checklist SSR do AGENTS.md + smoke-test com build de produção antes de cada deploy.
- ⚠️ Sessões do playwright local não têm `cf-ray`; o Ray ID aparece apenas em tráfego real pela Cloudflare (linha omitida quando ausente).

## DEC-060 — Termos de Uso e Política de Privacidade (LGPD) com Fonte Canônica Única

**Date:** 2026-09-23 · **Status:** Accepted

**Context:** o CriptEnv opera publicamente (dashboard, CLI, API, GitHub Action, doações Pix via Mercado Pago, OAuth Google/GitHub/Discord) sem instrumento jurídico publicado — ausência crítica para conformidade LGPD, para o aviso de irrecoverabilidade Zero-Knowledge e para a política de não-reembolso das doações. Uma auditoria do código (criptografia, coleta OAuth, logs de sessão/auditoria, fluxo de exclusão de conta em cascata, webhooks de pagamento) identificou os fatos que o texto legal precisa descrever com precisão, sob pena de prometer o que o sistema não entrega (ou omitir riscos que ele de fato tem).

**Decision:**
1. **Fonte canônica única:** documento combinado (Termos + Privacidade) em `docs/legal/termos-de-uso-e-politica-de-privacidade.md`, versionado no repositório junto com o código — a versão vigente acompanha deploys por release, não por canal editorial paralelo.
2. **Páginas públicas Server Components:** `/termos-de-uso` e `/politica-de-privacidade` sob o route group `(marketing)`, renderizadas sem JS de cliente (indexáveis, leves em Workers), com componentes compartilhados em `src/components/legal/` (`LegalDocument`, `LegalSection`, `LegalAlert` etc.) para DRY entre as duas páginas.
3. **Cláusulas alinhadas à implementação auditada:** AS-IS sem SLA; irrecoverabilidade por desenho; limites explícitos do zero-knowledge (terminal, exports, runners); responsabilidade do admin de equipe (RBAC owner/admin/developer/viewer); doações não reembolsáveis sob fluxo do Mercado Pago; coleta OAuth mínima (e-mail, nome, ID público, avatar) com escopos reais; operadores nomeados (Cloudflare, Mercado Pago, Resend, VPS, provedores OAuth); transferência internacional (art. 33); exclusão de conta em cascata com aviso pré-export; direitos do titular com prazo de resposta de 15 dias; aviso enfático produção vs. desenvolvimento.
4. **Descoberta (links de entrada):** links no rodapé global e na página de doações (âncora da cláusula 5), garantindo que a política de não-reembolso esteja visível no ponto de doação.

**Alternatives consideradas:**
- Página única combinada. Rejeitado: usabilidade e SEO piores; URLs separadas são a expectativa (signup/footer/compliance).
- Conteúdo jurídico como Markdown importado em runtime. Rejeitado: acopla render a parser no Worker; Server Component estático é mais simples e verificável por build.

**Consequences:**
- ✅ Conformidade LGPD básica publicada (transparência arts. 6º, VI, e 9º; direitos art. 18; incidentes art. 48; transferência art. 33) com texto espelhado na realidade do código.
- ✅ Salvaguardas contratuais críticas publicadas: sem SLA, irrecoverabilidade, isenção de danos indiretos (com salvaguardas CDC/dolo), responsabilidade de admin de equipe, doações não reembolsáveis.
- ⚠️ O documento é gêmeo do conteúdo das páginas — alterações futuras exigem editar ambos (fonte canônica + JSX) e bumpar a versão/data em três lugares (MD, duas páginas).
- ⚠️ Pendências fora do escopo desta decisão: `security.txt`/página de segurança para reporte de vulnerabilidades, nome/quadro do mantenedor e comarca do foro quando formalizados. O aceite explícito no signup (checkbox) foi implementado na sequência: `signupSchema` passou a exigir `acceptTerms: true` (refine), com componente `ui/checkbox.tsx` nativo + links para as páginas jurídicas e aviso de aceite por primeiro uso exibido junto aos botões OAuth. Seguindo a trilha de auditoria: `users.terms_accepted_at` + `users.terms_version` (migration `20260923_0011`), `accept_terms` obrigatório no `UserSignup` (422 sem aceite), gravação com `settings.TERMS_VERSION` e aceite por primeiro uso no OAuth — a versão registrada é server-authoritative; bump de termos exige atualizar MD + páginas + config juntas.

## DEC-061 — CSP Permite as Origens Públicas do R2 nos Avatares

**Date:** 2026-09-23 · **Status:** Accepted · **Branch:** `imageAvatar-fix`

**Context:** a DEC-053 introduziu os security headers no `worker/index.ts`, com `img-src 'self' data: blob:`. Os avatares são armazenados no Cloudflare R2 e renderizados com um `<img src={avatar_url}>` apontando direto para a URL pública do bucket (custom domain `avatars.77mdevseven.tech`, ou `*.r2.dev`). Em produção a CSP passou a bloquear essas origens: o upload continuava funcionando (`POST /api/auth/me/avatar` → 200 e o objeto presente no bucket), mas o browser recusava a imagem e a UI caía no fallback de iniciais — sintoma de "avatar parou do nada". Não reproduz em dev porque o dev server serve em http e os headers são aplicados apenas em `https:` (DEC-054).

**Decision:**
1. A `img-src` passa a incluir as origens dos avatares, resolvidas por `buildCsp(env)` a partir de `AVATAR_PUBLIC_ORIGIN` (lista separada por vírgula, aceita URL completa — é reduzida à origem) ou dos defaults `https://avatars.77mdevseven.tech` e `https://*.r2.dev`.
2. `withSecurityHeaders(response, url, env)` passa a receber o `env` para montar a CSP por request; as demais diretivas permanecem inalteradas.
3. Nada de `img-src https:` genérico: a allowlist continua explícita.

**Alternatives considered:**
- `img-src https:` genérico. Rejeitado: abre carregamento de imagem de qualquer origem (vetor de rastreamento) sem necessidade.
- Servir os avatares pelo próprio domínio (proxy no Worker). Rejeitado nesta rodada: adiciona um endpoint de streaming/proxy e custo no Worker; a allowlist resolve com menos superfície.
- Hardcode apenas do domínio de produção. Rejeitado: a env var cobre self-host e trocas de domínio sem alterar código.

**Consequences:**
- ✅ Avatares voltam a renderizar em produção após o deploy.
- ✅ Self-hosters ajustam a origem via `AVATAR_PUBLIC_ORIGIN` sem tocar no código.
- ⚠️ Enquanto a env var não estiver setada no Cloudflare, valem os defaults (domínio de produção + `*.r2.dev`).
- ⚠️ Headers só aparecem após deploy (o dev server não passa pelo Worker); validar com `curl -I` em https.

## DEC-062 — Cache-Busting de Avatar por Query Param (`?v=`)

**Date:** 2026-11-19 · **Status:** Accepted

**Context:** avatares são gravados no R2/Supabase sob chave estável `{user_id}{ext}` com upsert (uma imagem por usuário). A URL pública nunca muda entre uploads, e o objeto era gravado sem `Cache-Control`. Resultado: o upload sucede (objeto novo no R2), mas browser/CDN servem a imagem antiga por cache heurístico/edge — a UI "não atualiza" o avatar. Correlacionado a DEC-061 (CSP), mas causa distinta: aqui a imagem carrega, porém desatualizada.

**Decision:**
1. `AvatarService.upload_avatar` retorna a URL pública com sufixo `?v={time.time_ns()}` a cada upload (backends `r2` e `supabase`). O `avatar_url` persistido no DB (e devolvido no `UserResponse` do `POST /api/auth/me/avatar`) muda a cada upload, invalidando qualquer cache pela mudança de URL.
2. Uploads para o R2 passam a enviar header `Cache-Control: public, max-age=604800, immutable` (assinado no SigV4 via novo parâmetro `cache_control` em `_r2_signed_headers`). Seguro porque a URL versiona; caches ficam agressivos sem risco de stale.
3. Nada muda no frontend: `avatar-upload.tsx` e `top-nav.tsx` já renderizam o `avatar_url` retornado/estocado; com a URL mudando, o `<img>` recarrega naturalmente.

**Alternatives considered:**
- Nome de arquivo versionado (`{user_id}-{ts}{ext}`). Rejeitado: acumula objetos órfãos no bucket — `delete_avatar` só varre extensões conhecidas sob a chave estável.
- Apenas `Cache-Control: no-cache` no objeto. Rejeitado: não invalida o cache já existente nos browsers/CDN dos usuários atuais, e abre mão de cache agressivo.

**Consequences:**
- ✅ Novos uploads aparecem imediatamente (URL nova → cache miss).
- ✅ Leitura do avatar (`GET /me`, members, invites) não muda; o `?v=` viaja junto pelo `avatar_url` persistido.
- ⚠️ Objetos antigos já gravados sem `Cache-Control` mantêm o comportamento anterior até serem sobrescritos por um novo upload (que então grava o header).

## DEC-063 — Gestão de Sessões na Página Account (logout por sessão + revoke-all)

**Date:** 2026-10-01 · **Status:** Accepted

**Context:** a página `/account` listava sessões com o user-agent bruto, não identificava qual sessão pertencia ao chamador e não havia logout individual. O botão "Sair de todas" chamava `POST /api/auth/signout`, que invalida apenas a sessão do cookie — label e comportamento divergiam. Requisito veio de revisão de UX do painel.

**Decision:**
1. **Marcação de sessão atual no backend**, não no cliente: `GET /api/auth/sessions` compara o hash SHA-256 do token (cookie `session_token` ou header `Authorization: Bearer`) com o digest persistido e devolve `current: true` na linha correspondente. Evita heurística client-side (user-agent/IP são spoofáveis e insuficientes).
2. **Revogação escopada por dono:** `DELETE /api/auth/sessions/{session_id}` e `POST /api/auth/sessions/revoke-all` filtram sempre por `user_id == current_user.id` — impossível revogar sessão de outro usuário (BOLA). `revoke-all` exclui a sessão corrente da revogação (`exclude_session_id`), mantendo o dispositivo em uso logado.
3. **Frontend:** header da página ganha "Sair da conta" (logout da sessão atual via `POST /signout`, que também limpa o cookie); cada sessão tem "Encerrar" (a atual faz logout completo); "Encerrar outras" usa `revoke-all`. User-agent é parseado no cliente (`lib/device-info.ts`) apenas para exibição — detecção best-effort com fallback genérico.

**Alternatives considered:**
- Revogar todas as sessões incluindo a atual em `revoke-all`. Rejeitado: derruba o dispositivo que disparou a ação; logout do dispositivo atual já tem fluxo dedicado.
- Determinar a sessão atual no frontend comparando `localStorage`/fingerprint. Rejeitado: frágil e inseguro; o servidor é a fonte da verdade do token.
- Endpoint único `DELETE /sessions` com body. Rejeitado: convenção REST por recurso facilita cache, testes e semântica de 404.

**Consequences:**
- ✅ Usuário audita e encerra sessões individualmente; "Sair de todas" finalmente faz o que diz.
- ✅ Sem migração de banco: reutiliza a tabela `sessions` e o padrão de token já hasheado (DEC de sessões em digest).
- ⚠️ Respostas antigas em cache do peek (`GET /api/auth/sessions`, TTL 15s) podem não ter `current` — o frontend trata como `false` (campo opcional).

---

## DEC-064 — Sprint 1 da Auditoria 2026-10: OAuth email_verified, export sem preview e correções de runtime

**Date:** 2026-10 · **Status:** Accepted

**Context:** a auditoria completa (`docs/audits/2026-10-auditoria-completa.md`) identificou um P0 de account takeover (link automático de conta OAuth por e-mail sem checar verificação do provider), um P0 de exposição (ExportModal renderizava todos os segredos em plaintext), um bug de runtime no CLI (`ci login` com NameError por import faltante) e um provável `MissingGreenletError` no auth por API key (encoberto por testes 100% mockados).

**Decision:**
- `OAuthUserInfo` passa a carregar `email_verified`; o link por e-mail só ocorre quando o provider garante a verificação; novas contas espelham o status real (noreply sintéticos ficam `False`).
- `ExportModal` gera o `.env` apenas em memória no clique de download; nenhum preview em tela.
- `APIKey.user` é eager-carregado com `selectinload` em `get_db_api_key`.
- `import json` movido para o topo de `vault/queries.py`.
- Dockerfile da API: usuário não-root `criptenv` (uid 10001) + `HEALTHCHECK`; 56 PNGs de preview removidos da raiz com bloqueio no `.gitignore`; AGENTS.md/CLAUDE.md sincronizados com o estado real de CI/Docker.

**Consequences:**
- ✅ Vetores P0 fechados com regressões dedicadas (OAuth: 4 testes com stub de provider/DB; export: 3 testes jest; CI session: 3 testes; API key: 3 testes contra SQLite in-memory com modelos reais — primeira suíte não-mockada dessa middleware).
- ⚠️ Contas OAuth existentes criadas com e-mails sintéticos/não verificados mantêm `email_verified=True` retroativo; reavaliar em migração futura se necessário.
- ⚠️ Login OAuth com e-mail não verificado que colida com conta existente agora falha com mensagem acionável (comportamento intencional de segurança).
- ⚠️ O container da API muda de usuário; volumes host com owner root exigirão ajuste de permissão no deploy.

---

## DEC-065 — Sprint 2 da Auditoria 2026-10: Concorrência Real, Tokens em Digest, Lockout 2FA e Observabilidade

**Date:** 2026-10 · **Status:** Accepted

**Context:** a auditoria (`docs/audits/2026-10-auditoria-completa.md`) apontou: race no `expected_version` do vault (lost update silencioso), rotação que não incrementava `secrets_version`, tokens de reset/verificação e tokens OAuth de provider em plaintext, 2FA sem lockout por desafio, rate limit não atômico, ausência total de observabilidade e um cache caseiro no web que duplicava o React Query (que estava declarado e nunca usado).

**Decision:**
- OCC atômico: a versão do vault é reivindicada com `UPDATE ... WHERE secrets_version = <esperado>`; rotação passa pela mesma via e incrementa a versão do ambiente, aceitando `expected_version` opcional (409 no router).
- Bearer tokens de reset/verificação viram digest SHA-256 (`plaintext_token` entregue uma vez); tokens OAuth de provider são cifrados com AES-256-GCM sob `INTEGRATION_CONFIG_SECRET`, com fallback de leitura legada e re-escrita no próximo login.
- 2FA: `failed_attempts` por desafio (limite 5) consome o desafio; o endpoint commita o contador antes do 401 para o rollback do `get_db` não descartar o lockout.
- Rate limit passa a usar `check_and_increment` (INCR único).
- Observabilidade: logging JSON com `request_id` via contextvar + middleware, INFO em produção, Sentry opcional por DSN (soft dependency).
- CLI: prompts ocultos para segredos, export 0600, 401 acionável, piso de iterações PBKDF2.
- Web: React Query como store único de server-state, com `peekCached`/invalidação lendo/escrevendo o mesmo cache e provider no dashboard.

**Consequences:**
- ✅ 23 testes novos na API, 7 no CLI e 3 no web (total: API 615, CLI 201, Web 113).
- ⚠️ Tokens de reset/verificação emitidos antes do deploy param de funcionar (curta duração; reenvio resolve).
- ⚠️ `two_factor_challenges.failed_attempts` exige `alembic upgrade head` (revisão `20261015_0012`).
- ⚠️ O web mantém os call sites existentes usando `peekCached`; migrar para `useQuery`/`useMutation` (chaves por recurso, invalidação direcionada) é follow-up declarado — o cache agora é um só, mas a semântica de invalidação global permanece até lá.
- ⚠️ Com `SENTRY_DSN` unset o comportamento é idêntico ao anterior (sem error tracking); `LOG_FORMAT=text` restaura o formato antigo se necessário.

---

## DEC-066 — Sprint 3 da Auditoria 2026-10: Transações Unificadas, Acessibilidade, `run`/`diff` e Gates de CI

**Date:** 2026-10 · **Status:** Accepted

**Context:** a auditoria apontou fronteiras transacionais inconsistentes (services commitando antes do audit log), ausência de lint Python e de checagem de heads no CI, modais sem acessibilidade, `account/page.tsx` monolítico, e a falta dos comandos de ergonomia `run`/`diff` presentes nos concorrentes.

**Decision:**
- `RotationService`/`IntegrationService` só fazem `flush()`; o commit é do chamador (`get_db` por request, job por unidade no scheduler).
- CI ganha job de lint Python (ruff com `F`+`E9`) e um job que exige exatamente uma head Alembic; `make lint` passa a incluir Python.
- Confirmado que a diretiva `E` não é adotada agora — a config é deliberadamente estreita para não forçar reformatação em massa; ampliar incrementalmente.
- Web adota uma primitiva Radix Dialog compartilhada e os 7 overlays hand-rolled são migrados; a página de conta é decomposta em `_components/`.
- CLI ganha `run` (injeção de env em subprocesso) e `diff` (drift contra o vault, exit 1).
- A suíte obsoleta `testsprite_tests/` é removida e 14 branches mergeadas são limpas.

**Consequences:**
- ✅ A fronteira transacional única garante mutação + audit log atômicos; o comportamento do scheduler foi preservado (testes de commit por unidade continuam verdes).
- ✅ O gate do ruff pagou-se imediatamente: revelou um `UnboundLocalError` que quebrava `integrations connect` em 100% das execuções (F823), agora com teste de regressão que falha sem o fix.
- ✅ `run` mantém a promessa zero-knowledge (nenhum arquivo plaintext em disco); `diff` vira gate de CI com valores sempre mascarados.
- ⚠️ Migrar os modais para Radix muda o DOM (portal) — testes de componente continuaram verdes, mas snapshots/e2e futuros devem considerar o portal.
- ⚠️ Remoção de `testsprite_tests/` e de branches é reversível pelo histórico do git, mas o time deve confirmar que não dependia daquela suíte.
- ⚠️ E2E e Docker Build só bloqueiam merge se forem marcados como required checks no GitHub (configuração de repositório, fora do código).

## DEC-067 — i18n (pt-BR · en · es): next-intl no Web, Catálogo JSON na API e na CLI

**Date:** 2026-09-23 · **Status:** Accepted (piloto web executado e verificado) · **Branch:** `feature/i18n-support` · **Plan:** `plans/i18n-en-es-support.md` (§8.bis)

**Context:** o pedido de feature partia da premissa de que "o projeto está apenas em pt-BR". A auditoria das três aplicações mostrou que a premissa vale para **apenas uma**:

| App | Copy real | Volume | Natureza do trabalho |
|---|---|---|---|
| `apps/web` | **pt-BR** | ~2.500–3.500 strings / 179 arquivos | Extrair pt-BR → traduzir en/es (o que o pedido descreve) |
| `apps/api` | **Inglês** (6 literais pt-BR em 2 arquivos) | ~275 strings | Exportar inglês como base → adicionar pt-BR/es |
| `apps/cli` | **Inglês** (0 acentos em `src/`) | ~520 unidades | Exportar inglês como base → adicionar pt-BR/es |

Descobertas estruturais que condicionam a decisão:
- `apps/web`: **não há `middleware.ts`, mas existe `src/proxy.ts`** (guard de auth, convenção Next 16) que precisará ser **composto**, não substituído. `src/app/layout.tsx` fixa `<html lang="pt-BR">` e metadata pt-BR em escopo de módulo. `src/lib/validators/schemas.ts` tem mensagens Zod em escopo de módulo. 31 arquivos usam `next/link` e 32 usam `next/navigation`.
- `apps/api`: **dois envelopes de erro incompatíveis** (`{"detail": "<str>"}` na maioria, sem código algum; `{"detail": {"code","message"}}` em CI/middleware) e `app/schemas/error.py` **é código morto**. **102 das 120 strings `detail` não têm chave estável** — bloqueador anterior a qualquer catálogo. Não há handler de `RequestValidationError`. Não existe `user.locale` e e-mails de jobs agendados não têm request.
- `apps/cli`: **não existe ponto de estrangulamento** (398 `click.echo` inline em 20 arquivos, 0 `secho`, 0 Rich). Click **cacheia `help`/`short_help` em tempo de declaração**, o que torna `gettext` + `_` de módulo incompatível com `--lang`. 12 prompts `getpass` não passam pelo Click.

**Decision:**

1. **Web — `next-intl` 4.x + segmento `[locale]` + middleware.** Não por preferência, mas por evidência no próprio framework: `vinext/dist/check.js:204` marca `next-intl` como `supported` e `config/next-config.js` o **auto-detecta** a partir de `i18n/request.ts` (descartando `createNextIntlPlugin`, que quebra no vinext). Alternativas rejeitadas: `i18next` (sem integração RSC/App Router e não reconhecido pelo `vinext check`), solução caseira com Context (exigiria reimplementar plurais, interpolação, formatação e negociação de locale), e prefixo apenas por cookie (mata SEO e serve idioma errado no cache do Cloudflare por URL). `localePrefix: "as-needed"` para **preservar as URLs pt-BR já publicadas** (docs indexadas e páginas legais LGPD já linkadas em e-mails/rodapé/signup).
2. **`setRequestLocale(locale)` no layout de locale é obrigatório** e faz parte da decisão: sem ele os Server Components ignoram silenciosamente o segmento de URL e servem o `defaultLocale` — comportamento verificado empiricamente, não documentado pelo vinext.
3. **API — catálogo JSON + `Depends(get_translator)` + `ContextVar`, `gettext` rejeitado.** O corpus é pequeno (~275), **não há plurais reais**, não existe `pyproject.toml` nem CI, e o HTML dos e-mails é f-string (que o `xgettext` não extrai de forma útil). `.mo`/`babel` não se pagam. Fallback **por chave** (não pelo catálogo) para `en`. Reavaliar apenas se houver tradutores externos com fluxo `.po`/Weblate.
4. **CLI — catálogo JSON + módulo `ui.py` novo + subclasse de `Group`/`Command`, `gettext` rejeitado.** O `help` do Click é resolvido em **tempo de renderização** (não no import), senão `--lang` pareceria não funcionar em `--help`. `--lang` entra como `is_eager=True`. Precedência espelha o `resolve_project_id()` já existente: `--lang` → `CRIPTENV_LANG` → config SQLite → `LANGUAGE`/`LC_*`/`LANG` → `en`, com fallback silencioso (um `LANG` inválido nunca derruba a CLI).
5. **Contrato antes de catálogo (Fase B0, bloqueador):** introduzir `code` estável em todas as respostas de erro e manter `message` **byte-idêntico em inglês** durante a migração, para não quebrar as ~178 asserções de teste acopladas. `code` é contrato; `message` é apresentação.
6. **Localização no servidor E no cliente:** a API localiza `message` via `Accept-Language`/`?lang=`, mas **sempre devolve `code`**, para que CLI, GitHub Action e frontend possam localizar por conta própria. A CLI passa a preferir `code` e usa o `message` do servidor apenas como último recurso (hoje `CriptEnvAPIError` imprime o `detail` cru, o que produziria saída bilíngue).
7. **Empacotamento:** nenhuma mudança necessária na CLI — verificado com wheel de teste que `hatchling` com `packages = ["src/criptenv"]` **já inclui** arquivos não-`.py` (o wheel continha `locales/en.json`).

**Alternatives consideradas:**
- `gettext` + `.po`/`.mo` (sugerido no pedido). Rejeitado nos dois lados: sem plurais reais, com f-strings não extraíveis, sem CI para compilar catálogos, e — no caso da CLI — incompatível com `--lang` por causa do cache de `help` do Click.
- `react-i18next`/`i18next`. Rejeitado: exige provider cliente em tudo, o que regrediria o SSR das páginas de marketing conquistado em DEC-055.
- Prefixo de locale `always`. Rejeitado (não descartado): simétrico e melhor para cache, mas emite 307 em todas as URLs pt-BR já publicadas.
- Usar a chave `i18n` do `next.config.ts` (que o vinext suporta). Rejeitado: a detecção está implementada em `server/pages-i18n.js` (Pages Router); para App Router é extensão específica do vinext, menos portável que `[locale]` + `next-intl`.
- Reescrever os schemas Zod como factory `createSchemas(t)` vs. emitir chaves semânticas. **Resolvido no piloto:** adotada a **factory** (`createLoginSchema(t)`), não a chave semântica. Motivo: mantém o contrato de exibição `errors.x.message` intacto nos 5 schemas ainda não migrados, eliminando o risco de vazar chave crua na UI. Reavaliar por schema à medida que cada superfície for migrada.

**Resolvido pelo stakeholder antes da execução do piloto:**
- Prefixo de URL: **`as-needed`** (pt-BR sem prefixo, preservando as URLs já publicadas).
- Escopo do web: **completo** (inclui o site de docs, 40 páginas).
- Páginas legais: **só pt-BR até revisão jurídica** — não traduzir mecanicamente.
- `docs/` Markdown do repositório: **depois**; primeiro o site.

**Achados do piloto (executado e verificado, ver §8.bis do plano):**
1. `transpilePackages` é **obrigatório** para o Jest. `next-intl` publica ESM não transpilado e o `next/jest` deriva a allow-list de transformação de `next.config.transpilePackages`; corrigir via `transformIgnorePatterns` no `jest.config` **não funciona** (o `next/jest` faz append à lista padrão e o Jest une os padrões com `|`, então `/node_modules/` default sempre vence).
2. O helper de teste precisa espelhar a estrutura `{ <namespace>: <conteúdo> }` produzida por `loadMessages` — achatar com spread faz todo `t()` devolver a chave crua, silenciosamente.
3. O redirect de auth precisou preservar o prefixo de locale (`/en/dashboard` → `/en/login`, não `/login`), senão o visitante em inglês caía no login em português.
4. Componentes **async Server Components** (que passam a usar `await getTranslations`) não são renderizáveis por `@testing-library/react` — renderizam como nó vazio. O padrão de teste é chamar o componente e renderizar o elemento resolvido, com `next-intl/server` mockado por um tradutor de catálogo (`src/test/server-intl.ts`).
5. Empacotamento da CLI: confirmado com wheel de teste que `hatchling` já inclui arquivos não-`.py` — nenhuma mudança em `pyproject.toml`.

**Verificação do piloto:** build `vinext` verde; `tsc --noEmit` com **0 erros** nos arquivos tocados (os 394 restantes são pré-existentes); Jest **26/26 suítes e 112/112 testes**; 14 verificações de runtime em `wrangler`/workerd cobrindo `<html lang>`, conteúdo traduzido nos 3 idiomas, metadata por locale, hreflang + canonical, detecção por `Accept-Language`, precedência do cookie `NEXT_LOCALE`, fallback de locale não suportado, canonicalização do prefixo redundante, 404 e guard de auth com e sem prefixo.

**Consequences:**
- ✅ Decisão de ferramentas baseada em comportamento verificado, não em suposição: PoC completo executado e **revertido** (árvore limpa) provando `vinext build` com next-intl (exit 0), `[locale]` + `generateStaticParams`, `generateMetadata` por locale, provider propagando ao cliente, middleware rodando no **workerd** (307), detecção por `Accept-Language`, cookie `NEXT_LOCALE` vencendo o header, e fallback de locale não suportado.
- ⚠️ **Achado não documentado:** sem `setRequestLocale`, o segmento `[locale]` é ignorado silenciosamente por `getTranslations` e tudo cai no `defaultLocale`. Só apareceu com request real.
- ⚠️ **`src/proxy.ts` já existia** com o guard de auth e foi sobrescrito durante o spike (restaurado). O middleware do next-intl precisa ser composto com ele, e o guard precisa operar sobre o pathname **sem prefixo de locale**.
- ⚠️ O `src/app/layout.tsx` atual **não pode permanecer** como layout raiz: fixa `<html lang="pt-BR">` sem acesso a `params`. O layout raiz precisa migrar para `src/app/[locale]/layout.tsx`; `global-error.tsx` fica na raiz (já renderiza documento próprio, DEC-055).
- ⚠️ Risco de bundle no Workers: `NextIntlClientProvider` serializa as mensagens passadas ao cliente; com 3 locales × ~3.000 chaves é preciso fatiar por namespace e rota.
- ⚠️ Esforço estimado de engenharia: **~19–28 dias**, dos quais ~10–14 só na CLI (rewire de 398 echoes, ~200 fragmentos de f-string e 9 tabelas). O volume de **tradução** é paralelo e não é trabalho de engenharia.
- ✅ Fase 0 + Fase A (piloto) **concluídas**: infraestrutura completa, rotas sob `[locale]`, seletor de idioma, login/auth/marketing traduzidos nos 3 idiomas, hreflang e guard de auth ciente de locale — todas verificadas em runtime (§8.bis do plano).
- ⚠️ Todas as rotas saíram como `ƒ Dynamic` no build. Continua entregando HTML server-rendered e indexável (o que DEC-055 protege), mas sob demanda em vez de estático — medir impacto no cache do Cloudflare antes do deploy.

## DEC-068 — i18n da área de docs: chrome trilíngue, conteúdo em fases

**Data**: 2026-10-07 · **Status**: aceita · **Contexto**: continuação da DEC-067 (PR #46)

A área de docs (`(docs)` sob `[locale]`) tem ~36 páginas de referência com
grande volume de prosa técnica. Traduzir tudo de uma vez atrasaria o merge do
PR #46 sem valor proporcional. Decisão de escopo em fases:

1. **Chrome 100% trilíngue (já no PR #46)**: namespace `docs` com sidebar,
   busca (modal + índice pesquisável), TOC ("Nesta página"), breadcrumb,
   navbar e tabs. Novo namespace registrado em `src/i18n/messages.ts`.
2. **Hub + getting-started trilíngues** (docs/page.tsx, quickstart,
   installation, concepts) — primeira superfície de conteúdo.
3. **Referência profunda (CLI/API/segurança/integrações/SDKs/guides)**:
   conteúdo permanece pt-BR por enquanto — mesmo critério das páginas
   legais (DEC-067 §legal). Migração em follow-ups.

**Detalhes técnicos**:
- `doc-sidebar.tsx`: itens agora carregam `titleKey` (+`groupKey` nos
  grupos); labels resolvidos via `useTranslations("docs.sidebar")`.
- `search-modal.tsx`: índice construído a partir do sidebar + extras
  (`docs.searchIndex.*`), tudo resolvido do catálogo — busca funciona nos
  3 idiomas.
- O auditor `check:i18n` valida chaves estáticas; chaves dinâmicas
  (`t(\`sidebar.${...}\`)`) são cobertas pelos testes de runtime, não pelo
  auditor (limitação documentada).
- `doc-toc.tsx`: slugs de heading sanitizados (`[a-z0-9-]`) — corrige
  alerta CodeQL de texto DOM reinterpretado no `href`.

**Notável do merge com a main (contexto)**: main adotou vinext 1.0.1
(PR #47), o que **resolveu o bug de perda de contexto do next-intl no
runtime dev** que bloqueava o E2E (todas as 3 specs agora verdes; CI do
PR #46 100% verde em 56e875d).

## DEC-069 — Cache cifrado na CLI para quedas do servidor

**Data**: 2026-12-29 · **Status**: aceita · **Spec**: `docs/superpowers/specs/2026-12-29-server-outage-resilience-design.md`

Os segredos são lidos no start do app; com o servidor fora, nenhum contêiner sobe. Decisões:

1. **Só liga com `CRIPTENV_CACHE_DIR`.** Mantém a promessa de não gravar nada com chave de API e deixa CI de fora sem precisar detectá-la.
2. **A chave do cache depende da senha do cofre e da credencial.** Só com a senha, o cache derrubaria a regra de duas coisas para ler.
3. **72 h e falha fechada em todos os ambientes.** Decidir pelo nome `production` deixaria `prod` e `live` sem proteção.
4. **Recusa nunca cai no cache.** Só falta de resposta e `5xx`. Por isso a API passou a responder `503`, e não `401`, quando não consegue verificar a chave.

**Consequência aceita:** segredo revogado ou rotacionado segue utilizável no host até o contato com o servidor ou o fim do prazo.
