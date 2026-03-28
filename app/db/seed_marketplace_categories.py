"""Идемпотентно создаёт/обновляет 10 фиксированных категорий (как во frontend categoryConfig)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.category import Category

# display_order, name (RU), канонический slug, алиасы slug для поиска существующей строки
_MARKETPLACE_CATEGORIES: list[tuple[int, str, str, tuple[str, ...]]] = [
    (1, "Транспорт", "transport", ("transport", "avto", "cars")),
    (2, "Недвижимость", "nedvizhimost", ("nedvizhimost", "real-estate", "property")),
    (3, "Дом и сад", "dom-i-sad", ("dom-i-sad", "home-garden", "garden")),
    (4, "Услуги", "uslugi", ("uslugi", "services")),
    (5, "Работа", "rabota", ("rabota", "jobs", "work")),
    (6, "Личные вещи", "lichnye-veschi", ("lichnye-veschi", "personal", "clothes")),
    (7, "Животные", "zhivotnye", ("zhivotnye", "animals", "pets")),
    (8, "Детский мир", "detskiy-mir", ("detskiy-mir", "detskiy_mir", "detskij-mir", "kids", "children", "baby", "toys", "detmir")),
    (9, "Спорт и хобби", "sport-i-hobbi", ("sport-i-hobbi", "sport", "hobby")),
    (10, "Техника и электроника", "tekhnika-i-elektronika", ("tekhnika-i-elektronika", "electronics", "tech", "elektronika", "technic")),
]


def _all_known_slug_suffixes_lower() -> set[str]:
    s: set[str] = set()
    for _o, _n, cs, aliases in _MARKETPLACE_CATEGORIES:
        s.add(cs.lower())
        s.update(a.lower() for a in aliases)
    return s


def ensure_marketplace_categories(db: Session) -> None:
    for display_order, name, canonical_slug, aliases in _MARKETPLACE_CATEGORIES:
        found: Category | None = None
        for slug in aliases:
            row = db.execute(
                select(Category).where(func.lower(Category.slug) == slug.lower()),
            ).scalar_one_or_none()
            if row is not None:
                found = row
                break
        if found is not None:
            found.name = name
            found.slug = canonical_slug
            found.display_order = display_order
            found.is_active = True
        else:
            db.add(
                Category(
                    name=name,
                    slug=canonical_slug,
                    is_active=True,
                    display_order=display_order,
                ),
            )
    db.flush()

    # Фаза 2: на случай частичного сида или смены slug — гарантируем строку на каждый канонический slug.
    for display_order, name, canonical_slug, _aliases in _MARKETPLACE_CATEGORIES:
        exists = db.execute(
            select(Category).where(func.lower(Category.slug) == canonical_slug.lower()),
        ).scalar_one_or_none()
        if exists is None:
            db.add(
                Category(
                    name=name,
                    slug=canonical_slug,
                    is_active=True,
                    display_order=display_order,
                ),
            )
    db.flush()

    # Фаза 3: неактивные категории не отдаются в GET /categories — активируем все с известным slug.
    known = _all_known_slug_suffixes_lower()
    for cat in db.scalars(select(Category)):
        if cat.slug.lower() in known:
            cat.is_active = True
    db.flush()
