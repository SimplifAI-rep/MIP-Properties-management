from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.bank_account import BankAccount
from app.models.deposit import Deposit
from app.models.expected_deposit import ExpectedDeposit
from app.models.owner import Owner
from app.models.property import Property
from app.schemas import DepositCreate, DepositGap, DepositRead, DepositUpdate
from app.services.bank_statement_origin import is_bank_statement_row, list_sort_clause
from app.services.running_balance import compute_running_balances
from app.services.source_file import (
    load_batch_filenames,
    load_upload_filenames,
    resolve_source_file,
)
from app.services.transaction_filters import (
    apply_deposit_list_filters,
    collect_deposit_summary_filters,
    deposit_company_float_clause,
)


def _normalize_invoice_number(value: str | None) -> str | None:
    text = (value or "").strip()
    return text[:100] if text else None


def deposit_to_read(
    deposit: Deposit,
    property_name: str,
    owner_name: str,
    account_number: str | None,
    client_prop_id: str,
    *,
    upload_names: dict[str, str] | None = None,
    batch_names: dict[str, str] | None = None,
    balances: dict[tuple[str, str], Decimal] | None = None,
) -> DepositRead:
    balance = None
    if balances is not None:
        balance = balances.get(("deposit", str(deposit.id)))
    return DepositRead(
        id=deposit.id,
        property_id=deposit.property_id,
        client_prop_id=client_prop_id,
        property_name=property_name,
        owner_name=owner_name,
        bank_account_id=deposit.bank_account_id,
        account_number=account_number,
        transaction_date=deposit.transaction_date,
        amount=deposit.amount,
        currency=deposit.currency,
        reference=deposit.reference,
        description=deposit.description,
        source=deposit.source or "",
        created_at=getattr(deposit, "created_at", None),
        from_bank_statement=is_bank_statement_row(
            source=deposit.source,
            import_key=getattr(deposit, "import_key", None),
        ),
        is_rental_income=bool(deposit.is_rental_income),
        is_payback=bool(getattr(deposit, "is_payback", False)),
        payback_of_expense_id=getattr(deposit, "payback_of_expense_id", None),
        receipt_ref=deposit.receipt_ref,
        invoice_number=getattr(deposit, "invoice_number", None),
        source_file=resolve_source_file(
            source_file=deposit.source_file,
            receipt_ref=deposit.receipt_ref,
            import_batch_id=deposit.import_batch_id,
            source=deposit.source,
            upload_names=upload_names,
            batch_names=batch_names,
        ),
        balance_after=balance,
        needs_review=bool(getattr(deposit, "needs_review", False)),
        review_reasons=getattr(deposit, "review_reasons", None),
        transaction_ref=getattr(deposit, "transaction_ref", None),
        bank_verified_at=getattr(deposit, "bank_verified_at", None),
        bank_asmachta=getattr(deposit, "bank_asmachta", None),
        bank_reconcile_exclude=bool(
            getattr(deposit, "bank_reconcile_exclude", False)
        ),
    )


def list_deposits(
    db: Session,
    *,
    property_id: UUID | None = None,
    property_ids: list[UUID] | None = None,
    client_prop_id: str | None = None,
    client_prop_ids: list[str] | None = None,
    owner_id: UUID | None = None,
    owner_ids: list[UUID] | None = None,
    property_status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    min_amount: Decimal | None = None,
    max_amount: Decimal | None = None,
    source_file: str | None = None,
    needs_review: bool | None = None,
    review_reason: str | None = None,
    is_rental_income: bool | None = None,
    page: int = 1,
    page_size: int = 50,
    include_running_balance: bool = True,
    sort_by: str | None = None,
    sort_dir: str | None = None,
) -> tuple[list[DepositRead], int]:
    page_size = min(max(page_size, 1), 2000)
    page = max(page, 1)

    stmt = (
        select(
            Deposit,
            Property.name,
            Owner.name,
            BankAccount.account_number,
            Property.client_prop_id,
        )
        .join(Property, Deposit.property_id == Property.id)
        .join(Owner, Property.owner_id == Owner.id)
        .outerjoin(BankAccount, Deposit.bank_account_id == BankAccount.id)
        .order_by(list_sort_clause(Deposit, sort_by, sort_dir))
    )
    stmt = apply_deposit_list_filters(
        stmt,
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
    )

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = db.scalar(count_stmt) or 0

    rows = db.execute(
        stmt.offset((page - 1) * page_size).limit(page_size)
    ).all()

    deposits = [row[0] for row in rows]
    upload_names = load_upload_filenames(db, [d.receipt_ref for d in deposits])
    batch_names = load_batch_filenames(db, [d.import_batch_id for d in deposits])
    balances = (
        compute_running_balances(db, [d.property_id for d in deposits])
        if include_running_balance and deposits
        else {}
    )

    items = [
        deposit_to_read(
            deposit,
            property_name,
            owner_name,
            account_number,
            client_prop_id_val,
            upload_names=upload_names,
            batch_names=batch_names,
            balances=balances,
        )
        for deposit, property_name, owner_name, account_number, client_prop_id_val in rows
    ]
    from app.services.attachments import apply_attachments

    apply_attachments(db, "deposit", items, deposits)
    return items, total


def get_deposit_summary(
    db: Session,
    *,
    property_id: UUID | None = None,
    client_prop_id: str | None = None,
    owner_id: UUID | None = None,
    property_status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    min_amount: Decimal | None = None,
    max_amount: Decimal | None = None,
    source_file: str | None = None,
    needs_review: bool | None = None,
    is_rental_income: bool | None = None,
    include_all: bool = False,
) -> dict:
    # Default: rental-income rows are informational only — exclude from company float totals
    # Explicit is_rental_income overrides include_all default.
    filters, needs_property_join = collect_deposit_summary_filters(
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

    amount_stmt = select(func.coalesce(func.sum(Deposit.amount), 0))
    count_stmt = select(func.count()).select_from(Deposit)
    property_stmt = select(func.count(func.distinct(Deposit.property_id))).select_from(
        Deposit
    )

    if needs_property_join:
        amount_stmt = amount_stmt.select_from(Deposit).join(
            Property, Deposit.property_id == Property.id
        )
        count_stmt = count_stmt.join(Property, Deposit.property_id == Property.id)
        property_stmt = property_stmt.join(Property, Deposit.property_id == Property.id)
    elif filters:
        amount_stmt = amount_stmt.select_from(Deposit)

    if filters:
        amount_stmt = amount_stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)
        property_stmt = property_stmt.where(*filters)

    total_amount = db.scalar(amount_stmt) or 0
    deposit_count = db.scalar(count_stmt) or 0
    property_count = db.scalar(property_stmt) or 0

    today = date.today()
    gaps = find_deposit_gaps(db, year=today.year, month=today.month)

    return {
        "total_amount": total_amount,
        "deposit_count": deposit_count,
        "property_count": property_count,
        "missing_deposit_count": len(gaps),
    }


def find_deposit_gaps(
    db: Session,
    *,
    year: int | None = None,
    month: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    property_id: UUID | None = None,
    client_prop_id: str | None = None,
    owner_id: UUID | None = None,
    property_status: str | None = "active",
) -> list[DepositGap]:
    settings = get_settings()
    tolerance = Decimal(str(settings.import_amount_tolerance))

    if year and month:
        from datetime import timedelta

        period_start = date(year, month, 1)
        if month == 12:
            period_end = date(year, 12, 31)
        else:
            period_end = date(year, month + 1, 1) - timedelta(days=1)
    elif date_from and date_to:
        period_start = date_from
        period_end = date_to
    else:
        today = date.today()
        period_start = date(today.year, today.month, 1)
        if today.month == 12:
            period_end = date(today.year, 12, 31)
        else:
            from datetime import timedelta

            next_month = date(today.year, today.month + 1, 1)
            period_end = next_month - timedelta(days=1)

    expected_stmt = (
        select(ExpectedDeposit, Property, Owner)
        .join(Property, ExpectedDeposit.property_id == Property.id)
        .join(Owner, Property.owner_id == Owner.id)
        .where(ExpectedDeposit.active.is_(True))
    )
    if property_status in {"active", "inactive"}:
        expected_stmt = expected_stmt.where(Property.status == property_status)
    if property_id:
        expected_stmt = expected_stmt.where(Property.id == property_id)
    if client_prop_id:
        expected_stmt = expected_stmt.where(
            func.upper(Property.client_prop_id) == client_prop_id.strip().upper()
        )
    if owner_id:
        expected_stmt = expected_stmt.where(Property.owner_id == owner_id)

    expected_rows = db.execute(expected_stmt).all()
    if not expected_rows:
        return []

    property_ids = list({prop.id for _, prop, _ in expected_rows})
    deposits = db.scalars(
        select(Deposit).where(
            and_(
                Deposit.property_id.in_(property_ids),
                Deposit.transaction_date >= period_start,
                Deposit.transaction_date <= period_end,
                deposit_company_float_clause(),
            )
        )
    ).all()
    deposits_by_property: dict[UUID, list[Deposit]] = {}
    for deposit in deposits:
        deposits_by_property.setdefault(deposit.property_id, []).append(deposit)

    gaps: list[DepositGap] = []
    for expected, prop, owner in expected_rows:
        property_deposits = deposits_by_property.get(prop.id, [])
        matched = any(
            abs(dep.amount - expected.amount) <= tolerance for dep in property_deposits
        )
        if not matched:
            gaps.append(
                DepositGap(
                    property_id=prop.id,
                    property_name=prop.name,
                    owner_name=owner.name,
                    expected_amount=expected.amount,
                    due_day=expected.due_day,
                    period_start=period_start,
                    period_end=period_end,
                    status="missing",
                )
            )

    return gaps


def create_deposit(db: Session, payload: DepositCreate) -> DepositRead:
    from app.services.holding import reject_unassigned_for_manual_create

    property_row = db.get(Property, payload.property_id)
    if not property_row:
        raise HTTPException(status_code=404, detail="Property not found")
    reject_unassigned_for_manual_create(property_row)

    if payload.transaction_date is None:
        raise HTTPException(status_code=400, detail="Date is required.")
    if payload.amount is None or payload.amount <= 0:
        raise HTTPException(status_code=400, detail="Amount must be greater than 0.")
    if payload.is_payback and payload.is_rental_income:
        raise HTTPException(
            status_code=400, detail="A payback cannot also be rental income."
        )

    owner = db.get(Owner, property_row.owner_id)
    if not owner:
        raise HTTPException(status_code=404, detail="Owner not found")

    bank_account = None
    account_number = None
    if payload.bank_account_id:
        bank_account = db.get(BankAccount, payload.bank_account_id)
        if not bank_account:
            raise HTTPException(status_code=404, detail="Bank account not found")
        if (
            bank_account.property_id is not None
            and bank_account.property_id != payload.property_id
        ):
            raise HTTPException(
                status_code=400,
                detail="Bank account does not belong to the selected property",
            )
        account_number = bank_account.account_number

    deposit = Deposit(
        bank_account_id=bank_account.id if bank_account else None,
        property_id=payload.property_id,
        transaction_date=payload.transaction_date,
        amount=payload.amount,
        currency=payload.currency,
        reference=payload.reference,
        description=payload.description,
        source=(payload.source or "").strip(),
        invoice_number=_normalize_invoice_number(payload.invoice_number),
        is_rental_income=bool(payload.is_rental_income) and not payload.is_payback,
    )
    from app.services.payback import apply_payback_fields

    apply_payback_fields(
        db,
        deposit,
        is_payback=bool(payload.is_payback),
        payback_of_expense_id=payload.payback_of_expense_id,
    )
    db.add(deposit)
    db.commit()
    db.refresh(deposit)
    return deposit_to_read(
        deposit,
        property_row.name,
        owner.name,
        account_number,
        property_row.client_prop_id,
    )


def update_deposit(db: Session, deposit_id: UUID, payload: DepositUpdate) -> DepositRead:
    deposit = db.get(Deposit, deposit_id)
    if not deposit:
        raise HTTPException(status_code=404, detail="Advance not found")

    data = payload.model_dump(exclude_unset=True)
    property_id = data.get("property_id", deposit.property_id)
    property_row = db.get(Property, property_id)
    if not property_row:
        raise HTTPException(status_code=404, detail="Property not found")

    owner = db.get(Owner, property_row.owner_id)
    if not owner:
        raise HTTPException(status_code=404, detail="Owner not found")

    account_number = None
    if "bank_account_id" in data:
        bank_account_id = data["bank_account_id"]
        if bank_account_id is None:
            deposit.bank_account_id = None
        else:
            bank_account = db.get(BankAccount, bank_account_id)
            if not bank_account:
                raise HTTPException(status_code=404, detail="Bank account not found")
            if (
                bank_account.property_id is not None
                and bank_account.property_id != property_id
            ):
                raise HTTPException(
                    status_code=400,
                    detail="Bank account does not belong to the selected property",
                )
            deposit.bank_account_id = bank_account.id
            account_number = bank_account.account_number
            data.pop("bank_account_id", None)
    elif deposit.bank_account_id:
        bank_account = db.get(BankAccount, deposit.bank_account_id)
        account_number = bank_account.account_number if bank_account else None

    is_payback = data.pop("is_payback", None)
    payback_of_expense_id = data.pop("payback_of_expense_id", None)

    if "source" in data:
        data["source"] = (data.get("source") or "").strip()
    if "invoice_number" in data:
        data["invoice_number"] = _normalize_invoice_number(data.get("invoice_number"))
    for key, value in data.items():
        setattr(deposit, key, value)

    if is_payback is not None or payback_of_expense_id is not None:
        from app.services.payback import apply_payback_fields

        next_is_payback = (
            bool(is_payback) if is_payback is not None else bool(deposit.is_payback)
        )
        next_link = (
            payback_of_expense_id
            if payback_of_expense_id is not None
            else deposit.payback_of_expense_id
        )
        if deposit.is_rental_income and next_is_payback:
            deposit.is_rental_income = False
        apply_payback_fields(
            db,
            deposit,
            is_payback=next_is_payback,
            payback_of_expense_id=next_link,
        )

    from app.services.holding import (
        UNASSIGNED_PROP_ID,
        clear_unassigned_review,
        keep_created_from_verification,
    )

    clear_unassigned_review(deposit, property_row)
    if (
        getattr(deposit, "needs_review", False)
        and deposit.transaction_date is not None
        and deposit.amount is not None
        and deposit.amount > 0
        and property_row.client_prop_id != UNASSIGNED_PROP_ID
        and not (deposit.review_reasons or "")
    ):
        deposit.needs_review = False
        deposit.review_reasons = keep_created_from_verification(deposit.review_reasons)

    db.commit()
    db.refresh(deposit)
    return deposit_to_read(
        deposit,
        property_row.name,
        owner.name,
        account_number,
        property_row.client_prop_id,
    )


def delete_deposit(db: Session, deposit_id: UUID) -> None:
    deposit = db.get(Deposit, deposit_id)
    if not deposit:
        raise HTTPException(status_code=404, detail="Advance not found")
    db.delete(deposit)
    db.commit()
