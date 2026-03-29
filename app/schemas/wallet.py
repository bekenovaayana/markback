from __future__ import annotations

from pydantic import Field

from app.schemas.common import BaseSchema


class WalletRead(BaseSchema):
    user_id: int
    balance: int


class WalletTopUpBody(BaseSchema):
    amount: int = Field(gt=0, le=10_000_000, description="Amount in som to add to wallet balance")
