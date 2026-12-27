"""Signed-in user sessions stored in an httpOnly cookie."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import get_settings
from app.core.passwords import hash_token, new_token
from app.models.user import User, UserSession

SESSION_COOKIE = "simplifai_session"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def cookie_settings() -> dict:
    public = get_settings().app_public_url.lower()
    https = public.startswith("https://")
    return {
        "httponly": True,
        "secure": https,
        "samesite": "none" if https else "lax",
        "path": "/",
        "max_age": int(get_settings().user_session_hours * 3600),
    }


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(SESSION_COOKIE, token, **cookie_settings())


def clear_session_cookie(response: Response) -> None:
    params = cookie_settings()
    response.delete_cookie(
        SESSION_COOKIE,
        path=params["path"],
        secure=params["secure"],
        httponly=True,
        samesite=params["samesite"],
    )


def create_session(db: Session, user: User) -> str:
    token = new_token()
    hours = get_settings().user_session_hours
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=_utcnow() + timedelta(hours=hours),
        )
    )
    db.commit()
    return token


def delete_session(db: Session, token: str | None) -> None:
    if not token:
        return
    row = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
    if row is not None:
        db.delete(row)
        db.commit()


def user_from_request(request: Request, db: Session) -> User | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    session = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
    if session is None:
        return None
    expires = session.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires < _utcnow():
        db.delete(session)
        db.commit()
        return None
    user = db.get(User, session.user_id)
    if user is None or not user.is_active or user.email_confirmed_at is None:
        return None
    return user


def require_user(request: Request, db: Session = Depends(get_db)) -> User:
    user = user_from_request(request, db)
    if user is None:
        raise HTTPException(status_code=401, detail="Sign in required.")
    return user
