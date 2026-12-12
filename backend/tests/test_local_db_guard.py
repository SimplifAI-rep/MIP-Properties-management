import sys

import pytest

from app.core.config import DEFAULT_DB_PATH
from app.core.local_db_guard import (
    confirm_destructive,
    require_local_sqlite,
    sqlite_file_from_url,
)


def test_sqlite_file_from_render_url():
    path = sqlite_file_from_url("sqlite:////var/data/simplifai.db")
    assert path is not None
    assert path.as_posix().endswith("/var/data/simplifai.db")


def test_require_local_sqlite_allows_project_db():
    url = "sqlite:///" + str(DEFAULT_DB_PATH).replace("\\", "/")
    resolved = require_local_sqlite(url, action="rebuild")
    assert resolved == DEFAULT_DB_PATH.resolve()


def test_require_local_sqlite_allows_temp_copy(tmp_path):
    target = tmp_path / "copy.db"
    url = "sqlite:///" + str(target).replace("\\", "/")
    resolved = require_local_sqlite(url, action="rebuild")
    assert resolved == target.resolve()


def test_require_local_sqlite_refuses_postgres():
    with pytest.raises(SystemExit, match="non-SQLite"):
        require_local_sqlite("postgresql://user:pass@localhost/simplifai", action="rebuild")


def test_require_local_sqlite_refuses_render_disk():
    with pytest.raises(SystemExit, match="production-looking"):
        require_local_sqlite("sqlite:////var/data/simplifai.db", action="rebuild")


def test_require_local_sqlite_refuses_render_env(monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    url = "sqlite:///" + str(DEFAULT_DB_PATH).replace("\\", "/")
    with pytest.raises(SystemExit, match="Render"):
        require_local_sqlite(url, action="rebuild")


def test_confirm_destructive_requires_yes_when_unattended(monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    with pytest.raises(SystemExit, match="without --yes"):
        confirm_destructive(
            db_path=DEFAULT_DB_PATH,
            yes=False,
            action="rebuild the database",
        )


def test_confirm_destructive_accepts_yes_flag():
    confirm_destructive(
        db_path=DEFAULT_DB_PATH,
        yes=True,
        action="rebuild the database",
    )


def test_confirm_destructive_skips_throwaway_copy(tmp_path):
    confirm_destructive(
        db_path=tmp_path / "copy.db",
        yes=False,
        action="rebuild the database",
        explicit_db=True,
    )


def test_confirm_destructive_cancels_on_eof(monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)

    def _eof(_prompt=""):
        raise EOFError

    monkeypatch.setattr("builtins.input", _eof)
    with pytest.raises(SystemExit, match="Cancelled"):
        confirm_destructive(
            db_path=DEFAULT_DB_PATH,
            yes=False,
            action="rebuild the database",
        )


def test_confirm_destructive_still_protects_app_db_passed_as_db_flag(monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    with pytest.raises(SystemExit, match="without --yes"):
        confirm_destructive(
            db_path=DEFAULT_DB_PATH,
            yes=False,
            action="rebuild the database",
            explicit_db=True,
        )
