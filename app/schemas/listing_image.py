from __future__ import annotations

import re

from pydantic import Field, field_serializer, field_validator

from app.core.urlhelpers import public_asset_url
from app.schemas.common import BaseSchema, TimestampFields

_URL_RE = re.compile(r"^https?://", re.I)


def validate_listing_image_url_str(value: str) -> str:
    s = value.strip()
    if not s:
        raise ValueError("image url is empty")
    if s.startswith("/"):
        return s
    if _URL_RE.match(s):
        return s
    raise ValueError("image url must be an http(s) URL or an app-relative path starting with /")


def normalize_listing_images_input(raw: object) -> list[dict]:
    """Accept Flutter payloads: list of URL strings or list of {url, sort_order} dicts."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("images must be a list of URL strings or objects with url and sort_order")
    out: list[dict] = []
    pos = 0
    for item in raw:
        if isinstance(item, str):
            s = item.strip()
            if s:
                out.append({"url": s, "sort_order": pos})
                pos += 1
        elif isinstance(item, dict):
            url = item.get("url")
            if not isinstance(url, str) or not url.strip():
                raise ValueError("each image object must include a non-empty url string")
            try:
                so = int(item.get("sort_order", pos))
            except (TypeError, ValueError) as exc:
                raise ValueError("sort_order must be an integer") from exc
            out.append({"url": url.strip(), "sort_order": so})
            pos += 1
        else:
            raise ValueError("each image must be a URL string or an object with url")
    return out


class ListingImageCreate(BaseSchema):
    """Image reference for a listing: public/same-origin URL or path starting with ``/``."""

    url: str = Field(min_length=1, max_length=2048)
    sort_order: int = Field(default=0, ge=0)

    @field_validator("url")
    @classmethod
    def validate_listing_image_url(cls, value: str) -> str:
        return validate_listing_image_url_str(value)


class ListingImageUpdate(BaseSchema):
    url: str | None = Field(default=None, min_length=1, max_length=2048)
    sort_order: int | None = Field(default=None, ge=0)

    @field_validator("url")
    @classmethod
    def validate_listing_image_url_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_listing_image_url_str(value)


class ListingImageRead(BaseSchema, TimestampFields):
    id: int
    listing_id: int
    url: str
    sort_order: int

    @field_serializer("url", when_used="json")
    def _absolute_url_when_configured(self, value: str) -> str:
        return public_asset_url(value)
