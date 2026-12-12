from __future__ import annotations

import mimetypes
import uuid
from pathlib import Path

from fastapi import HTTPException

from app.core.config import PROJECT_ROOT, get_settings

ALLOWED_EXTENSIONS = {
    ".xlsx",
    ".xls",
    ".csv",
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
}

ALLOWED_MIME_TYPES = {
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.ms-excel",
    "text/csv",
    "application/pdf",
    "image/png",
    "image/jpeg",
    "image/webp",
}


def get_storage_root() -> Path:
    settings = get_settings()
    root = Path(settings.storage_dir)
    if not root.is_absolute():
        root = PROJECT_ROOT / root
    root.mkdir(parents=True, exist_ok=True)
    return root


def _looks_like_csv(content: bytes) -> bool:
    if b"\x00" in content[:4096]:
        return False
    sample = content[:4096]
    try:
        sample.decode("utf-8")
        return True
    except UnicodeDecodeError:
        try:
            sample.decode("latin-1")
            return True
        except UnicodeDecodeError:
            return False


def _content_matches_suffix(suffix: str, content: bytes) -> bool:
    if suffix == ".pdf":
        return content.startswith(b"%PDF")
    if suffix == ".png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")
    if suffix in {".jpg", ".jpeg"}:
        return content.startswith(b"\xff\xd8\xff")
    if suffix == ".webp":
        return len(content) >= 12 and content.startswith(b"RIFF") and content[8:12] == b"WEBP"
    if suffix == ".xlsx":
        return content.startswith(b"PK\x03\x04")
    if suffix == ".xls":
        return content.startswith(b"\xd0\xcf\x11\xe0")
    if suffix == ".csv":
        return _looks_like_csv(content)
    return False


def validate_upload(filename: str, content: bytes, mime_type: str | None) -> str:
    settings = get_settings()
    if len(content) > settings.upload_max_bytes:
        raise ValueError(
            f"File exceeds maximum size of {settings.upload_max_bytes // (1024 * 1024)} MB"
        )

    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type '{suffix}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
        )

    guessed = mimetypes.guess_type(filename)[0]
    resolved_mime = mime_type or guessed or "application/octet-stream"
    if resolved_mime in {"application/octet-stream", "binary/octet-stream"} and guessed:
        resolved_mime = guessed
    if resolved_mime not in ALLOWED_MIME_TYPES:
        raise ValueError(f"Unsupported MIME type: {resolved_mime}")
    if not _content_matches_suffix(suffix, content):
        raise ValueError("File contents do not match the file type.")

    return resolved_mime


def resolve_stored_file(stored_path: str) -> Path:
    """Return a stored file path only when it stays inside the storage root."""
    root = get_storage_root().resolve()
    relative = Path(stored_path)
    if relative.is_absolute() or ".." in relative.parts:
        raise HTTPException(status_code=400, detail="Invalid stored file path")
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise HTTPException(status_code=400, detail="Invalid stored file path")
    return path


def save_upload_file(
    *,
    filename: str,
    content: bytes,
    mime_type: str,
    property_id: uuid.UUID | None = None,
    owner_id: uuid.UUID | None = None,
) -> str:
    root = get_storage_root()
    if owner_id and property_id:
        folder = root / str(owner_id) / str(property_id)
    elif owner_id:
        folder = root / str(owner_id) / "pending"
    else:
        folder = root / "pending"
    folder.mkdir(parents=True, exist_ok=True)

    safe_name = Path(filename).name
    stored_name = f"{uuid.uuid4().hex}_{safe_name}"
    path = (folder / stored_name).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("Invalid stored file path")
    path.write_bytes(content)
    return str(path.relative_to(root.resolve())).replace("\\", "/")
