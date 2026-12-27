from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


def _create_engine():
    settings = get_settings()
    connect_args = {}
    if settings.database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
        _ensure_sqlite_parent_dir(settings.database_url)
    return create_engine(settings.database_url, connect_args=connect_args)


def _ensure_sqlite_parent_dir(database_url: str) -> None:
    """Create parent folders for absolute SQLite paths (e.g. /var/data/simplifai.db)."""
    # sqlite:///relative or sqlite:////absolute
    raw = database_url.removeprefix("sqlite:///")
    if raw.startswith("/") or (len(raw) > 1 and raw[1] == ":"):
        Path(raw).parent.mkdir(parents=True, exist_ok=True)


engine = _create_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def init_db() -> None:
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _ensure_sqlite_upload_nullable_columns()
    _ensure_sqlite_deposit_receipt_ref()
    _ensure_sqlite_source_file_columns()
    _ensure_sqlite_incomplete_transaction_support()
    _ensure_sqlite_bank_reconcile_columns()
    _ensure_sqlite_note_columns()
    _ensure_sqlite_invoice_number_columns()
    _ensure_sqlite_indexes()
    _ensure_expense_amount_allows_refunds()
    _backfill_transaction_refs_and_settings()


def _ensure_sqlite_indexes() -> None:
    """Create filter/sort indexes on existing SQLite DBs (create_all skips them)."""
    settings = get_settings()
    if not settings.database_url.startswith("sqlite"):
        return

    statements = (
        "CREATE INDEX IF NOT EXISTS ix_deposits_property_date ON deposits (property_id, transaction_date)",
        "CREATE INDEX IF NOT EXISTS ix_deposits_date ON deposits (transaction_date)",
        "CREATE INDEX IF NOT EXISTS ix_deposits_source_file ON deposits (source_file)",
        "CREATE INDEX IF NOT EXISTS ix_deposits_needs_review_created ON deposits (needs_review, created_at)",
        "CREATE INDEX IF NOT EXISTS ix_deposits_property_rental_date ON deposits (property_id, is_rental_income, transaction_date)",
        "CREATE INDEX IF NOT EXISTS ix_deposits_transaction_ref ON deposits (transaction_ref)",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_deposits_transaction_ref ON deposits (transaction_ref)",
        "CREATE INDEX IF NOT EXISTS ix_expenses_property_date ON expenses (property_id, transaction_date)",
        "CREATE INDEX IF NOT EXISTS ix_expenses_date ON expenses (transaction_date)",
        "CREATE INDEX IF NOT EXISTS ix_expenses_category ON expenses (category)",
        "CREATE INDEX IF NOT EXISTS ix_expenses_source ON expenses (source)",
        "CREATE INDEX IF NOT EXISTS ix_expenses_source_file ON expenses (source_file)",
        "CREATE INDEX IF NOT EXISTS ix_expenses_needs_review_created ON expenses (needs_review, created_at)",
        "CREATE INDEX IF NOT EXISTS ix_expenses_property_flags_date ON expenses (property_id, paid_by_resident, paid_by_owner, transaction_date)",
        "CREATE INDEX IF NOT EXISTS ix_expenses_ledger_column ON expenses (ledger_column)",
        "CREATE INDEX IF NOT EXISTS ix_expenses_transaction_ref ON expenses (transaction_ref)",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_expenses_transaction_ref ON expenses (transaction_ref)",
        "CREATE INDEX IF NOT EXISTS ix_properties_owner_status ON properties (owner_id, status)",
        "CREATE INDEX IF NOT EXISTS ix_expected_deposits_active_property ON expected_deposits (active, property_id)",
    )
    with engine.begin() as conn:
        for statement in statements:
            conn.exec_driver_sql(statement)


def _ensure_sqlite_deposit_receipt_ref() -> None:
    """Add deposits.receipt_ref for linking file uploads (SQLite only)."""
    settings = get_settings()
    if not settings.database_url.startswith("sqlite"):
        return

    with engine.begin() as conn:
        rows = conn.exec_driver_sql("PRAGMA table_info(deposits)").fetchall()
        if not rows:
            return
        cols = {row[1] for row in rows}
        if "receipt_ref" in cols:
            return
        conn.exec_driver_sql("ALTER TABLE deposits ADD COLUMN receipt_ref VARCHAR(100)")


def _ensure_sqlite_source_file_columns() -> None:
    """Add source_file to deposits/expenses for original upload filenames."""
    settings = get_settings()
    if not settings.database_url.startswith("sqlite"):
        return

    with engine.begin() as conn:
        for table in ("deposits", "expenses"):
            rows = conn.exec_driver_sql(f"PRAGMA table_info({table})").fetchall()
            if not rows:
                continue
            cols = {row[1] for row in rows}
            if "source_file" not in cols:
                conn.exec_driver_sql(
                    f"ALTER TABLE {table} ADD COLUMN source_file VARCHAR(255)"
                )


def _ensure_sqlite_incomplete_transaction_support() -> None:
    """Support incomplete Excel imports: nullable dates, needs_review, refund Amounts."""
    settings = get_settings()
    if not settings.database_url.startswith("sqlite"):
        return

    with engine.begin() as conn:
        for table in ("deposits", "expenses"):
            rows = conn.exec_driver_sql(f"PRAGMA table_info({table})").fetchall()
            if not rows:
                continue
            cols = {row[1]: row for row in rows}
            if "needs_review" not in cols:
                conn.exec_driver_sql(
                    f"ALTER TABLE {table} ADD COLUMN needs_review BOOLEAN NOT NULL DEFAULT 0"
                )
            if "review_reasons" not in cols:
                conn.exec_driver_sql(
                    f"ALTER TABLE {table} ADD COLUMN review_reasons VARCHAR(255)"
                )

        # Rebuild expenses if date is NOT NULL or old amount sign checks remain
        _rebuild_expenses_for_incomplete(conn)
        _rebuild_deposits_for_incomplete(conn)


def _ensure_expense_amount_allows_refunds() -> None:
    """Drop legacy non-negative expense checks so Excel Amount refunds can import."""
    settings = get_settings()
    if settings.database_url.startswith("sqlite"):
        return
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "ALTER TABLE expenses DROP CONSTRAINT IF EXISTS ck_expenses_amount_non_negative"
        )
        conn.exec_driver_sql(
            "ALTER TABLE expenses DROP CONSTRAINT IF EXISTS ck_expenses_amount_positive"
        )


def _rebuild_expenses_for_incomplete(conn) -> None:
    rows = conn.exec_driver_sql("PRAGMA table_info(expenses)").fetchall()
    if not rows:
        return
    cols = {row[1]: row for row in rows}
    date_notnull = bool(cols.get("transaction_date") and cols["transaction_date"][3])
    # Rebuild once if we still have an old amount-sign CHECK on expenses
    checks = conn.exec_driver_sql(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='expenses'"
    ).fetchone()
    sql = (checks[0] or "") if checks else ""
    needs_rebuild = (
        date_notnull
        or "amount > 0" in sql
        or "amount >= 0" in sql
        or "ck_expenses_amount_positive" in sql
        or "ck_expenses_amount_non_negative" in sql
    )
    if not needs_rebuild:
        return

    conn.exec_driver_sql(
        """
        CREATE TABLE IF NOT EXISTS expenses_new (
            id CHAR(36) NOT NULL PRIMARY KEY,
            property_id CHAR(36) NOT NULL,
            transaction_date DATE,
            amount NUMERIC(12, 2) NOT NULL,
            currency VARCHAR(3) NOT NULL,
            category VARCHAR(255) NOT NULL,
            source VARCHAR(50) NOT NULL,
            payment_method VARCHAR(50) NOT NULL,
            vendor_name VARCHAR(255),
            reference VARCHAR(100),
            description TEXT,
            notes TEXT,
            receipt_ref VARCHAR(100),
            reconciled BOOLEAN NOT NULL DEFAULT 0,
            paid_by_resident BOOLEAN NOT NULL DEFAULT 0,
            paid_by_company BOOLEAN NOT NULL DEFAULT 0,
            paid_by_owner BOOLEAN NOT NULL DEFAULT 0,
            ledger_column VARCHAR(50),
            import_key VARCHAR(255),
            source_file VARCHAR(255),
            needs_review BOOLEAN NOT NULL DEFAULT 0,
            review_reasons VARCHAR(255),
            created_at DATETIME NOT NULL DEFAULT (CURRENT_TIMESTAMP),
            updated_at DATETIME NOT NULL DEFAULT (CURRENT_TIMESTAMP),
            CONSTRAINT uq_expenses_import_key UNIQUE (import_key),
            FOREIGN KEY(property_id) REFERENCES properties (id)
        )
        """
    )
    # Copy whatever columns exist
    existing = {row[1] for row in rows}
    optional = [
        "vendor_name",
        "reference",
        "description",
        "notes",
        "receipt_ref",
        "ledger_column",
        "import_key",
        "source_file",
        "needs_review",
        "review_reasons",
        "paid_by_resident",
        "paid_by_company",
        "paid_by_owner",
        "reconciled",
        "created_at",
        "updated_at",
    ]
    select_cols = [
        "id",
        "property_id",
        "transaction_date",
        "amount",
        "currency",
        "category",
        "source",
        "payment_method",
    ]
    for col in optional:
        if col in existing:
            select_cols.append(col)

    insert_cols = list(select_cols)
    # Ensure defaults for new cols if missing from old table
    for col, default in (
        ("needs_review", "0"),
        ("review_reasons", "NULL"),
        ("paid_by_resident", "0"),
        ("paid_by_company", "0"),
        ("paid_by_owner", "0"),
        ("reconciled", "0"),
    ):
        if col not in existing:
            select_cols.append(default)
            insert_cols.append(col)

    conn.exec_driver_sql(
        f"""
        INSERT INTO expenses_new ({", ".join(insert_cols)})
        SELECT {", ".join(select_cols)} FROM expenses
        """
    )
    conn.exec_driver_sql("DROP TABLE expenses")
    conn.exec_driver_sql("ALTER TABLE expenses_new RENAME TO expenses")


def _rebuild_deposits_for_incomplete(conn) -> None:
    rows = conn.exec_driver_sql("PRAGMA table_info(deposits)").fetchall()
    if not rows:
        return
    cols = {row[1]: row for row in rows}
    date_notnull = bool(cols.get("transaction_date") and cols["transaction_date"][3])
    if not date_notnull and "needs_review" in cols:
        return

    existing = {row[1] for row in rows}
    conn.exec_driver_sql(
        """
        CREATE TABLE IF NOT EXISTS deposits_new (
            id CHAR(36) NOT NULL PRIMARY KEY,
            bank_account_id CHAR(36),
            property_id CHAR(36) NOT NULL,
            transaction_date DATE,
            amount NUMERIC(12, 2) NOT NULL,
            currency VARCHAR(3) NOT NULL,
            reference VARCHAR(100),
            description TEXT,
            source VARCHAR(50) NOT NULL,
            import_batch_id CHAR(36),
            is_rental_income BOOLEAN NOT NULL DEFAULT 0,
            import_key VARCHAR(255),
            receipt_ref VARCHAR(100),
            source_file VARCHAR(255),
            needs_review BOOLEAN NOT NULL DEFAULT 0,
            review_reasons VARCHAR(255),
            created_at DATETIME NOT NULL DEFAULT (CURRENT_TIMESTAMP),
            updated_at DATETIME NOT NULL DEFAULT (CURRENT_TIMESTAMP),
            CONSTRAINT uq_deposits_import_key UNIQUE (import_key),
            FOREIGN KEY(bank_account_id) REFERENCES bank_accounts (id),
            FOREIGN KEY(property_id) REFERENCES properties (id),
            FOREIGN KEY(import_batch_id) REFERENCES import_batches (id)
        )
        """
    )
    base = [
        "id",
        "bank_account_id",
        "property_id",
        "transaction_date",
        "amount",
        "currency",
        "reference",
        "description",
        "source",
        "import_batch_id",
        "is_rental_income",
        "import_key",
        "receipt_ref",
        "source_file",
        "created_at",
        "updated_at",
    ]
    select_parts = []
    insert_parts = []
    for col in base:
        if col in existing:
            select_parts.append(col)
            insert_parts.append(col)
    insert_parts.extend(["needs_review", "review_reasons"])
    select_parts.extend(
        [
            "needs_review" if "needs_review" in existing else "0",
            "review_reasons" if "review_reasons" in existing else "NULL",
        ]
    )
    conn.exec_driver_sql(
        f"""
        INSERT INTO deposits_new ({", ".join(insert_parts)})
        SELECT {", ".join(select_parts)} FROM deposits
        """
    )
    conn.exec_driver_sql("DROP TABLE deposits")
    conn.exec_driver_sql("ALTER TABLE deposits_new RENAME TO deposits")


def _ensure_sqlite_bank_reconcile_columns() -> None:
    """Add transaction_ref + bank-verify columns on deposits/expenses (SQLite)."""
    settings = get_settings()
    if not settings.database_url.startswith("sqlite"):
        return

    deposit_cols = {
        "transaction_ref": "VARCHAR(40)",
        "bank_verified_at": "DATETIME",
        "bank_asmachta": "VARCHAR(100)",
        "bank_reconcile_exclude": "BOOLEAN NOT NULL DEFAULT 0",
        "is_payback": "BOOLEAN NOT NULL DEFAULT 0",
        "payback_of_expense_id": "CHAR(36)",
    }
    expense_cols = {
        **deposit_cols,
        "cc_verified_at": "DATETIME",
        "cc_bank_confirmed_at": "DATETIME",
        "cc_settlement_group_id": "CHAR(36)",
        "card_last4": "VARCHAR(8)",
        "cc_deferred_until": "DATE",
    }

    with engine.begin() as conn:
        for table, cols in (("deposits", deposit_cols), ("expenses", expense_cols)):
            rows = conn.exec_driver_sql(f"PRAGMA table_info({table})").fetchall()
            if not rows:
                continue
            existing = {row[1] for row in rows}
            for name, ddl in cols.items():
                if name not in existing:
                    conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")

        # Bank account per-account verification settings
        ba_rows = conn.exec_driver_sql("PRAGMA table_info(bank_accounts)").fetchall()
        if ba_rows:
            existing = {row[1] for row in ba_rows}
            for name, ddl in (
                ("opening_balance", "NUMERIC(14, 2)"),
                ("opening_balance_as_of", "DATE"),
                ("last_verification_date", "DATE"),
                ("is_active", "BOOLEAN NOT NULL DEFAULT 1"),
            ):
                if name not in existing:
                    conn.exec_driver_sql(
                        f"ALTER TABLE bank_accounts ADD COLUMN {name} {ddl}"
                    )

        # Bank reconcile sessions: which operating account
        br_rows = conn.exec_driver_sql(
            "PRAGMA table_info(bank_reconcile_sessions)"
        ).fetchall()
        if br_rows:
            existing = {row[1] for row in br_rows}
            if "bank_account_id" not in existing:
                conn.exec_driver_sql(
                    "ALTER TABLE bank_reconcile_sessions "
                    "ADD COLUMN bank_account_id CHAR(36)"
                )

def _ensure_sqlite_note_columns() -> None:
    """Add optional owner/property notes on existing SQLite databases."""
    settings = get_settings()
    if not settings.database_url.startswith("sqlite"):
        return
    with engine.begin() as conn:
        for table in ("owners", "properties"):
            rows = conn.exec_driver_sql(f"PRAGMA table_info({table})").fetchall()
            if not rows:
                continue
            existing = {row[1] for row in rows}
            if "note" not in existing:
                conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN note TEXT")


def _ensure_sqlite_invoice_number_columns() -> None:
    """Add optional invoice_number and copy existing Excel Reciept values once."""
    settings = get_settings()
    if not settings.database_url.startswith("sqlite"):
        return

    with engine.begin() as conn:
        expense_rows = conn.exec_driver_sql("PRAGMA table_info(expenses)").fetchall()
        if expense_rows:
            existing = {row[1] for row in expense_rows}
            if "invoice_number" not in existing:
                conn.exec_driver_sql(
                    "ALTER TABLE expenses ADD COLUMN invoice_number VARCHAR(100)"
                )
                conn.exec_driver_sql(
                    """
                    UPDATE expenses
                    SET invoice_number = trim(receipt_ref)
                    WHERE receipt_ref IS NOT NULL
                      AND trim(receipt_ref) != ''
                      AND receipt_ref NOT GLOB
                        '????????-????-????-????-????????????'
                    """
                )

        deposit_rows = conn.exec_driver_sql("PRAGMA table_info(deposits)").fetchall()
        if deposit_rows:
            existing = {row[1] for row in deposit_rows}
            if "invoice_number" not in existing:
                conn.exec_driver_sql(
                    "ALTER TABLE deposits ADD COLUMN invoice_number VARCHAR(100)"
                )
                conn.exec_driver_sql(
                    """
                    UPDATE deposits
                    SET invoice_number = trim(reference)
                    WHERE source_file = 'Management expenses sheet.xlsx'
                      AND reference IS NOT NULL
                      AND trim(reference) != ''
                      AND lower(trim(reference)) NOT IN
                        ('t', 'check', 'y', 'cc', 'no', 'from_buffer', 'שק')
                    """
                )


def _backfill_transaction_refs_and_settings() -> None:
    """Backfill missing refs and ensure company bank settings row exists."""
    from app.services.transaction_ref import (
        backfill_missing_transaction_refs,
        ensure_company_bank_settings_row,
        register_transaction_ref_listeners,
    )

    register_transaction_ref_listeners()
    db = SessionLocal()
    try:
        backfill_missing_transaction_refs(db)
        ensure_company_bank_settings_row(db)
        from app.services.holding import ensure_company_holdings

        ensure_company_holdings(db)
        db.commit()
    finally:
        db.close()


def _ensure_sqlite_upload_nullable_columns() -> None:
    """Allow pending image/PDF uploads before a property is matched (SQLite only)."""
    settings = get_settings()
    if not settings.database_url.startswith("sqlite"):
        return

    with engine.begin() as conn:
        rows = conn.exec_driver_sql("PRAGMA table_info(uploaded_documents)").fetchall()
        if not rows:
            return
        # Rebuild table if property_id / owner_id are still NOT NULL
        cols = {row[1]: row for row in rows}
        property_notnull = bool(cols.get("property_id") and cols["property_id"][3])
        owner_notnull = bool(cols.get("owner_id") and cols["owner_id"][3])
        if not property_notnull and not owner_notnull:
            return

        conn.exec_driver_sql(
            """
            CREATE TABLE IF NOT EXISTS uploaded_documents_new (
                id CHAR(36) NOT NULL PRIMARY KEY,
                property_id CHAR(36),
                owner_id CHAR(36),
                filename VARCHAR(255) NOT NULL,
                stored_path VARCHAR(500) NOT NULL,
                mime_type VARCHAR(100) NOT NULL,
                transaction_type VARCHAR(20) NOT NULL,
                status VARCHAR(30) NOT NULL,
                parser VARCHAR(50),
                extraction_json JSON,
                confirmed_json JSON,
                created_at DATETIME NOT NULL DEFAULT (CURRENT_TIMESTAMP),
                FOREIGN KEY(property_id) REFERENCES properties (id),
                FOREIGN KEY(owner_id) REFERENCES owners (id)
            )
            """
        )
        conn.exec_driver_sql(
            """
            INSERT INTO uploaded_documents_new (
                id, property_id, owner_id, filename, stored_path, mime_type,
                transaction_type, status, parser, extraction_json, confirmed_json,
                created_at
            )
            SELECT
                id, property_id, owner_id, filename, stored_path, mime_type,
                transaction_type, status, parser, extraction_json, confirmed_json,
                created_at
            FROM uploaded_documents
            """
        )
        conn.exec_driver_sql("DROP TABLE uploaded_documents")
        conn.exec_driver_sql(
            "ALTER TABLE uploaded_documents_new RENAME TO uploaded_documents"
        )
