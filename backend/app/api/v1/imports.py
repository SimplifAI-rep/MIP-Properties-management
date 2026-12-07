import logging
import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.admin_auth import require_admin
from app.core.errors import client_error_detail
from app.schemas import (
    ClientDataImportJobAccepted,
    ClientDataImportJobStatus,
    ClientDataStatusResponse,
)
from app.services.client_data_upload import (
    database_counts,
    expected_file_labels,
    get_skip_report_path,
    stage_client_data_files,
)
from app.services.client_import import MANAGEMENT_FILE, repair_signed_management_amounts
from app.services.import_jobs import (
    create_staged_job_dir,
    enqueue_client_data_import,
    get_import_job,
)

router = APIRouter(prefix="/imports", tags=["imports"])


@router.get("/client-data/status", response_model=ClientDataStatusResponse)
def client_data_status(
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
) -> ClientDataStatusResponse:
    """Current database counts and expected ClientData file roles."""
    return ClientDataStatusResponse(
        database_counts=database_counts(db),
        expected_files=expected_file_labels(),
    )


@router.post(
    "/client-data",
    response_model=ClientDataImportJobAccepted,
    status_code=202,
)
async def import_client_data_files(
    client_list: UploadFile = File(..., description="client list to print.xlsx"),
    past_client_list: UploadFile | None = File(None, description="past client list.xlsx"),
    management: UploadFile = File(..., description="Management expenses sheet.xlsx"),
    bank: UploadFile | None = File(None, description="Bank Account example.xlsx"),
    credit_card_1: UploadFile | None = File(None, description="credit card 1 example.xlsx"),
    credit_card_2: UploadFile | None = File(None, description="credit card 2 example.xlsx"),
    reset: bool = Form(False),
    confirm_reset: bool = Form(False),
    _admin: str = Depends(require_admin),
) -> ClientDataImportJobAccepted:
    """Queue a ClientData Excel import (background job — poll GET .../jobs/{job_id}).

    Required: client_list + management.
    Optional: past_client_list, bank, credit_card_1, credit_card_2.
    Requires admin login. Set reset=true and confirm_reset=true to wipe all
    tables before importing.
    """
    if reset:
        if not confirm_reset:
            raise HTTPException(
                status_code=400,
                detail="confirm_reset must be true when reset is requested",
            )

    job_id, files_dir = create_staged_job_dir()
    try:
        _, files_used = await stage_client_data_files(
            client_list=client_list,
            past_client_list=past_client_list,
            management=management,
            bank=bank,
            credit_card_1=credit_card_1,
            credit_card_2=credit_card_2,
            target_dir=files_dir,
        )
        meta = enqueue_client_data_import(
            job_id=job_id,
            files_used=files_used,
            reset=reset,
        )
    except HTTPException:
        shutil.rmtree(files_dir.parent, ignore_errors=True)
        raise
    except RuntimeError as exc:
        shutil.rmtree(files_dir.parent, ignore_errors=True)
        raise HTTPException(
            status_code=409,
            detail=client_error_detail(exc, "Import is already running."),
        ) from exc
    except Exception:
        shutil.rmtree(files_dir.parent, ignore_errors=True)
        raise

    return ClientDataImportJobAccepted(
        job_id=meta["job_id"],
        status=meta["status"],
        message=meta.get("message") or "Import queued",
    )


@router.get("/client-data/jobs/{job_id}", response_model=ClientDataImportJobStatus)
def client_data_import_job_status(
    job_id: str,
    _admin: str = Depends(require_admin),
) -> ClientDataImportJobStatus:
    """Poll status of a background ClientData import job."""
    meta = get_import_job(job_id)
    if meta is None:
        raise HTTPException(status_code=404, detail="Import job not found")
    return ClientDataImportJobStatus(
        job_id=meta.get("job_id", job_id),
        status=meta.get("status", "unknown"),
        message=meta.get("message") or "",
        error=meta.get("error"),
        reset=bool(meta.get("reset")),
        files_used=list(meta.get("files_used") or []),
        result=meta.get("result"),
        created_at=meta.get("created_at"),
        updated_at=meta.get("updated_at"),
    )


class SignedAmountRepairResponse(BaseModel):
    repaired: int = Field(description="Number of expense/deposit rows updated")
    message: str


@router.post(
    "/client-data/repair-signed-amounts",
    response_model=SignedAmountRepairResponse,
)
async def repair_signed_ledger_amounts(
    management: UploadFile = File(
        ...,
        description="Management expenses sheet (or New Management) .xlsx",
    ),
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
) -> SignedAmountRepairResponse:
    """Fix abs()'d Excel refunds already in the DB without a full re-import.

    Upload only the management workbook. Matches existing ``mgmt:…:r{row}``
    import keys, flips wrong signs, and rewrites keys for future idempotency.
    """
    suffix = Path(management.filename or "management.xlsx").suffix.lower()
    if suffix not in {".xlsx", ".xls"}:
        raise HTTPException(status_code=400, detail="Upload an Excel .xlsx/.xls file")
    with tempfile.TemporaryDirectory(prefix="simplifai-sign-repair-") as tmp:
        tmp_dir = Path(tmp)
        dest = tmp_dir / MANAGEMENT_FILE
        content = await management.read()
        dest.write_bytes(content)
        try:
            repaired = repair_signed_management_amounts(
                db,
                data_dir=tmp_dir,
                management_path=dest,
            )
        except Exception as exc:
            logging.exception("Signed-amount repair failed")
            raise HTTPException(
                status_code=400,
                detail="Could not repair signed amounts.",
            ) from exc
    return SignedAmountRepairResponse(
        repaired=repaired,
        message=(
            f"Updated {repaired} ledger amount sign(s)."
            if repaired
            else "No amount signs needed repair."
        ),
    )


@router.get("/client-data/reports/{report_id}")
def download_client_data_skip_report(
    report_id: str,
    _admin: str = Depends(require_admin),
) -> FileResponse:
    """Download the Excel skip report generated by a client-data import."""
    path = get_skip_report_path(report_id)
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=f"import_skipped_rows_{report_id[:8]}.xlsx",
    )
