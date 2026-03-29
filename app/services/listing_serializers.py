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


def _image_urls_safe(listing: Listing) -> list[str]:
    out: list[str] = []
    for img in listing.images or []:
        try:
            out.append(public_asset_url(img.url))
        except Exception:
            logger.warning("skip bad image url listing_id=%s", listing.id, exc_info=True)
    return out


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
    imgs: list[ListingImageRead] = []
    for img in listing.images or []:
        try:
            imgs.append(ListingImageRead.model_validate(img, from_attributes=True))
        except Exception:
            logger.warning(
                "listing_to_public_read skip bad image listing_id=%s",
                listing.id,
                exc_info=True,
            )

    urls = _image_urls_safe(listing)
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

    owner_row = listing.owner
    if owner_row is None:
        from datetime import datetime, timezone

        ts = listing.updated_at or listing.created_at or datetime.now(timezone.utc)
        owner_pub = UserPublicRead(
            id=listing.owner_id,
            full_name="",
            city=None,
            avatar_url=None,
            bio=None,
            created_at=ts,
            updated_at=ts,
        )
    else:
        owner_pub = UserPublicRead.model_validate(owner_row, from_attributes=True)

    currency = listing.currency if listing.currency is not None and str(listing.currency).strip() else "KGS"

    return ListingPublicRead(
        id=listing.id,
        title=listing.title or "",
        description=listing.description or "",
        price=listing.price if listing.price is not None else Decimal(0),
        currency=currency,
        city=listing.city or "",
        contact_phone=listing.contact_phone or "",
        latitude=listing.latitude,
        longitude=listing.longitude,
        status=listing.status,
        is_boosted=bool(listing.is_boosted),
        is_promoted=listing.id in promo_ids,
        view_count=listing.view_count or 0,
        favorites_count=listing.favorites_count or 0,
        created_at=listing.created_at,
        updated_at=listing.updated_at,
        owner=owner_pub,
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
    imgs: list[ListingImageRead] = []
    for img in listing.images or []:
        try:
            imgs.append(ListingImageRead.model_validate(img, from_attributes=True))
        except Exception:
            logger.warning(
                "listing_to_with_owner_read skip bad image listing_id=%s",
                listing.id,
                exc_info=True,
            )

    urls = _image_urls_safe(listing)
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

    owner_row = listing.owner
    if owner_row is None:
        from datetime import datetime, timezone

        ts = listing.updated_at or listing.created_at or datetime.now(timezone.utc)
        owner_pub = UserPublicRead(
            id=listing.owner_id,
            full_name="",
            city=None,
            avatar_url=None,
            bio=None,
            created_at=ts,
            updated_at=ts,
        )
    else:
        owner_pub = UserPublicRead.model_validate(owner_row, from_attributes=True)

    currency = listing.currency if listing.currency is not None and str(listing.currency).strip() else "KGS"

    return ListingWithOwnerRead(
        id=listing.id,
        owner_id=listing.owner_id,
        category_id=listing.category_id,
        title=listing.title,
        description=listing.description,
        price=listing.price,
        currency=currency,
        city=listing.city,
        contact_phone=listing.contact_phone,
        latitude=listing.latitude,
        longitude=listing.longitude,
        status=listing.status,
        is_boosted=bool(listing.is_boosted),
        is_promoted=listing.id in promo_ids,
        view_count=listing.view_count or 0,
        favorites_count=listing.favorites_count or 0,
        deleted_at=listing.deleted_at,
        created_at=listing.created_at,
        updated_at=listing.updated_at,
        owner=owner_pub,
        images=imgs,
        is_owner=is_owner,
        is_favorite=is_favorite,
        image_urls=urls,
    )
