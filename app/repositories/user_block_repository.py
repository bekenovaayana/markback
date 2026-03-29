from __future__ import annotations

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models.user_block import UserBlock
from app.repositories.base import BaseRepository


class UserBlockRepository(BaseRepository[UserBlock]):
    def __init__(self, db: Session):
        super().__init__(db)

    def create(self, row: UserBlock) -> UserBlock:
        self.db.add(row)
        self.db.flush()
        self.db.refresh(row)
        return row

    def pair_is_blocked(self, *, user_a_id: int, user_b_id: int) -> bool:
        if user_a_id == user_b_id:
            return False
        stmt = (
            select(UserBlock.id)
            .where(
                or_(
                    and_(UserBlock.blocker_user_id == user_a_id, UserBlock.blocked_user_id == user_b_id),
                    and_(UserBlock.blocker_user_id == user_b_id, UserBlock.blocked_user_id == user_a_id),
                )
            )
            .limit(1)
        )
        return self.db.execute(stmt).scalar_one_or_none() is not None

    def block(self, *, blocker_user_id: int, blocked_user_id: int) -> UserBlock:
        row = UserBlock(blocker_user_id=blocker_user_id, blocked_user_id=blocked_user_id)
        return self.create(row)

    def get_direct_block(self, *, blocker_user_id: int, blocked_user_id: int) -> UserBlock | None:
        return self.db.execute(
            select(UserBlock).where(
                UserBlock.blocker_user_id == blocker_user_id,
                UserBlock.blocked_user_id == blocked_user_id,
            )
        ).scalar_one_or_none()
