"""Tolerant parsing of HTTP query values so empty/invalid filter params never force 422."""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any

logger = logging.getLogger(__name__)


def empty_str_to_none(value: Any) -> str | None:
    """``None``, ``""``, whitespace-only, ``null`` / ``none`` → ``None``; else stripped string."""
    if value is None:
        return None
    s = str(value).strip()
    if s == "" or s.lower() in ("null", "none"):
        return None
    return s


def safe_optional_positive_int(raw: Any, *, field_name: str = "param") -> int | None:
    """Parse a positive int filter; invalid / empty → ``None`` and log warning."""
    s = empty_str_to_none(raw)
    if s is None:
        return None
    try:
        v = int(s, 10)
    except ValueError:
        logger.warning("Invalid query param %s=%r, ignored", field_name, raw)
        return None
    if v <= 0:
        logger.warning("Invalid query param %s=%r (non-positive), ignored", field_name, raw)
        return None
    return v


def safe_int_clamped(
    raw: Any,
    *,
    default: int,
    minimum: int,
    maximum: int,
    field_name: str,
) -> int:
    """Integer in ``[minimum, maximum]``; empty/invalid → ``default`` (with warning)."""
    s = empty_str_to_none(raw)
    if s is None:
        return default
    try:
        v = int(s, 10)
    except ValueError:
        logger.warning("Invalid query param %s=%r, using default=%s", field_name, raw, default)
        return default
    if v < minimum or v > maximum:
        logger.warning("Invalid query param %s=%r out of range [%s,%s], clamped", field_name, raw, minimum, maximum)
        return max(minimum, min(maximum, v))
    return v


def safe_optional_decimal_nonneg(raw: Any, *, field_name: str = "param") -> Decimal | None:
    """Optional non-negative ``Decimal`` for price / geo-style query params."""
    s = empty_str_to_none(raw)
    if s is None:
        return None
    try:
        d = Decimal(s)
    except Exception:
        logger.warning("Invalid query param %s=%r, ignored", field_name, raw)
        return None
    if d < 0:
        logger.warning("Invalid query param %s=%r (negative), ignored", field_name, raw)
        return None
    return d
