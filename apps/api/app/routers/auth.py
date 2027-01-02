from fastapi import APIRouter, Depends, HTTPException, status, Request, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional, Union
from uuid import UUID

from app.database import get_db
from app.services.auth_service import AuthService
from app.services.email_service import EmailService
from app.config import settings
from app.schemas.auth import (
    UserSignup, UserSignin, AuthResponse, UserResponse, SessionResponse, MessageResponse,
    ForgotPasswordRequest, ForgotPasswordResponse, ResetPasswordRequest, ChangePasswordRequest,
    UpdateProfileRequest, TwoFactorSetupResponse, TwoFactorVerifyRequest, TwoFactorPasswordRequest,
    TwoFactorRequiredResponse, TwoFactorChallengeVerifyRequest,
    VerifyEmailRequest, SendVerificationResponse, VerifyEmailResponse,
    SessionsRevokedResponse,
)
from app.middleware.auth import get_current_user, get_current_user_or_api_key
from app.middleware.second_factor import clear_attempts, count_attempt, require_second_factor
from app.models.user import User
from app.services.audit_service import AuditService
from app.services.avatar_service import AvatarService
from app.strategies.exceptions import AccountOwnsSharedProjects, BillingProviderError
import logging

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

SESSION_COOKIE = "session_token"
TWO_FACTOR_CHALLENGE_COOKIE = "two_factor_challenge"
TWO_FACTOR_DEVICE_COOKIE = "two_factor_device"
TWO_FACTOR_CHALLENGE_MAX_AGE = 10 * 60
TWO_FACTOR_DEVICE_MAX_AGE = 30 * 24 * 60 * 60


def _cookie_secure() -> bool:
    return not settings.DEBUG


# Environments where echoing one-time tokens in an API response is acceptable
# for local development only.
_DEV_ENVIRONMENTS = frozenset({"development", "dev", "local", "test", "testing"})


def _dev_token_allowed() -> bool:
    """Whether one-time tokens may be echoed back in the API response.

    Password-reset and email-verification tokens are bearer credentials: any
    caller who receives one can take over the account. An unconfigured email
    service is NOT a safe signal on its own, because a production deployment
    that forgets RESEND_API_KEY would then hand out reset tokens to anyone who
    knows an email address. Requiring the debug flag *and* an explicitly
    non-production environment keeps the convenience local-only.
    """
    return (
        bool(settings.DEBUG)
        and settings.APP_ENV.strip().lower() in _DEV_ENVIRONMENTS
    )


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        httponly=True,
        secure=_cookie_secure(),
        samesite="lax",
        max_age=30 * 24 * 60 * 60,
    )


def _set_two_factor_challenge_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=TWO_FACTOR_CHALLENGE_COOKIE,
        value=token,
        httponly=True,
        secure=_cookie_secure(),
        samesite="lax",
        max_age=TWO_FACTOR_CHALLENGE_MAX_AGE,
    )


def _set_two_factor_device_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=TWO_FACTOR_DEVICE_COOKIE,
        value=token,
        httponly=True,
        secure=_cookie_secure(),
        samesite="lax",
        max_age=TWO_FACTOR_DEVICE_MAX_AGE,
    )


def _user_to_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=str(user.email),
        name=user.name,
        kdf_salt=user.kdf_salt,
        avatar_url=user.avatar_url,
        email_verified=user.email_verified,
        two_factor_enabled=user.two_factor_enabled,
        has_password=bool(user.password_hash),
        terms_accepted_at=getattr(user, "terms_accepted_at", None),
        terms_version=getattr(user, "terms_version", None),
        created_at=user.created_at,
        updated_at=user.updated_at,
        last_login_at=user.last_login_at,
    )


def _session_to_response(session) -> SessionResponse:
    return SessionResponse(
        id=session.id,
        user_id=session.user_id,
        expires_at=session.expires_at,
        created_at=session.created_at,
        last_accessed_at=getattr(session, "last_accessed_at", None),
        ip_address=str(session.ip_address) if session.ip_address else None,
        user_agent=session.user_agent,
        client=getattr(session, "client", None),
    )


@router.post("/signup", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
async def signup(
    request: Request,
    data: UserSignup,
    db: AsyncSession = Depends(get_db)
):
    auth_service = AuthService(db)
    email_service = EmailService()

    try:
        await auth_service.create_user(
            email=data.email,
            password=data.password,
            name=data.name,
            terms_version=settings.TERMS_VERSION,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e)
        )

    # Send verification email
    verification = await auth_service.create_email_verification(data.email)
    if verification:
        frontend_url = settings.FRONTEND_URL.rstrip("/")
        verification_url = f"{frontend_url}/verify-email?token={verification.plaintext_token}"
        email_service.send_email_verification(data.email, verification_url)

    return MessageResponse(
        message="Account created successfully. Please check your email to verify your account."
    )


@router.post("/signin", response_model=Union[AuthResponse, TwoFactorRequiredResponse])
async def signin(
    request: Request,
    response: Response,
    data: UserSignin,
    db: AsyncSession = Depends(get_db)
):
    auth_service = AuthService(db)
    email_service = EmailService()

    try:
        user = await auth_service.authenticate_credentials(
            email=data.email,
            password=data.password,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e)
        )

    # Check if email is verified
    if not user.email_verified:
        # Resend verification email for convenience
        verification = await auth_service.create_email_verification(data.email)
        if verification:
            frontend_url = settings.FRONTEND_URL.rstrip("/")
            verification_url = f"{frontend_url}/verify-email?token={verification.plaintext_token}"
            email_service.send_email_verification(data.email, verification_url)

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email not verified. A new verification email has been sent. Please check your inbox."
        )

    ip_address = request.client.host if request.client else None
    user_agent = request.headers.get("User-Agent")
    if user.two_factor_enabled:
        trusted = await auth_service.is_trusted_two_factor_device(
            user_id=user.id,
            device_token=request.cookies.get(TWO_FACTOR_DEVICE_COOKIE),
            user_agent=user_agent,
        )
        if not trusted:
            challenge_token, challenge = await auth_service.create_two_factor_challenge(
                user_id=user.id,
                ip_address=ip_address,
                user_agent=user_agent,
            )
            _set_two_factor_challenge_cookie(response, challenge_token)
            return TwoFactorRequiredResponse(expires_at=challenge.expires_at)

    session = await auth_service.create_session_for_login(
        user=user,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    _set_session_cookie(response, session.plaintext_token)

    return AuthResponse(
        user=_user_to_response(user),
        session=_session_to_response(session)
    )


@router.post("/signout", response_model=MessageResponse)
async def signout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db)
):
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header[7:]

    if token:
        auth_service = AuthService(db)
        await auth_service.invalidate_session(token)
        await db.commit()  # before answering, like revoke_session

    response.delete_cookie(SESSION_COOKIE)

    return MessageResponse(message="Successfully signed out")


@router.get("/session", response_model=UserResponse)
async def get_session(
    current_user: User = Depends(get_current_user_or_api_key)
):
    return _user_to_response(current_user)


def _extract_session_token(request: Request) -> Optional[str]:
    """Read the session token from the cookie or the Authorization header."""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header[7:]
    return token


@router.get("/sessions", response_model=list[SessionResponse])
async def get_sessions(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    auth_service = AuthService(db)
    sessions = await auth_service.get_user_sessions(current_user.id)

    token = _extract_session_token(request)
    current_token_hash = auth_service.hash_token(token) if token else None

    responses = []
    for session in sessions:
        payload = _session_to_response(session)
        payload.current = bool(current_token_hash) and session.token == current_token_hash
        responses.append(payload)
    return responses


@router.delete("/sessions/{session_id}", response_model=MessageResponse)
async def revoke_session(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    auth_service = AuthService(db)
    deleted = await auth_service.revoke_session(current_user.id, session_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    # get_db commits only after the response is sent: the access must already be gone when it arrives.
    await db.commit()
    return MessageResponse(message="Session revoked")


@router.post("/sessions/revoke-all", response_model=SessionsRevokedResponse)
async def revoke_all_sessions(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Revoke every active session except the one making the request."""
    auth_service = AuthService(db)

    token = _extract_session_token(request)
    current_session_id: Optional[UUID] = None
    if token:
        current_session = await auth_service.get_session_by_token(token)
        if current_session:
            current_session_id = current_session.id

    revoked = await auth_service.revoke_all_sessions(
        current_user.id, exclude_session_id=current_session_id
    )
    await db.commit()  # before answering, like revoke_session
    return SessionsRevokedResponse(
        message=f"{revoked} session(s) revoked",
        revoked=revoked,
    )


# ─── Password Reset ─────────────────────────────────────────────────────────

@router.post("/forgot-password", response_model=ForgotPasswordResponse)
async def forgot_password(
    request: Request,
    data: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_db)
):
    auth_service = AuthService(db)
    email_service = EmailService()

    reset = await auth_service.create_password_reset(data.email)
    if reset:
        # Build reset URL
        frontend_url = settings.FRONTEND_URL.rstrip("/")
        reset_url = f"{frontend_url}/reset-password?token={reset.plaintext_token}"
        email_service.send_password_reset(data.email, reset_url)

        # Dev fallback: expose token when email service is not configured
        if not email_service.enabled and _dev_token_allowed():
            return ForgotPasswordResponse(
                message="If an account exists with this email, a reset link has been sent.",
                dev_token=reset.plaintext_token,
                dev_warning="Email service is not configured (RESEND_API_KEY is missing). This token is exposed for local development only. In production, configure RESEND_API_KEY to hide this value.",
            )

    # Always return success to prevent email enumeration
    return ForgotPasswordResponse(message="If an account exists with this email, a reset link has been sent.")


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(
    data: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db)
):
    auth_service = AuthService(db)
    success = await auth_service.reset_password(data.token, data.new_password)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired token"
        )
    return MessageResponse(message="Password reset successfully. Please sign in with your new password.")


# ─── Email Verification ─────────────────────────────────────────────────────

@router.post("/send-verification", response_model=SendVerificationResponse)
async def send_verification(
    request: Request,
    data: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_db)
):
    """Send or resend an email verification link."""
    auth_service = AuthService(db)
    email_service = EmailService()

    verification = await auth_service.create_email_verification(data.email)
    if verification:
        frontend_url = settings.FRONTEND_URL.rstrip("/")
        verification_url = f"{frontend_url}/verify-email?token={verification.plaintext_token}"
        email_service.send_email_verification(data.email, verification_url)

        # Dev fallback: expose token when email service is not configured
        if not email_service.enabled and _dev_token_allowed():
            return SendVerificationResponse(
                message="If the account exists and is unverified, a verification link has been sent.",
                dev_token=verification.plaintext_token,
                dev_warning="Email service is not configured (RESEND_API_KEY is missing). This token is exposed for local development only.",
            )

    # Always return success to prevent email enumeration
    return SendVerificationResponse(message="If the account exists and is unverified, a verification link has been sent.")


@router.post("/verify-email", response_model=VerifyEmailResponse)
async def verify_email(
    data: VerifyEmailRequest,
    db: AsyncSession = Depends(get_db)
):
    """Verify an email address using a token."""
    auth_service = AuthService(db)
    email_service = EmailService()
    user = await auth_service.verify_email(data.token)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification token"
        )

    # Send welcome email on first verification
    email_service.send_welcome(to=str(user.email), name=user.name or "")

    return VerifyEmailResponse(message="Email verified successfully. You can now sign in.", email_verified=True)


@router.post("/change-password", response_model=MessageResponse)
async def change_password(
    data: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    auth_service = AuthService(db)
    success = await auth_service.change_password(current_user, data.current_password, data.new_password)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect"
        )
    return MessageResponse(message="Password changed successfully. Please sign in again.")


# ─── Profile Management ─────────────────────────────────────────────────────

@router.patch("/me", response_model=UserResponse)
async def update_profile(
    request: Request,
    data: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    auth_service = AuthService(db)
    email_service = EmailService()

    # The profile form sends the address even when only the name changed.
    new_email = data.email if data.email and data.email != str(current_user.email) else None
    old_email = str(current_user.email)
    if new_email:
        # Whoever holds the address can reset the password: a session alone must not be enough to change it.
        # 2FA does not stand in for the password, since without one the session turns 2FA on by itself.
        if not current_user.password_hash:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "PASSWORD_NOT_SET",
                    "message": "This account has no password. Create one first with \"Forgot password\": "
                               "the link goes to your current e-mail.",
                },
            )
        _require_password(auth_service, current_user, data.password)
        await require_second_factor(request, current_user, db)

    try:
        user = await auth_service.update_profile(
            current_user,
            name=data.name,
            email=new_email
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e)
        )

    # Send email change notifications if email was updated
    if new_email:
        email_service.send_email_changed(to=new_email, old_email=old_email)
        email_service.send_email_changed_alert_to_old(to=old_email, new_email=new_email)

    return _user_to_response(user)


logger = logging.getLogger(__name__)


@router.post("/me/avatar", response_model=UserResponse)
async def upload_avatar(
    request: Request,
    file: UploadFile,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Upload or replace the current user's avatar image.

    Accepts PNG or JPG images up to 5MB. The file is stored in the configured
    object storage backend
    with the filename set to the user's ID (e.g., '<uuid>.png'), using upsert
    to overwrite any previous avatar and keep storage clean.
    """
    logger.info(
        "Avatar upload started: user=%s content_type=%s filename=%s",
        current_user.id,
        request.headers.get("content-type"),
        file.filename,
    )

    avatar_service = AvatarService()
    auth_service = AuthService(db)
    audit_service = AuditService(db)

    try:
        public_url = await avatar_service.upload_avatar(current_user.id, file)
        logger.info("Avatar upload successful: user=%s url=%s", current_user.id, public_url)
    except HTTPException:
        logger.warning("Avatar upload HTTPException: user=%s", current_user.id)
        raise
    except Exception as exc:
        logger.exception("Unexpected error uploading avatar for user %s", current_user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process avatar upload: {str(exc)}",
        ) from exc

    # Update user record with new avatar URL
    try:
        user = await auth_service.update_avatar(current_user, avatar_url=public_url)
    except Exception as exc:
        logger.exception("Failed to update avatar_url in DB for user %s", current_user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Avatar uploaded but failed to update profile: {str(exc)}",
        ) from exc

    try:
        await audit_service.log(
            action="avatar.updated",
            resource_type="user",
            resource_id=str(current_user.id),
            user_id=current_user.id,
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("User-Agent"),
            metadata={"avatar_url": public_url},
        )
    except Exception:
        # Audit log failure is non-fatal
        logger.exception("Failed to write audit log for avatar update")

    await db.refresh(user)
    return _user_to_response(user)


@router.delete("/me/avatar", response_model=UserResponse)
async def delete_avatar(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Remove the current user's avatar.

    Deletes the image from the configured object storage backend and clears the avatar_url
    column in the database.
    """
    avatar_service = AvatarService()
    auth_service = AuthService(db)
    audit_service = AuditService(db)

    try:
        await avatar_service.delete_avatar(current_user.id)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Unexpected error deleting avatar for user %s", current_user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete avatar: {str(exc)}",
        ) from exc

    try:
        user = await auth_service.update_avatar(current_user, avatar_url=None)
    except Exception as exc:
        logger.exception("Failed to clear avatar_url in DB for user %s", current_user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update profile: {str(exc)}",
        ) from exc

    try:
        await audit_service.log(
            action="avatar.deleted",
            resource_type="user",
            resource_id=str(current_user.id),
            user_id=current_user.id,
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("User-Agent"),
        )
    except Exception:
        logger.exception("Failed to write audit log for avatar deletion")

    await db.refresh(user)
    return _user_to_response(user)


@router.delete("/me", response_model=MessageResponse)
async def delete_account(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    await require_second_factor(request, current_user, db)

    auth_service = AuthService(db)
    email_service = EmailService()
    user_id, email, avatar_url = current_user.id, str(current_user.email), current_user.avatar_url

    try:
        await auth_service.delete_account(current_user)
    except AccountOwnsSharedProjects as e:
        raise HTTPException(
            status_code=e.status_code,
            detail={"code": "ACCOUNT_OWNS_SHARED_PROJECTS", "message": e.detail, "projects": e.projects},
        )
    except BillingProviderError as e:
        # The subscription could not be stopped at Mercado Pago: the account stays, nothing was deleted.
        raise HTTPException(status_code=e.status_code, detail=e.detail)

    await db.commit()
    # Only now that the account is really gone, and nothing here may answer that it is not.
    if avatar_url:
        try:
            await AvatarService().delete_avatar(user_id)
        except Exception as e:
            logger.error("Could not remove the avatar of the deleted account %s: %s", user_id, type(e).__name__)
    try:
        email_service.send_account_deleted(email)
    except Exception as e:
        logger.error("Could not send the deletion notice of account %s: %s", user_id, type(e).__name__)
    return MessageResponse(message="Account deleted successfully.")


# ─── Two-Factor Authentication ──────────────────────────────────────────────

def _require_password(auth_service: AuthService, user: User, password: str | None) -> None:
    """The password, when the account has one. One created with Google, GitHub or Discord has none to ask for."""
    if user.password_hash and not auth_service.verify_password(password or "", user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "PASSWORD_INCORRECT", "message": "The account password is missing or incorrect."},
        )


@router.post("/2fa/setup", response_model=TwoFactorSetupResponse)
async def setup_2fa(
    request: Request,
    data: TwoFactorPasswordRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # Turning 2FA off asks for a code: whoever only holds the session could turn it on with an authenticator of
    # their own, and the owner would be locked out of it.
    auth_service = AuthService(db)
    _require_password(auth_service, current_user, data.password if data else None)
    # With 2FA already on, this replaces the authenticator and the backup codes: whoever only holds the
    # session would get codes of their own, and pass every other check that asks for one.
    await require_second_factor(request, current_user, db)

    secret_uri, backup_codes = await auth_service.setup_2fa(current_user)

    return TwoFactorSetupResponse(secret_uri=secret_uri, backup_codes=backup_codes)


@router.post("/2fa/verify", response_model=MessageResponse)
async def verify_2fa(
    data: TwoFactorVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    auth_service = AuthService(db)
    email_service = EmailService()

    # Says whether a code is right, so it must not be open to guessing.
    await count_attempt(current_user)
    success = await auth_service.verify_and_enable_2fa(current_user, data.code)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid verification code"
        )

    await clear_attempts(current_user)
    email_service.send_2fa_enabled(str(current_user.email))
    return MessageResponse(message="Two-factor authentication enabled successfully.")


@router.post("/2fa/challenge/verify", response_model=AuthResponse)
async def verify_2fa_challenge(
    request: Request,
    response: Response,
    data: TwoFactorChallengeVerifyRequest,
    db: AsyncSession = Depends(get_db)
):
    challenge_token = request.cookies.get(TWO_FACTOR_CHALLENGE_COOKIE)
    if not challenge_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="2FA challenge is missing or expired"
        )

    auth_service = AuthService(db)
    try:
        user, session, trusted_token = await auth_service.complete_two_factor_challenge(
            challenge_token=challenge_token,
            code=data.code,
            remember_device=data.remember_device,
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("User-Agent"),
        )
    except ValueError as e:
        # The service persists the failed-attempt counter (and challenge
        # lockout) via flush; commit it explicitly — raising here would make
        # get_db roll the lockout back (audit P2 #11, 2026-10).
        try:
            await db.commit()
        except Exception:
            await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e)
        )

    response.delete_cookie(TWO_FACTOR_CHALLENGE_COOKIE)
    _set_session_cookie(response, session.plaintext_token)
    if trusted_token:
        _set_two_factor_device_cookie(response, trusted_token)

    return AuthResponse(
        user=_user_to_response(user),
        session=_session_to_response(session)
    )


@router.get("/invites/lookup", response_model=dict)
async def lookup_invite_by_token(
    token: str,
    db: AsyncSession = Depends(get_db)
):
    """Lookup an invite by token to show project info before accepting."""
    auth_service = AuthService(db)
    invite = await auth_service.get_invite_by_token(token)
    if not invite:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invite not found or expired"
        )
    return {
        "project_id": str(invite.project_id),
        "email": invite.email,
        "role": invite.role,
        "expires_at": invite.expires_at.isoformat() if invite.expires_at else None,
    }


@router.post("/invites/accept", response_model=MessageResponse)
async def accept_invite_by_token(
    request: Request,
    token: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Accept a project invite using a token from an email link."""
    auth_service = AuthService(db)
    audit_service = AuditService(db)

    invite = await auth_service.accept_invite_by_token(token, current_user)
    if not invite:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid, expired, or already accepted invite"
        )

    await audit_service.log(
        action="invite.accepted",
        resource_type="invite",
        resource_id=invite.id,
        user_id=current_user.id,
        project_id=invite.project_id,
        # The invite token is a bearer credential; never persist it in the audit
        # trail, which is readable by project members.
        metadata={"email": invite.email, "role": invite.role},
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("User-Agent")
    )

    return MessageResponse(message="Invite accepted successfully.")


@router.post("/2fa/disable", response_model=MessageResponse)
async def disable_2fa(
    request: Request,
    data: TwoFactorPasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Turn 2FA off: the password, when the account has one, and a code. The password comes first, so that a typo
    in it does not spend a backup code."""
    auth_service = AuthService(db)
    _require_password(auth_service, current_user, data.password)
    await require_second_factor(request, current_user, db)
    await auth_service.disable_2fa(current_user)
    return MessageResponse(message="Two-factor authentication disabled successfully.")
