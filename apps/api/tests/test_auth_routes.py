from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4
import hashlib

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.database import get_db
from app.middleware.auth import get_current_user
from app.routers.auth import router as auth_router
from app.routers.auth import _user_to_response
from app.services.audit_service import AuditService
from app.services.auth_service import AuthService
from app.services.avatar_service import AvatarService
from app.services.email_service import EmailService


async def _dummy_db():
    yield SimpleNamespace(commit=AsyncMock())


def make_user():
    now = datetime.now(timezone.utc)
    return SimpleNamespace(
        id=uuid4(),
        email="dev@example.com",
        name="Dev",
        kdf_salt="salt",
        avatar_url=None,
        email_verified=True,
        two_factor_enabled=False,
        password_hash="hash",
        created_at=now,
        updated_at=now,
        last_login_at=now,
    )


def make_session():
    now = datetime.now(timezone.utc)
    return SimpleNamespace(
        id=uuid4(),
        user_id=uuid4(),
        token="sha256-digest-not-persisted-in-tests",
        plaintext_token="super-secret-session-token",
        expires_at=now + timedelta(days=30),
        created_at=now,
        updated_at=now,
        last_accessed_at=now,
        ip_address="127.0.0.1",
        user_agent="pytest",
    )


def make_app() -> FastAPI:
    app = FastAPI()
    app.include_router(auth_router)
    app.dependency_overrides[get_db] = _dummy_db
    return app


def test_signup_returns_message_and_sends_verification(monkeypatch):
    captured_kwargs = {}

    async def fake_create_user(self, **kwargs):
        captured_kwargs.update(kwargs)
        return make_user()

    async def fake_create_email_verification(self, email):
        return SimpleNamespace(token="hashed", plaintext_token="dev-verification-token-123")

    monkeypatch.setattr(AuthService, "create_user", fake_create_user)
    monkeypatch.setattr(AuthService, "create_email_verification", fake_create_email_verification)
    monkeypatch.setattr(EmailService, "__init__", lambda self: setattr(self, "enabled", False))

    with TestClient(make_app()) as client:
        response = client.post(
            "/api/auth/signup",
            json={
                "email": "dev@example.com",
                "password": "password123",
                "name": "Dev",
                "accept_terms": True,
            },
        )

    assert response.status_code == 201
    assert "set-cookie" not in response.headers
    payload = response.json()
    assert "message" in payload
    assert "verify" in payload["message"].lower() or "check your email" in payload["message"].lower()
    # The signup evidence recorded server-side: timestamp + instrument version.
    assert captured_kwargs.get("terms_version")


@pytest.mark.parametrize(
    "payload",
    [
        # Missing accept_terms entirely
        {"email": "dev@example.com", "password": "password123", "name": "Dev"},
        # Explicit refusal
        {
            "email": "dev@example.com",
            "password": "password123",
            "name": "Dev",
            "accept_terms": False,
        },
    ],
)
def test_signup_rejects_account_creation_without_terms_acceptance(monkeypatch, payload):
    called = False

    async def fake_create_user(self, **kwargs):
        nonlocal called
        called = True
        return make_user()

    monkeypatch.setattr(AuthService, "create_user", fake_create_user)

    with TestClient(make_app()) as client:
        response = client.post("/api/auth/signup", json=payload)

    assert response.status_code == 422
    assert not called


def test_user_response_exposes_terms_acceptance_evidence():
    user = make_user()
    user.terms_accepted_at = datetime.now(timezone.utc)
    user.terms_version = "1.0"
    response = _user_to_response(user)

    assert response.terms_accepted_at == user.terms_accepted_at
    assert response.terms_version == "1.0"


def test_signin_sets_cookie_without_returning_session_token(monkeypatch):
    async def fake_authenticate_credentials(self, **kwargs):
        return make_user()

    async def fake_create_session_for_login(self, **kwargs):
        return make_session()

    monkeypatch.setattr(AuthService, "authenticate_credentials", fake_authenticate_credentials)
    monkeypatch.setattr(AuthService, "create_session_for_login", fake_create_session_for_login)

    with TestClient(make_app()) as client:
        response = client.post(
            "/api/auth/signin",
            json={"email": "dev@example.com", "password": "password123"},
        )

    assert response.status_code == 200
    assert "session_token=" in response.headers["set-cookie"]
    payload = response.json()
    assert "session_token" not in payload
    assert "token" not in payload["session"]


def test_signin_rejects_unverified_email(monkeypatch):
    unverified_user = make_user()
    unverified_user.email_verified = False

    async def fake_authenticate_credentials(self, **kwargs):
        return unverified_user

    async def fake_create_email_verification(self, email):
        return SimpleNamespace(token="hashed", plaintext_token="dev-verification-token-456")

    monkeypatch.setattr(AuthService, "authenticate_credentials", fake_authenticate_credentials)
    monkeypatch.setattr(AuthService, "create_email_verification", fake_create_email_verification)
    monkeypatch.setattr(EmailService, "__init__", lambda self: setattr(self, "enabled", False))

    with TestClient(make_app()) as client:
        response = client.post(
            "/api/auth/signin",
            json={"email": "dev@example.com", "password": "password123"},
        )

    assert response.status_code == 403
    payload = response.json()
    assert "not verified" in payload["detail"].lower() or "verif" in payload["detail"].lower()


def test_signin_with_2fa_requires_challenge_without_session_cookie(monkeypatch):
    two_factor_user = make_user()
    two_factor_user.two_factor_enabled = True
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)

    async def fake_authenticate_credentials(self, **kwargs):
        return two_factor_user

    async def fake_is_trusted_two_factor_device(self, **kwargs):
        return False

    async def fake_create_two_factor_challenge(self, **kwargs):
        return "challenge-token", SimpleNamespace(expires_at=expires_at)

    monkeypatch.setattr(AuthService, "authenticate_credentials", fake_authenticate_credentials)
    monkeypatch.setattr(AuthService, "is_trusted_two_factor_device", fake_is_trusted_two_factor_device)
    monkeypatch.setattr(AuthService, "create_two_factor_challenge", fake_create_two_factor_challenge)

    with TestClient(make_app()) as client:
        response = client.post(
            "/api/auth/signin",
            json={"email": "dev@example.com", "password": "password123"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["requires_two_factor"] is True
    assert "expires_at" in payload
    assert "two_factor_challenge=challenge-token" in response.headers["set-cookie"]
    assert "session_token=" not in response.headers["set-cookie"]


def test_signin_with_2fa_skips_challenge_for_trusted_device(monkeypatch):
    two_factor_user = make_user()
    two_factor_user.two_factor_enabled = True
    session = make_session()

    async def fake_authenticate_credentials(self, **kwargs):
        return two_factor_user

    async def fake_is_trusted_two_factor_device(self, **kwargs):
        return True

    async def fake_create_session_for_login(self, **kwargs):
        return session

    monkeypatch.setattr(AuthService, "authenticate_credentials", fake_authenticate_credentials)
    monkeypatch.setattr(AuthService, "is_trusted_two_factor_device", fake_is_trusted_two_factor_device)
    monkeypatch.setattr(AuthService, "create_session_for_login", fake_create_session_for_login)

    with TestClient(make_app()) as client:
        response = client.post(
            "/api/auth/signin",
            json={"email": "dev@example.com", "password": "password123"},
            cookies={"two_factor_device": "trusted-token"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert "requires_two_factor" not in payload
    assert payload["user"]["two_factor_enabled"] is True
    assert "session_token=super-secret-session-token" in response.headers["set-cookie"]


def test_verify_2fa_challenge_sets_session_and_remembered_device(monkeypatch):
    session = make_session()
    challenge_user = make_user()
    challenge_user.two_factor_enabled = True

    async def fake_complete_two_factor_challenge(self, **kwargs):
        assert kwargs["challenge_token"] == "challenge-token"
        assert kwargs["code"] == "123456"
        assert kwargs["remember_device"] is True
        return challenge_user, session, "trusted-token"

    monkeypatch.setattr(AuthService, "complete_two_factor_challenge", fake_complete_two_factor_challenge)

    with TestClient(make_app()) as client:
        response = client.post(
            "/api/auth/2fa/challenge/verify",
            json={"code": "123456", "remember_device": True},
            cookies={"two_factor_challenge": "challenge-token"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["user"]["id"] == str(challenge_user.id)
    set_cookie = response.headers["set-cookie"]
    assert "session_token=super-secret-session-token" in set_cookie
    assert "two_factor_device=trusted-token" in set_cookie
    assert "two_factor_challenge=" in set_cookie


def test_verify_2fa_challenge_rejects_missing_challenge_cookie():
    with TestClient(make_app()) as client:
        response = client.post(
            "/api/auth/2fa/challenge/verify",
            json={"code": "123456", "remember_device": False},
        )

    assert response.status_code == 401
    assert "challenge" in response.json()["detail"].lower()


def test_get_sessions_hides_session_tokens(monkeypatch):
    app = make_app()
    app.dependency_overrides[get_current_user] = lambda: make_user()

    async def fake_get_user_sessions(self, user_id):
        return [make_session()]

    monkeypatch.setattr(AuthService, "get_user_sessions", fake_get_user_sessions)

    with TestClient(app) as client:
        response = client.get("/api/auth/sessions")

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert "token" not in payload[0]


def test_get_sessions_marks_current_session(monkeypatch):
    app = make_app()
    app.dependency_overrides[get_current_user] = lambda: make_user()

    session = make_session()
    session.token = hashlib.sha256(b"current-session-token").hexdigest()

    async def fake_get_user_sessions(self, user_id):
        return [session]

    monkeypatch.setattr(AuthService, "get_user_sessions", fake_get_user_sessions)

    with TestClient(app) as client:
        client.cookies.set("session_token", "current-session-token")
        response = client.get("/api/auth/sessions")

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["current"] is True


def test_get_sessions_marks_other_sessions_as_not_current(monkeypatch):
    app = make_app()
    app.dependency_overrides[get_current_user] = lambda: make_user()

    session = make_session()
    session.token = "different-digest"

    async def fake_get_user_sessions(self, user_id):
        return [session]

    monkeypatch.setattr(AuthService, "get_user_sessions", fake_get_user_sessions)

    with TestClient(app) as client:
        client.cookies.set("session_token", "current-session-token")
        response = client.get("/api/auth/sessions")

    assert response.status_code == 200
    assert response.json()[0]["current"] is False


def test_revoke_session_deletes_owned_session(monkeypatch):
    app = make_app()
    user = make_user()
    app.dependency_overrides[get_current_user] = lambda: user

    session = make_session()
    session.user_id = user.id
    captured = {}

    async def fake_revoke_session(self, user_id, session_id):
        captured["user_id"] = user_id
        captured["session_id"] = session_id
        return True

    monkeypatch.setattr(AuthService, "revoke_session", fake_revoke_session)

    with TestClient(app) as client:
        response = client.delete(f"/api/auth/sessions/{session.id}")

    assert response.status_code == 200
    assert captured["user_id"] == user.id
    assert captured["session_id"] == session.id


def test_revoke_session_returns_404_for_unknown_session(monkeypatch):
    app = make_app()
    app.dependency_overrides[get_current_user] = lambda: make_user()

    async def fake_revoke_session(self, user_id, session_id):
        return False

    monkeypatch.setattr(AuthService, "revoke_session", fake_revoke_session)

    with TestClient(app) as client:
        response = client.delete(f"/api/auth/sessions/{uuid4()}")

    assert response.status_code == 404


def test_revoke_all_sessions_keeps_current_session(monkeypatch):
    app = make_app()
    app.dependency_overrides[get_current_user] = lambda: make_user()

    current_session = make_session()
    captured = {}

    async def fake_get_session_by_token(self, token):
        return current_session

    async def fake_revoke_all_sessions(self, user_id, exclude_session_id=None):
        captured["exclude_session_id"] = exclude_session_id
        return 2

    monkeypatch.setattr(AuthService, "get_session_by_token", fake_get_session_by_token)
    monkeypatch.setattr(AuthService, "revoke_all_sessions", fake_revoke_all_sessions)

    with TestClient(app) as client:
        client.cookies.set("session_token", "current-session-token")
        response = client.post("/api/auth/sessions/revoke-all")

    assert response.status_code == 200
    payload = response.json()
    assert payload["revoked"] == 2
    assert captured["exclude_session_id"] == current_session.id


def _make_email_service(enabled: bool):
    """Factory for mocked EmailService instances."""
    svc = object.__new__(EmailService)
    svc.enabled = enabled
    return svc


def test_forgot_password_exposes_dev_token_when_email_disabled(monkeypatch):
    """When RESEND_API_KEY is not set, the reset token is exposed for local development."""
    reset_record = SimpleNamespace(token="hashed", plaintext_token="dev-reset-token-123", email="dev@example.com")

    async def fake_create_password_reset(self, email):
        return reset_record

    monkeypatch.setattr(AuthService, "create_password_reset", fake_create_password_reset)
    monkeypatch.setattr(EmailService, "__init__", lambda self: setattr(self, "enabled", False))

    with TestClient(make_app()) as client:
        response = client.post(
            "/api/auth/forgot-password",
            json={"email": "dev@example.com"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["message"] == "If an account exists with this email, a reset link has been sent."
    assert payload["dev_token"] == "dev-reset-token-123"
    assert "dev_warning" in payload
    assert "RESEND_API_KEY is missing" in payload["dev_warning"]


def test_forgot_password_hides_token_when_email_enabled(monkeypatch):
    """When RESEND_API_KEY is set, the reset token is never exposed."""
    reset_record = SimpleNamespace(token="hashed", plaintext_token="prod-reset-token-456", email="dev@example.com")

    async def fake_create_password_reset(self, email):
        return reset_record

    monkeypatch.setattr(AuthService, "create_password_reset", fake_create_password_reset)
    monkeypatch.setattr(EmailService, "__init__", lambda self: setattr(self, "enabled", True))
    monkeypatch.setattr(EmailService, "send_password_reset", lambda self, to, reset_url: {"id": "sent"})

    with TestClient(make_app()) as client:
        response = client.post(
            "/api/auth/forgot-password",
            json={"email": "dev@example.com"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["message"] == "If an account exists with this email, a reset link has been sent."
    assert "dev_token" not in payload or payload["dev_token"] is None
    assert "dev_warning" not in payload or payload["dev_warning"] is None


def test_forgot_password_returns_generic_message_when_user_not_found(monkeypatch):
    """When user doesn't exist, return generic message without dev_token."""
    async def fake_create_password_reset(self, email):
        return None

    monkeypatch.setattr(AuthService, "create_password_reset", fake_create_password_reset)
    monkeypatch.setattr(EmailService, "__init__", lambda self: setattr(self, "enabled", False))

    with TestClient(make_app()) as client:
        response = client.post(
            "/api/auth/forgot-password",
            json={"email": "nonexistent@example.com"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["message"] == "If an account exists with this email, a reset link has been sent."
    assert "dev_token" not in payload or payload["dev_token"] is None


# ─── Email Verification Tests ───────────────────────────────────────────────


def test_send_verification_exposes_dev_token_when_email_disabled(monkeypatch):
    """When RESEND_API_KEY is not set, the verification token is exposed for local development."""
    verification_record = SimpleNamespace(token="hashed", plaintext_token="dev-verification-token-789")

    async def fake_create_email_verification(self, email):
        return verification_record

    monkeypatch.setattr(AuthService, "create_email_verification", fake_create_email_verification)
    monkeypatch.setattr(EmailService, "__init__", lambda self: setattr(self, "enabled", False))

    with TestClient(make_app()) as client:
        response = client.post(
            "/api/auth/send-verification",
            json={"email": "dev@example.com"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["dev_token"] == "dev-verification-token-789"
    assert "dev_warning" in payload
    assert "RESEND_API_KEY is missing" in payload["dev_warning"]


def test_send_verification_hides_token_when_email_enabled(monkeypatch):
    """When RESEND_API_KEY is set, the verification token is never exposed."""
    verification_record = SimpleNamespace(token="hashed", plaintext_token="prod-verification-token-abc")

    async def fake_create_email_verification(self, email):
        return verification_record

    monkeypatch.setattr(AuthService, "create_email_verification", fake_create_email_verification)
    monkeypatch.setattr(EmailService, "__init__", lambda self: setattr(self, "enabled", True))
    monkeypatch.setattr(EmailService, "send_email_verification", lambda self, to, url: {"id": "sent"})

    with TestClient(make_app()) as client:
        response = client.post(
            "/api/auth/send-verification",
            json={"email": "dev@example.com"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert "dev_token" not in payload or payload["dev_token"] is None
    assert "dev_warning" not in payload or payload["dev_warning"] is None


def test_verify_email_with_valid_token(monkeypatch):
    async def fake_verify_email(self, token):
        user = make_user()
        user.email_verified = True
        return user

    monkeypatch.setattr(AuthService, "verify_email", fake_verify_email)
    monkeypatch.setattr(EmailService, "send_welcome", lambda self, to, name: {"id": "welcome-test"})

    with TestClient(make_app()) as client:
        response = client.post(
            "/api/auth/verify-email",
            json={"token": "valid-token-123"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["email_verified"] is True
    assert "verified" in payload["message"].lower()


def test_verify_email_with_invalid_token(monkeypatch):
    async def fake_verify_email(self, token):
        return None

    monkeypatch.setattr(AuthService, "verify_email", fake_verify_email)

    with TestClient(make_app()) as client:
        response = client.post(
            "/api/auth/verify-email",
            json={"token": "invalid-token"},
        )

    assert response.status_code == 400
    payload = response.json()
    assert "Invalid" in payload["detail"] or "expired" in payload["detail"].lower()


# ─── Avatar Route Tests ──────────────────────────────────────────────────────


def test_upload_avatar_refreshes_user_after_audit_before_response(monkeypatch):
    """Upload route should refresh the user after audit flushes and before serialization."""
    user = make_user()
    fake_db = SimpleNamespace(refresh=AsyncMock())

    async def fake_db_dependency():
        yield fake_db

    async def fake_upload_avatar(self, user_id, file):
        return "https://abc.supabase.co/storage/v1/object/public/avatars/avatar.png"

    async def fake_update_avatar(self, current_user, avatar_url=None):
        current_user.avatar_url = avatar_url
        return current_user

    async def fake_audit_log(self, **kwargs):
        return None

    app = make_app()
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = fake_db_dependency
    monkeypatch.setattr(AvatarService, "upload_avatar", fake_upload_avatar)
    monkeypatch.setattr(AuthService, "update_avatar", fake_update_avatar)
    monkeypatch.setattr(AuditService, "log", fake_audit_log)

    with TestClient(app) as client:
        response = client.post(
            "/api/auth/me/avatar",
            files={"file": ("avatar.png", b"avatar-bytes", "image/png")},
        )

    assert response.status_code == 200
    assert response.json()["avatar_url"].endswith("/avatar.png")
    fake_db.refresh.assert_awaited_once_with(user)


def test_delete_avatar_refreshes_user_after_audit_before_response(monkeypatch):
    """Delete route should refresh the user after audit flushes and before serialization."""
    user = make_user()
    user.avatar_url = "https://abc.supabase.co/storage/v1/object/public/avatars/avatar.png"
    fake_db = SimpleNamespace(refresh=AsyncMock())

    async def fake_db_dependency():
        yield fake_db

    async def fake_delete_avatar(self, user_id):
        return None

    async def fake_update_avatar(self, current_user, avatar_url=None):
        current_user.avatar_url = avatar_url
        return current_user

    async def fake_audit_log(self, **kwargs):
        return None

    app = make_app()
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = fake_db_dependency
    monkeypatch.setattr(AvatarService, "delete_avatar", fake_delete_avatar)
    monkeypatch.setattr(AuthService, "update_avatar", fake_update_avatar)
    monkeypatch.setattr(AuditService, "log", fake_audit_log)

    with TestClient(app) as client:
        response = client.delete("/api/auth/me/avatar")

    assert response.status_code == 200
    assert response.json()["avatar_url"] is None
    fake_db.refresh.assert_awaited_once_with(user)


# ─── Dev-token exposure gate (CR-P1-4) ───────────────────────────────────────


def _force_env(monkeypatch, *, debug: bool, app_env: str):
    from app.config import settings

    monkeypatch.setattr(settings, "DEBUG", debug)
    monkeypatch.setattr(settings, "APP_ENV", app_env)


@pytest.mark.parametrize("app_env", ["production", "prod", "release", "staging"])
def test_reset_token_never_exposed_outside_development(monkeypatch, app_env):
    """A production deployment missing RESEND_API_KEY must not echo reset tokens."""
    reset_record = SimpleNamespace(token="hashed", plaintext_token="LEAKED-reset-token", email="victim@example.com")

    async def fake_create_password_reset(self, email):
        return reset_record

    monkeypatch.setattr(AuthService, "create_password_reset", fake_create_password_reset)
    monkeypatch.setattr(EmailService, "__init__", lambda self: setattr(self, "enabled", False))
    _force_env(monkeypatch, debug=True, app_env=app_env)

    with TestClient(make_app()) as client:
        response = client.post(
            "/api/auth/forgot-password",
            json={"email": "victim@example.com"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert "dev_token" not in payload or payload["dev_token"] is None
    assert "LEAKED-reset-token" not in response.text


def test_reset_token_not_exposed_when_debug_is_off(monkeypatch):
    """Even in a development environment, DEBUG=false hides the token."""
    reset_record = SimpleNamespace(token="hashed", plaintext_token="LEAKED-reset-token", email="victim@example.com")

    async def fake_create_password_reset(self, email):
        return reset_record

    monkeypatch.setattr(AuthService, "create_password_reset", fake_create_password_reset)
    monkeypatch.setattr(EmailService, "__init__", lambda self: setattr(self, "enabled", False))
    _force_env(monkeypatch, debug=False, app_env="development")

    with TestClient(make_app()) as client:
        response = client.post(
            "/api/auth/forgot-password",
            json={"email": "victim@example.com"},
        )

    assert response.status_code == 200
    assert "LEAKED-reset-token" not in response.text


def test_reset_token_exposed_in_local_development(monkeypatch):
    """DEBUG + development keeps the local convenience fallback working."""
    reset_record = SimpleNamespace(token="hashed", plaintext_token="local-reset-token", email="dev@example.com")

    async def fake_create_password_reset(self, email):
        return reset_record

    monkeypatch.setattr(AuthService, "create_password_reset", fake_create_password_reset)
    monkeypatch.setattr(EmailService, "__init__", lambda self: setattr(self, "enabled", False))
    _force_env(monkeypatch, debug=True, app_env="development")

    with TestClient(make_app()) as client:
        response = client.post(
            "/api/auth/forgot-password",
            json={"email": "dev@example.com"},
        )

    assert response.json()["dev_token"] == "local-reset-token"


def test_verification_token_never_exposed_outside_development(monkeypatch):
    """Same gate applies to the email-verification resend endpoint."""
    verification_record = SimpleNamespace(token="hashed", plaintext_token="LEAKED-verification-token")

    async def fake_create_email_verification(self, email):
        return verification_record

    monkeypatch.setattr(AuthService, "create_email_verification", fake_create_email_verification)
    monkeypatch.setattr(EmailService, "__init__", lambda self: setattr(self, "enabled", False))
    _force_env(monkeypatch, debug=True, app_env="production")

    with TestClient(make_app()) as client:
        response = client.post(
            "/api/auth/send-verification",
            json={"email": "victim@example.com"},
        )

    assert response.status_code == 200
    assert "LEAKED-verification-token" not in response.text
