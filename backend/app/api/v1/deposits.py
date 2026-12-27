from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.user_auth import require_user
from app.schemas import (
    AttachmentRead,
    DepositCreate,
    DepositGap,
    DepositListResponse,
    DepositRead,
    DepositSummary,
    DepositUpdate,
)
from app.services.attachments import add_attachment, list_attachments, remove_attachment
from app.services.deposit_query import (
    create_deposit,
    delete_deposit,
    deposit_to_read,
    find_deposit_gaps,
    get_deposit_summary,
    list_deposits,
    update_deposit,
)
from app.services.holding import write_off_awaiting_to_buffer
from app.models.deposit import Deposit
from app.models.owner import Owner

router = APIRouter(prefix="/deposits", tags=["deposits"], dependencies=[Depends(require_user)])


@router.get("", response_model=DepositListResponse)
def get_deposits(
    property_id: UUID | None = None,
    property_ids: list[UUID] | None = Query(None),
    client_prop_id: str | None = None,
    client_prop_ids: list[str] | None = Query(None),
    owner_id: UUID | None = None,
    owner_ids: list[UUID] | None = Query(None),
    property_status: str | None = Query(
        None, pattern="^(active|inactive)$", description="Filter by property status"
    ),
    date_from: date | None = None,
    date_to: date | None = None,
    min_amount: Decimal | None = None,
    max_amount: Decimal | None = None,
    source_file: str | None = None,
    needs_review: bool | None = None,
    review_reason: str | None = None,
    is_rental_income: bool | None = None,
    include_running_balance: bool = Query(True),
    sort_by: str | None = Query(None, pattern="^(transaction_date|created_at)$"),
    sort_dir: str | None = Query(None, pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=2000),
    db: Session = Depends(get_db),
) -> DepositListResponse:
    items, total = list_deposits(
        db,
        property_id=property_id,
        property_ids=property_ids,
        client_prop_id=client_prop_id,
        client_prop_ids=client_prop_ids,
        owner_id=owner_id,
        owner_ids=owner_ids,
        property_status=property_status,
        date_from=date_from,
        date_to=date_to,
        min_amount=min_amount,
        max_amount=max_amount,
        source_file=source_file,
        needs_review=needs_review,
        review_reason=review_reason,
        is_rental_income=is_rental_income,
        page=page,
        page_size=page_size,
        include_running_balance=include_running_balance,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
    return DepositListResponse(
        items=items, total=total, page=page, page_size=page_size
    )


@router.post("", response_model=DepositRead, status_code=201)
def post_deposit(
    payload: DepositCreate,
    db: Session = Depends(get_db),
) -> DepositRead:
    return create_deposit(db, payload)


@router.get("/summary", response_model=DepositSummary)
def deposit_summary(
    property_id: UUID | None = None,
    client_prop_id: str | None = None,
    owner_id: UUID | None = None,
    property_status: str | None = Query(
        None, pattern="^(active|inactive)$", description="Filter by property status"
    ),
    date_from: date | None = None,
    date_to: date | None = None,
    min_amount: Decimal | None = None,
    max_amount: Decimal | None = None,
    source_file: str | None = None,
    needs_review: bool | None = None,
    is_rental_income: bool | None = None,
    include_all: bool = False,
    db: Session = Depends(get_db),
) -> DepositSummary:
    data = get_deposit_summary(
        db,
        property_id=property_id,
        client_prop_id=client_prop_id,
        owner_id=owner_id,
        property_status=property_status,
        date_from=date_from,
        date_to=date_to,
        min_amount=min_amount,
        max_amount=max_amount,
        source_file=source_file,
        needs_review=needs_review,
        is_rental_income=is_rental_income,
        include_all=include_all,
    )
    return DepositSummary(**data)


@router.get("/gaps", response_model=list[DepositGap])
def deposit_gaps(
    year: int | None = None,
    month: int | None = Query(None, ge=1, le=12),
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
) -> list[DepositGap]:
    return find_deposit_gaps(
        db,
        year=year,
        month=month,
        date_from=date_from,
        date_to=date_to,
    )


@router.get("/{deposit_id}/attachments", response_model=list[AttachmentRead])
def get_deposit_attachments(
    deposit_id: UUID,
    db: Session = Depends(get_db),
) -> list[AttachmentRead]:
    return list_attachments(db, "deposit", deposit_id)


@router.post("/{deposit_id}/attachments", response_model=list[AttachmentRead])
async def post_deposit_attachment(
    deposit_id: UUID,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> list[AttachmentRead]:
    content = await file.read()
    return add_attachment(
        db,
        "deposit",
        deposit_id,
        filename=file.filename or "attachment",
        content=content,
        content_type=file.content_type,
    )


@router.delete("/{deposit_id}/attachments/{attachment_id}", response_model=list[AttachmentRead])
def delete_deposit_attachment(
    deposit_id: UUID,
    attachment_id: str,
    db: Session = Depends(get_db),
) -> list[AttachmentRead]:
    return remove_attachment(db, "deposit", deposit_id, attachment_id)


@router.patch("/{deposit_id}", response_model=DepositRead)
def patch_deposit(
    deposit_id: UUID,
    payload: DepositUpdate,
    db: Session = Depends(get_db),
) -> DepositRead:
    return update_deposit(db, deposit_id, payload)


@router.post("/{deposit_id}/write-off-to-buffer", response_model=DepositRead)
def write_off_deposit_to_buffer(
    deposit_id: UUID,
    db: Session = Depends(get_db),
) -> DepositRead:
    deposit = db.get(Deposit, deposit_id)
    if deposit is None:
        raise HTTPException(status_code=404, detail="Advance not found")
    try:
        buffer = write_off_awaiting_to_buffer(db, deposit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    db.refresh(deposit)
    owner = db.get(Owner, buffer.owner_id)
    return deposit_to_read(
        deposit,
        buffer.name,
        owner.name if owner else "",
        None,
        buffer.client_prop_id,
    )


@router.delete("/{deposit_id}", status_code=204)
def remove_deposit(
    deposit_id: UUID,
    db: Session = Depends(get_db),
) -> None:
    delete_deposit(db, deposit_id)
