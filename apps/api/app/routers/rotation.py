"""Rotation Router for M3.5 Secret Alerts

Endpoints for secret rotation, expiration management, and rotation status.

GRASP Patterns:
- Controller: Thin router delegating to RotationService
- Protected Variations: Auth via get_current_user dependency
- Information Expert: RotationService handles business logic
"""

from uuid import UUID
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, HTTPException, status, Request, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.services import secret_versions
from app.services.environment_inheritance import is_gone
from app.services.rotation_service import RotationService
from app.services.project_service import ProjectService
from app.services.audit_service import AuditService
from app.strategies.exceptions import RotationNotDue, VaultConflict
from app.schemas.secret_expiration import (
    ExpirationCreate, ExpirationUpdate, ExpirationResponse,
    ExpirationListResponse, RotationRequest, RotationResponse,
    RotationStatus, RotationHistoryResponse,
    SecretVersionBlob, SecretVersionItem, SecretVersionListResponse,
)
from app.middleware.auth import get_current_user
from app.middleware.ci_auth import (
    CI_SESSION_PREFIX, require_ci_session_environment, require_ci_session_scope, validate_ci_session,
)
from app.middleware.rate_limit import get_client_ip
from app.models.user import User
from app.models.environment import Environment
from app.routers.vault import _extract_bearer_token, _get_environment_or_404, _resolve_current_user
from app.services.environment_access import credential_reaches, hidden_ids, sees_restricted


router = APIRouter(
    prefix="/api/v1/projects/{project_id}/environments/{environment_id}/secrets",
    tags=["Rotation"]
)

expiring_router = APIRouter(
    prefix="/api/v1/projects/{project_id}/secrets",
    tags=["Rotation"]
)


def _load_expiration_fields(e):
    """Force-load expiration fields to avoid async lazy-loading."""
    _ = e.id, e.secret_key, e.expires_at, e.rotation_policy
    _ = e.notify_days_before, e.last_notified_at, e.rotated_at
    _ = e.created_at, e.updated_at, e.project_id, e.environment_id
    return e


async def _check_access(
    user: User, 
    project_id: UUID, 
    environment_id: UUID,
    project_service: ProjectService, 
    db: AsyncSession,
    required_role: str | None = None
):
    """Verify the user can access this project *and* this environment.

    Checking only the project is not enough: every route carries both ids, and an
    admin of project A could otherwise pass an environment id belonging to project
    B, creating cross-project expiration records that feed the alert scheduler.
    """
    member = await project_service.check_user_access(user.id, project_id, required_role)
    if not member:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found or insufficient permissions"
        )

    result = await db.execute(
        select(Environment).where(
            Environment.id == environment_id,
            Environment.project_id == project_id,
        )
    )
    environment = result.scalar_one_or_none()
    if (
        is_gone(environment)  # archived, or an expired child
        # For anyone but the owner and admins a restricted environment does not exist.
        or (environment.restricted and not sees_restricted(member.role))
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Environment not found",
        )


async def _ci_session(request: Request, project_id: UUID, scope: str) -> dict | None:
    """The CI session behind the request, with the scope it needs; None when a person is calling."""
    token = _extract_bearer_token(request)
    if not token or not token.startswith(CI_SESSION_PREFIX):
        return None
    session = await validate_ci_session(token, project_id)
    require_ci_session_scope(session, scope)
    return session


@router.post("/{secret_key:path}/rotate", response_model=RotationResponse)
async def rotate_secret(
    project_id: UUID,
    environment_id: UUID,
    secret_key: str,
    request: Request,
    payload: RotationRequest,
    db: AsyncSession = Depends(get_db)
):
    """Rotate a secret with a new encrypted value.
    
    Creates a new version of the secret, marks old as rotated,
    and logs the rotation to audit. An admin; or a CI session with
    write:secrets, and then only a secret whose auto-rotation is due.
    """
    project_service = ProjectService(db)
    rotation_service = RotationService(db)
    audit_service = AuditService(db)

    ci_session = await _ci_session(request, project_id, "write:secrets")
    if ci_session:
        current_user = None
        environment = await _get_environment_or_404(db, project_id, environment_id)
        require_ci_session_environment(ci_session, environment.name, restricted=environment.restricted)
        # Same as a push: the token alone, without the vault password, must not be able to replace a value.
        project = await project_service.get_project(project_id)
        if not project:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
        if project_service.has_vault_config(project) and not project_service.verify_vault_proof(project, payload.vault_proof):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid vault password")
    else:
        current_user = await _resolve_current_user(request, db)
        await _check_access(current_user, project_id, environment_id, project_service, db, "admin")

    try:
        rotation, new_version = await rotation_service.rotate_secret(
            project_id=project_id,
            environment_id=environment_id,
            secret_key=secret_key,
            payload=payload,
            user_id=current_user.id if current_user else None,
            only_if_due=ci_session is not None,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except RotationNotDue as e:
        raise HTTPException(status_code=e.status_code, detail={"code": "ROTATION_NOT_DUE", "message": e.detail})
    except VaultConflict as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "VERSION_CONFLICT",
                "message": "Vault was modified concurrently; pull the latest version and retry.",
                "current_version": e.current_version,
                "expected_version": e.expected_version,
            },
        )

    await audit_service.log(
        action="secret.rotated",
        resource_type="vault",
        resource_id=environment_id,
        user_id=current_user.id if current_user else None,
        project_id=project_id,
        metadata={
            "secret_key": secret_key, 
            "new_version": new_version,
            "previous_version": rotation.previous_version,
            "auth_type": "ci_session" if ci_session else "session",
            "ci_session_id": ci_session.get("session_id") if ci_session else None,
            "ci_token_id": ci_session.get("ci_token_id") if ci_session else None,
        },
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("User-Agent")
    )

    # get_db commits only after the response is sent, and the client reads the new value right away.
    await db.commit()
    return RotationResponse(
        rotation_id=rotation.id,
        secret_key=secret_key,
        rotated_at=rotation.rotated_at,
        new_version=new_version,
        previous_version=rotation.previous_version
    )


@router.post("/{secret_key}/expiration", response_model=ExpirationResponse, status_code=status.HTTP_201_CREATED)
async def set_expiration(
    project_id: UUID,
    environment_id: UUID,
    secret_key: str,
    request: Request,
    payload: ExpirationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Configure expiration for a secret.
    
    If expiration already exists, updates it. Otherwise creates new.
    """
    project_service = ProjectService(db)
    rotation_service = RotationService(db)
    audit_service = AuditService(db)

    await _check_access(current_user, project_id, environment_id, project_service, db, "admin")

    # Nobody would ever be told about it: a typo, or a secret inherited from another environment.
    if not await rotation_service.secret_exists(environment_id, secret_key):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This environment has no secret with that name")

    # Check if expiration already exists
    existing = await rotation_service.get_expiration(project_id, environment_id, secret_key)
    
    if existing:
        # Update existing
        update_payload = ExpirationUpdate(
            expires_at=payload.expires_at,
            rotation_policy=payload.rotation_policy,
            notify_days_before=payload.notify_days_before
        )
        expiration = await rotation_service.update_expiration(
            project_id, environment_id, secret_key, update_payload
        )
    else:
        # Override secret_key from path (user provides in body but we use path)
        create_values = {
            "secret_key": secret_key,
            "expires_at": payload.expires_at,
            "rotation_policy": payload.rotation_policy,
        }
        # Preserve omission so the service can snapshot the current project default.
        if "notify_days_before" in payload.model_fields_set:
            create_values["notify_days_before"] = payload.notify_days_before
        create_payload = ExpirationCreate(
            **create_values
        )
        expiration = await rotation_service.create_expiration(
            project_id, environment_id, create_payload
        )

    await audit_service.log(
        action="expiration.set",
        resource_type="vault",
        resource_id=environment_id,
        user_id=current_user.id,
        project_id=project_id,
        metadata={
            "secret_key": secret_key, 
            "expires_at": str(expiration.expires_at),
            "policy": expiration.rotation_policy
        },
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("User-Agent")
    )

    # Force-load fields to avoid lazy loading issues
    _load_expiration_fields(expiration)

    return ExpirationResponse(
        id=expiration.id,
        secret_key=expiration.secret_key,
        expires_at=expiration.expires_at,
        rotation_policy=expiration.rotation_policy,
        notify_days_before=expiration.notify_days_before,
        rotation_days=expiration.rotation_days,
        last_notified_at=expiration.last_notified_at,
        rotated_at=expiration.rotated_at,
        created_at=expiration.created_at,
        updated_at=expiration.updated_at,
        project_id=expiration.project_id,
        environment_id=expiration.environment_id,
        is_expired=expiration.is_expired,
        days_until_expiration=expiration.days_until_expiration
    )


@router.get("/{secret_key}/rotation", response_model=RotationStatus)
async def get_rotation_status(
    project_id: UUID,
    environment_id: UUID,
    secret_key: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get rotation status for a secret.
    
    Returns current version, expiration info, and rotation policy.
    """
    project_service = ProjectService(db)
    rotation_service = RotationService(db)

    await _check_access(current_user, project_id, environment_id, project_service, db)

    status_data = await rotation_service.get_rotation_status(
        project_id, environment_id, secret_key
    )

    if not status_data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="Secret not found or no expiration configured"
        )

    return status_data


@expiring_router.get("/expiring", response_model=ExpirationListResponse)
async def list_expiring_secrets(
    project_id: UUID,
    request: Request,
    days: int = Query(default=30, ge=1, le=365, description="Days to look ahead"),
    include_expired: bool = Query(default=False, description="Include already expired secrets"),
    db: AsyncSession = Depends(get_db)
):
    """List secrets expiring within N days.
    
    Returns all secrets in the project that will expire within
    the specified number of days, ordered by expiration date. A CI session
    with read:secrets gets those of the environments it reaches.
    """
    project_service = ProjectService(db)
    rotation_service = RotationService(db)

    ci_session = await _ci_session(request, project_id, "read:secrets")
    if ci_session:
        environments = await db.scalars(select(Environment).where(Environment.project_id == project_id))
        hidden = {e.id for e in environments if not credential_reaches(e, ci_session.get("environment_scope"))}
    else:
        current_user = await _resolve_current_user(request, db)
        member = await project_service.check_user_access(current_user.id, project_id)
        if not member:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found"
            )
        hidden = await hidden_ids(db, project_id, member.role)

    # Get all expirations for project
    expirations, total = await rotation_service.list_expirations(
        project_id=project_id,
        include_expired=include_expired
    )

    # Filter by days
    cutoff = datetime.now(timezone.utc) + timedelta(days=days)
    now = datetime.now(timezone.utc)
    filtered = [
        e for e in expirations
        if e.environment_id not in hidden and e.expires_at <= cutoff and (include_expired or e.expires_at >= now)
    ]

    # Force-load fields
    for e in filtered:
        _load_expiration_fields(e)

    items = [
        ExpirationResponse(
            id=e.id,
            secret_key=e.secret_key,
            expires_at=e.expires_at,
            rotation_policy=e.rotation_policy,
            notify_days_before=e.notify_days_before,
            rotation_days=e.rotation_days,
            last_notified_at=e.last_notified_at,
            rotated_at=e.rotated_at,
            created_at=e.created_at,
            updated_at=e.updated_at,
            project_id=e.project_id,
            environment_id=e.environment_id,
            is_expired=e.is_expired,
            days_until_expiration=e.days_until_expiration
        )
        for e in sorted(filtered, key=lambda x: x.expires_at)
    ]

    return ExpirationListResponse(items=items, total=len(items))


@router.get("/{secret_key}/rotation/history", response_model=RotationHistoryResponse)
async def get_rotation_history(
    project_id: UUID,
    environment_id: UUID,
    secret_key: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get rotation history for a secret.
    
    Returns list of all rotation events for this secret,
    ordered by most recent first.
    """
    project_service = ProjectService(db)
    rotation_service = RotationService(db)

    await _check_access(current_user, project_id, environment_id, project_service, db)

    history = await rotation_service.get_rotation_history(
        project_id, environment_id, secret_key
    )

    return RotationHistoryResponse(items=history, total=len(history))


@router.get("/{secret_key}/versions", response_model=SecretVersionListResponse)
async def list_secret_versions(
    project_id: UUID,
    environment_id: UUID,
    secret_key: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Previous values of a secret: when each was replaced and by whom. No value, not even encrypted."""
    await _check_access(current_user, project_id, environment_id, ProjectService(db), db)
    versions = await secret_versions.list_versions(db, environment_id, secret_key)
    return SecretVersionListResponse(
        items=[
            SecretVersionItem(id=v.id, version=v.version, replaced_at=v.replaced_at, replaced_by_name=name)
            for v, name in versions
        ],
        keep=secret_versions.KEEP,
    )


@router.get("/{secret_key}/versions/{version_id}", response_model=SecretVersionBlob)
async def read_secret_version(
    project_id: UUID,
    environment_id: UUID,
    secret_key: str,
    version_id: UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """One previous value, encrypted. Handing it out is recorded, like a vault pull."""
    await _check_access(current_user, project_id, environment_id, ProjectService(db), db)
    version = await secret_versions.get_version(db, environment_id, secret_key, version_id)
    if version is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Version not found")
    environment = await db.get(Environment, environment_id)

    await AuditService(db).log(
        action="secret.version_read",
        resource_type="secret",
        resource_id=environment_id,
        user_id=current_user.id,
        project_id=project_id,
        metadata={
            "auth_type": "session", "environment_name": environment.name,
            "secret_key": secret_key, "version": version.version,
        },
        ip_address=get_client_ip(request, settings.trusted_proxies_set),
        user_agent=(request.headers.get("User-Agent") or "")[:512] or None,
    )
    body = SecretVersionBlob(
        id=version.id, version=version.version, replaced_at=version.replaced_at,
        iv=version.iv, ciphertext=version.ciphertext, auth_tag=version.auth_tag,
    )
    # get_db commits only after the response is sent: the record must exist before the value leaves.
    await db.commit()
    return body


@router.delete("/{secret_key}/expiration")
async def delete_expiration(
    project_id: UUID,
    environment_id: UUID,
    secret_key: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Delete expiration configuration for a secret.
    
    This removes the expiration tracking but does not affect
    the secret itself.
    """
    project_service = ProjectService(db)
    rotation_service = RotationService(db)
    audit_service = AuditService(db)

    await _check_access(current_user, project_id, environment_id, project_service, db, "admin")

    deleted = await rotation_service.delete_expiration(
        project_id, environment_id, secret_key
    )

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Expiration not found"
        )

    await audit_service.log(
        action="expiration.deleted",
        resource_type="vault",
        resource_id=environment_id,
        user_id=current_user.id,
        project_id=project_id,
        metadata={"secret_key": secret_key},
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("User-Agent")
    )

    return {"message": "Expiration deleted", "secret_key": secret_key}
