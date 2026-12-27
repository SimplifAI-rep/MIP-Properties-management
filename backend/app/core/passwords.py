"""Password hashing and the site password rule."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets

PBKDF2_ROUNDS = 210_000
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,32}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

COMMON_PASSWORDS = {
    "password",
    "password1",
    "password12",
    "password123",
    "1234567890",
    "12345678910",
    "qwertyuiop",
    "letmein123",
    "welcome123",
    "admin12345",
    "simplifai1",
    "iloveyou12",
    "abc1234567",
}


def normalize_email(email: str) -> str:
    return email.strip().lower()


def normalize_username(username: str) -> str:
    return username.strip()


def validate_username(username: str) -> str:
    cleaned = normalize_username(username)
    if not USERNAME_RE.fullmatch(cleaned):
        raise ValueError("Username must be 3–32 letters, numbers, or underscores.")
    return cleaned


def validate_email(email: str) -> str:
    cleaned = normalize_email(email)
    if not EMAIL_RE.fullmatch(cleaned) or len(cleaned) > 255:
        raise ValueError("Enter a valid email address.")
    return cleaned


def validate_password(password: str, *, username: str, email: str) -> None:
    if len(password) < 10:
        raise ValueError("Password must be at least 10 characters.")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValueError("Password must include at least one letter and one number.")
    lowered = password.lower()
    if username and username.lower() in lowered:
        raise ValueError("Password cannot contain the username.")
    local = email.split("@", 1)[0].lower() if email else ""
    if local and local in lowered:
        raise ValueError("Password cannot contain the email name.")
    if lowered in COMMON_PASSWORDS:
        raise ValueError("Choose a less common password.")


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ROUNDS,
    ).hex()
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, rounds_raw, salt, digest = stored.split("$", 3)
        rounds = int(rounds_raw)
    except ValueError:
        return False
    if scheme != "pbkdf2_sha256":
        return False
    candidate = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        rounds,
    ).hex()
    return hmac.compare_digest(candidate, digest)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)
