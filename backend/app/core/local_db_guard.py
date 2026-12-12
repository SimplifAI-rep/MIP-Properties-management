"""Keep destructive CLI scripts away from production-looking databases."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from app.core.config import DEFAULT_DB_PATH

_PRODUCTION_MARKERS = (
    "/var/data",
    "\\var\\data",
    "onrender.com",
)


def sqlite_file_from_url(database_url: str) -> Path | None:
    """Return the SQLite file path, or None when the URL is not SQLite."""
    if not database_url.startswith("sqlite"):
        return None
    raw = database_url.removeprefix("sqlite:///")
    if raw in {":memory:", ""}:
        return None
    return Path(raw)


def _normalized(value: str) -> str:
    return value.replace("\\", "/").lower()


def is_production_looking_url(database_url: str) -> bool:
    lowered = _normalized(database_url)
    return any(_normalized(marker) in lowered for marker in _PRODUCTION_MARKERS)


def running_on_render() -> bool:
    return bool(os.environ.get("RENDER") or os.environ.get("RENDER_SERVICE_ID"))


def require_local_sqlite(database_url: str, *, action: str) -> Path:
    """Refuse anything that looks like a hosted or non-SQLite database."""
    if running_on_render():
        raise SystemExit(
            f"Refusing to {action}: this script is local-only and will not run on Render."
        )
    if is_production_looking_url(database_url):
        raise SystemExit(
            f"Refusing to {action}: production-looking database ({database_url}). "
            "These scripts only touch a local SQLite file."
        )
    db_path = sqlite_file_from_url(database_url)
    if db_path is None:
        raise SystemExit(
            f"Refusing to {action}: non-SQLite or in-memory database ({database_url}). "
            "These scripts only touch a local SQLite file."
        )
    resolved = db_path.expanduser().resolve()
    if is_production_looking_url(str(resolved)):
        raise SystemExit(
            f"Refusing to {action}: production-looking path ({resolved}). "
            "These scripts only touch a local SQLite file."
        )
    return resolved


def is_app_database(db_path: Path, *, explicit_db: bool) -> bool:
    """True when the target is the working app database, not a throwaway copy."""
    resolved = db_path.expanduser().resolve()
    if resolved == DEFAULT_DB_PATH.resolve():
        return True
    return not explicit_db


def confirm_destructive(
    *,
    db_path: Path,
    yes: bool,
    action: str,
    explicit_db: bool = False,
) -> None:
    """Require --yes or a typed confirmation before wiping the working database."""
    resolved = db_path.expanduser().resolve()
    if not is_app_database(resolved, explicit_db=explicit_db):
        print(f"{action} on local copy: {resolved}")
        return
    if yes:
        print(f"Confirmed {action}: {resolved}")
        return
    prompt = (
        f"This will {action}:\n  {resolved}\n"
        "Type yes to continue, or re-run with --yes."
    )
    if sys.stdin is not None and sys.stdin.isatty():
        print(prompt)
        try:
            answer = input("> ").strip().lower()
        except EOFError:
            raise SystemExit("Cancelled. Database was not changed.") from None
        if answer not in {"yes", "y"}:
            raise SystemExit("Cancelled. Database was not changed.")
        return
    raise SystemExit(
        f"Refusing to {action} {resolved} without --yes. "
        "These scripts are local-only and will not wipe the app database unattended."
    )
