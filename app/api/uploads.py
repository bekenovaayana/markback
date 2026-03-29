from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.core.dependencies import get_current_user
from app.models.user import User
from app.schemas.upload import UploadUrlResponse
from app.services.upload_service import UploadService

router = APIRouter(prefix="/uploads", tags=["uploads"])
_log = logging.getLogger(__name__)

_UPLOAD_SUMMARY = "Upload listing image (canonical)"
_UPLOAD_DESC = (
    "Multipart form field **file** (one image per request). "
    "Returns JSON ``{ \"url\": \"...\" }`` (path under ``/uploads``). "
    "JPEG, PNG, WebP, HEIC/HEIF, or ``application/octet-stream`` with image payload; max ~64 MB. "
    "HEIC/HEIF is stored as JPEG. Video: use **POST /listing-media**."
)


@router.post(
    "",
    response_model=UploadUrlResponse,
    summary=_UPLOAD_SUMMARY,
    description=_UPLOAD_DESC,
)
def upload_listing_file_canonical(
    file: UploadFile = File(..., description="Image file (form field name: file)"),
    current_user: User = Depends(get_current_user),
) -> UploadUrlResponse:
    fn = (file.filename or "")[:200]
    ct = (file.content_type or "")[:80]
    _log.info(
        "upload.start user_id=%s filename=%s content_type=%s",
        current_user.id,
        fn,
        ct,
    )
    try:
        path = UploadService().upload_listing_public_image(upload_file=file)
    except HTTPException as exc:
        _log.warning(
            "upload.failed user_id=%s status=%s detail=%s",
            current_user.id,
            exc.status_code,
            exc.detail,
        )
        raise
    except Exception:
        _log.exception("upload.failed user_id=%s unexpected_error", current_user.id)
        raise
    _log.info("upload.ok user_id=%s path=%s", current_user.id, path[:120])
    return UploadUrlResponse(url=path)


@router.post(
    "/images",
    response_model=UploadUrlResponse,
    summary="Upload listing image (alias)",
    description="Same as **POST /uploads** — field **file**, response ``{ \"url\" }``.",
)
def upload_listing_file_legacy_path(
    file: UploadFile = File(..., description="Image file"),
    current_user: User = Depends(get_current_user),
) -> UploadUrlResponse:
    return upload_listing_file_canonical(file=file, current_user=current_user)
