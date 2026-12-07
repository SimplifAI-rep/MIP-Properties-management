"""Redact automatic error reports before they are emailed."""

from __future__ import annotations

import re
from urllib.parse import urlsplit, urlunsplit

_EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
_AMOUNT = re.compile(r"[+\-−]?₪\s?\d[\d,]*(?:\.\d{1,2})?")
_CARD = re.compile(r"(?:••|\*\*|xx)\s*\d{4}\b", re.IGNORECASE)
_UUID = re.compile(
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b",
    re.IGNORECASE,
)
_WIN_PATH = re.compile(r"\b[A-Za-z]:\\(?:[^\\\s]+\\)*[^\\\s]+")
_UNIX_PATH = re.compile(r"(?<![\w./])/(?:var|home|Users|tmp|storage)(?:/[\w.-]+)+")
_TRACE = re.compile(
    r"traceback|sqlalchemy|sqlite3|psycopg|uvicorn|fastapi|exception at",
    re.IGNORECASE,
)
_URL = re.compile(r"https?://[^\s]+", re.IGNORECASE)


def strip_url_query(url: str | None) -> str | None:
    if not url:
        return None
    raw = url.strip()
    if not raw:
        return None
    try:
        parts = urlsplit(raw)
    except ValueError:
        return raw.split("?", 1)[0].split("#", 1)[0]
    if parts.scheme or parts.netloc:
        return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
    return raw.split("?", 1)[0].split("#", 1)[0]


def redact_auto_report_text(text: str) -> str:
    """Remove financial and technical details from an automatic error report."""
    lines: list[str] = []
    for line in text.splitlines():
        if _TRACE.search(line):
            lines.append("[redacted technical detail]")
            continue
        cleaned = _URL.sub(lambda match: strip_url_query(match.group(0)) or "", line)
        cleaned = _EMAIL.sub("[redacted email]", cleaned)
        cleaned = _AMOUNT.sub("[redacted amount]", cleaned)
        cleaned = _CARD.sub("[redacted card]", cleaned)
        cleaned = _UUID.sub("[redacted id]", cleaned)
        cleaned = _WIN_PATH.sub("[redacted path]", cleaned)
        cleaned = _UNIX_PATH.sub("[redacted path]", cleaned)
        lines.append(cleaned)
    redacted = "\n".join(lines).strip()
    if len(redacted) > 2000:
        return redacted[:2000] + "\n[truncated]"
    return redacted


def is_automatic_error_report(name: str | None) -> bool:
    return (name or "").strip().lower().startswith("simplifai automatic error")
