"""wheel_picks: the Wheel's random stock each week

A benchmark beside the game (context/WHEEL_PLAN.md, approved by Cole 2026-12-04).
The game's scoring, standings and portfolios never read it.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-04 20:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "wheel_picks",
        sa.Column("week_id", sa.Integer(), nullable=False),
        sa.Column("security_id", sa.Integer(), nullable=False),
        sa.Column("pool_size", sa.Integer(), nullable=False),
        sa.Column("tries", sa.Integer(), nullable=False),
        sa.Column("spun_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("start_price", sa.Numeric(precision=14, scale=4), nullable=True),
        sa.Column("end_price", sa.Numeric(precision=14, scale=4), nullable=True),
        sa.Column("return_pct", sa.Numeric(precision=12, scale=8), nullable=True),
        sa.CheckConstraint("pool_size > 0", name=op.f("ck_wheel_picks_pool_size_positive")),
        sa.CheckConstraint("tries > 0", name=op.f("ck_wheel_picks_tries_positive")),
        sa.CheckConstraint(
            "(start_price IS NULL) = (end_price IS NULL)"
            " AND (start_price IS NULL) = (return_pct IS NULL)",
            name=op.f("ck_wheel_picks_scored_together"),
        ),
        sa.ForeignKeyConstraint(
            ["security_id"], ["securities.id"], name=op.f("fk_wheel_picks_security_id_securities")
        ),
        sa.ForeignKeyConstraint(
            ["week_id"], ["weeks.id"], name=op.f("fk_wheel_picks_week_id_weeks")
        ),
        sa.PrimaryKeyConstraint("week_id", name=op.f("pk_wheel_picks")),
    )


def downgrade() -> None:
    op.drop_table("wheel_picks")
