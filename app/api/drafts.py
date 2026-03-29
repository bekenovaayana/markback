"""Top-level draft aliases for Flutter clients (``/drafts`` vs ``/listings/drafts``)."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.repositories.favorite_repository import FavoriteRepository
from app.repositories.promotion_repository import PromotionRepository
from app.schemas.listing import ListingDraftCreate, ListingWithOwnerRead
from app.services.listing_serializers import listing_to_with_owner_read
from app.services.listing_service import ListingService

router = APIRouter(prefix="/drafts", tags=["drafts"])
_log = logging.getLogger(__name__)


@router.post(
    "",
    response_model=ListingWithOwnerRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create draft (alias of POST /listings)",
)
def create_draft_root(
    payload: ListingDraftCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ListingWithOwnerRead:
    dump = payload.model_dump()
    imgs = dump.get("images") or []
    _log.info(
        "api.post_drafts user_id=%s image_count=%s",
        current_user.id,
        len(imgs),
    )
    listing = ListingService(db).create_draft_listing(owner=current_user, **dump)
    raw = ListingService(db).get_listing(listing_id=listing.id, with_owner=True)
    fav_ids = FavoriteRepository(db).listing_ids_favorited_by_user(
        user_id=current_user.id, listing_ids=[raw.id]
    )
    promo_ids = PromotionRepository(db).listing_ids_with_active_promotion(
        [raw.id], at=datetime.now(timezone.utc)
    )
    return listing_to_with_owner_read(
        raw, actor=current_user, favorited_listing_ids=fav_ids, promoted_listing_ids=promo_ids
    )


@router.get(
    "/{listing_id}",
    response_model=ListingWithOwnerRead,
    summary="Get draft or owned listing by id",
    description=(
        "Returns the full listing row (all nullable draft fields, **images** with **url** / **sort_order**) "
        "for the authenticated owner. Use this to resume editing; public **GET /listings/{id}** only serves **active** listings."
    ),
)
def get_owned_listing_as_draft(
    listing_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ListingWithOwnerRead:
    listing = ListingService(db).get_listing(listing_id=listing_id, with_owner=True)
    if listing.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed")
    _log.info("api.get_drafts id=%s user_id=%s status=%s", listing_id, current_user.id, listing.status)
    fav_ids = FavoriteRepository(db).listing_ids_favorited_by_user(
        user_id=current_user.id, listing_ids=[listing.id]
    )
    promo_ids = PromotionRepository(db).listing_ids_with_active_promotion(
        [listing.id], at=datetime.now(timezone.utc)
    )
    return listing_to_with_owner_read(
        listing, actor=current_user, favorited_listing_ids=fav_ids, promoted_listing_ids=promo_ids
    )
