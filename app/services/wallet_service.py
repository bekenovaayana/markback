from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.listing import Listing, ListingStatus
from app.models.payment import Payment, PaymentStatus
from app.models.promotion import Promotion, PromotionStatus, PromotionType
from app.models.user import User
from app.models.wallet import Wallet, WalletTransaction, WalletTransactionKind
from app.repositories.listing_repository import ListingRepository
from app.repositories.payment_repository import PaymentRepository
from app.repositories.promotion_repository import PromotionRepository
from app.repositories.wallet_repository import WalletRepository

logger = logging.getLogger(__name__)

PROMOTE_COST_SOM = 100
PROMOTE_DURATION_DAYS = 3
MAX_TOP_UP_SOM = 10_000_000


class WalletService:
    def __init__(self, db: Session):
        self.db = db
        self.wallets = WalletRepository(db)
        self.listings = ListingRepository(db)
        self.payments = PaymentRepository(db)
        self.promotions = PromotionRepository(db)

    def get_or_create_wallet_row(self, user_id: int) -> Wallet:
        w = self.wallets.get_by_user_id(user_id)
        if w is None:
            w = Wallet(user_id=user_id, balance=0)
            self.wallets.create(w)
            self.db.flush()
        return w

    def get_wallet_for_user(self, *, user_id: int) -> Wallet:
        w = self.get_or_create_wallet_row(user_id)
        self.db.commit()
        self.db.refresh(w)
        return w

    def top_up(self, *, user_id: int, amount: int) -> Wallet:
        if amount <= 0:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="amount must be positive")
        if amount > MAX_TOP_UP_SOM:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"amount cannot exceed {MAX_TOP_UP_SOM}",
            )
        try:
            self.get_or_create_wallet_row(user_id)
            locked = self.wallets.get_by_user_id_for_update(user_id)
            if locked is None:
                raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Wallet not found")
            new_balance = locked.balance + amount
            locked.balance = new_balance
            self.wallets.add_transaction(
                WalletTransaction(
                    wallet_id=locked.id,
                    kind=WalletTransactionKind.TOP_UP,
                    amount=amount,
                    balance_after=new_balance,
                    listing_id=None,
                    payment_id=None,
                )
            )
            self.db.commit()
            self.db.refresh(locked)
            return locked
        except HTTPException:
            self.db.rollback()
            raise
        except Exception:
            logger.exception("wallet.top_up failed user_id=%s", user_id)
            self.db.rollback()
            raise

    def promote_listing(self, *, actor: User, listing_id: int) -> Listing:
        listing = self.listings.get_by_id(listing_id, with_owner=True)
        if not listing or listing.deleted_at is not None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Listing not found")
        if listing.owner_id != actor.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed")
        if listing.status != ListingStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Only active listings can be promoted",
            )

        cost = PROMOTE_COST_SOM
        now = datetime.now(timezone.utc)
        ends_at = now + timedelta(days=PROMOTE_DURATION_DAYS)

        try:
            self.get_or_create_wallet_row(actor.id)
            locked = self.wallets.get_by_user_id_for_update(actor.id)
            if locked is None:
                raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Wallet not found")
            if locked.balance < cost:
                self.db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_402_PAYMENT_REQUIRED,
                    detail=f"Insufficient wallet balance (need {cost} som)",
                )

            new_balance = locked.balance - cost

            self.promotions.cancel_active_for_listing(listing_id, reason="wallet_promote")

            payment = Payment(
                user_id=actor.id,
                listing_id=listing_id,
                amount=Decimal(cost),
                currency="KGS",
                status=PaymentStatus.SUCCESSFUL,
                provider="wallet",
                provider_reference=None,
                paid_at=now,
            )
            self.payments.create(payment)

            promotion = Promotion(
                user_id=actor.id,
                listing_id=listing_id,
                payment_id=payment.id,
                package_id=None,
                promotion_type=PromotionType.BOOSTED,
                status=PromotionStatus.ACTIVE,
                days=PROMOTE_DURATION_DAYS,
                starts_at=now,
                ends_at=ends_at,
                purchased_price=Decimal(cost),
                amount=Decimal(cost),
                currency="KGS",
                payment_provider="wallet",
            )
            self.promotions.create(promotion)

            locked.balance = new_balance
            self.wallets.add_transaction(
                WalletTransaction(
                    wallet_id=locked.id,
                    kind=WalletTransactionKind.SPEND,
                    amount=cost,
                    balance_after=new_balance,
                    listing_id=listing_id,
                    payment_id=payment.id,
                )
            )

            self.listings.update(listing, {"is_boosted": True})

            self.db.commit()
            self.db.refresh(listing)
            return listing
        except HTTPException:
            self.db.rollback()
            raise
        except Exception:
            logger.exception("wallet.promote_listing failed listing_id=%s user_id=%s", listing_id, actor.id)
            self.db.rollback()
            raise
