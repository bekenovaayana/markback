from __future__ import annotations

from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.wallet_promotion import WalletPromotion
from app.repositories.base import BaseRepository


class WalletPromotionRepository(BaseRepository[WalletPromotion]):
    def __init__(self, db: Session):
        super().__init__(db)

    def create(self, row: WalletPromotion) -> WalletPromotion:
        self.db.add(row)
        self.db.flush()
        self.db.refresh(row)
        return row

    def deactivate_all_for_listing(self, listing_id: int) -> None:
        stmt = (
            update(WalletPromotion)
            .where(WalletPromotion.listing_id == listing_id, WalletPromotion.is_active.is_(True))
            .values(is_active=False)
        )
        self.db.execute(stmt)
        self.db.flush()

    def listing_ids_with_active_promotion(self, listing_ids: list[int], *, at: datetime) -> set[int]:
        if not listing_ids:
            return set()
        stmt = (
            select(WalletPromotion.listing_id)
            .where(
                WalletPromotion.listing_id.in_(listing_ids),
                WalletPromotion.is_active.is_(True),
                WalletPromotion.expires_at > at,
            )
            .distinct()
        )
        return set(self.db.execute(stmt).scalars().all())
