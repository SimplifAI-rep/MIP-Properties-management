from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.core.admin_auth import create_admin_token
from app.core.config import get_settings
from app.core.database import Base
from app.core.passwords import hash_password, hash_token
from app.main import app
from app.models.user import EmailToken, User, UserInvite

pytestmark = pytest.mark.real_auth


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


@pytest.fixture
def client(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _admin_header(monkeypatch) -> dict[str, str]:
    monkeypatch.setenv("ADMIN_PASSWORD", "test-admin-secret")
    get_settings.cache_clear()
    token, _ = create_admin_token()
    return {"Authorization": f"Bearer {token}"}


def test_financial_routes_require_sign_in(client):
    denied = client.get("/api/v1/owners")
    assert denied.status_code == 401
    health = client.get("/api/v1/health")
    assert health.status_code == 200


def test_invite_accept_login_and_logout(client, db, monkeypatch):
    monkeypatch.setenv("AUTH_DEV_LOG_LINKS", "true")
    get_settings.cache_clear()
    headers = _admin_header(monkeypatch)

    invited = client.post(
        "/api/v1/auth/admin/invites",
        json={"email": "pat@example.com"},
        headers=headers,
    )
    assert invited.status_code == 200, invited.text

    invite = db.query(UserInvite).one()
    raw = "invite-token-value-123456"
    invite.token_hash = hash_token(raw)
    db.commit()

    weak = client.post(
        "/api/v1/auth/invites/accept",
        json={"token": raw, "username": "patricia", "password": "short"},
    )
    assert weak.status_code == 400

    accepted = client.post(
        "/api/v1/auth/invites/accept",
        json={"token": raw, "username": "patricia", "password": "correcthorse1"},
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["username"] == "patricia"

    owners = client.get("/api/v1/owners")
    assert owners.status_code == 200

    client.post("/api/v1/auth/logout")
    denied = client.get("/api/v1/owners")
    assert denied.status_code == 401

    bad = client.post(
        "/api/v1/auth/login",
        json={"username": "patricia", "password": "wrong-password"},
    )
    assert bad.status_code == 401

    ok = client.post(
        "/api/v1/auth/login",
        json={"username": "patricia", "password": "correcthorse1"},
    )
    assert ok.status_code == 200
    assert client.get("/api/v1/owners").status_code == 200
    get_settings.cache_clear()


def test_forgot_and_reset_password(client, db, monkeypatch):
    monkeypatch.setenv("AUTH_DEV_LOG_LINKS", "true")
    get_settings.cache_clear()
    user = User(
        username="patricia",
        email="pat@example.com",
        password_hash=hash_password("correcthorse1"),
        email_confirmed_at=datetime.now(timezone.utc),
        is_active=True,
    )
    db.add(user)
    db.commit()

    missing = client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"})
    assert missing.status_code == 200
    assert "If that account exists" in missing.json()["message"]

    sent = client.post("/api/v1/auth/forgot-password", json={"email": "pat@example.com"})
    assert sent.status_code == 200

    raw = "reset-token-value-123456"
    db.add(
        EmailToken(
            user_id=user.id,
            purpose="reset",
            token_hash=hash_token(raw),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        )
    )
    db.commit()

    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw, "password": "newpassword2"},
    )
    assert reset.status_code == 200, reset.text

    old = client.post(
        "/api/v1/auth/login",
        json={"username": "patricia", "password": "correcthorse1"},
    )
    assert old.status_code == 401
    fresh = client.post(
        "/api/v1/auth/login",
        json={"username": "patricia", "password": "newpassword2"},
    )
    assert fresh.status_code == 200
    get_settings.cache_clear()


def test_upload_file_requires_sign_in(client):
    denied = client.get("/api/v1/uploads/00000000-0000-0000-0000-000000000001/file")
    assert denied.status_code == 401
