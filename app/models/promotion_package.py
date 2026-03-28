from __future__ import annotations

from decimal import Decimal

from sqlalchemy import Boolean, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin


class PromotionPackage(Base, TimestampMixin):
    __tablename__ = "promotion_packages"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="7")
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="USD")
    promotion_type: Mapped[str] = mapped_column(String(32), nullable=False, server_default="boosted")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="1", index=True)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")

    promotions = relationship("Promotion", back_populates="package")
    payments = relationship("Payment", back_populates="promotion_package")

