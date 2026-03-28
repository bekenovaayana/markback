"""Добавить в БД все 10 категорий маркетплейса (если не хватает — вставит, если есть по slug — обновит).

Запуск из корня репозитория:
  python scripts/seed_marketplace_categories.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db.seed_marketplace_categories import ensure_marketplace_categories
from app.db.session import SessionLocal


def main() -> None:
    db = SessionLocal()
    try:
        ensure_marketplace_categories(db)
        db.commit()
        print("OK: marketplace categories ensured (10 fixed categories).")
    except Exception as e:
        db.rollback()
        print("Error:", e, file=sys.stderr)
        raise SystemExit(1) from e
    finally:
        db.close()


if __name__ == "__main__":
    main()
