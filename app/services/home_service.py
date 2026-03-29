from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.user import User
from app.repositories.favorite_repository import FavoriteRepository
from app.repositories.promotion_repository import PromotionRepository
from app.schemas.home import HomeRead
from app.services.category_service import CategoryService
from app.services.listing_serializers import listing_to_public_read
from app.services.listing_service import ListingService

logger = logging.getLogger(__name__)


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
        fav_ids: set[int] = set()
        if actor and all_ids:
            try:
                fav_ids = FavoriteRepository(self.db).listing_ids_favorited_by_user(
                    user_id=actor.id, listing_ids=all_ids
                )
            except Exception:
                logger.exception("home.get_home favorites lookup failed user_id=%s", actor.id)

        promo_ids: set[int] = set()
        if all_ids:
            try:
                promo_ids = PromotionRepository(self.db).listing_ids_with_active_promotion(
                    all_ids, at=datetime.now(timezone.utc)
                )
            except Exception:
                logger.exception("home.get_home promotion lookup failed")

        def _serialize_list(items: list) -> list:
            out = []
            for x in items:
                try:
                    out.append(
                        listing_to_public_read(
                            x,
                            actor=actor,
                            favorited_listing_ids=fav_ids,
                            promoted_listing_ids=promo_ids,
                        )
                    )
                except Exception:
                    logger.exception("home.get_home skip listing_id=%s", getattr(x, "id", None))
            return out

        try:
            cats = self.categories.list_public(limit=categories_limit)
        except Exception:
            logger.exception("home.get_home categories failed")
            cats = []

        return HomeRead(
            categories=cats,
            recommended=_serialize_list(recommended),
            latest=_serialize_list(latest),
        )
