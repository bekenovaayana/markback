from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.category import CategoryPublicRead
from app.services.category_service import CategoryService

router = APIRouter(prefix="/categories", tags=["categories"])


@router.get(
    "",
    response_model=list[CategoryPublicRead],
    summary="List categories",
    description=(
        "Returns a JSON array of categories with **id**, **name**, **slug**, **listings_count**. "
        "Mobile clients should pass **limit=500** (max 500)."
    ),
)
def list_categories(
    db: Session = Depends(get_db),
    limit: int = Query(default=500, ge=1, le=500, description="Max categories to return (up to 500)"),
) -> list[CategoryPublicRead]:
    return CategoryService(db).list_public(limit=limit)
