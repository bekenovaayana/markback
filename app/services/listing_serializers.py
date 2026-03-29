"""ORM listing → API schemas (absolute image URLs, is_owner, image_urls)."""

from __future__ import annotations

import logging
from decimal import Decimal

from app.core.urlhelpers import public_asset_url
from app.models.listing import Listing, ListingStatus
from app.models.user import User
from app.schemas.category import CategoryRead
from app.schemas.listing import ListingPublicRead, ListingWithOwnerRead
from app.schemas.listing_image import ListingImageRead
from app.schemas.user import UserPublicRead

logger = logging.getLogger(__name__)


def _image_urls(listing: Listing) -> list[str]:
    return [public_asset_url(img.url) for img in (listing.images or [])]


def category_read_for_listing(listing: Listing) -> CategoryRead:
    """Favorites / feed must not 500 when ``category_id`` is null (draft edge cases, legacy rows)."""
    if listing.category is not None:
        return CategoryRead.model_validate(listing.category, from_attributes=True)
    ts = listing.updated_at or listing.created_at
    cid = listing.category_id if listing.category_id is not None else 0
    return CategoryRead(
        id=cid,
        name="Другое",
        slug="other",
        is_active=True,
        display_order=0,
        created_at=ts,
        updated_at=ts,
    )


def listing_is_available_for_buyer(listing: Listing) -> bool:
    """Lalafo-style: карточка в избранном кликабельна, если объявление ещё в ленте или продано."""
    if listing.deleted_at is not None:
        return False
    return listing.status in (ListingStatus.ACTIVE, ListingStatus.SOLD)


def listing_to_public_read(
    listing: Listing,
    *,
    actor: User | None,
    favorited_listing_ids: set[int] | None = None,
    promoted_listing_ids: set[int] | None = None,
) -> ListingPublicRead:
    imgs = [ListingImageRead.model_validate(img, from_attributes=True) for img in (listing.images or [])]
    urls = _image_urls(listing)
    is_owner = bool(actor and actor.id == listing.owner_id)
    fav_ids = favorited_listing_ids or set()
    promo_ids = promoted_listing_ids if promoted_listing_ids is not None else set()
    is_favorite = bool(actor and listing.id in fav_ids)
    in_fav_set = listing.id in fav_ids
    logger.debug(
        "FAVORITE CHECK listing_id=%s in_favorited_ids=%s actor_id=%s",
        listing.id,
        in_fav_set,
        actor.id if actor else None,
    )
    return ListingPublicRead(
        id=listing.id,
        title=listing.title or "",
        description=listing.description or "",
        price=listing.price if listing.price is not None else Decimal(0),
        currency=listing.currency,
        city=listing.city or "",
        contact_phone=listing.contact_phone or "",
        latitude=listing.latitude,
        longitude=listing.longitude,
        status=listing.status,
        is_boosted=listing.is_boosted,
        is_promoted=listing.id in promo_ids,
        view_count=listing.view_count or 0,
        favorites_count=listing.favorites_count or 0,
        created_at=listing.created_at,
        updated_at=listing.updated_at,
        owner=UserPublicRead.model_validate(listing.owner, from_attributes=True),
        category=category_read_for_listing(listing),
        images=imgs,
        is_owner=is_owner,
        is_favorite=is_favorite,
        user_id=listing.owner_id,
        image_urls=urls,
    )


def listing_to_with_owner_read(
    listing: Listing,
    *,
    actor: User | None,
    favorited_listing_ids: set[int] | None = None,
    promoted_listing_ids: set[int] | None = None,
) -> ListingWithOwnerRead:
    imgs = [ListingImageRead.model_validate(img, from_attributes=True) for img in (listing.images or [])]
    urls = _image_urls(listing)
    is_owner = bool(actor and actor.id == listing.owner_id)
    fav_ids = favorited_listing_ids or set()
    promo_ids = promoted_listing_ids if promoted_listing_ids is not None else set()
    is_favorite = bool(actor and listing.id in fav_ids)
    in_fav_set = listing.id in fav_ids
    logger.debug(
        "FAVORITE CHECK listing_id=%s in_favorited_ids=%s actor_id=%s is_owner=%s",
        listing.id,
        in_fav_set,
        actor.id if actor else None,
        is_owner,
    )
    return ListingWithOwnerRead(
        id=listing.id,
        owner_id=listing.owner_id,
        category_id=listing.category_id,
        title=listing.title,
        description=listing.description,
        price=listing.price,
        currency=listing.currency,
        city=listing.city,
        contact_phone=listing.contact_phone,
        latitude=listing.latitude,
        longitude=listing.longitude,
        status=listing.status,
        is_boosted=listing.is_boosted,
        is_promoted=listing.id in promo_ids,
        view_count=listing.view_count or 0,
        favorites_count=listing.favorites_count or 0,
        deleted_at=listing.deleted_at,
        created_at=listing.created_at,
        updated_at=listing.updated_at,
        owner=UserPublicRead.model_validate(listing.owner, from_attributes=True),
        images=imgs,
        is_owner=is_owner,
        is_favorite=is_favorite,
        image_urls=urls,
    )
