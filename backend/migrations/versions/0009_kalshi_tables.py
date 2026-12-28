"""Kalshi tables: kalshi_picks, kalshi_markets

Paper bets uploaded by a player's Kalshi trader, and how their markets settled
(context/KALSHI_PLAN.md, approved by Cole 2026-12-23). An add-on: the game's scoring,
standings and portfolios never read these tables.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-28 13:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "kalshi_picks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("participant_id", sa.Integer(), nullable=False),
        sa.Column("game", sa.String(length=40), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("strategy", sa.String(length=10), nullable=False),
        sa.Column("bet", sa.Text(), nullable=False),
        sa.Column("nba_player", sa.String(length=100), nullable=True),
        sa.Column("market", sa.String(length=80), nullable=False),
        sa.Column("side", sa.String(length=3), nullable=False),
        sa.Column("price", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("chance", sa.Numeric(precision=12, scale=8), nullable=False),
        sa.Column("contracts", sa.Integer(), nullable=False),
        sa.Column("cost", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("picked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("imported", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("nba_start", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("strategy IN ('moneyline', 'props')", name=op.f("ck_kalshi_picks_strategy")),
        sa.CheckConstraint("side IN ('yes', 'no')", name=op.f("ck_kalshi_picks_side")),
        sa.CheckConstraint("price > 0 AND price < 1", name=op.f("ck_kalshi_picks_price_range")),
        sa.CheckConstraint("chance > 0 AND chance < 1", name=op.f("ck_kalshi_picks_chance_range")),
        sa.CheckConstraint("contracts >= 1", name=op.f("ck_kalshi_picks_contracts_positive")),
        sa.CheckConstraint("cost >= contracts * price", name=op.f("ck_kalshi_picks_cost_covers_price")),
        sa.CheckConstraint(
            "(strategy = 'props') = (nba_player IS NOT NULL)",
            name=op.f("ck_kalshi_picks_player_for_props"),
        ),
        sa.ForeignKeyConstraint(
            ["participant_id"],
            ["participants.id"],
            name=op.f("fk_kalshi_picks_participant_id_participants"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_kalshi_picks")),
        sa.UniqueConstraint("participant_id", "market", name=op.f("uq_kalshi_picks_participant_id_market")),
    )
    op.create_index("ix_kalshi_picks_starts_at", "kalshi_picks", ["starts_at"], unique=False)
    op.create_index(op.f("ix_kalshi_picks_received_at"), "kalshi_picks", ["received_at"], unique=False)
    op.create_table(
        "kalshi_markets",
        sa.Column("market", sa.String(length=80), nullable=False),
        sa.Column("result", sa.String(length=10), nullable=True),
        sa.Column("settled_value", sa.Numeric(precision=14, scale=4), nullable=True),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("result IN ('yes', 'no', 'other')", name=op.f("ck_kalshi_markets_result")),
        sa.CheckConstraint("settled_value BETWEEN 0 AND 1", name=op.f("ck_kalshi_markets_settled_value_range")),
        sa.CheckConstraint(
            "(result IS NULL) = (settled_value IS NULL) AND (result IS NULL) = (settled_at IS NULL)",
            name=op.f("ck_kalshi_markets_settled_together"),
        ),
        sa.PrimaryKeyConstraint("market", name=op.f("pk_kalshi_markets")),
    )


def downgrade() -> None:
    op.drop_table("kalshi_markets")
    op.drop_index(op.f("ix_kalshi_picks_received_at"), table_name="kalshi_picks")
    op.drop_index("ix_kalshi_picks_starts_at", table_name="kalshi_picks")
    op.drop_table("kalshi_picks")
