from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import Enum

from pydantic import Field, computed_field, field_serializer, field_validator, model_validator

from app.models.listing import ListingStatus
from app.schemas.category import CategoryRead
from app.schemas.common import BaseSchema, TimestampFields
from app.schemas.listing_image import ListingImageCreate, ListingImageRead, normalize_listing_images_input
from app.schemas.user import UserPublicRead


def serialize_listing_currency_for_json(value: str) -> str:
    """Regional display: KGS and legacy USD → ``som`` for mobile UI."""
    code = (value or "KGS").strip().upper()
    if code in ("KGS", "USD"):
        return "som"
    return code.lower()


class ListingCreate(BaseSchema):
    category_id: int = Field(gt=0)
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10)
    price: Decimal = Field(ge=0)
    currency: str = Field(default="KGS", min_length=3, max_length=3)
    city: str = Field(min_length=2, max_length=120)
    contact_phone: str = Field(min_length=6, max_length=32)
    latitude: Decimal | None = Field(default=None, ge=Decimal("-90"), le=Decimal("90"))
    longitude: Decimal | None = Field(default=None, ge=Decimal("-180"), le=Decimal("180"))
    images: list[ListingImageCreate] = Field(default_factory=list, max_length=10)

    @field_validator("images", mode="before")
    @classmethod
    def create_coerce_images(cls, value: object) -> object:
        return normalize_listing_images_input(value)

    @field_validator("contact_phone")
    @classmethod
    def validate_contact_phone(cls, value: str) -> str:
        normalized = " ".join(value.strip().split())
        if not normalized:
            raise ValueError("contact_phone is required")
        allowed_chars = set("0123456789+ -()")
        if any(ch not in allowed_chars for ch in normalized):
            raise ValueError("contact_phone contains invalid characters")
        return normalized


class ListingDraftCreate(BaseSchema):
    """Partial listing payload for POST /listings, POST/PUT /listings/drafts, PATCH (autosave)."""

    category_id: int | None = Field(default=None, gt=0, description="Optional for draft, required on publish")
    title: str | None = Field(default=None, max_length=200, description="Optional for draft; min length enforced on publish")
    description: str | None = Field(default=None, max_length=50000, description="Optional for draft")
    price: Decimal | None = Field(default=None, ge=0, description="Optional for draft")
    currency: str = Field(default="KGS", min_length=3, max_length=3)
    city: str | None = Field(default=None, max_length=120, description="Optional for draft")
    contact_phone: str | None = Field(default=None, max_length=32, description="Optional for draft")
    latitude: Decimal | None = Field(default=None, ge=Decimal("-90"), le=Decimal("90"))
    longitude: Decimal | None = Field(default=None, ge=Decimal("-180"), le=Decimal("180"))
    images: list[ListingImageCreate] = Field(default_factory=list, max_length=10)

    @field_validator("images", mode="before")
    @classmethod
    def draft_coerce_images(cls, value: object) -> object:
        return normalize_listing_images_input(value)

    @field_validator("title", "description", "city", mode="before")
    @classmethod
    def draft_strip_blank_strings(cls, value: object) -> object:
        if value is None or value == "":
            return None
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("contact_phone")
    @classmethod
    def validate_draft_contact_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = " ".join(value.strip().split())
        if not normalized:
            return None
        if len(normalized) < 6:
            raise ValueError("contact_phone must be at least 6 characters when provided")
        allowed_chars = set("0123456789+ -()")
        if any(ch not in allowed_chars for ch in normalized):
            raise ValueError("contact_phone contains invalid characters")
        return normalized


class ListingUpdate(BaseSchema):
    category_id: int | None = Field(default=None, gt=0)
    title: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=50000)
    price: Decimal | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    city: str | None = Field(default=None, max_length=120)
    contact_phone: str | None = Field(default=None, max_length=32)
    latitude: Decimal | None = Field(default=None, ge=Decimal("-90"), le=Decimal("90"))
    longitude: Decimal | None = Field(default=None, ge=Decimal("-180"), le=Decimal("180"))
    images: list[ListingImageCreate] | None = Field(default=None, max_length=10)
    status: ListingStatus | None = None

    @field_validator("images", mode="before")
    @classmethod
    def update_coerce_images(cls, value: object) -> object:
        if value is None:
            return None
        return normalize_listing_images_input(value)

    @field_validator("title", "description", "city", mode="before")
    @classmethod
    def update_strip_blank_strings(cls, value: object) -> object:
        if value is None or value == "":
            return None
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("contact_phone")
    @classmethod
    def validate_contact_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = " ".join(value.strip().split())
        if not normalized:
            return None
        if len(normalized) < 6:
            raise ValueError("contact_phone must be at least 6 characters when provided")
        allowed_chars = set("0123456789+ -()")
        if any(ch not in allowed_chars for ch in normalized):
            raise ValueError("contact_phone contains invalid characters")
        return normalized


class ListingImageReorderRequest(BaseSchema):
    images: list[ListingImageCreate] = Field(
        max_length=10,
        description=(
            "Canonical body: **{ \"images\": [ {\"url\", \"sort_order\"}, ... ] }**. "
            "Same array may be sent as the JSON root (fallback) for older clients."
        ),
        examples=[
            {"images": [{"url": "http://localhost:8000/uploads/listings/a.png", "sort_order": 0}]},
            [{"url": "http://localhost:8000/uploads/listings/a.png", "sort_order": 0}],
        ],
    )

    @model_validator(mode="before")
    @classmethod
    def allow_root_array_payload(cls, data: object) -> object:
        if isinstance(data, list):
            data = {"images": data}
        if isinstance(data, dict) and "images" in data and data["images"] is not None:
            return {**data, "images": normalize_listing_images_input(data["images"])}
        return data


class ListingMyStatus(str, Enum):
    DRAFT = "draft"
    PENDING_REVIEW = "pending_review"
    ACTIVE = "active"
    REJECTED = "rejected"
    ARCHIVED = "archived"
    INACTIVE = "inactive"
    SOLD = "sold"


class PublishListingResponse(BaseSchema):
    detail: str
    listing: "ListingWithOwnerRead"


class ListingRead(BaseSchema, TimestampFields):
    id: int
    owner_id: int
    category_id: int | None
    title: str | None
    description: str | None
    price: Decimal | None
    currency: str
    city: str | None
    contact_phone: str | None
    latitude: Decimal | None
    longitude: Decimal | None
    status: ListingStatus
    is_boosted: bool
    is_promoted: bool = False
    view_count: int = 0
    favorites_count: int = 0
    deleted_at: datetime | None

    @field_validator("price", mode="before")
    @classmethod
    def price_coerce(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return Decimal(str(value))
        return value

    @field_serializer("price", when_used="json")
    def _serialize_price_json(self, value: Decimal | None) -> int | float | None:
        if value is None:
            return None
        if value == value.to_integral_value():
            return int(value)
        return float(value)

    @field_serializer("currency", when_used="json")
    def _serialize_currency_json(self, value: str) -> str:
        return serialize_listing_currency_for_json(value)

    @computed_field
    @property
    def views_count(self) -> int:
        return self.view_count

    @computed_field
    @property
    def views(self) -> int:
        return self.view_count

    @computed_field
    @property
    def favourites_count(self) -> int:
        return self.favorites_count

    @computed_field
    @property
    def saved_count(self) -> int:
        return self.favorites_count

    @computed_field
    @property
    def user_id(self) -> int:
        """Alias for ``owner_id`` (mobile contract)."""
        return self.owner_id


class ListingPublicRead(BaseSchema, TimestampFields):
    id: int
    title: str
    description: str
    price: Decimal
    currency: str
    city: str
    contact_phone: str
    latitude: Decimal | None
    longitude: Decimal | None
    status: ListingStatus
    is_boosted: bool
    is_promoted: bool = False
    view_count: int = 0
    favorites_count: int = 0
    owner: UserPublicRead
    category: CategoryRead
    images: list[ListingImageRead] = []
    is_owner: bool = False
    is_favorite: bool = Field(default=False, description="True when the current user saved this listing (guest: false)")
    user_id: int
    image_urls: list[str] = Field(
        default_factory=list,
        description="Full http(s) URLs for gallery (use as Image.network sources; same order as images)",
    )

    @computed_field
    @property
    def category_id(self) -> int:
        """Flat id for feed filters (same as ``category.id``)."""
        return self.category.id

    @field_serializer("price", when_used="json")
    def _serialize_public_price_json(self, value: Decimal) -> int | float:
        if value == value.to_integral_value():
            return int(value)
        return float(value)

    @field_serializer("currency", when_used="json")
    def _serialize_public_currency_json(self, value: str) -> str:
        return serialize_listing_currency_for_json(value)

    @computed_field
    @property
    def views_count(self) -> int:
        return self.view_count


class ListingWithOwnerRead(ListingRead):
    owner: UserPublicRead
    images: list[ListingImageRead] = []
    is_owner: bool = False
    is_favorite: bool = Field(default=False, description="True when the current user has this listing in favorites")
    image_urls: list[str] = Field(default_factory=list, description="Absolute http(s) URLs for Image.network")

