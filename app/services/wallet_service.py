from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.listing import Listing, ListingStatus
from app.models.user import User
from app.models.wallet import Wallet, WalletLedgerEntry, WalletLedgerReason, WalletLedgerType
from app.models.wallet_promotion import WalletPromoPackage, WalletPromotion
from app.repositories.listing_repository import ListingRepository
from app.repositories.promotion_repository import PromotionRepository
from app.repositories.wallet_promotion_repository import WalletPromotionRepository
from app.repositories.wallet_repository import WalletRepository

logger = logging.getLogger(__name__)

MAX_TOP_UP = Decimal("10000000")
MIN_PROMO_DAYS = 1
MAX_PROMO_DAYS = 365

# KGS per day (simple tariff; adjust in one place).
_DAY_RATE: dict[WalletPromoPackage, Decimal] = {
    WalletPromoPackage.BOOST: Decimal("20"),
    WalletPromoPackage.TOP: Decimal("40"),
    WalletPromoPackage.VIP: Decimal("100"),
}


class WalletService:
    def __init__(self, db: Session):
        self.db = db
        self.wallets = WalletRepository(db)
        self.listings = ListingRepository(db)
        self.promotions = PromotionRepository(db)
        self.wallet_promotions = WalletPromotionRepository(db)

    def get_or_create_wallet_row(self, user_id: int) -> Wallet:
        w = self.wallets.get_by_user_id(user_id)
        if w is not None:
            return w
        wallet = Wallet(user_id=user_id, balance=Decimal("0"), currency="KGS")
        self.db.add(wallet)
        try:
            self.db.flush()
            self.db.refresh(wallet)
            return wallet
        except IntegrityError:
            self.db.rollback()
            w = self.wallets.get_by_user_id(user_id)
            if w is None:
                logger.exception("wallet get_or_create: IntegrityError but no row user_id=%s", user_id)
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Unable to create wallet",
                )
            return w

    def get_wallet_for_user(self, *, user_id: int) -> Wallet:
        try:
            w = self.get_or_create_wallet_row(user_id)
            self.db.commit()
            self.db.refresh(w)
            return w
        except IntegrityError:
            self.db.rollback()
            w = self.wallets.get_by_user_id(user_id)
            if w is None:
                logger.exception("wallet get_wallet_for_user: commit IntegrityError user_id=%s", user_id)
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Unable to load wallet",
                )
            return w

    def top_up(self, *, user_id: int, amount: Decimal) -> Wallet:
        if amount <= 0:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="amount must be positive")
        if amount > MAX_TOP_UP:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"amount cannot exceed {MAX_TOP_UP}",
            )
        try:
            self.get_or_create_wallet_row(user_id)
            locked = self.wallets.get_by_user_id_for_update(user_id)
            if locked is None:
                raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Wallet not found")

            new_balance = (locked.balance or Decimal("0")) + amount
            locked.balance = new_balance
            self._append_ledger(
                wallet_id=locked.id,
                amount=amount,
                tx_type=WalletLedgerType.CREDIT,
                reason=WalletLedgerReason.TOP_UP,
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

    def _append_ledger(
        self,
        *,
        wallet_id: int,
        amount: Decimal,
        tx_type: WalletLedgerType,
        reason: WalletLedgerReason,
    ) -> None:
        self.wallets.add_ledger_entry(
            WalletLedgerEntry(
                wallet_id=wallet_id,
                amount=amount,
                tx_type=tx_type,
                reason=reason,
            )
        )

    def purchase_promotion(
        self,
        *,
        actor: User,
        listing_id: int,
        promo_type: WalletPromoPackage,
        days: int,
    ) -> tuple[WalletPromotion, Listing]:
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

        if days < MIN_PROMO_DAYS or days > MAX_PROMO_DAYS:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"days must be between {MIN_PROMO_DAYS} and {MAX_PROMO_DAYS}",
            )
        price = _DAY_RATE[promo_type] * days
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(days=days)

        try:
            self.get_or_create_wallet_row(actor.id)
            locked = self.wallets.get_by_user_id_for_update(actor.id)
            if locked is None:
                raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Wallet not found")

            bal = locked.balance or Decimal("0")
            if bal < price:
                self.db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Insufficient wallet balance",
                )

            new_balance = bal - price
            if new_balance < 0:
                self.db.rollback()
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Insufficient wallet balance")

            self.wallet_promotions.deactivate_all_for_listing(listing_id)
            self.promotions.cancel_active_for_listing(listing_id, reason="wallet_promotion")

            self._append_ledger(
                wallet_id=locked.id,
                amount=price,
                tx_type=WalletLedgerType.DEBIT,
                reason=WalletLedgerReason.PROMOTION,
            )
            locked.balance = new_balance

            row = WalletPromotion(
                listing_id=listing_id,
                user_id=actor.id,
                promo_type=promo_type,
                price=price,
                expires_at=expires_at,
                is_active=True,
            )
            self.wallet_promotions.create(row)
            self.listings.update(listing, {"is_boosted": True})

            self.db.commit()
            self.db.refresh(row)
            self.db.refresh(listing)
            return row, listing
        except HTTPException:
            self.db.rollback()
            raise
        except Exception:
            logger.exception("wallet.purchase_promotion failed listing_id=%s user_id=%s", listing_id, actor.id)
            self.db.rollback()
            raise

    def promote_listing(self, *, actor: User, listing_id: int) -> Listing:
        """Backward-compatible shortcut: **boost** for 7 days."""
        _, listing = self.purchase_promotion(
            actor=actor,
            listing_id=listing_id,
            promo_type=WalletPromoPackage.BOOST,
            days=7,
        )
        return listing
