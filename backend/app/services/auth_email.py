"""Send invite, confirmation, and password-reset emails."""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class AuthEmailError(Exception):
    """Raised when an auth email cannot be sent."""


def smtp_configured(settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    return bool(
        settings.smtp_host
        and settings.smtp_username
        and settings.smtp_password
        and (settings.smtp_from_email or settings.smtp_username)
    )


def public_app_url(path: str) -> str:
    base = get_settings().app_public_url.rstrip("/")
    if not path.startswith("/"):
        path = f"/{path}"
    return f"{base}{path}"


def send_auth_email(*, to_email: str, subject: str, body: str) -> None:
    settings = get_settings()
    if settings.auth_dev_log_links:
        logger.warning("AUTH_DEV_LOG_LINKS is on. %s -> %s\n%s", subject, to_email, body)
        return
    if not smtp_configured(settings):
        raise AuthEmailError(
            "Email is not configured. Set SMTP settings before inviting users or resetting passwords."
        )

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from_email or settings.smtp_username
    msg["To"] = to_email
    msg.set_content(body)

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as smtp:
            if settings.smtp_use_tls:
                smtp.starttls()
            smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(msg)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Failed to send auth email")
        raise AuthEmailError(
            "We could not send the email right now. Please try again later."
        ) from exc
