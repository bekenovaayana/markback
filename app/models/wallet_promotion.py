from __future__ import annotations

import enum
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin


class WalletPromoPackage(str, enum.Enum):
    """Paid listing visibility packages (wallet-funded; separate from legacy ``promotions`` checkout)."""

    BOOST = "boost"
    TOP = "top"
    VIP = "vip"


class WalletPromotion(Base, TimestampMixin):
    __tablename__ = "wallet_promotions"

    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    promo_type: Mapped[WalletPromoPackage] = mapped_column(
        Enum(
            WalletPromoPackage,
            name="wallet_promo_package",
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
        index=True,
    )
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="1", index=True)

    listing = relationship("Listing", back_populates="wallet_promotions")
    user = relationship("User", back_populates="wallet_promotions")


Index("ix_wallet_promotions_listing_active_expires", WalletPromotion.listing_id, WalletPromotion.is_active, WalletPromotion.expires_at)
