"""market interaction counters

Revision ID: c6f2a9418d30
Revises: 7b91d0c4a2f0
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c6f2a9418d30"
down_revision: str | None = "7b91d0c4a2f0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "market_interactions",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("visitor_id", sa.String(64), nullable=True),
        sa.Column("event_type", sa.String(20), nullable=False),
        sa.Column("brand", sa.String(100), nullable=False),
        sa.Column("model", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default="now()", nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_market_interactions_type_created",
        "market_interactions",
        ["event_type", "created_at"],
    )
    op.create_index(
        "idx_market_interactions_vehicle_created",
        "market_interactions",
        ["brand", "model", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "idx_market_interactions_vehicle_created",
        table_name="market_interactions",
    )
    op.drop_index(
        "idx_market_interactions_type_created",
        table_name="market_interactions",
    )
    op.drop_table("market_interactions")
