from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.promotion_package import PromotionPackage
from app.repositories.base import BaseRepository


class PromotionPackageRepository(BaseRepository[PromotionPackage]):
    def __init__(self, db: Session):
        super().__init__(db)

    def create(self, item: PromotionPackage) -> PromotionPackage:
        self.db.add(item)
        self.db.flush()
        self.db.refresh(item)
        return item

    def get_by_id(self, package_id: int) -> PromotionPackage | None:
        return self.db.get(PromotionPackage, package_id)

    def list(self, *, page: int = 1, page_size: int = 50, only_active: bool = False) -> tuple[list[PromotionPackage], int]:
        stmt = select(PromotionPackage).order_by(PromotionPackage.display_order.asc(), PromotionPackage.id.asc())
        if only_active:
            stmt = stmt.where(PromotionPackage.is_active.is_(True))
        return self._paginate(stmt, page=page, page_size=page_size)

    def update(self, item: PromotionPackage, data: dict) -> PromotionPackage:
        for key, value in data.items():
            setattr(item, key, value)
        self.db.flush()
        self.db.refresh(item)
        return item

