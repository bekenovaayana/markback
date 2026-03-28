from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import Field

from app.models.promotion import PromotionStatus, PromotionType
from app.schemas.common import BaseSchema, TimestampFields


class PromotionRead(BaseSchema, TimestampFields):
    id: int
    user_id: int
    listing_id: int
    payment_id: int
    promotion_type: PromotionType
    status: PromotionStatus
    days: int = Field(ge=1, le=365)
    target_city: str | None
    starts_at: datetime
    ends_at: datetime
    amount: Decimal = Field(ge=0)
    currency: str
    payment_provider: str | None = None
    payment_intent_id: str | None = None


class PromotionOption(BaseSchema):
    days: int = Field(ge=1, le=365)
    price: Decimal = Field(ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    package_id: int | None = None
    title: str | None = None


class PromotionOptionsResponse(BaseSchema):
    currency: str = Field(default="USD", min_length=3, max_length=3)
    price_per_day: Decimal = Field(ge=0)
    options: list[PromotionOption]


class PromotionCheckoutRequest(BaseSchema):
    listing_id: int = Field(gt=0)
    days: int = Field(default=7, ge=1, le=365)
    package_id: int | None = Field(default=None, gt=0)
    promotion_type: PromotionType = PromotionType.BOOSTED
    target_city: str | None = Field(default=None, max_length=120)
    target_category_id: int | None = Field(default=None, gt=0)


class PromotionCheckoutResponse(BaseSchema):
    promotion_id: int
    payment_provider: str
    payment_intent_id: str
    amount: Decimal
    currency: str
    checkout_url: str | None = None
    client_secret: str | None = None


class PromotionWebhookRequest(BaseSchema):
    payment_provider: str
    payment_intent_id: str
    event: str = Field(description="e.g. payment_succeeded or payment_failed")


class PromotionPackageRead(BaseSchema, TimestampFields):
    id: int
    code: str
    title: str
    description: str | None
    days: int
    price: Decimal
    currency: str
    promotion_type: str
    is_active: bool
    display_order: int


class PromotionPackageCreate(BaseSchema):
    code: str = Field(min_length=2, max_length=80)
    title: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    days: int = Field(default=7, ge=1, le=365)
    price: Decimal = Field(ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    promotion_type: str = Field(default="boosted", min_length=3, max_length=32)
    is_active: bool = True
    display_order: int = Field(default=0, ge=0)


class PromotionPackageUpdate(BaseSchema):
    title: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    days: int | None = Field(default=None, ge=1, le=365)
    price: Decimal | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    promotion_type: str | None = Field(default=None, min_length=3, max_length=32)
    is_active: bool | None = None
    display_order: int | None = Field(default=None, ge=0)

