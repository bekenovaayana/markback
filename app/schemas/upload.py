from __future__ import annotations

from pydantic import field_serializer

from app.core.urlhelpers import public_asset_url
from app.schemas.common import BaseSchema


class UploadUrlResponse(BaseSchema):
    """Canonical mobile upload response (POST /uploads and POST /uploads/images).

    When ``PUBLIC_BASE_URL`` is set, ``url`` is serialized as an absolute URL;
    relative ``/uploads/...`` paths are prefixed. Existing https URLs are unchanged.
    """

    url: str

    @field_serializer("url", when_used="json")
    def _public_upload_url(self, value: str) -> str:
        return public_asset_url(value)


class UploadedImageRead(BaseSchema):
    url: str
    content_type: str
    size_bytes: int


class ListingMediaUploadRead(BaseSchema):
    """Response for POST /listing-media after attaching a file to a listing."""

    url: str
    sort_order: int
