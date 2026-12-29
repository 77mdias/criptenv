import logging
from dataclasses import dataclass
from typing import Optional

from fastapi import Depends, Request, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services.auth_service import AuthService
from app.models.user import User
from app.models.api_key import APIKey
from app.models.api_key import API_KEY_PREFIX

logger = logging.getLogger(__name__)


@dataclass
class AuthContext:
    """Authenticated principal plus optional programmatic credential metadata."""

    user: User
    auth_type: str
    api_key: Optional[APIKey] = None


def _extract_token(request: Request) -> Optional[str]:
    """Extract Bearer token from Authorization header or cookie."""
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        return auth_header[7:]
    return request.cookies.get("session_token")


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> User:
    token = _extract_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if token.startswith(API_KEY_PREFIX):
        # A revoked or unknown key still gets 401; a valid one is refused for what it is: read-only.
        from app.middleware.api_key_auth import validate_api_key_context

        await validate_api_key_context(token)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="API keys only read secrets and audit logs. To change anything, use a CI token "
            "(criptenv ci login) or sign in (criptenv login).",
        )
    return await _user_from_session_token(token, db)


async def get_current_web_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> User:
    """Dashboard-only auth: the httpOnly session cookie, never a header.

    CLI sessions, API keys and CI tokens all travel as `Authorization: Bearer`,
    so rejecting the header keeps web-only features (personal vault) off them.
    """
    if request.headers.get("Authorization"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Personal vault is only available in the web dashboard",
        )
    token = request.cookies.get("session_token")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    session, user = await AuthService(db).resolve_session(token)
    _require_verified_user(user)
    # CLI sessions are Session rows too, and rows from before migration 0015 have no
    # origin: only a session created by a dashboard login opens the vault.
    if session.client != "web":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sign in again on the web dashboard to use the personal vault",
        )
    return user


async def _user_from_session_token(token: str, db: AsyncSession) -> User:
    user = await AuthService(db).validate_session(token)
    _require_verified_user(user)
    return user


def _require_verified_user(user: Optional[User]) -> None:
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email not verified. Please verify your email before accessing this resource.",
        )


async def get_current_user_or_api_key(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> User:
    """Authenticate via session token OR API key (cek_ prefix).
    
    This enables dual-auth for public API endpoints:
    - Session tokens (JWT) for web dashboard users
    - API keys (cek_ prefix) for programmatic access
    """
    context = await get_current_auth_context(request, db)
    return context.user


async def get_current_auth_context(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> AuthContext:
    """Authenticate via session token or API key while preserving auth metadata."""
    token = _extract_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # API Key authentication
    if token.startswith(API_KEY_PREFIX):
        from app.middleware.api_key_auth import validate_api_key_context, APIKeyError
        try:
            api_context = await validate_api_key_context(token)
            return AuthContext(
                user=api_context.user,
                auth_type=api_context.auth_type,
                api_key=api_context.api_key,
            )
        except APIKeyError:
            raise
        except Exception as exc:
            # The key was not judged (the database is down, for example). A 401 here told clients that a
            # good key was revoked, and kept them from using what they have for a server outage.
            logger.error("API key check failed: %s", type(exc).__name__)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="The API key could not be checked right now. Try again shortly.",
            )
    
    # Session authentication
    auth_service = AuthService(db)
    user = await auth_service.validate_session(token)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return AuthContext(user=user, auth_type="session")


async def get_optional_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> Optional[User]:
    try:
        return await get_current_user(request, db)
    except HTTPException:
        return None
