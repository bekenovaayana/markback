"""Build browser- or mobile-accessible URLs for uploaded assets."""

from __future__ import annotations

import logging
from contextvars import ContextVar, Token

from starlette.requests import Request

from app.core.config import settings

logger = logging.getLogger(__name__)

# Set per HTTP request in middleware so mobile clients get http://<lan-ip>:port/... not 127.0.0.1.
_request_public_base_origin: ContextVar[str | None] = ContextVar("request_public_base_origin", default=None)


def origin_from_request(request: Request) -> str:
    """Public origin (scheme + host[:port]) for building absolute asset URLs."""
    fwd_host = request.headers.get("x-forwarded-host")
    if fwd_host:
        host = fwd_host.split(",")[0].strip()
        proto_hdr = request.headers.get("x-forwarded-proto")
        scheme = (proto_hdr.split(",")[0].strip() if proto_hdr else request.url.scheme) or "http"
        return f"{scheme}://{host}".rstrip("/")
    return f"{request.url.scheme}://{request.url.netloc}".rstrip("/")


def bind_request_public_base_url(request: Request) -> Token:
    return _request_public_base_origin.set(origin_from_request(request))


def reset_request_public_base_url(token: Token) -> None:
    _request_public_base_origin.reset(token)


def resolved_public_base_url() -> str:
    """Origin used to prefix stored paths (e.g. /uploads/...). Never use file://."""
    raw = (settings.BASE_URL or settings.PUBLIC_BASE_URL or "").strip().rstrip("/")
    if raw:
        return raw
    ctx = _request_public_base_origin.get()
    if ctx:
        return ctx
    if settings.ENV == "local":
        return "http://127.0.0.1:8000"
    logger.warning(
        "BASE_URL and PUBLIC_BASE_URL are unset (ENV=%s); defaulting to http://127.0.0.1:8000 for asset URLs",
        settings.ENV,
    )
    return "http://127.0.0.1:8000"


def public_asset_url(path_or_url: str) -> str:
    """Return an http(s) URL suitable for mobile Image.network. Strips accidental file://."""
    if not path_or_url:
        return path_or_url
    s = path_or_url.strip()
    if s.startswith("file://"):
        s = s[7:]
    if s.startswith("http://") or s.startswith("https://"):
        return s
    base = resolved_public_base_url().rstrip("/")
    path = s if s.startswith("/") else f"/{s}"
    return f"{base}{path}"


def build_upload_response_url(relative_path: str) -> str:
    """Same as public_asset_url; use after saving under UPLOADS_DIR."""
    return public_asset_url(relative_path)
