from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.admin_auth import (
    admin_password_configured,
    check_admin_login_rate_limit,
    clear_admin_login_rate_limit,
    create_admin_token,
    require_admin,
    verify_admin_password,
    verify_admin_token,
)
from app.core.passwords import (
    hash_password,
    hash_token,
    new_token,
    validate_email,
    validate_password,
    validate_username,
    verify_password,
)
from app.core.rate_limit import check_rate_limit, clear_rate_limit
from app.core.user_auth import (
    SESSION_COOKIE,
    clear_session_cookie,
    create_session,
    delete_session,
    require_user,
    set_session_cookie,
    user_from_request,
)
from app.models.user import EmailToken, User, UserInvite
from app.services.auth_email import AuthEmailError, public_app_url, send_auth_email

router = APIRouter(prefix="/auth", tags=["auth"])

INVITE_HOURS = 72
RESET_HOURS = 2
LOGIN_MAX_ATTEMPTS = 10
LOGIN_WINDOW_SECONDS = 15 * 60


class AdminLoginRequest(BaseModel):
    password: str = Field(min_length=1)


class AdminLoginResponse(BaseModel):
    token: str
    expires_at: int
    role: str = "admin"


class AdminSessionResponse(BaseModel):
    authenticated: bool
    role: str | None = None
    configured: bool = False


class UserSessionResponse(BaseModel):
    authenticated: bool
    username: str | None = None
    email: str | None = None


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=200)


class InviteCreateRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)


class InviteAcceptRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=1, max_length=200)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: str = Field(min_length=1, max_length=200)


class ConfirmEmailRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class InviteRead(BaseModel):
    id: str
    email: str
    expires_at: datetime
    accepted_at: datetime | None = None


class UserRead(BaseModel):
    id: str
    username: str
    email: str
    email_confirmed: bool
    is_active: bool


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _bearer_token(authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


@router.post("/admin/login", response_model=AdminLoginResponse)
def admin_login(payload: AdminLoginRequest, request: Request) -> AdminLoginResponse:
    """Exchange the admin password for a session token."""
    check_admin_login_rate_limit(request)
    if not admin_password_configured():
        raise HTTPException(
            status_code=503,
            detail="Admin login is not configured.",
        )
    if not verify_admin_password(payload.password):
        raise HTTPException(status_code=401, detail="Incorrect password.")
    clear_admin_login_rate_limit(request)
    token, expires_at = create_admin_token()
    return AdminLoginResponse(token=token, expires_at=expires_at)


@router.get("/admin/session", response_model=AdminSessionResponse)
def admin_session(
    authorization: str | None = Header(default=None),
) -> AdminSessionResponse:
    """Soft check: returns authenticated true/false without raising."""
    token = _bearer_token(authorization)
    ok = verify_admin_token(token)
    return AdminSessionResponse(
        authenticated=ok,
        role="admin" if ok else None,
        configured=admin_password_configured(),
    )


@router.get("/admin/me", response_model=AdminSessionResponse)
def admin_me(_token: str = Depends(require_admin)) -> AdminSessionResponse:
    """Strict check: 401 if the admin token is missing or invalid."""
    return AdminSessionResponse(authenticated=True, role="admin", configured=True)


@router.get("/session", response_model=UserSessionResponse)
def user_session(request: Request, db: Session = Depends(get_db)) -> UserSessionResponse:
    user = user_from_request(request, db)
    if user is None:
        return UserSessionResponse(authenticated=False)
    return UserSessionResponse(
        authenticated=True,
        username=user.username,
        email=user.email,
    )


@router.post("/login", response_model=UserSessionResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> UserSessionResponse:
    check_rate_limit(
        request,
        bucket="user-login",
        max_hits=LOGIN_MAX_ATTEMPTS,
        window_seconds=LOGIN_WINDOW_SECONDS,
        detail="Too many login attempts. Try again later.",
    )
    username = payload.username.strip()
    user = db.scalar(select(User).where(User.username == username))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect username or password.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="This account is disabled.")
    if user.email_confirmed_at is None:
        raise HTTPException(
            status_code=403,
            detail="Confirm your email before signing in.",
        )
    clear_rate_limit("user-login")
    token = create_session(db, user)
    set_session_cookie(response, token)
    return UserSessionResponse(
        authenticated=True,
        username=user.username,
        email=user.email,
    )


@router.post("/logout", response_model=UserSessionResponse)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> UserSessionResponse:
    delete_session(db, request.cookies.get(SESSION_COOKIE))
    clear_session_cookie(response)
    return UserSessionResponse(authenticated=False)


@router.get("/me", response_model=UserSessionResponse)
def me(user: User = Depends(require_user)) -> UserSessionResponse:
    return UserSessionResponse(
        authenticated=True,
        username=user.username,
        email=user.email,
    )


@router.post("/invites/accept", response_model=UserSessionResponse)
def accept_invite(
    payload: InviteAcceptRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> UserSessionResponse:
    try:
        username = validate_username(payload.username)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    invite = db.scalar(
        select(UserInvite).where(UserInvite.token_hash == hash_token(payload.token.strip()))
    )
    if invite is None or invite.accepted_at is not None:
        raise HTTPException(status_code=400, detail="This invite is invalid or already used.")
    if _as_utc(invite.expires_at) < _utcnow():
        raise HTTPException(status_code=400, detail="This invite has expired.")

    try:
        validate_password(payload.password, username=username, email=invite.email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if db.scalar(select(User).where(User.username == username)):
        raise HTTPException(status_code=400, detail="That username is already taken.")
    if db.scalar(select(User).where(User.email == invite.email)):
        raise HTTPException(status_code=400, detail="That email already has an account.")

    user = User(
        username=username,
        email=invite.email,
        password_hash=hash_password(payload.password),
        email_confirmed_at=_utcnow(),
        is_active=True,
    )
    db.add(user)
    invite.accepted_at = _utcnow()
    db.commit()
    db.refresh(user)

    token = create_session(db, user)
    set_session_cookie(response, token)
    return UserSessionResponse(
        authenticated=True,
        username=user.username,
        email=user.email,
    )


@router.post("/confirm-email")
def confirm_email(
    payload: ConfirmEmailRequest,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    row = db.scalar(
        select(EmailToken).where(
            EmailToken.token_hash == hash_token(payload.token.strip()),
            EmailToken.purpose == "confirm",
        )
    )
    if row is None or row.used_at is not None:
        raise HTTPException(status_code=400, detail="This confirmation link is invalid or already used.")
    if _as_utc(row.expires_at) < _utcnow():
        raise HTTPException(status_code=400, detail="This confirmation link has expired.")
    user = db.get(User, row.user_id)
    if user is None:
        raise HTTPException(status_code=400, detail="This confirmation link is invalid or already used.")
    user.email_confirmed_at = _utcnow()
    row.used_at = _utcnow()
    db.commit()
    return {"message": "Email confirmed. You can sign in now."}


@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    check_rate_limit(
        request,
        bucket="forgot-password",
        max_hits=8,
        window_seconds=15 * 60,
        detail="Too many reset requests. Try again later.",
    )
    generic = {
        "message": "If that account exists, we sent a reset link.",
    }
    try:
        email = validate_email(payload.email)
    except ValueError:
        return generic

    user = db.scalar(select(User).where(User.email == email))
    if user is None or not user.is_active:
        return generic

    raw = new_token()
    db.add(
        EmailToken(
            user_id=user.id,
            purpose="reset",
            token_hash=hash_token(raw),
            expires_at=_utcnow() + timedelta(hours=RESET_HOURS),
        )
    )
    db.commit()
    link = public_app_url(f"/reset-password?token={raw}")
    try:
        send_auth_email(
            to_email=user.email,
            subject="Reset your SimplifAI password",
            body=(
                "Use this link to choose a new SimplifAI password. "
                f"It expires in {RESET_HOURS} hours.\n\n{link}\n"
            ),
        )
    except AuthEmailError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return generic


@router.post("/reset-password")
def reset_password(
    payload: ResetPasswordRequest,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    row = db.scalar(
        select(EmailToken).where(
            EmailToken.token_hash == hash_token(payload.token.strip()),
            EmailToken.purpose == "reset",
        )
    )
    if row is None or row.used_at is not None:
        raise HTTPException(status_code=400, detail="This reset link is invalid or already used.")
    if _as_utc(row.expires_at) < _utcnow():
        raise HTTPException(status_code=400, detail="This reset link has expired.")

    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=400, detail="This reset link is invalid or already used.")
    try:
        validate_password(payload.password, username=user.username, email=user.email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    user.password_hash = hash_password(payload.password)
    row.used_at = _utcnow()
    db.commit()
    return {"message": "Password updated. You can sign in now."}


@router.post("/admin/invites", response_model=InviteRead)
def create_invite(
    payload: InviteCreateRequest,
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
) -> InviteRead:
    try:
        email = validate_email(payload.email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=400, detail="That email already has an account.")

    raw = new_token()
    invite = UserInvite(
        email=email,
        token_hash=hash_token(raw),
        expires_at=_utcnow() + timedelta(hours=INVITE_HOURS),
    )
    db.add(invite)
    db.commit()
    db.refresh(invite)

    link = public_app_url(f"/invite?token={raw}")
    try:
        send_auth_email(
            to_email=email,
            subject="You are invited to SimplifAI",
            body=(
                "You were invited to SimplifAI. Open this link to choose a username "
                f"and password. It expires in {INVITE_HOURS} hours.\n\n{link}\n"
            ),
        )
    except AuthEmailError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return InviteRead(
        id=str(invite.id),
        email=invite.email,
        expires_at=invite.expires_at,
        accepted_at=invite.accepted_at,
    )


@router.get("/admin/invites", response_model=list[InviteRead])
def list_invites(
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
) -> list[InviteRead]:
    rows = db.scalars(select(UserInvite).order_by(UserInvite.created_at.desc())).all()
    return [
        InviteRead(
            id=str(row.id),
            email=row.email,
            expires_at=row.expires_at,
            accepted_at=row.accepted_at,
        )
        for row in rows
    ]


@router.get("/admin/users", response_model=list[UserRead])
def list_users(
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
) -> list[UserRead]:
    rows = db.scalars(select(User).order_by(User.username)).all()
    return [
        UserRead(
            id=str(row.id),
            username=row.username,
            email=row.email,
            email_confirmed=row.email_confirmed_at is not None,
            is_active=row.is_active,
        )
        for row in rows
    ]
