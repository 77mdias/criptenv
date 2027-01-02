# Database — CriptEnv

## Overview

CriptEnv uses PostgreSQL as its primary database with SQLAlchemy async for ORM operations.

---

## Technology Stack

| Component | Technology | Version |
|-----------|------------|---------|
| **Database** | PostgreSQL | 15 in VPS Compose |
| **ORM** | SQLAlchemy (async) | 2.0+ |
| **Driver** | asyncpg | 0.30+ |
| **Connection Pool** | asyncpg built-in | — |
| **Migrations** | Alembic | 1.18+ |

---

## Connection Configuration

**Connection URL format:**

```python
# App and Alembic input
DATABASE_URL=postgresql://user:password@host:5432/db

# SQLAlchemy async runtime form (derived by Settings.async_database_url)
postgresql+asyncpg://user:password@host:5432/db
```

**Pool settings (in `apps/api/app/database.py`):**
- Pool size: 2
- Max overflow: 5 by application default; VPS example overrides to 2
- Prepared statements: disabled (compatibility with pgbouncer)

**Note:** `Settings.async_database_url` converts `postgresql://` to `postgresql+asyncpg://` and strips Prisma-only query params such as `pgbouncer` and `schema`.

---

## Models

### User

**File:** `apps/api/app/models/user.py`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | Primary key |
| email | String(255) | Unique, not null |
| password_hash | String(255) | Not null |
| created_at | DateTime | Server default |
| updated_at | DateTime | On update |

### Project

**File:** `apps/api/app/models/project.py`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | Primary key |
| name | String(255) | Not null |
| user_id | UUID | Foreign key → users.id |
| created_at | DateTime | Server default |
| updated_at | DateTime | On update |

### Environment

**File:** `apps/api/app/models/environment.py`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | Primary key |
| name | String(255) | Not null |
| project_id | UUID | Foreign key → projects.id |
| restricted | Boolean | Not null, default false; only the owner and admins reach it |
| created_at | DateTime | Server default |
| updated_at | DateTime | On update |

### VaultBlob

**File:** `apps/api/app/models/vault.py`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | Primary key |
| project_id | UUID | Foreign key → projects.id |
| environment_id | UUID | Foreign key → environments.id |
| key_id | String(255) | Not null (encrypted key name) |
| encrypted_value | Text | Not null (base64 encoded blob) |
| version | Integer | Default 1 |
| created_at | DateTime | Server default |
| updated_at | DateTime | On update |

### Member (includes CI tokens)

**File:** `apps/api/app/models/member.py`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | Primary key |
| user_id | UUID | Foreign key → users.id |
| project_id | UUID | Foreign key → projects.id |
| role | String(50) | Not null (owner, admin, member, viewer) |
| created_at | DateTime | Server default |

### CIToken (within Member)

**File:** `apps/api/app/models/member.py`

| Column | Type | Constraints |
|--------|------|-------------|
| token_hash | String(255) | Unique, not null |
| prefix | String(10) | Not null (starts with `ci_`) |
| name | String(255) | Not null |
| expires_at | DateTime | Nullable |
| last_used_at | DateTime | Nullable |
| created_at | DateTime | Server default |

### CISession (Phase 3)

**File:** `apps/api/app/models/member.py`

Temporary CI sessions are created by `POST /api/v1/auth/ci-login` after a valid `ci_` token is presented. Only the hash of the temporary `ci_s_` token is stored.

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | Primary key |
| token_hash | String(255) | Unique, indexed, not null |
| ci_token_id | UUID | Foreign key → ci_tokens.id |
| project_id | UUID | Foreign key → projects.id, indexed |
| scopes | JSON | Defaults to `["read:secrets"]` |
| environment_scope | String(255) | Nullable; null means all environments that are not restricted |
| expires_at | DateTime | Indexed, not null |
| created_at | DateTime | Server default |
| last_used_at | DateTime | Nullable |

#### Migration: `ci_sessions`

Tracked by Alembic revision `20260503_0001_create_ci_sessions.py`. Apply with:

```bash
make db-upgrade
```

### Invite

**File:** `apps/api/app/models/member.py`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | Primary key |
| project_id | UUID | Foreign key → projects.id |
| email | String(255) | Not null |
| role | String(50) | Not null |
| token | String(255) | Unique, not null |
| expires_at | DateTime | Not null |
| created_at | DateTime | Server default |

### AuditLog

**File:** `apps/api/app/models/audit.py`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | Primary key |
| project_id | UUID | Foreign key → projects.id, indexed |
| user_id | UUID | Foreign key → users.id, nullable |
| action | String(50) | Not null |
| resource_type | String(50) | Not null |
| resource_id | UUID | Nullable |
| metadata | JSONB | Nullable |
| ip_address | String(45) | Nullable |
| created_at | DateTime | Server default, indexed |

### SecretExpiration (Phase 3)

**File:** `apps/api/app/models/secret_expiration.py`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | Primary key |
| project_id | UUID | Foreign key → projects.id, indexed |
| environment_id | UUID | Foreign key → environments.id, indexed |
| secret_key | String(255) | Not null |
| expires_at | DateTime | Not null |
| rotation_policy | String(20) | Default 'manual' |
| notify_days_before | Integer | Default 7 |
| rotation_days | Integer | Nullable; policy `auto` only: days each new value lasts |
| last_notified_at | DateTime | Nullable |
| rotated_at | DateTime | Nullable |
| created_at | DateTime | Server default |

---

## Schema Diagram

```mermaid
erDiagram
    USER ||--o{ PROJECT : owns
    USER ||--o{ MEMBER : "is member of"
    PROJECT ||--o{ MEMBER : has
    PROJECT ||--o{ ENVIRONMENT : has
    PROJECT ||--o{ AUDIT_LOG : generates
    PROJECT ||--o{ VAULT_BLOB : stores
    PROJECT ||--o{ INVITE : has
    PROJECT ||--o{ SECRET_EXPIRATION : tracks
    ENVIRONMENT ||--o{ VAULT_BLOB : contains
    ENVIRONMENT ||--o{ SECRET_EXPIRATION : tracks
    USER ||--o{ AUDIT_LOG : performs

    USER {
        uuid id PK
        string email UK
        string password_hash
        datetime created_at
        datetime updated_at
    }

    PROJECT {
        uuid id PK
        string name
        uuid user_id FK
        datetime created_at
        datetime updated_at
    }

    ENVIRONMENT {
        uuid id PK
        string name
        uuid project_id FK
        datetime created_at
        datetime updated_at
    }

    VAULT_BLOB {
        uuid id PK
        uuid project_id FK
        uuid environment_id FK
        string key_id
        text encrypted_value
        int version
        datetime created_at
        datetime updated_at
    }

    MEMBER {
        uuid id PK
        uuid user_id FK
        uuid project_id FK
        string role
        datetime created_at
    }

    AUDIT_LOG {
        uuid id PK
        uuid project_id FK
        uuid user_id FK
        string action
        string resource_type
        uuid resource_id
        json metadata
        string ip_address
        datetime created_at
    }

    SECRET_EXPIRATION {
        uuid id PK
        uuid project_id FK
        uuid environment_id FK
        string secret_key
        datetime expires_at
        string rotation_policy
        int notify_days_before
        int rotation_days
        datetime last_notified_at
        datetime rotated_at
        datetime created_at
    }
```

---

## Database Operations

### Migrations

Alembic is configured in `apps/api/alembic.ini` with async SQLAlchemy support in `apps/api/migrations/env.py`.

```bash
make db-upgrade                 # Apply migrations to head
make db-migrate                 # Alias for db-upgrade
make db-current                 # Show current revision
make db-history                 # Show migration history
make db-downgrade REV=-1        # Downgrade one revision by default
make db-revision MSG="message"  # Create autogenerate revision
```

### Migration Pattern

For schema changes:

1. Make schema changes in models
2. Run `make db-revision MSG="describe change"`
3. Review the generated file in `apps/api/migrations/versions/`
4. Run `make db-upgrade`

---

## Query Patterns

### Async Session Usage

```python
# Always use dependency injection
async def get_db():
    async with async_session() as session:
        yield session

# Router usage
@router.post("/projects")
async def create_project(db: AsyncSession = Depends(get_db)):
    project = Project(name="My Project", user_id=user.id)
    db.add(project)
    await db.commit()
    await db.refresh(project)
    return project
```

### Transaction Handling

The `get_db()` dependency handles commit/rollback automatically:
- Success: auto-commit
- Exception: auto-rollback

```python
# This is handled automatically:
async with get_db() as db:
    try:
        db.add(project)
        await db.commit()  # auto on success exit
    except:
        await db.rollback()  # auto on exception
```

---

## Common Operations

### Insert

```python
project = Project(name="New Project", user_id=user.id)
db.add(project)
await db.flush()  # Get ID without commit
await db.commit()
```

### Select with Join

```python
from sqlalchemy import select
from sqlalchemy.orm import joinedload

stmt = select(Project).options(joinedload(Project.environments)).where(Project.user_id == user.id)
result = await db.execute(stmt)
projects = result.scalars().unique().all()
```

### Update

```python
project.name = "Updated Name"
await db.commit()
```

### Delete (Soft)

```python
# Soft delete pattern (if implemented)
project.deleted_at = datetime.utcnow()
await db.commit()
```

### Pagination

```python
from sqlalchemy import select, func

# Count
count_stmt = select(func.count()).select_from(Project).where(Project.user_id == user.id)
total = await db.scalar(count_stmt)

# Paginated query
stmt = select(Project).where(Project.user_id == user.id).offset(offset).limit(limit)
result = await db.execute(stmt)
```

---

## Audit Logging

All significant operations create audit log entries:

```python
await AuditService.log(
    db=db,
    project_id=project.id,
    user_id=user.id,
    action="project.create",
    resource_type="project",
    resource_id=project.id,
    metadata={"name": project.name},
    ip_address=request.client.host if request else None
)
```

---

## Testing

Tests use a separate test database or temporary directories with SQLite for CLI tests. API tests use pytest fixtures with proper cleanup.

---

**Document Version**: 1.1
**Last Updated**: 2026-09-18
