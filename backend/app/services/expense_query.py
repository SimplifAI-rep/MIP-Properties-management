from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.expense import Expense
from app.models.owner import Owner
from app.models.property import Property
from app.schemas import ExpenseCategoryTotal, ExpenseCreate, ExpenseRead, ExpenseUpdate
from app.services.bank_statement_origin import is_bank_statement_row, list_sort_clause
from app.services.running_balance import compute_running_balances
from app.services.source_file import load_upload_filenames, resolve_source_file
from app.services.holding import (
    clear_unassigned_review,
    keep_created_from_verification,
    reject_unassigned_for_manual_create,
)
from app.services.transaction_filters import (
    apply_expense_list_filters,
    collect_expense_summary_filters,
)


def _normalize_invoice_number(value: str | None) -> str | None:
    text = (value or "").strip()
    return text[:100] if text else None


def expense_to_read(
    expense: Expense,
    property_name: str,
    owner_name: str,
    client_prop_id: str,
    *,
    upload_names: dict[str, str] | None = None,
    balances: dict[tuple[str, str], Decimal] | None = None,
) -> ExpenseRead:
    balance = None
    if balances is not None:
        balance = balances.get(("expense", str(expense.id)))
    return ExpenseRead(
        id=expense.id,
        property_id=expense.property_id,
        client_prop_id=client_prop_id,
        property_name=property_name,
        owner_name=owner_name,
        transaction_date=expense.transaction_date,
        amount=expense.amount,
        currency=expense.currency,
        category=expense.category,
        source=expense.source or "",
        created_at=getattr(expense, "created_at", None),
        from_bank_statement=is_bank_statement_row(
            source=expense.source,
            import_key=getattr(expense, "import_key", None),
        ),
        payment_method=expense.payment_method,
        vendor_name=expense.vendor_name,
        reference=expense.reference,
        description=expense.description,
        notes=expense.notes,
        receipt_ref=expense.receipt_ref,
        invoice_number=getattr(expense, "invoice_number", None),
        source_file=resolve_source_file(
            source_file=expense.source_file,
            receipt_ref=expense.receipt_ref,
            source=expense.source,
            upload_names=upload_names,
        ),
        balance_after=balance,
        reconciled=bool(expense.reconciled),
        paid_by_resident=bool(expense.paid_by_resident),
        paid_by_company=bool(expense.paid_by_company),
        paid_by_owner=bool(expense.paid_by_owner),
        ledger_column=expense.ledger_column,
        needs_review=bool(getattr(expense, "needs_review", False)),
        review_reasons=getattr(expense, "review_reasons", None),
        transaction_ref=getattr(expense, "transaction_ref", None),
        bank_verified_at=getattr(expense, "bank_verified_at", None),
        bank_asmachta=getattr(expense, "bank_asmachta", None),
        bank_reconcile_exclude=bool(
            getattr(expense, "bank_reconcile_exclude", False)
        ),
        cc_verified_at=getattr(expense, "cc_verified_at", None),
        cc_bank_confirmed_at=getattr(expense, "cc_bank_confirmed_at", None),
        cc_settlement_group_id=getattr(expense, "cc_settlement_group_id", None),
        card_last4=getattr(expense, "card_last4", None),
        cc_deferred_until=getattr(expense, "cc_deferred_until", None),
    )


def _validate_expense_enums(
    *,
    category: str,
    source: str,
    payment_method: str,
) -> None:
    """Validate required fields are non-empty. Preferred enums are optional."""
    if not category or not str(category).strip():
        raise HTTPException(status_code=400, detail="category is required")
    if not payment_method or not str(payment_method).strip():
        raise HTTPException(status_code=400, detail="payment_method is required")


def list_expenses(
    db: Session,
    *,
    property_id: UUID | None = None,
    property_ids: list[UUID] | None = None,
    client_prop_id: str | None = None,
    client_prop_ids: list[str] | None = None,
    owner_id: UUID | None = None,
    owner_ids: list[UUID] | None = None,
    property_status: str | None = None,
    category: str | None = None,
    source: str | None = None,
    payment_method: str | None = None,
    card_last4: str | None = None,
    search_text: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    min_amount: Decimal | None = None,
    max_amount: Decimal | None = None,
    source_file: str | None = None,
    needs_review: bool | None = None,
    review_reason: str | None = None,
    paid_by_resident: bool | None = None,
    paid_by_owner: bool | None = None,
    paid_by_company: bool | None = None,
    ledger_column: str | None = None,
    deferred_only: bool = False,
    page: int = 1,
    page_size: int = 50,
    include_running_balance: bool = True,
    sort_by: str | None = None,
    sort_dir: str | None = None,
) -> tuple[list[ExpenseRead], int]:
    page_size = min(max(page_size, 1), 2000)
    page = max(page, 1)

    stmt = (
        select(Expense, Property.name, Owner.name, Property.client_prop_id)
        .join(Property, Expense.property_id == Property.id)
        .join(Owner, Property.owner_id == Owner.id)
    )
    if deferred_only:
        stmt = stmt.order_by(
            Expense.cc_deferred_until.asc(), Expense.transaction_date.desc()
        )
    else:
        stmt = stmt.order_by(list_sort_clause(Expense, sort_by, sort_dir))
    stmt = apply_expense_list_filters(
        stmt,
        property_id=property_id,
        property_ids=property_ids,
        client_prop_id=client_prop_id,
        client_prop_ids=client_prop_ids,
        owner_id=owner_id,
        owner_ids=owner_ids,
        property_status=property_status,
        category=category,
        source=source,
        payment_method=payment_method,
        card_last4=card_last4,
        search_text=search_text,
        date_from=date_from,
        date_to=date_to,
        min_amount=min_amount,
        max_amount=max_amount,
        source_file=source_file,
        needs_review=needs_review,
        review_reason=review_reason,
        paid_by_resident=paid_by_resident,
        paid_by_owner=paid_by_owner,
        paid_by_company=paid_by_company,
        ledger_column=ledger_column,
        deferred_only=deferred_only,
    )

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = db.scalar(count_stmt) or 0

    rows = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    expenses = [row[0] for row in rows]
    upload_names = load_upload_filenames(db, [e.receipt_ref for e in expenses])
    balances = (
        compute_running_balances(db, [e.property_id for e in expenses])
        if include_running_balance and expenses
        else {}
    )
    items = [
        expense_to_read(
            expense,
            property_name,
            owner_name,
            client_prop_id_val,
            upload_names=upload_names,
            balances=balances,
        )
        for expense, property_name, owner_name, client_prop_id_val in rows
    ]
    from app.services.attachments import apply_attachments

    apply_attachments(db, "expense", items, expenses)
    return items, total


def create_expense(db: Session, payload: ExpenseCreate) -> ExpenseRead:
    _validate_expense_enums(
        category=payload.category,
        source=payload.source,
        payment_method=payload.payment_method,
    )

    property_row = db.get(Property, payload.property_id)
    if not property_row:
        raise HTTPException(status_code=404, detail="Property not found")
    reject_unassigned_for_manual_create(property_row)

    if payload.transaction_date is None:
        raise HTTPException(status_code=400, detail="Date is required.")
    if payload.amount is None or payload.amount <= 0:
        raise HTTPException(status_code=400, detail="Amount must be greater than 0.")

    owner = db.get(Owner, property_row.owner_id)
    if not owner:
        raise HTTPException(status_code=404, detail="Owner not found")

    last4 = (payload.card_last4 or "").strip() or None
    if payload.payment_method != "credit_card":
        last4 = None
    elif not last4:
        raise HTTPException(status_code=400, detail="Select a credit card.")
    expense = Expense(
        property_id=payload.property_id,
        transaction_date=payload.transaction_date,
        amount=payload.amount,
        currency=payload.currency,
        category=payload.category,
        source=(payload.source or "").strip(),
        payment_method=payload.payment_method,
        vendor_name=payload.vendor_name,
        reference=payload.reference,
        description=payload.description,
        invoice_number=_normalize_invoice_number(payload.invoice_number),
        card_last4=last4,
        ledger_column=(
            "cash"
            if payload.payment_method == "cash"
            else "owner_paid"
            if payload.paid_by_owner
            else None
        ),
        paid_by_resident=bool(payload.paid_by_resident),
        paid_by_owner=bool(payload.paid_by_owner),
    )
    db.add(expense)
    db.commit()
    db.refresh(expense)
    return expense_to_read(expense, property_row.name, owner.name, property_row.client_prop_id)


def _clear_review_if_complete(expense: Expense, prop: Property | None = None) -> None:
    if prop is not None:
        clear_unassigned_review(expense, prop)
        if getattr(expense, "needs_review", False) and expense.review_reasons:
            return
    if (
        getattr(expense, "needs_review", False)
        and expense.transaction_date is not None
        and expense.amount is not None
        and expense.amount != 0
        and (prop is None or prop.client_prop_id != "UNASSIGNED")
    ):
        expense.needs_review = False
        expense.review_reasons = keep_created_from_verification(expense.review_reasons)


def update_expense(db: Session, expense_id: UUID, payload: ExpenseUpdate) -> ExpenseRead:
    expense = db.get(Expense, expense_id)
    if not expense:
        raise HTTPException(status_code=404, detail="Expense not found")

    data = payload.model_dump(exclude_unset=True)
    if "category" in data or "source" in data or "payment_method" in data:
        _validate_expense_enums(
            category=data.get("category", expense.category),
            source=data.get("source", expense.source),
            payment_method=data.get("payment_method", expense.payment_method),
        )

    property_id = data.get("property_id", expense.property_id)
    property_row = db.get(Property, property_id)
    if not property_row:
        raise HTTPException(status_code=404, detail="Property not found")

    owner = db.get(Owner, property_row.owner_id)
    if not owner:
        raise HTTPException(status_code=404, detail="Owner not found")

    if "source" in data:
        data["source"] = (data.get("source") or "").strip()
    if "invoice_number" in data:
        data["invoice_number"] = _normalize_invoice_number(data.get("invoice_number"))
    for key, value in data.items():
        setattr(expense, key, value)

    if expense.payment_method != "credit_card":
        expense.card_last4 = None
    elif "card_last4" in data:
        last4 = (data.get("card_last4") or "").strip() or None
        expense.card_last4 = last4
        if not last4:
            raise HTTPException(status_code=400, detail="Select a credit card.")
    if expense.payment_method == "cash":
        expense.ledger_column = "cash"
    elif expense.ledger_column == "cash":
        expense.ledger_column = None
    if expense.paid_by_owner:
        expense.ledger_column = "owner_paid"
    elif expense.ledger_column == "owner_paid":
        expense.ledger_column = None

    # Keep description in sync when section/notes style updates are sent
    if "category" in data and "description" not in data and expense.notes:
        expense.description = f"{expense.category} | {expense.notes}"
    elif "category" in data and "description" not in data and not expense.notes:
        expense.description = expense.category
    elif "notes" in data and "description" not in data:
        notes = data.get("notes")
        expense.description = (
            f"{expense.category} | {notes}" if notes else expense.category
        )

    _clear_review_if_complete(expense, property_row)
    db.commit()
    db.refresh(expense)
    return expense_to_read(expense, property_row.name, owner.name, property_row.client_prop_id)


def delete_expense(db: Session, expense_id: UUID) -> None:
    expense = db.get(Expense, expense_id)
    if not expense:
        raise HTTPException(status_code=404, detail="Expense not found")
    db.delete(expense)
    db.commit()


def get_expense_summary(
    db: Session,
    *,
    property_id: UUID | None = None,
    client_prop_id: str | None = None,
    owner_id: UUID | None = None,
    property_status: str | None = None,
    category: str | None = None,
    source: str | None = None,
    payment_method: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    min_amount: Decimal | None = None,
    max_amount: Decimal | None = None,
    source_file: str | None = None,
    needs_review: bool | None = None,
    paid_by_resident: bool | None = None,
    paid_by_owner: bool | None = None,
    paid_by_company: bool | None = None,
    include_all: bool = False,
) -> dict:
    # Default: resident/owner-paid rows are informational only — exclude from company totals.
    # Explicit paid_by_* flags override that default.
    filters, needs_property_join = collect_expense_summary_filters(
        property_id=property_id,
        client_prop_id=client_prop_id,
        owner_id=owner_id,
        property_status=property_status,
        category=category,
        source=source,
        payment_method=payment_method,
        date_from=date_from,
        date_to=date_to,
        min_amount=min_amount,
        max_amount=max_amount,
        source_file=source_file,
        needs_review=needs_review,
        paid_by_resident=paid_by_resident,
        paid_by_owner=paid_by_owner,
        paid_by_company=paid_by_company,
        include_all=include_all,
    )

    amount_stmt = select(func.coalesce(func.sum(Expense.amount), 0))
    count_stmt = select(func.count()).select_from(Expense)
    property_stmt = select(func.count(func.distinct(Expense.property_id))).select_from(
        Expense
    )
    category_stmt = select(
        Expense.category,
        func.coalesce(func.sum(Expense.amount), 0),
        func.count(),
    ).group_by(Expense.category)

    if needs_property_join:
        amount_stmt = amount_stmt.select_from(Expense).join(
            Property, Expense.property_id == Property.id
        )
        count_stmt = count_stmt.join(Property, Expense.property_id == Property.id)
        property_stmt = property_stmt.join(Property, Expense.property_id == Property.id)
        category_stmt = category_stmt.join(Property, Expense.property_id == Property.id)
    elif filters:
        amount_stmt = amount_stmt.select_from(Expense)

    if filters:
        amount_stmt = amount_stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)
        property_stmt = property_stmt.where(*filters)
        category_stmt = category_stmt.where(*filters)

    total_amount = db.scalar(amount_stmt) or 0
    expense_count = db.scalar(count_stmt) or 0
    property_count = db.scalar(property_stmt) or 0

    category_rows = db.execute(category_stmt).all()

    by_category = [
        ExpenseCategoryTotal(
            category=category_name,
            total_amount=total,
            expense_count=count,
        )
        for category_name, total, count in category_rows
    ]

    return {
        "total_amount": total_amount,
        "expense_count": expense_count,
        "property_count": property_count,
        "by_category": by_category,
    }
