from __future__ import annotations

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin


class AdminAuditLog(Base, TimestampMixin):
    __tablename__ = "admin_audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    admin_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    target_type: Mapped[str | None] = mapped_column(String(60), nullable=True, index=True)
    target_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    details_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    admin_user = relationship("User", foreign_keys=[admin_user_id], back_populates="admin_audit_logs")


Index("ix_admin_audit_target", AdminAuditLog.target_type, AdminAuditLog.target_id)

