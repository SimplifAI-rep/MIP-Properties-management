"""Normalize DepositRead / ExpenseRead into the shared TransactionRead view model."""

from __future__ import annotations

from typing import Any

from app.schemas import TransactionRead
from app.services.bank_statement_origin import is_bank_statement_row


def _expense_notes(item: dict[str, Any]) -> str | None:
    notes = item.get("notes")
    if notes is not None and str(notes).strip():
        return str(notes).strip()
    desc = (item.get("description") or "").strip()
    section = str(item.get("category") or "").strip()
    if not desc:
        return None
    if section and desc.lower().startswith(section.lower()):
        rest = desc[len(section) :].lstrip(" |").strip()
        return rest or None
    return desc or None


def deposit_dict_to_transaction(item: dict[str, Any]) -> dict[str, Any]:
    source = item.get("source")
    if item.get("is_rental_income"):
        section = "Rental income"
    else:
        section = str(source or "Inflow").replace("_", " ")
    return TransactionRead(
        kind="deposit",
        id=item["id"],
        property_id=item["property_id"],
        transaction_date=item.get("transaction_date"),
        amount=item["amount"],
        currency=item.get("currency") or "ILS",
        client_prop_id=item.get("client_prop_id") or "",
        property_name=item.get("property_name") or "",
        owner_name=item.get("owner_name") or "",
        section=section,
        notes=item.get("description") or item.get("notes"),
        company=None,
        payment_method=None,
        source=source,
        created_at=item.get("created_at"),
        receipt_ref=item.get("receipt_ref"),
        invoice_number=item.get("invoice_number"),
        attachments=item.get("attachments") or [],
        source_file=item.get("source_file"),
        balance_after=item.get("balance_after"),
        needs_review=bool(item.get("needs_review")),
        review_reasons=item.get("review_reasons"),
        is_rental_income=bool(item.get("is_rental_income")),
        is_payback=bool(item.get("is_payback")),
        payback_of_expense_id=item.get("payback_of_expense_id"),
        paid_by_resident=None,
        paid_by_owner=None,
        paid_by_company=None,
        ledger_column=None,
        from_bank_statement=bool(item.get("from_bank_statement"))
        or is_bank_statement_row(source=source, import_key=item.get("import_key")),
        transaction_ref=item.get("transaction_ref"),
        bank_verified_at=item.get("bank_verified_at"),
        bank_asmachta=item.get("bank_asmachta"),
        bank_reconcile_exclude=bool(item.get("bank_reconcile_exclude")),
        cc_verified_at=None,
        cc_bank_confirmed_at=None,
        cc_settlement_group_id=None,
    ).model_dump(mode="json")


def expense_dict_to_transaction(item: dict[str, Any]) -> dict[str, Any]:
    source = item.get("source")
    section = item.get("category") or "other"
    return TransactionRead(
        kind="expense",
        id=item["id"],
        property_id=item["property_id"],
        transaction_date=item.get("transaction_date"),
        amount=item["amount"],
        currency=item.get("currency") or "ILS",
        client_prop_id=item.get("client_prop_id") or "",
        property_name=item.get("property_name") or "",
        owner_name=item.get("owner_name") or "",
        section=str(section),
        notes=_expense_notes(item),
        company=item.get("vendor_name") or item.get("company"),
        payment_method=item.get("payment_method"),
        source=source,
        created_at=item.get("created_at"),
        receipt_ref=item.get("receipt_ref"),
        invoice_number=item.get("invoice_number"),
        attachments=item.get("attachments") or [],
        source_file=item.get("source_file"),
        balance_after=item.get("balance_after"),
        needs_review=bool(item.get("needs_review")),
        review_reasons=item.get("review_reasons"),
        is_rental_income=None,
        paid_by_resident=bool(item.get("paid_by_resident")),
        paid_by_owner=bool(item.get("paid_by_owner")),
        paid_by_company=bool(item.get("paid_by_company")),
        ledger_column=item.get("ledger_column"),
        from_bank_statement=bool(item.get("from_bank_statement"))
        or is_bank_statement_row(source=source, import_key=item.get("import_key")),
        transaction_ref=item.get("transaction_ref"),
        bank_verified_at=item.get("bank_verified_at"),
        bank_asmachta=item.get("bank_asmachta"),
        bank_reconcile_exclude=bool(item.get("bank_reconcile_exclude")),
        cc_verified_at=item.get("cc_verified_at"),
        cc_bank_confirmed_at=item.get("cc_bank_confirmed_at"),
        cc_settlement_group_id=item.get("cc_settlement_group_id"),
        card_last4=item.get("card_last4"),
        cc_deferred_until=item.get("cc_deferred_until"),
    ).model_dump(mode="json")


def normalize_transaction_row(kind: str, item: dict[str, Any]) -> dict[str, Any]:
    if kind == "expense":
        return expense_dict_to_transaction(item)
    return deposit_dict_to_transaction(item)
