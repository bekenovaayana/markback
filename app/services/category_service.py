from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.category import Category
from app.schemas.category import CategoryPublicRead
from app.repositories.category_repository import CategoryRepository


class CategoryService:
    def __init__(self, db: Session):
        self.categories = CategoryRepository(db)

    def list_public(self, *, limit: int | None = None) -> list[CategoryPublicRead]:
        rows = self.categories.list_public_with_counts(limit=limit)
        return [
            CategoryPublicRead(
                id=category.id,
                name=category.name,
                slug=category.slug,
                listings_count=count,
            )
            for category, count in rows
        ]

    def list_all(self, *, page: int = 1, page_size: int = 50):
        return self.categories.list(page=page, page_size=page_size)

    def create(self, *, data: dict) -> Category:
        item = Category(**data)
        created = self.categories.create(item)
        self.categories.db.commit()
        return created

    def update(self, *, category_id: int, data: dict) -> Category:
        item = self.categories.get_by_id(category_id)
        if not item:
            from fastapi import HTTPException, status

            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
        updated = self.categories.update(item, data)
        self.categories.db.commit()
        return updated
