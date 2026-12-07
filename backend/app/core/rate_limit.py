"""Simple in-memory request limits. Fine for a single API instance."""

from __future__ import annotations

import time
from collections import defaultdict

from fastapi import HTTPException, Request

_hits: dict[str, list[float]] = defaultdict(list)


def client_key(request: Request | None, bucket: str) -> str:
    host = "unknown"
    if request is not None and request.client is not None and request.client.host:
        host = request.client.host
    return f"{bucket}:{host}"


def check_rate_limit(
    request: Request | None,
    *,
    bucket: str,
    max_hits: int,
    window_seconds: int,
    detail: str,
) -> None:
    key = client_key(request, bucket)
    now = time.time()
    recent = [stamp for stamp in _hits[key] if now - stamp < window_seconds]
    if len(recent) >= max_hits:
        _hits[key] = recent
        raise HTTPException(status_code=429, detail=detail)
    recent.append(now)
    _hits[key] = recent


def clear_rate_limit(bucket: str | None = None) -> None:
    if bucket is None:
        _hits.clear()
        return
    for key in [item for item in _hits if item.startswith(f"{bucket}:")]:
        _hits.pop(key, None)
