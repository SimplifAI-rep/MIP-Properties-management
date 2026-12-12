"""Simple admin session tokens (HMAC). No user accounts — password from env only."""

from __future__ import annotations

import hashlib
import hmac
import time
from collections import defaultdict
from typing import Optional

from fastapi import Header, HTTPException, Request

from app.core.config import get_settings

TOKEN_PREFIX = "sa1"
LOGIN_MAX_ATTEMPTS = 10
LOGIN_WINDOW_SECONDS = 15 * 60
_login_attempts: dict[str, list[float]] = defaultdict(list)


def _secret() -> str:
    settings = get_settings()
    custom = settings.admin_token_secret.strip()
    if custom:
        return hashlib.sha256(
            f"simplifai-admin-token:{custom}".encode("utf-8")
        ).hexdigest()
    # Default: derive a stable signing key from the admin password.
    return hashlib.sha256(
        f"simplifai-admin:{settings.admin_password}".encode("utf-8")
    ).hexdigest()


def admin_password_configured() -> bool:
    return bool(get_settings().admin_password.strip())


def create_admin_token() -> tuple[str, int]:
    """Return (token, expires_at_unix)."""
    settings = get_settings()
    if not settings.admin_password.strip():
        raise HTTPException(
            status_code=503,
            detail="Admin login is not configured (set ADMIN_PASSWORD).",
        )
    expires_at = int(time.time()) + int(settings.admin_token_hours * 3600)
    payload = f"{TOKEN_PREFIX}:{expires_at}"
    signature = hmac.new(
        _secret().encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{payload}:{signature}", expires_at


def verify_admin_token(token: str | None) -> bool:
    if not token or not admin_password_configured():
        return False
    parts = token.strip().split(":")
    if len(parts) != 3 or parts[0] != TOKEN_PREFIX:
        return False
    _, expires_raw, signature = parts
    try:
        expires_at = int(expires_raw)
    except ValueError:
        return False
    if expires_at < int(time.time()):
        return False
    payload = f"{TOKEN_PREFIX}:{expires_at}"
    expected = hmac.new(
        _secret().encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


def verify_admin_password(password: str) -> bool:
    settings = get_settings()
    configured = settings.admin_password
    if not configured.strip():
        return False
    return hmac.compare_digest(configured, password)


def _client_key(request: Request | None) -> str:
    if request is None or request.client is None:
        return "unknown"
    return request.client.host or "unknown"


def check_admin_login_rate_limit(request: Request | None) -> None:
    """Block brute-force admin login attempts from the same address."""
    key = _client_key(request)
    now = time.time()
    recent = [stamp for stamp in _login_attempts[key] if now - stamp < LOGIN_WINDOW_SECONDS]
    if len(recent) >= LOGIN_MAX_ATTEMPTS:
        _login_attempts[key] = recent
        raise HTTPException(
            status_code=429,
            detail="Too many login attempts. Try again later.",
        )
    recent.append(now)
    _login_attempts[key] = recent


def clear_admin_login_rate_limit(request: Request | None) -> None:
    _login_attempts.pop(_client_key(request), None)


def require_admin(
    authorization: Optional[str] = Header(default=None),
) -> str:
    """FastAPI dependency: require a valid admin Bearer token."""
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if not verify_admin_token(token):
        raise HTTPException(
            status_code=401,
            detail="Admin login required for this action.",
        )
    return token or ""
