"""research_views: the Research section's shared recently viewed stocks

Not a game fact; the game never reads it (decided by Cole 2026-12-04,
context/RESEARCH_PLAN.md).

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-04 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "research_views",
        sa.Column("ticker", sa.String(length=20), nullable=False),
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column("participant_id", sa.Integer(), nullable=False),
        sa.Column("viewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("ticker = upper(ticker)", name=op.f("ck_research_views_ticker_upper")),
        sa.ForeignKeyConstraint(
            ["participant_id"],
            ["participants.id"],
            name=op.f("fk_research_views_participant_id_participants"),
        ),
        sa.PrimaryKeyConstraint("ticker", name=op.f("pk_research_views")),
    )
    op.create_index(
        op.f("ix_research_views_viewed_at"), "research_views", ["viewed_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_research_views_viewed_at"), table_name="research_views")
    op.drop_table("research_views")
