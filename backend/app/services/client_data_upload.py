"""Stage uploaded ClientData Excel files and run the full import pipeline."""

from __future__ import annotations

import gc
import shutil
import tempfile
import uuid
from collections.abc import Callable
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import Base, SessionLocal, engine, init_db
from app.models.bank_account import BankAccount
from app.models.deposit import Deposit
from app.models.expense import Expense
from app.models.owner import Owner
from app.models.property import Property
from app.schemas import ClientDataImportCounts, ClientDataImportResponse
from app.services.client_import import (
    BANK_FILE,
    CLIENT_DATA_DIR,
    CLIENT_LIST_FILE,
    CREDIT_CARD_FILES,
    MANAGEMENT_FILE,
    PAST_CLIENT_LIST_FILE,
    build_skip_report_excel,
    import_client_data,
)
from app.services.document_storage import get_storage_root

# Canonical filenames expected by ClientDataImportService
FILE_ROLES: dict[str, str] = {
    "client_list": CLIENT_LIST_FILE,
    "past_client_list": PAST_CLIENT_LIST_FILE,
    "management": MANAGEMENT_FILE,
    "bank": BANK_FILE,
    "credit_card_1": CREDIT_CARD_FILES[0],
    "credit_card_2": CREDIT_CARD_FILES[1],
}

REQUIRED_ROLES = ("client_list", "management")
MAX_CLIENT_DATA_BYTES = 50 * 1024 * 1024
ALLOWED_SUFFIXES = {".xlsx", ".xls"}

ProgressCallback = Callable[[str], None]


def expected_file_labels() -> list[str]:
    return [
        f"{role} → {filename}"
        for role, filename in FILE_ROLES.items()
    ]


def database_counts(db: Session) -> ClientDataImportCounts:
    properties_total = db.scalar(select(func.count()).select_from(Property)) or 0
    properties_active = (
        db.scalar(
            select(func.count()).select_from(Property).where(Property.status == "active")
        )
        or 0
    )
    return ClientDataImportCounts(
        owners=db.scalar(select(func.count()).select_from(Owner)) or 0,
        properties=properties_total,
        properties_active=properties_active,
        properties_inactive=max(properties_total - properties_active, 0),
        bank_accounts=db.scalar(select(func.count()).select_from(BankAccount)) or 0,
        expenses=db.scalar(select(func.count()).select_from(Expense)) or 0,
        deposits=db.scalar(select(func.count()).select_from(Deposit)) or 0,
    )


def reset_database() -> None:
    """Drop and recreate all tables (destructive)."""
    engine.dispose()
    Base.metadata.drop_all(bind=engine)
    init_db()
    gc.collect()


async def _read_excel_upload(upload: UploadFile | None, *, role: str) -> bytes | None:
    if upload is None or not upload.filename:
        return None
    suffix = Path(upload.filename).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(
            status_code=400,
            detail=f"{role}: unsupported file type '{suffix}'. Use .xlsx or .xls",
        )
    content = await upload.read()
    if not content:
        raise HTTPException(status_code=400, detail=f"{role}: file is empty")
    if len(content) > MAX_CLIENT_DATA_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"{role}: file exceeds {MAX_CLIENT_DATA_BYTES // (1024 * 1024)} MB",
        )
    return content


async def stage_client_data_files(
    *,
    client_list: UploadFile | None,
    past_client_list: UploadFile | None = None,
    management: UploadFile | None = None,
    bank: UploadFile | None = None,
    credit_card_1: UploadFile | None = None,
    credit_card_2: UploadFile | None = None,
    target_dir: Path | None = None,
) -> tuple[Path, list[str]]:
    """Write uploads into a ClientData-shaped directory.

    If target_dir is set, files are written there (job staging).
    Otherwise a temporary directory is created.
    """
    uploads = {
        "client_list": client_list,
        "past_client_list": past_client_list,
        "management": management,
        "bank": bank,
        "credit_card_1": credit_card_1,
        "credit_card_2": credit_card_2,
    }

    staged: dict[str, bytes] = {}
    for role, upload in uploads.items():
        content = await _read_excel_upload(upload, role=role)
        if content is not None:
            staged[role] = content

    missing = [role for role in REQUIRED_ROLES if role not in staged]
    if missing:
        raise HTTPException(
            status_code=400,
            detail=(
                "Missing required files: "
                + ", ".join(f"{role} ({FILE_ROLES[role]})" for role in missing)
            ),
        )

    owns_temp = target_dir is None
    temp_dir = target_dir or Path(tempfile.mkdtemp(prefix="simplifai-client-data-"))
    temp_dir.mkdir(parents=True, exist_ok=True)
    files_used: list[str] = []
    try:
        for role, content in staged.items():
            filename = FILE_ROLES[role]
            (temp_dir / filename).write_bytes(content)
            files_used.append(filename)
            # Drop bytes from memory ASAP after write
            staged[role] = b""
        dest_past = temp_dir / PAST_CLIENT_LIST_FILE
        default_past = CLIENT_DATA_DIR / PAST_CLIENT_LIST_FILE
        if not dest_past.exists() and default_past.exists():
            shutil.copy2(default_past, dest_past)
            files_used.append(PAST_CLIENT_LIST_FILE)
    except Exception:
        if owns_temp:
            shutil.rmtree(temp_dir, ignore_errors=True)
        raise
    finally:
        staged.clear()
        gc.collect()

    return temp_dir, files_used


def run_client_data_import(
    *,
    data_dir: Path,
    files_used: list[str],
    reset: bool,
    db: Session,
    progress: ProgressCallback | None = None,
) -> ClientDataImportResponse:
    def report(message: str) -> None:
        if progress:
            progress(message)

    work_db = db
    owns_session = False
    try:
        if reset:
            report("Resetting database…")
            db.close()
            reset_database()
            work_db = SessionLocal()
            owns_session = True

        report("Importing ClientData files…")
        stats = import_client_data(work_db, data_dir=data_dir, progress=progress)
        verified_deposits = 0
        verified_expenses = 0
        last_verification_date = None
        if reset:
            report("Marking imported history as verified…")
            from app.services.bank_settings import mark_reset_import_verified

            verified_deposits, verified_expenses, last_verification_date = (
                mark_reset_import_verified(work_db)
            )
        counts = database_counts(work_db)

        report("Building skip report…")
        report_id = None
        report_url = None
        skipped_total = len(stats.skipped_rows) + getattr(stats, "skipped_rows_omitted", 0)
        if stats.skipped_rows or stats.rows_seen:
            report_id = uuid.uuid4().hex
            report_dir = get_storage_root() / "import_reports"
            report_dir.mkdir(parents=True, exist_ok=True)
            report_path = report_dir / f"{report_id}_skipped_rows.xlsx"
            report_path.write_bytes(build_skip_report_excel(stats))
            report_url = f"/api/v1/imports/client-data/reports/{report_id}"

        return ClientDataImportResponse(
            reset=reset,
            files_used=files_used,
            owners_created=stats.owners_created,
            properties_created=stats.properties_created,
            bank_accounts_created=stats.bank_accounts_created,
            expenses_created=stats.expenses_created,
            expenses_skipped=stats.expenses_skipped,
            deposits_created=stats.deposits_created,
            deposits_skipped=stats.deposits_skipped,
            rows_seen=stats.rows_seen,
            rows_skipped_empty=stats.rows_skipped_empty,
            needs_review_created=stats.needs_review_created,
            properties_marked_active=stats.properties_marked_active,
            properties_marked_inactive=stats.properties_marked_inactive,
            properties_active=stats.properties_active,
            properties_inactive=stats.properties_inactive,
            properties_active_ids=list(stats.properties_active_ids),
            properties_inactive_ids=list(stats.properties_inactive_ids),
            skipped_row_count=skipped_total,
            skip_reason_counts=dict(stats.skip_reason_counts),
            incomplete_reason_counts=dict(stats.incomplete_reason_counts),
            skip_report_id=report_id,
            skip_report_url=report_url,
            warnings=stats.warnings[:100],
            errors=stats.errors[:100],
            database_counts=counts,
            verified_deposits=verified_deposits,
            verified_expenses=verified_expenses,
            last_verification_date=last_verification_date,
        )
    finally:
        if owns_session:
            work_db.close()
        gc.collect()


def get_skip_report_path(report_id: str) -> Path:
    safe_id = Path(report_id).name
    if safe_id != report_id or not report_id.isalnum():
        raise HTTPException(status_code=400, detail="Invalid report id")
    from app.services.document_storage import resolve_stored_file

    path = resolve_stored_file(f"import_reports/{safe_id}_skipped_rows.xlsx")
    if not path.exists():
        raise HTTPException(status_code=404, detail="Skip report not found")
    return path
