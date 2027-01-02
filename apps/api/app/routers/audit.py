from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID

from app.services.environment_access import hidden_ids
from datetime import datetime
from typing import Literal, Optional

from app.database import get_db
from app.services.plan_limits import PlanLimits
from app.services.project_service import ProjectService
from app.services.audit_service import AuditService, to_audit_response
from app.schemas.audit import AuditLogListResponse
from app.middleware.api_key_auth import require_api_key_project, require_api_key_scope
from app.middleware.auth import AuthContext, get_current_auth_context
from app.services.environment_access import hidden_ids_for_credential

router = APIRouter(prefix="/api/v1/projects/{project_id}/audit", tags=["Audit"])


@router.get("", response_model=AuditLogListResponse)
async def list_audit_logs(
    project_id: str,
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=100),
    action: Optional[str] = None,
    resource_type: Optional[str] = None,
    auth_type: Optional[Literal["session", "api_key", "ci_session"]] = None,
    actor_id: Optional[UUID] = None,
    from_: Optional[datetime] = Query(None, alias="from"),
    to: Optional[datetime] = None,
    auth_context: AuthContext = Depends(get_current_auth_context),
    db: AsyncSession = Depends(get_db)
):
    project_service = ProjectService(db)
    audit_service = AuditService(db)

    try:
        project_uuid = UUID(project_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid project ID"
        )

    api_key = auth_context.api_key if auth_context.auth_type == "api_key" else None
    if api_key is not None:
        require_api_key_project(api_key, project_uuid)
        require_api_key_scope(api_key, "read:audit")
        if api_key.environment_scope:
            # The history is project-wide; a key limited to one environment never reads it.
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="read:audit requires a key for every environment",
            )

    # A key acts as whoever created it: their current role decides, like a session.
    member = await project_service.check_user_access(auth_context.user.id, project_uuid)
    if not member:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found"
        )

    hidden = await hidden_ids(db, project_uuid, member.role)
    if api_key is not None:
        # A key for every environment still does not reach a restricted one.
        hidden |= await hidden_ids_for_credential(db, project_uuid, None)

    logs, total = await audit_service.get_project_logs(
        project_id=project_uuid,
        page=page,
        per_page=per_page,
        action=action,
        resource_type=resource_type,
        since=await PlanLimits(db).audit_since(project_uuid),
        hidden_resource_ids=hidden,
        auth_type=auth_type,
        actor_id=actor_id,
        period=(from_, to),
    )

    actors = await audit_service.get_actors({log.user_id for log in logs if log.user_id})

    return AuditLogListResponse(
        logs=[to_audit_response(log, actors) for log in logs],
        total=total,
        page=page,
        per_page=per_page
    )
