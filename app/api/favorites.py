from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.repositories.promotion_repository import PromotionRepository
from app.schemas.common import Page, PageMeta
from app.models.favorite import Favorite
from app.schemas.favorite import FavoriteWithListingRead
from app.schemas.listing import ListingPublicRead
from app.services.favorite_service import FavoriteService
from app.services.listing_serializers import listing_is_available_for_buyer, listing_to_public_read


router = APIRouter(prefix="/favorites", tags=["favorites"])


def _favorite_with_listing(
    fav: Favorite,
    *,
    actor: User,
    favorited_listing_ids: set[int] | None = None,
    promoted_listing_ids: set[int] | None = None,
) -> FavoriteWithListingRead:
    lid = fav.listing_id
    fav_ids = favorited_listing_ids if favorited_listing_ids is not None else {lid}
    promo_ids = promoted_listing_ids if promoted_listing_ids is not None else set()
    listing = fav.listing
    return FavoriteWithListingRead(
        id=fav.id,
        user_id=fav.user_id,
        listing_id=lid,
        created_at=fav.created_at,
        updated_at=fav.updated_at,
        listing_is_available=listing_is_available_for_buyer(listing),
        listing=listing_to_public_read(
            listing, actor=actor, favorited_listing_ids=fav_ids, promoted_listing_ids=promo_ids
        ),
    )


@router.post("/{listing_id}", response_model=FavoriteWithListingRead)
def add_favorite(
    listing_id: int,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FavoriteWithListingRead:
    fav, created = FavoriteService(db).add_favorite(actor=current_user, listing_id=listing_id)
    loaded = FavoriteService(db).get_favorite(favorite_id=fav.id)
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    promo_ids = PromotionRepository(db).listing_ids_with_active_promotion(
        [loaded.listing_id], at=datetime.now(timezone.utc)
    )
    return _favorite_with_listing(loaded, actor=current_user, promoted_listing_ids=promo_ids)


@router.get(
    "/listings",
    response_model=Page[ListingPublicRead],
    summary="Избранное как лента объявлений",
    description=(
        "Тот же JSON, что элементы **GET /listings** (`ListingPublicRead`): можно переиспользовать карточку ленты / Lalafo-style сетку. "
        "Порядок — по дате добавления в избранное (новые сверху). У каждого элемента **is_favorite: true**."
    ),
)
def list_favorite_listings_feed(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> Page[ListingPublicRead]:
    items, total = FavoriteService(db).list_favorites(actor=current_user, page=page, page_size=page_size)
    total_pages = (total + page_size - 1) // page_size if page_size else 0
    lids = [f.listing_id for f in items]
    fav_set = set(lids)
    promo_ids = PromotionRepository(db).listing_ids_with_active_promotion(
        lids, at=datetime.now(timezone.utc)
    )
    serialized = [
        listing_to_public_read(
            f.listing, actor=current_user, favorited_listing_ids=fav_set, promoted_listing_ids=promo_ids
        )
        for f in items
    ]
    return Page(
        items=serialized,
        meta=PageMeta(page=page, page_size=page_size, total_items=total, total_pages=total_pages),
    )


@router.delete("/{listing_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_favorite(
    listing_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    FavoriteService(db).remove_favorite(actor=current_user, listing_id=listing_id)
    return None


@router.get("", response_model=Page[FavoriteWithListingRead])
def list_favorites(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> Page[FavoriteWithListingRead]:
    items, total = FavoriteService(db).list_favorites(actor=current_user, page=page, page_size=page_size)
    total_pages = (total + page_size - 1) // page_size if page_size else 0
    lid_set = {f.listing_id for f in items}
    promo_ids = PromotionRepository(db).listing_ids_with_active_promotion(
        list(lid_set), at=datetime.now(timezone.utc)
    )
    wrapped = [
        _favorite_with_listing(
            f, actor=current_user, favorited_listing_ids=lid_set, promoted_listing_ids=promo_ids
        )
        for f in items
    ]
    return Page(items=wrapped, meta=PageMeta(page=page, page_size=page_size, total_items=total, total_pages=total_pages))

