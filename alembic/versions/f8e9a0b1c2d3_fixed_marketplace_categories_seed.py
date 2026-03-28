"""Normalize and seed fixed marketplace categories (RU names, canonical slugs).

Revision ID: f8e9a0b1c2d3
Revises: d4e5f6a7b8c9
Create Date: 2026-03-28

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f8e9a0b1c2d3"
down_revision: Union[str, Sequence[str], None] = "d4e5f6a7b8c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Единый список: display_order, name (RU), canonical slug, aliases (все slug, по которым ищем существующую строку)
_FIXED: list[tuple[int, str, str, tuple[str, ...]]] = [
    (1, "Транспорт", "transport", ("transport", "avto", "cars")),
    (2, "Недвижимость", "nedvizhimost", ("nedvizhimost", "real-estate", "property")),
    (3, "Дом и сад", "dom-i-sad", ("dom-i-sad", "home-garden", "garden")),
    (4, "Услуги", "uslugi", ("uslugi", "services")),
    (5, "Работа", "rabota", ("rabota", "jobs", "work")),
    (6, "Личные вещи", "lichnye-veschi", ("lichnye-veschi", "personal", "clothes")),
    (7, "Животные", "zhivotnye", ("zhivotnye", "animals", "pets")),
    (8, "Детский мир", "detskiy-mir", ("detskiy-mir", "detskiy_mir", "detskij-mir", "kids", "children", "baby", "toys", "detmir")),
    (9, "Спорт и хобби", "sport-i-hobbi", ("sport-i-hobbi", "sport", "hobby")),
    (10, "Техника и электроника", "tekhnika-i-elektronika", ("tekhnika-i-elektronika", "electronics", "tech", "elektronika", "technic", "gadgets")),
]


def upgrade() -> None:
    conn = op.get_bind()
    for display_order, name, canonical_slug, aliases in _FIXED:
        found_id: int | None = None
        for slug in aliases:
            row = conn.execute(
                sa.text("SELECT id FROM categories WHERE lower(slug) = lower(:s)"),
                {"s": slug},
            ).fetchone()
            if row is not None:
                found_id = int(row[0])
                break
        if found_id is not None:
            conn.execute(
                sa.text(
                    "UPDATE categories SET name = :n, slug = :cs, display_order = :o, is_active = 1 "
                    "WHERE id = :id"
                ),
                {"n": name, "cs": canonical_slug, "o": display_order, "id": found_id},
            )
        else:
            conn.execute(
                sa.text(
                    "INSERT INTO categories (name, slug, is_active, display_order, created_at, updated_at) "
                    "VALUES (:n, :cs, 1, :o, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                ),
                {"n": name, "cs": canonical_slug, "o": display_order},
            )


def downgrade() -> None:
    pass
