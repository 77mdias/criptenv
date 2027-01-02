from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer, APIKeyHeader
from fastapi.openapi.utils import get_openapi
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import time
import logging

from app.config import settings
from app.database import close_db
from app.routers import (
    auth_router,
    oauth_router,
    projects_router,
    environments_router,
    vault_router,
    members_router,
    invites_router,
    audit_router,
    tokens_router,
    ci_router,
    integrations_router,
    contributions_router,
    webhooks_router,
    cli_auth_router,
    rotation_router,
    expiring_router,
    notifications_router,
    alert_settings_router,
    me_router,
    personal_vault_router,
    icons_router,
    billing_router,
    support_router,
)
from app.routers.v1 import v1_router  # M3.4: API Versioning
from app.middleware.api_version import APIVersionMiddleware  # M3.4: API Version header
from app.middleware.rate_limit import RateLimitConfig, RateLimitMiddleware  # M3.4: Rate limiting
from app.middleware.request_context import RequestContextMiddleware
from app.strategies.exceptions import PlanFeatureRequired, PlanLimitReached
from app.observability import configure_logging, init_error_tracking, install_icon_log_redaction, redact_path

configure_logging()
install_icon_log_redaction()
logger = logging.getLogger(__name__)


# M3.4.6: OpenAPI Security Schemes
bearer_scheme = HTTPBearer(
    scheme_name="BearerAuth",
    description="JWT token obtained from /api/auth/signin or /api/auth/signup",
    auto_error=False,
)
api_key_header = APIKeyHeader(
    name="X-API-Key",
    scheme_name="ApiKeyAuth",
    description="API key with cek_ prefix for programmatic access",
    auto_error=False,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting CriptEnv API...")

    # Optional error tracking (no-op unless SENTRY_DSN is configured)
    if init_error_tracking():
        logger.info("Sentry error tracking enabled")
    
    # M3.6: Start scheduler if enabled
    scheduler_manager = None
    if getattr(settings, 'SCHEDULER_ENABLED', True):
        try:
            from app.jobs.scheduler import init_scheduler_job, get_scheduler
            from app.jobs.expiration_check import create_session_scoped_scheduler_job
            from app.jobs.session_cleanup import create_session_scoped_scheduler_job as create_session_cleanup_job
            from app.database import async_session_factory
            from apscheduler.triggers.interval import IntervalTrigger
            
            scheduler_manager = get_scheduler()
            
            # Add secret expiration check job
            expiration_job = create_session_scoped_scheduler_job(async_session_factory)
            scheduler_manager.scheduler.add_job(
                expiration_job,
                trigger=IntervalTrigger(hours=getattr(settings, 'SCHEDULER_INTERVAL_HOURS', 1)),
                # Now, not one interval from now: every deploy restarts the count. Alerts are sent only once.
                next_run_time=datetime.now(timezone.utc),
                id="expiration_check",
                name="Secret Expiration Check",
                replace_existing=True,
                misfire_grace_time=300,
            )
            logger.info(
                f"Added expiration check job (interval: {getattr(settings, 'SCHEDULER_INTERVAL_HOURS', 1)}h)"
            )
            
            # Add session cleanup job (runs every hour)
            cleanup_job = create_session_cleanup_job(async_session_factory)
            scheduler_manager.scheduler.add_job(
                cleanup_job,
                trigger=IntervalTrigger(hours=1),
                id="session_cleanup",
                name="Inactive Session Cleanup",
                replace_existing=True,
                misfire_grace_time=300,
            )
            logger.info("Added session cleanup job (interval: 1h)")

            # Ephemeral child environments past their TTL (routes already treat them as gone).
            from app.jobs.environment_cleanup import create_session_scoped_scheduler_job as create_env_cleanup_job
            scheduler_manager.scheduler.add_job(
                create_env_cleanup_job(async_session_factory),
                trigger=IntervalTrigger(minutes=15),
                id="environment_cleanup",
                name="Expired Environment Cleanup",
                replace_existing=True,
                max_instances=1,
                misfire_grace_time=300,
            )
            logger.info("Added environment cleanup job (interval: 15m)")

            # Fire the provider deploys that pushes asked for (integrations.deploy_due_at)
            from app.jobs.deploy_due import create_session_scoped_scheduler_job as create_deploy_due_job
            scheduler_manager.scheduler.add_job(
                create_deploy_due_job(async_session_factory),
                trigger=IntervalTrigger(seconds=30),
                id="deploy_due",
                name="Due Provider Deploys",
                replace_existing=True,
                max_instances=1,
                misfire_grace_time=30,
            )
            logger.info("Added deploy_due job (interval: 30s)")

            # Billing: paid periods that ended, grace after a refused charge, lost webhooks.
            from app.services.billing_service import billing_enabled
            if billing_enabled():
                from app.jobs.billing_cycle import create_session_scoped_scheduler_job as create_billing_cycle_job
                scheduler_manager.scheduler.add_job(
                    create_billing_cycle_job(async_session_factory),
                    trigger=IntervalTrigger(hours=1),
                    id="billing_cycle",
                    name="Billing Cycle",
                    replace_existing=True,
                    max_instances=1,
                    misfire_grace_time=300,
                )
                logger.info("Added billing_cycle job (interval: 1h)")

            scheduler_manager.start()
            logger.info("Scheduler started")
        except ImportError:
            logger.warning("APScheduler not installed, skipping scheduler init")
        except Exception as e:
            logger.warning(f"Failed to start scheduler: {e}")
    
    yield
    
    # Graceful shutdown
    if scheduler_manager:
        scheduler_manager.stop()
        logger.info("Scheduler stopped")
    
    logger.info("Shutting down CriptEnv API...")
    await close_db()


app = FastAPI(
    title="CriptEnv API",
    description="""Secret management platform API for CriptEnv.
    
    ## Authentication

    This API supports two authentication methods:
    - **Bearer Token**: JWT token obtained from `/api/auth/signin` or `/api/auth/signup`
    - **API Key**: For programmatic access, use an API key with `cek_` prefix

    ## Rate Limiting

    Different endpoints have different rate limits:
    - Auth endpoints: 5 requests/minute per IP
    - API Key endpoints: 1000 requests/minute per key
    - Public endpoints: 100 requests/minute per IP

    ## Versioning

    This API is versioned. Current version: **v1** (prefix: `/api/v1/`)

    ## Error Responses

    All errors follow a consistent format with `code`, `message`, and optional `details`.
    """,
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
    # The schema enumerates every route and payload; it is a development aid, not
    # a public contract, so it follows the same gate as /docs.
    openapi_url="/openapi.json" if settings.DEBUG else None,
    swagger_ui_parameters={"syntaxHighlight": False},
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Add API Version middleware (M3.4)
app.add_middleware(APIVersionMiddleware)

# Request correlation: assigns/propagates X-Request-ID and binds it to logs.
# Added last so it wraps the other middlewares (outermost) and every log line
# in the request — including rate limit and auth decisions — carries the id.
app.add_middleware(RequestContextMiddleware)

# Add Rate Limit middleware (M3.4)
app.add_middleware(
    RateLimitMiddleware,
    config=RateLimitConfig(
        enabled=settings.RATE_LIMIT_ENABLED,
        storage_backend=settings.RATE_LIMIT_STORAGE,
        storage_uri=settings.REDIS_URL or None,
        trusted_proxies=settings.trusted_proxies_set,
    ),
)


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    start_time = time.time()

    response = await call_next(request)

    process_time = time.time() - start_time
    logger.info(
        f"{request.method} {redact_path(request.url.path)} "
        f"status={response.status_code} "
        f"duration={process_time:.4f}s "
        f"client={request.client.host if request.client else 'unknown'}"
    )

    response.headers["X-Process-Time"] = str(process_time)

    return response


@app.exception_handler(PlanFeatureRequired)
@app.exception_handler(PlanLimitReached)
async def plan_limit_handler(request: Request, exc: PlanLimitReached | PlanFeatureRequired):
    """One place for every 402: a create that passes a plan limit, or a feature the plan lacks."""
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"error": {
            "code": "INTERNAL_ERROR",
            "message": "Internal server error"
        }}
    )


# M3.4: Legacy health endpoints (backwards compatibility)
@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "ok", "service": "criptenv-api"}


@app.get("/api/health", tags=["Health"])
async def api_health_check():
    return await health_check()


@app.get("/health/ready", tags=["Health"])
async def readiness_check():
    from app.database import engine
    from sqlalchemy import text

    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return {"status": "ready", "database": "connected"}
    except Exception as e:
        logger.error(f"Readiness check failed: {e}")
        return JSONResponse(
            status_code=503,
            content={"status": "not ready", "database": "disconnected"}
        )


@app.get("/api/health/ready", tags=["Health"])
async def api_readiness_check():
    return await readiness_check()


# M3.4: Include v1 API router with /api/v1/ prefix
app.include_router(v1_router)

# Legacy routers (backwards compatibility - no prefix)
app.include_router(auth_router)
app.include_router(oauth_router)
app.include_router(projects_router)
app.include_router(environments_router)
app.include_router(vault_router)
app.include_router(members_router)
app.include_router(invites_router)
app.include_router(audit_router)
app.include_router(tokens_router)
app.include_router(ci_router)
app.include_router(integrations_router)
app.include_router(contributions_router)
app.include_router(webhooks_router)
app.include_router(cli_auth_router)
app.include_router(rotation_router)
app.include_router(expiring_router)
app.include_router(notifications_router)
app.include_router(alert_settings_router)
app.include_router(me_router)
app.include_router(personal_vault_router)
app.include_router(icons_router)
app.include_router(billing_router)
app.include_router(support_router)


# Custom OpenAPI schema with dual security schemes
def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema
    
    openapi_schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
    )
    
    openapi_schema["components"]["securitySchemes"] = {
        "BearerAuth": {
            "type": "http",
            "scheme": "bearer",
            "description": "JWT session token obtained from /api/auth/signin",
        },
        "ApiKeyAuth": {
            "type": "apiKey",
            "in": "header",
            "name": "Authorization",
            "description": "API key with cek_ prefix passed as Bearer token (e.g., 'Bearer cek_live_xxx')",
        },
    }
    
    # Define dual-auth security for public API read endpoints
    dual_auth = [{"BearerAuth": []}, {"ApiKeyAuth": []}]
    
    # Apply dual auth to read endpoints that support API key access
    public_paths = [
        ("/api/v1/projects", "get"),
        ("/api/v1/projects/{project_id}", "get"),
        ("/api/v1/projects/{project_id}/environments", "get"),
        ("/api/v1/projects/{project_id}/environments/{environment_id}", "get"),
        ("/api/v1/projects/{project_id}/environments/{environment_id}/vault/pull", "get"),
        ("/api/v1/projects/{project_id}/environments/{environment_id}/vault/version", "get"),
    ]
    
    for path, method in public_paths:
        if path in openapi_schema.get("paths", {}):
            if method in openapi_schema["paths"][path]:
                openapi_schema["paths"][path][method]["security"] = dual_auth
    
    app.openapi_schema = openapi_schema
    return app.openapi_schema


app.openapi = custom_openapi


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG
    )
