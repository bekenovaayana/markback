from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.models.admin_audit_log import AdminAuditLog
from app.models.user import User
from app.repositories.admin_audit_log_repository import AdminAuditLogRepository


class AdminAuditService:
    def __init__(self, db: Session):
        self.db = db
        self.logs = AdminAuditLogRepository(db)

    def log_action(
        self,
        *,
        actor: User,
        action: str,
        target_type: str | None = None,
        target_id: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> AdminAuditLog:
        payload = json.dumps(details or {}, ensure_ascii=True)
        item = AdminAuditLog(
            admin_user_id=actor.id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details_json=payload,
        )
        created = self.logs.create(item)
        return created

