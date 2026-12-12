from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app
from app.services.feedback_email import FeedbackEmailError


@pytest.fixture(autouse=True)
def clear_settings_cache():
    from app.core.rate_limit import clear_rate_limit

    get_settings.cache_clear()
    clear_rate_limit("feedback")
    yield
    get_settings.cache_clear()
    clear_rate_limit("feedback")


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_submit_feedback_sends_email(client, monkeypatch):
    monkeypatch.setenv("FEEDBACK_TO_EMAIL", "owner@example.com")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_USERNAME", "sender@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "secret")
    get_settings.cache_clear()

    with patch("app.api.v1.feedback.send_feedback_email") as send_mock:
        response = client.post(
            "/api/v1/feedback",
            json={
                "message": "Please add CSV export for owners",
                "name": "Alex",
                "email": "alex@client.com",
                "page_url": "https://app.example.com/owners",
            },
        )

    assert response.status_code == 200
    assert response.json()["ok"] is True
    send_mock.assert_called_once()
    kwargs = send_mock.call_args.kwargs
    assert kwargs["message"] == "Please add CSV export for owners"
    assert kwargs["name"] == "Alex"
    assert kwargs["reply_email"] == "alex@client.com"


def test_submit_feedback_rate_limit(client, monkeypatch):
    from app.api.v1.feedback import FEEDBACK_MAX_HITS

    monkeypatch.setenv("FEEDBACK_TO_EMAIL", "owner@example.com")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_USERNAME", "sender@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "secret")
    get_settings.cache_clear()

    with patch("app.api.v1.feedback.send_feedback_email"):
        for _ in range(FEEDBACK_MAX_HITS):
            ok = client.post("/api/v1/feedback", json={"message": "Please add a note"})
            assert ok.status_code == 200
        blocked = client.post("/api/v1/feedback", json={"message": "Please add a note"})
    assert blocked.status_code == 429


def test_submit_feedback_requires_message(client):
    response = client.post("/api/v1/feedback", json={"message": "hi"})
    assert response.status_code == 422


def test_submit_feedback_smtp_failure(client, monkeypatch):
    monkeypatch.setenv("FEEDBACK_TO_EMAIL", "owner@example.com")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_USERNAME", "sender@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "secret")
    get_settings.cache_clear()

    with patch(
        "app.api.v1.feedback.send_feedback_email",
        side_effect=FeedbackEmailError("Could not send feedback email. Try again later."),
    ):
        response = client.post(
            "/api/v1/feedback",
            json={"message": "Something broke on deposits"},
        )

    assert response.status_code == 503


def test_send_feedback_email_builds_message(monkeypatch):
    from app.services.feedback_email import send_feedback_email

    monkeypatch.setenv("FEEDBACK_TO_EMAIL", "owner@example.com")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USERNAME", "sender@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "secret")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "noreply@example.com")
    get_settings.cache_clear()
    settings = get_settings()

    smtp_instance = MagicMock()
    smtp_cm = MagicMock()
    smtp_cm.__enter__.return_value = smtp_instance
    smtp_cm.__exit__.return_value = False

    with patch("app.services.feedback_email.smtplib.SMTP", return_value=smtp_cm) as smtp_cls:
        send_feedback_email(
            settings=settings,
            message="Bug on properties table",
            name="Sam",
            reply_email="sam@example.com",
            page_url="/properties",
        )

    smtp_cls.assert_called_once_with("smtp.example.com", 587, timeout=30)
    smtp_instance.starttls.assert_called_once()
    smtp_instance.login.assert_called_once_with("sender@example.com", "secret")
    smtp_instance.send_message.assert_called_once()
    sent = smtp_instance.send_message.call_args.args[0]
    assert sent["To"] == "owner@example.com"
    assert sent["Reply-To"] == "sam@example.com"
    assert "Bug on properties table" in sent.get_content()


def test_manual_feedback_keeps_client_details(monkeypatch):
    from app.services.feedback_email import send_feedback_email

    monkeypatch.setenv("FEEDBACK_TO_EMAIL", "owner@example.com")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_USERNAME", "sender@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "secret")
    get_settings.cache_clear()
    settings = get_settings()

    smtp_instance = MagicMock()
    smtp_cm = MagicMock()
    smtp_cm.__enter__.return_value = smtp_instance
    smtp_cm.__exit__.return_value = False

    with patch("app.services.feedback_email.smtplib.SMTP", return_value=smtp_cm):
        send_feedback_email(
            settings=settings,
            message="Owner asked about −₪18.40 on card ••3848",
            name="Alex",
            reply_email="alex@client.com",
            page_url="https://app.example.com/transactions?owner=levi",
        )

    sent = smtp_instance.send_message.call_args.args[0]
    body = sent.get_content()
    assert "−₪18.40" in body
    assert "••3848" in body
    assert "alex@client.com" in body
    assert "owner=levi" in body
    assert sent["Reply-To"] == "alex@client.com"


def test_automatic_error_report_redacts_details(monkeypatch):
    from app.services.feedback_email import send_feedback_email
    from app.services.feedback_redact import redact_auto_report_text, strip_url_query

    raw = "\n".join(
        [
            "Automatic error report from SimplifAI",
            "Page: Transactions",
            "What the user saw: Something went wrong on our side.",
            "URL: https://app.example.com/transactions?owner=levi&amount=18.40",
            "Technical details:",
            "Could not save expense −₪18.40 for owner@example.com on card ••3848",
            "sqlite3.OperationalError at C:\\Users\\dev\\SimplifAI\\backend\\app\\api.py",
            "id 11111111-2222-4333-8444-555555555555",
        ]
    )
    redacted = redact_auto_report_text(raw)
    assert "Transactions" in redacted
    assert "Something went wrong on our side." in redacted
    assert "−₪18.40" not in redacted
    assert "owner@example.com" not in redacted
    assert "••3848" not in redacted
    assert "owner=levi" not in redacted
    assert "C:\\Users\\dev" not in redacted
    assert "11111111-2222-4333-8444-555555555555" not in redacted
    assert "sqlite3" not in redacted
    assert strip_url_query("https://app.example.com/transactions?owner=levi") == (
        "https://app.example.com/transactions"
    )

    monkeypatch.setenv("FEEDBACK_TO_EMAIL", "owner@example.com")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_USERNAME", "sender@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "secret")
    get_settings.cache_clear()
    settings = get_settings()

    smtp_instance = MagicMock()
    smtp_cm = MagicMock()
    smtp_cm.__enter__.return_value = smtp_instance
    smtp_cm.__exit__.return_value = False

    with patch("app.services.feedback_email.smtplib.SMTP", return_value=smtp_cm):
        send_feedback_email(
            settings=settings,
            message=raw,
            name="SimplifAI automatic error report",
            page_url="https://app.example.com/transactions?owner=levi",
        )

    sent = smtp_instance.send_message.call_args.args[0]
    body = sent.get_content()
    assert sent["Subject"] == "SimplifAI error report"
    assert "−₪18.40" not in body
    assert "owner@example.com" not in body
    assert "owner=levi" not in body
    assert "Page: https://app.example.com/transactions" in body
    assert "Reply-To" not in sent
