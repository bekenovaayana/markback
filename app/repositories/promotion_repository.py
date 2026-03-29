from __future__ import annotations

from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.promotion import Promotion, PromotionStatus
from app.repositories.base import BaseRepository


class PromotionRepository(BaseRepository[Promotion]):
    def __init__(self, db: Session):
        super().__init__(db)

    def create(self, promotion: Promotion) -> Promotion:
        self.db.add(promotion)
        self.db.flush()
        self.db.refresh(promotion)
        return promotion

    def get_by_id(self, promotion_id: int) -> Promotion | None:
        return self.db.get(Promotion, promotion_id)

    def get_by_payment_id(self, *, payment_id: int) -> Promotion | None:
        return self.db.execute(select(Promotion).where(Promotion.payment_id == payment_id)).scalar_one_or_none()

    def list(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        user_id: int | None = None,
        status: PromotionStatus | None = None,
    ) -> tuple[list[Promotion], int]:
        stmt = select(Promotion).order_by(Promotion.created_at.desc(), Promotion.id.desc())
        if user_id is not None:
            stmt = stmt.where(Promotion.user_id == user_id)
        if status is not None:
            stmt = stmt.where(Promotion.status == status)
        return self._paginate(stmt, page=page, page_size=page_size)

    def update(self, promotion: Promotion, data: dict) -> Promotion:
        for k, v in data.items():
            setattr(promotion, k, v)
        self.db.flush()
        self.db.refresh(promotion)
        return promotion

    def delete(self, promotion: Promotion) -> None:
        self.db.delete(promotion)
        self.db.flush()

    def listing_ids_with_active_promotion(self, listing_ids: list[int], *, at: datetime) -> set[int]:
        """Legacy checkout promotions plus wallet-funded ``WalletPromotion`` rows."""
        if not listing_ids:
            return set()
        from app.repositories.wallet_promotion_repository import WalletPromotionRepository

        stmt = (
            select(Promotion.listing_id)
            .where(
                Promotion.listing_id.in_(listing_ids),
                Promotion.status == PromotionStatus.ACTIVE,
                Promotion.ends_at > at,
            )
            .distinct()
        )
        legacy = set(self.db.execute(stmt).scalars().all())
        wallet_ids = WalletPromotionRepository(self.db).listing_ids_with_active_promotion(listing_ids, at=at)
        return legacy | wallet_ids

    def cancel_active_for_listing(self, listing_id: int, *, reason: str | None = None) -> None:
        stmt = (
            update(Promotion)
            .where(
                Promotion.listing_id == listing_id,
                Promotion.status == PromotionStatus.ACTIVE,
            )
            .values(
                status=PromotionStatus.CANCELLED,
                deactivated_reason=reason or "replaced",
            )
        )
        self.db.execute(stmt)
        self.db.flush()

