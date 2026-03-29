"""Ensure tests use a local SQLite DB unless DATABASE_URL is already set.

Avoids failures when developers have .env pointing at MySQL without latest migrations applied.
"""

from __future__ import annotations

import os
from pathlib import Path

# Must run before `app` is imported by test modules.
if not os.environ.get("DATABASE_URL"):
    os.environ["DATABASE_URL"] = "sqlite:///./pytest_marketplace.sqlite3"

# Recreate SQLite file each run so `Base.metadata.create_all` matches current models.
_db_url = os.environ.get("DATABASE_URL", "")
if _db_url.startswith("sqlite:///"):
    _p = Path(_db_url.removeprefix("sqlite:///")).resolve()
    if _p.suffix in (".sqlite3", ".db") and _p.is_file():
        _p.unlink(missing_ok=True)
