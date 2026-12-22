from __future__ import annotations

import uuid

from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import TimestampMixin, uuid_pk
from app.core.database import Base


class Property(Base, TimestampMixin):
    __tablename__ = "properties"
    __table_args__ = (
        UniqueConstraint("client_prop_id", name="uq_properties_client_prop_id"),
        Index("ix_properties_owner_status", "owner_id", "status"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("owners.id"), nullable=False
    )
    # Client's operational property code (e.g. "5", "C19", "N160", "BUFFER")
    client_prop_id: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    address: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="active")
    note: Mapped[str | None] = mapped_column(Text)

    owner: Mapped["Owner"] = relationship(back_populates="properties")
    bank_accounts: Mapped[list["BankAccount"]] = relationship(
        back_populates="property"
    )
    expected_deposits: Mapped[list["ExpectedDeposit"]] = relationship(
        back_populates="property"
    )
    deposits: Mapped[list["Deposit"]] = relationship(back_populates="property")
    expenses: Mapped[list["Expense"]] = relationship(back_populates="property")
