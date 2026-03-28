from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.admin_audit_log import AdminAuditLog
from app.repositories.base import BaseRepository


class AdminAuditLogRepository(BaseRepository[AdminAuditLog]):
    def __init__(self, db: Session):
        super().__init__(db)

    def create(self, item: AdminAuditLog) -> AdminAuditLog:
        self.db.add(item)
        self.db.flush()
        self.db.refresh(item)
        return item

    def list(
        self,
        *,
        page: int = 1,
        page_size: int = 50,
        admin_user_id: int | None = None,
        action: str | None = None,
    ) -> tuple[list[AdminAuditLog], int]:
        stmt = select(AdminAuditLog).order_by(AdminAuditLog.created_at.desc(), AdminAuditLog.id.desc())
        if admin_user_id is not None:
            stmt = stmt.where(AdminAuditLog.admin_user_id == admin_user_id)
        if action:
            stmt = stmt.where(AdminAuditLog.action == action)
        return self._paginate(stmt, page=page, page_size=page_size)

