# Backlog — CriptEnv

## Overview

Planned and future features organized by priority.

---

## High Priority

### Phase 3 Closure

#### Railway Integration

- [ ] **RailwayProvider**
  - Implement `RailwayProvider` strategy following RenderProvider pattern
  - push_secrets/pull_secrets/validate_connection
  - Files: `apps/api/app/strategies/integrations/railway.py`
  - Status: Not started

#### Project Alert Follow-ups

- [x] **Production migration rollout**
  - `20260918_0010_create_alert_deliveries.py` is applied: production runs migrations up to `20261110_0021`, which come after it in the same chain.

- [x] **Alert E2E fixture/provider validation**
  - `cypress/e2e/project-alert-settings.cy.ts` passes in the full E2E run (2026-11-11, 24/24) and in CI.

- [ ] **Production alert operations validation**
  - The web part is done (settings card, per-secret deadline and notice, bell, dashboard attention card). What is missing is one real delivery in production: set a short deadline on a test secret, wait for the hourly `scheduler` job, and check the bell, the e-mail (Resend) and the webhook.
  - Status: Pending, needs access to production (the owner's account and the VPS logs)

#### VPS Operations Baseline

- [ ] **Operational runbook and monitoring**
  - PostgreSQL backups and restore procedure: done on 2026-12-29. Encrypted daily backup with a copy in another provider, and a real backup restored and compared with the live server (`deploy/vps/drill-restore.sh`, to repeat every quarter)
  - External monitor on `/health/ready`: done on 2026-12-29
  - Firewall, OS patching and Docker log rotation
  - Status: Partially done

---

## Medium Priority

### GitHub Action Polish

- [ ] **Publish to GitHub Marketplace**
  - Complete README with usage examples
  - Add version tags
  - Submit for review
  - Files: `packages/github-action/README.md`
  - Status: Not started

- [ ] **E2E Tests**
  - Integration tests with real GitHub repository
  - Test against public and private repos
  - Status: Not started

### Webhook Enhancements

- [ ] **Additional Email Provider Options**
  - Add SMTP or another provider only if required beyond the implemented Resend adapter.
  - Status: Not started

- [ ] **Slack Integration**
  - Slack webhook notifications
  - Interactive "Rotate Now" button
  - Status: Not started

### Documentation

- [ ] **Integration Guides**
  - Vercel setup guide
  - Railway setup guide
  - GitHub Actions tutorial
  - Files: `docs/technical/integration-guides/`
  - Status: Not started

- [ ] **Public API Documentation**
  - API usage examples
  - Rate limit documentation
  - Files: `docs/technical/api-reference/`
  - Status: Partial (OpenAPI docs exist)

---

## Low Priority

### Phase 3 Features

- [x] **Auto-Rotation Policy**
  - Automatically rotate secrets on schedule (`criptenv ci rotate`)
  - Configurable rotation interval per secret
  - Preserve rotation history
  - Status: Done

- [ ] **Secret Versioning History**
  - Store previous secret values
  - View/restore old values
  - Diff view between versions
  - Status: Not started

- [ ] **Docker Integration**
  - Docker Compose plugin
  - Inject secrets at container startup
  - Status: Not started

- [ ] **Kubernetes Operator**
  - Kubernetes operator for secret injection
  - Helm chart for deployment
  - Status: Not started

- [ ] **Terraform Provider**
  - Terraform provider for CriptEnv
  - Manage secrets via Infrastructure as Code
  - Status: Not started

### Phase 4: Enterprise

- [ ] **SSO/SAML**
  - Okta integration
  - Azure AD integration
  - Google Workspace integration
  - Status: Planned

- [ ] **SCIM Provisioning**
  - Automated user provisioning
  - Directory sync
  - Status: Planned

- [ ] **SIEM Export**
  - Splunk integration
  - Datadog integration
  - Elastic integration
  - Status: Planned

- [ ] **Self-Hosted Option**
  - Docker Compose distribution
  - Kubernetes Helm chart
  - One-click deployment
  - Status: Planned

- [ ] **Secret Policies**
  - Enforce rotation schedules
  - Naming conventions
  - Complexity requirements
  - Status: Planned

- [ ] **Audit Archive**
  - Long-term audit storage
  - Search and export
  - Compliance reports
  - Status: Planned

---

## Future Ideas

### User Experience

- [ ] **Secret Templates**
  - Predefined templates for common services (AWS, Stripe, etc.)
  - One-click setup for new projects

- [ ] **Command Palette**
  - `Cmd+K` quick actions
  - Fuzzy search for secrets

- [ ] **Mobile App**
  - Native mobile for viewing secrets
  - Push notifications for alerts

### Developer Experience

- [ ] **VSCode Extension**
  - Inline secret viewing
  - `.env` file auto-completion

- [ ] **GitHub Bot**
  - Auto-detect exposed secrets in PRs
  - Suggest rotation

- [ ] **CLI Plugin System**
  - Extensible CLI commands
  - Community plugins

### Analytics & Insights

- [ ] **Usage Analytics**
  - Secrets accessed per day
  - Popular integrations
  - Team activity

- [ ] **Security Score**
  - Score based on secret age, rotation frequency
  - Recommendations for improvement

---

## Feature Requests (Not Started)

### From User Research

- [ ] **Bulk Operations**
  - Select multiple secrets
  - Bulk rotate, delete, export

- [ ] **Folders/Groups**
  - Organize secrets by category
  - Nested hierarchy

- [ ] **Secret Dependencies**
  - Define dependencies between secrets
  - Auto-inject dependent services

### Technical Improvements

- [ ] **Offline Mode (CLI)**
  - Full offline vault access
  - Sync when connection restored

- [ ] **Merge Tool**
  - Visual merge for conflicting secrets
  - Three-way diff

- [ ] **Audit Export**
  - Export audit logs as CSV/JSON
  - Scheduled export to S3

---

## Ideas (Unvalidated)

These are ideas that have been discussed but not validated with users:

- [ ] **Secret Sharing Links**
  - Time-limited share links for secrets
  - View-only access without account

- [ ] **Secret Gifting**
  - Gift premium features

- [ ] **Secret Auctions**
  - (Completely unvalidated)

---

## Dependency Map

```
Phase 3 (CI/CD) — Core implemented; closure work pending
├── M3.1: GitHub Action ✅ (publishing pending)
├── M3.2: Cloud Integrations
│   ├── Vercel ✅
│   ├── Render ✅
│   └── Railway ──► Next pending task
├── M3.3: CI Tokens ✅
├── M3.4: Public API ✅
├── M3.5: Secret Alerts
│   ├── ExpirationBadge ✅
│   ├── Project alert settings ✅ (E2E/provider validation pending)
│   ├── Production migration/ops ──► validation pending
│   └── Rotation modal ──► P1 pending
├── M3.6: APScheduler ✅
├── M3.7: OAuth ✅
├── Integration Config Encryption ✅
└── VPS operations baseline ──► pending

Phase 4 (Enterprise)
├── SSO/SAML ──► Depends on user research validation
├── SCIM ──► Depends on SSO
└── Self-hosted ──► Depends on Docker/K8s expertise
```

---

**Document Version**: 1.1  
**Last Updated**: 2026-05-03
