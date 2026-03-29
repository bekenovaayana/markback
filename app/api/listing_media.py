from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.urlhelpers import public_asset_url
from app.db.session import get_db
from app.models.user import User
from app.schemas.upload import ListingMediaUploadRead
from app.services.listing_service import ListingService

router = APIRouter(prefix="/listing-media", tags=["listings"])


@router.post(
    "",
    response_model=ListingMediaUploadRead,
    summary="Attach media to listing (optional)",
    description=(
        "Multipart **listing_id** + **file**. Supports images and video. "
        "Canonical image upload for new postings is **POST /uploads** (field **file**, response **{url}**)."
    ),
)
def upload_listing_media(
    listing_id: str = Form(..., description="Listing id (draft or owned listing)"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ListingMediaUploadRead:
    try:
        lid = int(listing_id.strip())
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="listing_id must be an integer") from exc
    url, sort_order = ListingService(db).add_listing_media(
        listing_id=lid,
        actor=current_user,
        upload_file=file,
    )
    return ListingMediaUploadRead(url=public_asset_url(url), sort_order=sort_order)
