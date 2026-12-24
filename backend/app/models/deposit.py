from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import TimestampMixin, uuid_pk
from app.core.database import Base


class Deposit(Base, TimestampMixin):
    __tablename__ = "deposits"
    __table_args__ = (
        UniqueConstraint("import_key", name="uq_deposits_import_key"),
        UniqueConstraint("transaction_ref", name="uq_deposits_transaction_ref"),
        Index("ix_deposits_property_date", "property_id", "transaction_date"),
        Index("ix_deposits_date", "transaction_date"),
        Index("ix_deposits_source_file", "source_file"),
        Index("ix_deposits_needs_review_created", "needs_review", "created_at"),
        Index(
            "ix_deposits_property_rental_date",
            "property_id",
            "is_rental_income",
            "transaction_date",
        ),
        Index("ix_deposits_transaction_ref", "transaction_ref"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    # Nullable for management-ledger inflows that are not tied to a bank row
    bank_account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("bank_accounts.id"), nullable=True
    )
    property_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("properties.id"), nullable=False
    )
    # Nullable when imported incomplete (missing Excel date) — needs_review=True
    transaction_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="ILS")
    reference: Mapped[str | None] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    # Optional Excel Reciept / invoice number. Separate from receipt_ref file links.
    invoice_number: Mapped[str | None] = mapped_column(String(100))
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("import_batches.id")
    )
    # True when Excel "Rental income" — tracked rent, not company float inflow
    is_rental_income: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Bank refund / partial return — a separate deposit, not a rewrite of the original
    is_payback: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    payback_of_expense_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("expenses.id"), nullable=True
    )
    # Stable idempotency key from client Excel row (e.g. mgmt:05ex:r12:inflow)
    import_key: Mapped[str | None] = mapped_column(String(255))
    # UploadedDocument.id when created from a receipt/PDF/image upload
    receipt_ref: Mapped[str | None] = mapped_column(String(100))
    # Original upload/import filename (Excel workbook, PDF receipt, etc.)
    source_file: Mapped[str | None] = mapped_column(String(255))
    # Incomplete Excel import (missing date and/or money) awaiting user fix
    needs_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    review_reasons: Mapped[str | None] = mapped_column(String(255))
    # SimplifAI unique readable id (date-based), e.g. 20260708-0042
    transaction_ref: Mapped[str | None] = mapped_column(String(40))
    # Bank reconcile (separate from any ledger concepts)
    bank_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    bank_asmachta: Mapped[str | None] = mapped_column(String(100))
    bank_reconcile_exclude: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )

    bank_account: Mapped["BankAccount | None"] = relationship(back_populates="deposits")
    property: Mapped["Property"] = relationship(back_populates="deposits")
    import_batch: Mapped["ImportBatch | None"] = relationship(back_populates="deposits")
