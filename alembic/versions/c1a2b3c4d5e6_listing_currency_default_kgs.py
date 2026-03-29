"""listing currency migrate USD to KGS

Revision ID: c1a2b3c4d5e6
Revises: a9b2c1d4e6f7
Create Date: 2026-03-28
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c1a2b3c4d5e6"
down_revision: Union[str, Sequence[str], None] = "a9b2c1d4e6f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(sa.text("UPDATE listings SET currency = 'KGS' WHERE currency = 'USD'"))


def downgrade() -> None:
    op.execute(sa.text("UPDATE listings SET currency = 'USD' WHERE currency = 'KGS'"))
