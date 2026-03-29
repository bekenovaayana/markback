from __future__ import annotations

from app.schemas.common import BaseSchema


class ListingOwnerStatsRead(BaseSchema):
    views_count: int
    favorites_count: int
    contacts_count: int
