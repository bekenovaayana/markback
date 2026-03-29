from __future__ import annotations

import logging
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from starlette.requests import Request

from app.core.dependencies import get_current_user, get_optional_current_user
from app.db.session import get_db
from app.models.listing import ListingStatus
from app.models.user import User
from app.repositories.favorite_repository import FavoriteRepository
from app.repositories.promotion_repository import PromotionRepository
from app.schemas.common import Page, PageMeta
from app.schemas.listing_stats import ListingOwnerStatsRead
from app.schemas.listing import (
    ListingDraftCreate,
    ListingImageReorderRequest,
    ListingMyStatus,
    ListingPublicRead,
    ListingUpdate,
    ListingWithOwnerRead,
    PublishListingResponse,
)
from app.schemas.user import DetailMessage
from app.services.listing_serializers import listing_to_public_read, listing_to_with_owner_read
from app.services.listing_service import ListingService
from app.services.wallet_service import WalletService

_log = logging.getLogger(__name__)

_ALLOWED_LIST_SORTS = frozenset(
    {"newest", "price_asc", "price_desc", "recommended", "relevance", "distance", "oldest"}
)


def _strip_query_empty(value: str | None) -> str | None:
    if value is None:
        return None
    t = str(value).strip()
    if t == "" or t.lower() in ("null", "none"):
        return None
    return t


def _safe_page(raw: str | None, *, default: int = 1) -> int:
    s = _strip_query_empty(raw)
    if s is None:
        return default
    try:
        v = int(s, 10)
    except ValueError:
        return default
    return max(1, v)


def _safe_page_size(raw: str | None, *, default: int = 20) -> int:
    s = _strip_query_empty(raw)
    if s is None:
        return default
    try:
        v = int(s, 10)
    except ValueError:
        return default
    return min(100, max(1, v))


def _safe_category_id(raw: str | None) -> int | None:
    s = _strip_query_empty(raw)
    if s is None:
        return None
    try:
        v = int(s, 10)
    except ValueError:
        return None
    if v <= 0:
        return None
    return v


def _safe_decimal_nonneg(raw: str | None) -> Decimal | None:
    s = _strip_query_empty(raw)
    if s is None:
        return None
    try:
        d = Decimal(s)
    except Exception:
        return None
    if d < 0:
        return None
    return d


def _safe_lat_lng(lat_raw: str | None, lng_raw: str | None) -> tuple[Decimal | None, Decimal | None]:
    lat_s = _strip_query_empty(lat_raw)
    lng_s = _strip_query_empty(lng_raw)
    lat: Decimal | None = None
    lng: Decimal | None = None
    if lat_s is not None:
        try:
            cand = Decimal(lat_s)
        except Exception:
            cand = None
        else:
            lat = cand if cand >= Decimal("-90") and cand <= Decimal("90") else None
    if lng_s is not None:
        try:
            cand = Decimal(lng_s)
        except Exception:
            cand = None
        else:
            lng = cand if cand >= Decimal("-180") and cand <= Decimal("180") else None
    return lat, lng


def _safe_sort(raw: str | None) -> str:
    s = (_strip_query_empty(raw) or "newest").lower()
    if s not in _ALLOWED_LIST_SORTS:
        _log.warning("Unknown sort=%r → newest", raw)
        return "newest"
    return s


def _safe_bool_query(raw: str | None, *, default: bool = False) -> bool:
    if raw is None or str(raw).strip() == "":
        return default
    return str(raw).strip().lower() in ("1", "true", "yes", "on")


def _safe_listing_status_query(raw: str | None, *, default: ListingStatus = ListingStatus.ACTIVE) -> ListingStatus:
    """For ``GET /listings?user_id=&status=`` — invalid values fall back to default."""
    s = _strip_query_empty(raw)
    if s is None:
        return default
    try:
        return ListingStatus(s.lower())
    except ValueError:
        return default


def _active_promoted_listing_ids(db: Session, listing_ids: list[int]) -> set[int]:
    if not listing_ids:
        return set()
    return PromotionRepository(db).listing_ids_with_active_promotion(
        listing_ids, at=datetime.now(timezone.utc)
    )


def _as_owner_read(db: Session, listing_id: int, actor: User) -> ListingWithOwnerRead:
    raw = ListingService(db).get_listing(listing_id=listing_id, with_owner=True)
    fav_ids = FavoriteRepository(db).listing_ids_favorited_by_user(
        user_id=actor.id, listing_ids=[listing_id]
    )
    promo_ids = _active_promoted_listing_ids(db, [listing_id])
    return listing_to_with_owner_read(
        raw, actor=actor, favorited_listing_ids=fav_ids, promoted_listing_ids=promo_ids
    )

router = APIRouter(
    prefix="/listings",
    tags=["listings"],
)


@router.post(
    "",
    response_model=ListingWithOwnerRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create draft listing (preferred)",
    description=(
        "Creates a **draft** with optional partial body (snake_case; omit nulls). "
        "Response is a flat JSON object including numeric **id** (and full listing fields). "
        "Fallback for clients: **POST /listings/drafts** with the same body if this route errors."
    ),
)
def create_listing(
    payload: ListingDraftCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ListingWithOwnerRead:
    body = payload.model_dump()
    imgs = body.get("images") or []
    _log.info(
        "api.post_listings user_id=%s image_count=%s image_urls=%s",
        current_user.id,
        len(imgs),
        [str(i.get("url", ""))[:120] for i in imgs[:5]],
    )
    listing = ListingService(db).create_draft_listing(owner=current_user, **body)
    return _as_owner_read(db, listing.id, current_user)


@router.get("", response_model=Page[ListingPublicRead])
def list_listings(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_optional_current_user),
    page: str | None = Query(default="1", description="Page number (invalid values default to 1)"),
    page_size: str | None = Query(default="20", description="Page size 1–100 (invalid values clamped)"),
    q: str | None = Query(default=None, description="Search keyword for title/description", example="acer"),
    category_id: str | None = Query(default=None, description="Category id; invalid or empty ignored"),
    city: str | None = Query(default=None, description="City filter; empty ignored", example="Bishkek"),
    min_price: str | None = Query(default=None, description="Min price (alias in query: price_min)"),
    max_price: str | None = Query(default=None, description="Max price (alias in query: price_max)"),
    sort: str | None = Query(
        default="newest",
        description="newest | price_asc | price_desc | recommended | relevance | distance | oldest. "
        "distance without valid lat+lng falls back to newest.",
        example="newest",
    ),
    lat: str | None = Query(default=None, description="Viewer latitude (string; invalid ignored)"),
    lng: str | None = Query(default=None, description="Viewer longitude (string; invalid ignored)"),
    include_facets: str | None = Query(default="false", description="true/false"),
) -> Page[ListingPublicRead]:
    qp = request.query_params
    min_raw = qp.get("min_price") or qp.get("price_min") or min_price
    max_raw = qp.get("max_price") or qp.get("price_max") or max_price

    page_i = _safe_page(page)
    page_size_i = _safe_page_size(page_size)
    q_clean = _strip_query_empty(q)
    category_i = _safe_category_id(qp.get("category_id") or qp.get("categoryId") or category_id)
    city_clean = _strip_query_empty(city)
    min_price_d = _safe_decimal_nonneg(min_raw)
    max_price_d = _safe_decimal_nonneg(max_raw)
    if min_price_d is not None and max_price_d is not None and min_price_d > max_price_d:
        _log.warning("min_price > max_price → dropping max_price filter")
        max_price_d = None

    sort_eff = _safe_sort(sort)
    lat_d, lng_d = _safe_lat_lng(lat, lng)

    if sort_eff == "distance" and (lat_d is None or lng_d is None):
        _log.warning("Distance sort requested without valid coordinates → fallback to newest")
        sort_eff = "newest"

    facets_flag = _safe_bool_query(include_facets, default=False)

    storefront_owner_id = _safe_category_id(
        qp.get("user_id") or qp.get("userId") or qp.get("owner_id") or qp.get("seller_id")
    )
    if storefront_owner_id is not None:
        status_for_store = _safe_listing_status_query(qp.get("status"), default=ListingStatus.ACTIVE)
        sort_store = sort_eff
        if sort_store in ("distance", "relevance", "recommended"):
            sort_store = "newest"
        _log.info(
            "Listings storefront owner_id=%s status=%s sort=%s page=%s page_size=%s",
            storefront_owner_id,
            status_for_store.value,
            sort_store,
            page_i,
            page_size_i,
        )
        items, total = ListingService(db).list_public_by_owner_storefront(
            owner_id=storefront_owner_id,
            listing_status=status_for_store,
            page=page_i,
            page_size=page_size_i,
            sort=sort_store,
            category_id=category_i,
        )
        facets = None
    else:
        _log.info("Listings query: sort=%s lat=%s lng=%s page=%s page_size=%s", sort_eff, lat_d, lng_d, page_i, page_size_i)

        items, total, facets = ListingService(db).list_public_active(
            page=page_i,
            page_size=page_size_i,
            q=q_clean,
            category_id=category_i,
            city=city_clean,
            min_price=min_price_d,
            max_price=max_price_d,
            sort=sort_eff,
            viewer_lat=lat_d,
            viewer_lng=lng_d,
            actor=current_user,
            include_facets=facets_flag,
            with_owner=True,
        )
    total_pages = (total + page_size_i - 1) // page_size_i if page_size_i else 0
    ids = [li.id for li in items]
    fav_ids = (
        FavoriteRepository(db).listing_ids_favorited_by_user(user_id=current_user.id, listing_ids=ids)
        if current_user
        else set()
    )
    promo_ids = _active_promoted_listing_ids(db, ids)
    serialized = [
        listing_to_public_read(
            li, actor=current_user, favorited_listing_ids=fav_ids, promoted_listing_ids=promo_ids
        )
        for li in items
    ]
    return Page(
        items=serialized,
        meta=PageMeta(page=page_i, page_size=page_size_i, total_items=total, total_pages=total_pages),
        facets=facets,
    )


class MyListingsSort(str, Enum):
    NEWEST = "newest"
    PRICE_ASC = "price_asc"
    PRICE_DESC = "price_desc"


@router.get(
    "/me",
    response_model=Page[ListingWithOwnerRead],
    summary="My listings",
    description=(
        "Static path **/me** is registered before **/{listing_id}** so it is never parsed as an id. "
        "Response: **items** array plus **meta** (and duplicated pagination fields on the root). "
        "Query: **page**, **page_size**, **sort**, optional **status**, **category_id**."
    ),
)
def list_my_listings(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    status_filter: ListingMyStatus | None = Query(default=None, alias="status"),
    category_id: int | None = Query(default=None, gt=0, description="Filter by listing category"),
    sort: MyListingsSort = Query(
        default=MyListingsSort.NEWEST,
        description="Sort: newest, price_asc, price_desc; boosted listings rank first",
    ),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> Page[ListingWithOwnerRead]:
    filter_value = ListingStatus(status_filter.value) if status_filter else None
    items, total = ListingService(db).list_my_listings(
        actor=current_user,
        status_filter=filter_value,
        category_id=category_id,
        sort=sort.value,
        page=page,
        page_size=page_size,
    )
    _log.info(
        "api.listings_me user_id=%s status=%s category_id=%s sort=%s page=%s page_size=%s returned=%s total=%s",
        current_user.id,
        status_filter.value if status_filter else None,
        category_id,
        sort.value,
        page,
        page_size,
        len(items),
        total,
    )
    total_pages = (total + page_size - 1) // page_size if page_size else 0
    lid_batch = [li.id for li in items]
    fav_ids = FavoriteRepository(db).listing_ids_favorited_by_user(
        user_id=current_user.id, listing_ids=lid_batch
    )
    promo_ids = _active_promoted_listing_ids(db, lid_batch)
    mine = [
        listing_to_with_owner_read(
            li, actor=current_user, favorited_listing_ids=fav_ids, promoted_listing_ids=promo_ids
        )
        for li in items
    ]
    return Page(items=mine, meta=PageMeta(page=page, page_size=page_size, total_items=total, total_pages=total_pages))


@router.post(
    "/drafts",
    response_model=ListingWithOwnerRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create draft listing (fallback path)",
    description="Same semantics and body as **POST /listings**; returns the same shape including **id**.",
)
def create_draft_listing(
    payload: ListingDraftCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ListingWithOwnerRead:
    listing = ListingService(db).create_draft_listing(owner=current_user, **payload.model_dump())
    return _as_owner_read(db, listing.id, current_user)


@router.put(
    "/drafts/{listing_id}",
    response_model=ListingWithOwnerRead,
    summary="Replace/update draft (fallback)",
    description=(
        "Partial JSON with **exclude_unset** semantics: only keys present in the body are applied; "
        "omitted fields are **not** cleared. Allowed for owner when listing status is **draft** or **inactive**. "
        "Use when **PATCH /listings/{id}** is unavailable (404/405)."
    ),
)
def update_draft_listing(
    listing_id: int,
    payload: ListingDraftCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ListingWithOwnerRead:
    updated = ListingService(db).update_draft_listing(
        listing_id=listing_id,
        actor=current_user,
        data=payload.model_dump(exclude_unset=True),
    )
    return _as_owner_read(db, updated.id, current_user)


@router.put(
    "/{listing_id}/images/reorder",
    response_model=ListingWithOwnerRead,
    summary="Reorder listing images",
    description="Canonical JSON: **{ \"images\": [ {\"url\", \"sort_order\"}, ... ] }**. A raw JSON array is also accepted.",
)
def reorder_listing_images(
    listing_id: int,
    payload: ListingImageReorderRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ListingWithOwnerRead:
    updated = ListingService(db).reorder_images(listing_id=listing_id, actor=current_user, images=[i.model_dump() for i in payload.images])
    return _as_owner_read(db, updated.id, current_user)


@router.post("/{listing_id}/publish", response_model=PublishListingResponse)
def publish_listing(
    listing_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PublishListingResponse:
    listing = ListingService(db).publish_listing(listing_id=listing_id, actor=current_user)
    reloaded = ListingService(db).get_listing(listing_id=listing.id, with_owner=True)
    _log.info("api.publish_ok listing_id=%s owner_id=%s", listing_id, current_user.id)
    fav_ids = FavoriteRepository(db).listing_ids_favorited_by_user(
        user_id=current_user.id, listing_ids=[reloaded.id]
    )
    promo_ids = _active_promoted_listing_ids(db, [reloaded.id])
    return PublishListingResponse(
        detail="Listing published successfully",
        listing=listing_to_with_owner_read(
            reloaded, actor=current_user, favorited_listing_ids=fav_ids, promoted_listing_ids=promo_ids
        ),
    )


@router.post("/{listing_id}/unpublish", response_model=PublishListingResponse)
def unpublish_listing(
    listing_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PublishListingResponse:
    listing = ListingService(db).unpublish_listing(listing_id=listing_id, actor=current_user)
    reloaded = ListingService(db).get_listing(listing_id=listing.id, with_owner=True)
    fav_ids = FavoriteRepository(db).listing_ids_favorited_by_user(
        user_id=current_user.id, listing_ids=[reloaded.id]
    )
    promo_ids = _active_promoted_listing_ids(db, [reloaded.id])
    return PublishListingResponse(
        detail="Listing unpublished successfully",
        listing=listing_to_with_owner_read(
            reloaded, actor=current_user, favorited_listing_ids=fav_ids, promoted_listing_ids=promo_ids
        ),
    )


@router.get(
    "/{listing_id}/preview",
    response_model=ListingWithOwnerRead,
    summary="Listing preview (owner draft or public active)",
    description=(
        "Canonical response: **flat** JSON object (same schema as owner read) with listing fields and **images** "
        "``[{url, sort_order, ...}]``. No ``{listing: {...}}`` wrapper. "
        "Fallback read: **GET /listings/{id}** (public active only)."
    ),
)
def preview_listing(
    listing_id: int,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_optional_current_user),
) -> ListingWithOwnerRead:
    raw = ListingService(db).get_preview_listing(listing_id=listing_id, actor=current_user, with_owner=True)
    fav_ids = (
        FavoriteRepository(db).listing_ids_favorited_by_user(user_id=current_user.id, listing_ids=[raw.id])
        if current_user
        else set()
    )
    promo_ids = _active_promoted_listing_ids(db, [raw.id])
    return listing_to_with_owner_read(
        raw, actor=current_user, favorited_listing_ids=fav_ids, promoted_listing_ids=promo_ids
    )


@router.post(
    "/{listing_id}/contact-intent",
    response_model=DetailMessage,
    status_code=status.HTTP_200_OK,
    summary="Notify seller of contact interest",
    description=(
        "Records that the current user wants to contact the seller about this listing. "
        "Idempotent: repeated calls within 24h return **200** without error (no duplicate notification). "
        "Uses notify_contact_request preference on the seller."
    ),
)
def record_listing_contact_intent(
    listing_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DetailMessage:
    detail = ListingService(db).record_contact_intent(actor=current_user, listing_id=listing_id)
    return DetailMessage(detail=detail)


@router.get(
    "/{listing_id}/stats",
    response_model=ListingOwnerStatsRead,
    summary="Listing stats (owner only)",
    description="Views, favorites, and contact-intent counts for the authenticated owner.",
)
def get_listing_stats(
    listing_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ListingOwnerStatsRead:
    data = ListingService(db).get_listing_owner_stats(listing_id=listing_id, actor=current_user)
    return ListingOwnerStatsRead(**data)


@router.post(
    "/{listing_id}/promote",
    response_model=ListingWithOwnerRead,
    summary="Promote listing from wallet (shortcut)",
    description=(
        "Shortcut for **POST /promotions** with **type=boost** and **days=7**. Debits wallet at the current "
        "daily **boost** rate × 7. **400** if insufficient balance."
    ),
    responses={
        200: {"description": "Listing promoted"},
        400: {"description": "Insufficient wallet balance"},
        403: {"description": "Not the listing owner"},
        404: {"description": "Listing not found"},
        409: {"description": "Listing not active"},
    },
)
def promote_listing_from_wallet(
    listing_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ListingWithOwnerRead:
    WalletService(db).promote_listing(actor=current_user, listing_id=listing_id)
    return _as_owner_read(db, listing_id, current_user)


@router.get("/{listing_id}", response_model=ListingPublicRead)
def get_listing(
    listing_id: int,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_optional_current_user),
) -> ListingPublicRead:
    raw = ListingService(db).get_public_listing(listing_id=listing_id, actor=current_user, with_owner=True)
    if current_user:
        is_fav = FavoriteRepository(db).exists(user_id=current_user.id, listing_id=raw.id)
        fav_ids = {raw.id} if is_fav else set()
    else:
        fav_ids = set()
    promo_ids = _active_promoted_listing_ids(db, [raw.id])
    return listing_to_public_read(
        raw, actor=current_user, favorited_listing_ids=fav_ids, promoted_listing_ids=promo_ids
    )


@router.put(
    "/{listing_id}",
    response_model=ListingWithOwnerRead,
    summary="Update listing (full or partial)",
    description="Same semantics as **PATCH**: only keys present in the body are applied; omitted fields are not cleared.",
)
def update_listing(
    listing_id: int,
    payload: ListingUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ListingWithOwnerRead:
    updated = ListingService(db).update_listing(
        listing_id=listing_id,
        actor=current_user,
        data=payload.model_dump(exclude_unset=True),
    )
    return _as_owner_read(db, updated.id, current_user)


@router.patch(
    "/{listing_id}",
    response_model=ListingWithOwnerRead,
    summary="Partial update listing (autosave)",
    description=(
        "Only keys present in the JSON body are updated; omitted fields are **not** cleared. "
        "Same body shape as the draft payload. Fallback: **PUT /listings/drafts/{id}**."
    ),
)
def patch_listing(
    listing_id: int,
    payload: ListingUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ListingWithOwnerRead:
    updated = ListingService(db).update_listing(
        listing_id=listing_id,
        actor=current_user,
        data=payload.model_dump(exclude_unset=True),
    )
    return _as_owner_read(db, updated.id, current_user)


@router.delete(
    "/{listing_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete my listing",
    description=(
        "Soft-deletes the listing (sets **deleted_at**, status **inactive**). "
        "Only the **owner** may delete; others receive **403**. "
        "Removed from public feed and **GET /listings/me**; idempotent **404** if already deleted."
    ),
    responses={
        204: {"description": "Listing deleted"},
        403: {"description": "Not the listing owner"},
        404: {"description": "Listing not found or already deleted"},
    },
)
def delete_listing(
    listing_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    ListingService(db).soft_delete_listing(listing_id=listing_id, actor=current_user)

