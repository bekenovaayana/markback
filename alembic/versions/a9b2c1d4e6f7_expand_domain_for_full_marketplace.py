"""expand domain for full marketplace

Revision ID: a9b2c1d4e6f7
Revises: f8e9a0b1c2d3
Create Date: 2026-03-28
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a9b2c1d4e6f7"
down_revision: Union[str, Sequence[str], None] = "f8e9a0b1c2d3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "reports",
        "target_type",
        existing_type=sa.Enum("listing", "user", name="report_target_type"),
        type_=sa.Enum("listing", "user", "message", name="report_target_type"),
        existing_nullable=False,
    )

    op.alter_column(
        "users",
        "status",
        existing_type=sa.Enum("active", "suspended", "deleted", name="user_status"),
        type_=sa.Enum("active", "pending_verification", "suspended", "deleted", name="user_status"),
        existing_nullable=False,
        server_default="active",
    )

    op.alter_column(
        "listings",
        "status",
        existing_type=sa.Enum("draft", "active", "inactive", "sold", name="listing_status"),
        type_=sa.Enum(
            "draft",
            "pending_review",
            "active",
            "rejected",
            "archived",
            "inactive",
            "sold",
            name="listing_status",
        ),
        existing_nullable=False,
        server_default="draft",
    )
    op.add_column("listings", sa.Column("moderation_note", sa.Text(), nullable=True))
    op.add_column("listings", sa.Column("published_at", sa.DateTime(timezone=True), nullable=True))

    op.alter_column(
        "payments",
        "status",
        existing_type=sa.Enum("pending", "successful", "failed", "cancelled", name="payment_status"),
        type_=sa.Enum("pending", "successful", "failed", "cancelled", "refunded", name="payment_status"),
        existing_nullable=False,
        server_default="pending",
    )
    op.alter_column("payments", "listing_id", existing_type=sa.Integer(), nullable=True)

    op.create_table(
        "promotion_packages",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("days", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="USD"),
        sa.Column("promotion_type", sa.String(length=32), nullable=False, server_default="boosted"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index(op.f("ix_promotion_packages_code"), "promotion_packages", ["code"], unique=True)
    op.create_index(op.f("ix_promotion_packages_is_active"), "promotion_packages", ["is_active"], unique=False)

    op.add_column("payments", sa.Column("promotion_package_id", sa.Integer(), nullable=True))
    op.create_index(op.f("ix_payments_promotion_package_id"), "payments", ["promotion_package_id"], unique=False)
    op.create_foreign_key(
        "fk_payments_promotion_package_id",
        "payments",
        "promotion_packages",
        ["promotion_package_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.alter_column(
        "promotions",
        "promotion_type",
        existing_type=sa.Enum("boosted", name="promotion_type"),
        type_=sa.Enum("boosted", "featured", "top_feed", name="promotion_type"),
        existing_nullable=False,
        server_default="boosted",
    )
    op.add_column("promotions", sa.Column("package_id", sa.Integer(), nullable=True))
    op.add_column("promotions", sa.Column("target_category_id", sa.Integer(), nullable=True))
    op.add_column("promotions", sa.Column("impressions_limit", sa.Integer(), nullable=True))
    op.add_column("promotions", sa.Column("daily_budget", sa.Numeric(precision=12, scale=2), nullable=True))
    op.add_column("promotions", sa.Column("deactivated_reason", sa.String(length=255), nullable=True))
    op.create_index(op.f("ix_promotions_package_id"), "promotions", ["package_id"], unique=False)
    op.create_index(op.f("ix_promotions_target_category_id"), "promotions", ["target_category_id"], unique=False)
    op.create_foreign_key(
        "fk_promotions_package_id",
        "promotions",
        "promotion_packages",
        ["package_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_promotions_target_category_id",
        "promotions",
        "categories",
        ["target_category_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_table(
        "admin_audit_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("admin_user_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=120), nullable=False),
        sa.Column("target_type", sa.String(length=60), nullable=True),
        sa.Column("target_id", sa.Integer(), nullable=True),
        sa.Column("details_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["admin_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_admin_audit_logs_action"), "admin_audit_logs", ["action"], unique=False)
    op.create_index(op.f("ix_admin_audit_logs_admin_user_id"), "admin_audit_logs", ["admin_user_id"], unique=False)
    op.create_index(op.f("ix_admin_audit_logs_target_id"), "admin_audit_logs", ["target_id"], unique=False)
    op.create_index(op.f("ix_admin_audit_logs_target_type"), "admin_audit_logs", ["target_type"], unique=False)
    op.create_index("ix_admin_audit_target", "admin_audit_logs", ["target_type", "target_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_admin_audit_target", table_name="admin_audit_logs")
    op.drop_index(op.f("ix_admin_audit_logs_target_type"), table_name="admin_audit_logs")
    op.drop_index(op.f("ix_admin_audit_logs_target_id"), table_name="admin_audit_logs")
    op.drop_index(op.f("ix_admin_audit_logs_admin_user_id"), table_name="admin_audit_logs")
    op.drop_index(op.f("ix_admin_audit_logs_action"), table_name="admin_audit_logs")
    op.drop_table("admin_audit_logs")

    op.drop_constraint("fk_promotions_target_category_id", "promotions", type_="foreignkey")
    op.drop_constraint("fk_promotions_package_id", "promotions", type_="foreignkey")
    op.drop_index(op.f("ix_promotions_target_category_id"), table_name="promotions")
    op.drop_index(op.f("ix_promotions_package_id"), table_name="promotions")
    op.drop_column("promotions", "deactivated_reason")
    op.drop_column("promotions", "daily_budget")
    op.drop_column("promotions", "impressions_limit")
    op.drop_column("promotions", "target_category_id")
    op.drop_column("promotions", "package_id")
    op.alter_column(
        "promotions",
        "promotion_type",
        existing_type=sa.Enum("boosted", "featured", "top_feed", name="promotion_type"),
        type_=sa.Enum("boosted", name="promotion_type"),
        existing_nullable=False,
        server_default="boosted",
    )

    op.drop_constraint("fk_payments_promotion_package_id", "payments", type_="foreignkey")
    op.drop_index(op.f("ix_payments_promotion_package_id"), table_name="payments")
    op.drop_column("payments", "promotion_package_id")

    op.drop_index(op.f("ix_promotion_packages_is_active"), table_name="promotion_packages")
    op.drop_index(op.f("ix_promotion_packages_code"), table_name="promotion_packages")
    op.drop_table("promotion_packages")

    op.alter_column("payments", "listing_id", existing_type=sa.Integer(), nullable=False)
    op.alter_column(
        "payments",
        "status",
        existing_type=sa.Enum("pending", "successful", "failed", "cancelled", "refunded", name="payment_status"),
        type_=sa.Enum("pending", "successful", "failed", "cancelled", name="payment_status"),
        existing_nullable=False,
        server_default="pending",
    )

    op.drop_column("listings", "published_at")
    op.drop_column("listings", "moderation_note")
    op.alter_column(
        "listings",
        "status",
        existing_type=sa.Enum(
            "draft",
            "pending_review",
            "active",
            "rejected",
            "archived",
            "inactive",
            "sold",
            name="listing_status",
        ),
        type_=sa.Enum("draft", "active", "inactive", "sold", name="listing_status"),
        existing_nullable=False,
        server_default="draft",
    )

    op.alter_column(
        "reports",
        "target_type",
        existing_type=sa.Enum("listing", "user", "message", name="report_target_type"),
        type_=sa.Enum("listing", "user", name="report_target_type"),
        existing_nullable=False,
    )

    op.alter_column(
        "users",
        "status",
        existing_type=sa.Enum("active", "pending_verification", "suspended", "deleted", name="user_status"),
        type_=sa.Enum("active", "suspended", "deleted", name="user_status"),
        existing_nullable=False,
        server_default="active",
    )

