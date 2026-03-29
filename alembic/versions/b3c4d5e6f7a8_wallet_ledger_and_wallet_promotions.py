"""Decimal wallet + wallet_ledger_entries + wallet_promotions (drops legacy wallet_transactions)

Revision ID: b3c4d5e6f7a8
Revises: a1b2c3d4e5f7
Create Date: 2026-03-29
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b3c4d5e6f7a8"
down_revision: Union[str, Sequence[str], None] = "a1b2c3d4e5f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ledger_type = sa.Enum("credit", "debit", name="wallet_ledger_type")
_ledger_reason = sa.Enum("top_up", "promotion", name="wallet_ledger_reason")
_promo_pkg = sa.Enum("boost", "top", "vip", name="wallet_promo_package")


def upgrade() -> None:
    op.drop_table("wallet_transactions")

    bind = op.get_bind()
    with op.batch_alter_table("wallets") as batch:
        batch.add_column(
            sa.Column("currency", sa.String(length=3), server_default="KGS", nullable=False),
        )
        coltype = sa.Numeric(12, 2)
        if bind.dialect.name == "sqlite":
            batch.alter_column(
                "balance",
                existing_type=sa.Integer(),
                type_=coltype,
                nullable=False,
                server_default="0",
            )
        else:
            batch.alter_column(
                "balance",
                existing_type=sa.Integer(),
                type_=coltype,
                existing_nullable=False,
                nullable=False,
                server_default=sa.text("0"),
            )

    _ledger_type.create(bind, checkfirst=True)
    _ledger_reason.create(bind, checkfirst=True)
    _promo_pkg.create(bind, checkfirst=True)

    op.create_table(
        "wallet_ledger_entries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("wallet_id", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("tx_type", _ledger_type, nullable=False),
        sa.Column("reason", _ledger_reason, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["wallet_id"], ["wallets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_wallet_ledger_entries_wallet_id", "wallet_ledger_entries", ["wallet_id"])
    op.create_index("ix_wallet_ledger_entries_tx_type", "wallet_ledger_entries", ["tx_type"])
    op.create_index("ix_wallet_ledger_entries_reason", "wallet_ledger_entries", ["reason"])
    op.create_index(
        "ix_wallet_ledger_wallet_created",
        "wallet_ledger_entries",
        ["wallet_id", "created_at"],
    )

    op.create_table(
        "wallet_promotions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("listing_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("promo_type", _promo_pkg, nullable=False),
        sa.Column("price", sa.Numeric(12, 2), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="1", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["listing_id"], ["listings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_wallet_promotions_listing_id", "wallet_promotions", ["listing_id"])
    op.create_index("ix_wallet_promotions_user_id", "wallet_promotions", ["user_id"])
    op.create_index("ix_wallet_promotions_promo_type", "wallet_promotions", ["promo_type"])
    op.create_index("ix_wallet_promotions_expires_at", "wallet_promotions", ["expires_at"])
    op.create_index("ix_wallet_promotions_is_active", "wallet_promotions", ["is_active"])
    op.create_index(
        "ix_wallet_promotions_listing_active_expires",
        "wallet_promotions",
        ["listing_id", "is_active", "expires_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_wallet_promotions_listing_active_expires", table_name="wallet_promotions")
    op.drop_index("ix_wallet_promotions_is_active", table_name="wallet_promotions")
    op.drop_index("ix_wallet_promotions_expires_at", table_name="wallet_promotions")
    op.drop_index("ix_wallet_promotions_promo_type", table_name="wallet_promotions")
    op.drop_index("ix_wallet_promotions_user_id", table_name="wallet_promotions")
    op.drop_index("ix_wallet_promotions_listing_id", table_name="wallet_promotions")
    op.drop_table("wallet_promotions")

    op.drop_index("ix_wallet_ledger_wallet_created", table_name="wallet_ledger_entries")
    op.drop_index("ix_wallet_ledger_entries_reason", table_name="wallet_ledger_entries")
    op.drop_index("ix_wallet_ledger_entries_tx_type", table_name="wallet_ledger_entries")
    op.drop_index("ix_wallet_ledger_entries_wallet_id", table_name="wallet_ledger_entries")
    op.drop_table("wallet_ledger_entries")

    with op.batch_alter_table("wallets") as batch:
        batch.drop_column("currency")
        batch.alter_column(
            "balance",
            existing_type=sa.Numeric(12, 2),
            type_=sa.Integer(),
            nullable=False,
            server_default="0",
        )

    _wallet_tx_kind = sa.Enum("top_up", "spend", name="wallet_transaction_kind")
    _wallet_tx_kind.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "wallet_transactions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("wallet_id", sa.Integer(), nullable=False),
        sa.Column("kind", _wallet_tx_kind, nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("balance_after", sa.Integer(), nullable=False),
        sa.Column("listing_id", sa.Integer(), nullable=True),
        sa.Column("payment_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["listing_id"], ["listings.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["payment_id"], ["payments.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["wallet_id"], ["wallets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    _promo_pkg.drop(op.get_bind(), checkfirst=True)
    _ledger_reason.drop(op.get_bind(), checkfirst=True)
    _ledger_type.drop(op.get_bind(), checkfirst=True)
