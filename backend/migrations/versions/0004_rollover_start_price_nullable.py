"""rollovers.start_price nullable until the buy-day open is stored

A rollover is requested before the open it buys at, so its price isn't known yet;
fetch_prices fills it in (decided by Cole 2026-12-03, phase 8).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-03 22:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0004'
down_revision: str | None = '0003'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column('rollovers', 'start_price',
               existing_type=sa.NUMERIC(precision=14, scale=4),
               nullable=True)


def downgrade() -> None:
    # Fails while a rollover is still waiting for its open: let fetch_prices fill it first
    # (dropping a player's rollover would lose data that can't be rebuilt).
    op.alter_column('rollovers', 'start_price',
               existing_type=sa.NUMERIC(precision=14, scale=4),
               nullable=False)
