from __future__ import annotations

from datetime import datetime

from pydantic import ConfigDict, Field

from app.models.wallet_promotion import WalletPromoPackage
from app.schemas.common import BaseSchema


class WalletPromotionPurchaseBody(BaseSchema):
    model_config = ConfigDict(populate_by_name=True)

    listing_id: int = Field(gt=0)
    promo_type: WalletPromoPackage = Field(alias="type")
    days: int = Field(default=7, ge=1, le=365)


class WalletPromotionCreatedRead(BaseSchema):
    id: int
    type: str
    expires_at: datetime
