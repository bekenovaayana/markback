from __future__ import annotations

import enum
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin


class WalletLedgerType(str, enum.Enum):
    CREDIT = "credit"
    DEBIT = "debit"


class WalletLedgerReason(str, enum.Enum):
    TOP_UP = "top_up"
    PROMOTION = "promotion"


class Wallet(Base, TimestampMixin):
    __tablename__ = "wallets"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    balance: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, server_default="0")
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="KGS")

    user = relationship("User", back_populates="wallet")
    ledger_entries = relationship("WalletLedgerEntry", back_populates="wallet")


class WalletLedgerEntry(Base):
    """Append-only ledger: every balance change must have exactly one row."""

    __tablename__ = "wallet_ledger_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    wallet_id: Mapped[int] = mapped_column(ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    tx_type: Mapped[WalletLedgerType] = mapped_column(
        Enum(
            WalletLedgerType,
            name="wallet_ledger_type",
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
        index=True,
    )
    reason: Mapped[WalletLedgerReason] = mapped_column(
        Enum(
            WalletLedgerReason,
            name="wallet_ledger_reason",
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    wallet = relationship("Wallet", back_populates="ledger_entries")


Index("ix_wallet_ledger_wallet_created", WalletLedgerEntry.wallet_id, WalletLedgerEntry.created_at)
