from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from starlette.requests import Request

from app.core.dependencies import get_optional_current_user
from app.core.query_sanitize import (
    empty_str_to_none,
    safe_int_clamped,
    safe_optional_positive_int,
)
from app.db.session import get_db
from app.models.user import User
from app.schemas.home import HomeRead
from app.services.home_service import HomeService

router = APIRouter(prefix="/home", tags=["home"])
_log = logging.getLogger(__name__)


@router.get("", response_model=HomeRead)
def get_home(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_optional_current_user),
) -> HomeRead:
    """Query params are parsed leniently so broken clients (empty ``category_id``, bare ``city``) never get 422."""
    qp = request.query_params
    categories_limit = safe_int_clamped(
        qp.get("categories_limit"),
        default=20,
        minimum=1,
        maximum=100,
        field_name="categories_limit",
    )
    items_limit = safe_int_clamped(
        qp.get("items_limit"),
        default=20,
        minimum=1,
        maximum=100,
        field_name="items_limit",
    )
    city = empty_str_to_none(qp.get("city"))
    category_raw = qp.get("category_id") or qp.get("categoryId")
    category_id = safe_optional_positive_int(category_raw, field_name="category_id")
    _log.debug(
        "GET /home categories_limit=%s items_limit=%s city=%r category_id=%s",
        categories_limit,
        items_limit,
        city,
        category_id,
    )
    return HomeService(db).get_home(
        categories_limit=categories_limit,
        items_limit=items_limit,
        city=city,
        category_id=category_id,
        actor=current_user,
    )
