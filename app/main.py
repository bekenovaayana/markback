from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI
from starlette.requests import Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.api import wallet as wallet_routes
from app.api.api_router import api_router
from app.core.config import settings
from app.core.urlhelpers import bind_request_public_base_url, reset_request_public_base_url
from app.db.base import Base
from app.db.seed_marketplace_categories import ensure_marketplace_categories
from app.db.session import SessionLocal, engine
from app.models import __all_models  # noqa: F401
from app.web.admin import router as admin_router

logger = logging.getLogger(__name__)

app = FastAPI(title=settings.APP_NAME)


@app.middleware("http")
async def public_asset_base_url_middleware(request: Request, call_next):
    token = bind_request_public_base_url(request)
    try:
        return await call_next(request)
    finally:
        reset_request_public_base_url(token)


# Allow any localhost / 127.0.0.1 origin regardless of port.
# The regex covers both http and https and any port number so that
# the Flutter web dev server (random high port) is always accepted.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.JWT_SECRET,
    same_site="lax",
    https_only=settings.ENV != "local",
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error. Please try again later."},
    )


@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """FastAPI-style ``detail`` list (``loc``, ``msg``, …) for mobile form mapping."""
    logger.warning(
        "validation error %s %s: %s",
        request.method,
        request.url.path,
        jsonable_encoder(exc.errors()),
    )
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(exc.errors())})


app.include_router(api_router)
# Alias for clients that use ``/api/wallet`` (same handlers as ``/wallet``).
app.include_router(wallet_routes.router, prefix="/api")
app.include_router(admin_router)


@app.on_event("startup")
def _local_db_bootstrap() -> None:
    """SQLite: создать таблицы. Любой local + AUTO_CREATE_DB: всегда засидить 10 категорий (и активировать по slug)."""
    if settings.ENV != "local" or not settings.AUTO_CREATE_DB:
        return
    if settings.sqlalchemy_database_uri.startswith("sqlite"):
        Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_marketplace_categories(db)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Не удалось засидить категории при старте")
        raise
    finally:
        db.close()

uploads_path = Path(settings.UPLOADS_DIR)
uploads_path.mkdir(parents=True, exist_ok=True)
app.mount(settings.UPLOADS_URL_PREFIX, StaticFiles(directory=str(uploads_path)), name="uploads")
