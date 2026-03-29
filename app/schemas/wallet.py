from __future__ import annotations

from decimal import Decimal

from pydantic import Field, field_serializer

from app.schemas.common import BaseSchema


class WalletRead(BaseSchema):
    balance: Decimal
    currency: str = "KGS"

    @field_serializer("balance", when_used="json")
    def serialize_balance(self, value: Decimal) -> int | float:
        if value == value.to_integral_value():
            return int(value)
        return float(value)


class WalletTopUpBody(BaseSchema):
    amount: Decimal = Field(
        gt=Decimal("0"),
        description="Amount in KGS to credit (mock top-up; no PSP)",
    )
