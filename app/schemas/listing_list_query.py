"""Documentation model for GET /listings query (validation is done in the route with safe fallbacks)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ListingListQueryDocs(BaseModel):
    """Reference shape for listing feed filters — not used as FastAPI dependency (see ``list_listings``)."""

    model_config = ConfigDict(extra="ignore")

    page: int | None = Field(default=1, description="Defaults to 1 if missing/invalid")
    page_size: int | None = Field(default=20, ge=1, le=100, description="Clamped 1–100 if invalid")
    q: str | None = None
    category_id: int | None = Field(default=None, description="Ignored if not a positive int")
    city: str | None = Field(default=None, description="Empty/whitespace ignored")
    min_price: float | None = None
    max_price: float | None = None
    price_min: float | None = Field(default=None, description="Alias for min_price in query string")
    price_max: float | None = Field(default=None, description="Alias for max_price in query string")
    sort: str | None = Field(
        default="newest",
        description="distance without lat+lng falls back to newest server-side",
    )
    lat: float | None = None
    lng: float | None = None
    include_facets: bool = False
