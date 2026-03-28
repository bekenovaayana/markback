from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.payment import Payment, PaymentStatus
from app.models.user import User
from app.repositories.listing_repository import ListingRepository
from app.repositories.payment_repository import PaymentRepository


class PaymentService:
    def __init__(self, db: Session):
        self.db = db
        self.payments = PaymentRepository(db)
        self.listings = ListingRepository(db)

    def create_payment(
        self,
        *,
        actor: User,
        listing_id: int | None,
        amount: Decimal,
        currency: str = "USD",
        promotion_package_id: int | None = None,
    ) -> Payment:
        if listing_id is not None:
            listing = self.listings.get_by_id(listing_id)
            if not listing or listing.deleted_at is not None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Listing not found")

        provider_reference = f"mock_pi_{uuid4().hex}"
        payment = Payment(
            user_id=actor.id,
            listing_id=listing_id,
            promotion_package_id=promotion_package_id,
            amount=amount,
            currency=currency,
            status=PaymentStatus.PENDING,
            provider="mock",
            provider_reference=provider_reference,
        )
        self.payments.create(payment)
        self.db.commit()
        return payment

    def process_webhook(self, *, provider_reference: str, event: str) -> Payment:
        payment = self.payments.get_by_provider_reference(provider_reference=provider_reference)
        if not payment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")

        if event == "payment_succeeded":
            if payment.status == PaymentStatus.SUCCESSFUL:
                return payment
            if payment.status != PaymentStatus.PENDING:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Payment is not pending")
            updated = self.payments.update(
                payment,
                {"status": PaymentStatus.SUCCESSFUL, "paid_at": datetime.now(timezone.utc)},
            )
            self.db.commit()
            return updated

        if event == "payment_failed":
            if payment.status in (PaymentStatus.FAILED, PaymentStatus.CANCELLED):
                return payment
            if payment.status != PaymentStatus.PENDING:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Payment is not pending")
            updated = self.payments.update(payment, {"status": PaymentStatus.FAILED})
            self.db.commit()
            return updated

        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Unsupported webhook event")

    def simulate_success(self, *, actor: User, payment_id: int) -> Payment:
        payment = self.payments.get_by_id(payment_id)
        if not payment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
        if payment.user_id != actor.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed")
        if payment.status != PaymentStatus.PENDING:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Payment is not pending")

        updated = self.payments.update(
            payment,
            {
                "status": PaymentStatus.SUCCESSFUL,
                "paid_at": datetime.now(timezone.utc),
                "provider_reference": f"mock_{uuid4().hex}",
            },
        )
        self.db.commit()
        return updated

    def list_payments(self, *, actor: User, page: int = 1, page_size: int = 20) -> tuple[list[Payment], int]:
        return self.payments.list(page=page, page_size=page_size, user_id=actor.id)

    def list_all(self, *, page: int = 1, page_size: int = 20) -> tuple[list[Payment], int]:
        return self.payments.list(page=page, page_size=page_size, user_id=None)

