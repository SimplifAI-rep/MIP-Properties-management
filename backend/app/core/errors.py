"""Client-facing error text. Unexpected details stay in logs when debug is off."""

from __future__ import annotations

import logging

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def client_error_detail(exc: BaseException, fallback: str) -> str:
    """Return exception text locally; hide unexpected internals when DEBUG_ERRORS=false."""
    if get_settings().debug_errors:
        text = str(exc).strip()
        return text or fallback
    logger.exception("%s", fallback)
    return fallback
