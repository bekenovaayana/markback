from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.category import CategoryPublicRead
from app.schemas.common import BaseSchema
from app.schemas.listing import ListingPublicRead


class HomeQueryParamsDocs(BaseModel):
    """Reference for ``GET /home`` query string. Parsing uses ``app.core.query_sanitize`` (no 422 on bad input)."""

    model_config = ConfigDict(extra="ignore")

    categories_limit: int = Field(default=20, ge=1, le=100)
    items_limit: int = Field(default=20, ge=1, le=100)
    city: str | None = Field(default=None, description="Empty or bare key ignored")
    category_id: int | None = Field(default=None, description="Empty, non-int, or ≤0 ignored")


class HomeRead(BaseSchema):
    categories: list[CategoryPublicRead]
    recommended: list[ListingPublicRead]
    latest: list[ListingPublicRead]
