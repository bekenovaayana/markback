from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.user import User
from app.repositories.favorite_repository import FavoriteRepository
from app.repositories.promotion_repository import PromotionRepository
from app.schemas.home import HomeRead
from app.services.category_service import CategoryService
from app.services.listing_serializers import listing_to_public_read
from app.services.listing_service import ListingService


class HomeService:
    def __init__(self, db: Session):
        self.db = db
        self.categories = CategoryService(db)
        self.listings = ListingService(db)

    def get_home(
        self,
        *,
        categories_limit: int = 20,
        items_limit: int = 20,
        city: str | None = None,
        category_id: int | None = None,
        actor: User | None = None,
    ) -> HomeRead:
        recommended, _, _ = self.listings.list_public_active(
            page=1,
            page_size=items_limit,
            city=city,
            category_id=category_id,
            sort="recommended",
            actor=actor,
            with_owner=True,
        )
        latest, _, _ = self.listings.list_public_active(
            page=1,
            page_size=items_limit,
            city=city,
            category_id=category_id,
            sort="newest",
            with_owner=True,
        )
        all_ids = list(dict.fromkeys([x.id for x in recommended] + [x.id for x in latest]))
        fav_ids = (
            FavoriteRepository(self.db).listing_ids_favorited_by_user(user_id=actor.id, listing_ids=all_ids)
            if actor
            else set()
        )
        promo_ids = PromotionRepository(self.db).listing_ids_with_active_promotion(
            all_ids, at=datetime.now(timezone.utc)
        )
        return HomeRead(
            categories=self.categories.list_public(limit=categories_limit),
            recommended=[
                listing_to_public_read(
                    x, actor=actor, favorited_listing_ids=fav_ids, promoted_listing_ids=promo_ids
                )
                for x in recommended
            ],
            latest=[
                listing_to_public_read(
                    x, actor=actor, favorited_listing_ids=fav_ids, promoted_listing_ids=promo_ids
                )
                for x in latest
            ],
        )
