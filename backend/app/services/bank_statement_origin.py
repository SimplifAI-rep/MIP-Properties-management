"""Identify rows that came from a bank statement.

Older rows stored source ``bank_statement``. New imports leave Source empty
and keep the bank import key (``bank:...``).
"""

from __future__ import annotations


def list_sort_clause(model, sort_by: str | None, sort_dir: str | None):
    """Order a deposit or expense list. Unknown values keep newest transaction date first."""
    column = model.created_at if sort_by == "created_at" else model.transaction_date
    if sort_dir == "asc":
        return column.asc()
    return column.desc()


def is_bank_statement_row(
    *,
    source: str | None = None,
    import_key: str | None = None,
) -> bool:
    if (source or "").strip() == "bank_statement":
        return True
    key = (import_key or "").strip()
    return key.startswith("bank:")
