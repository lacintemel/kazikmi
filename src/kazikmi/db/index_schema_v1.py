"""Frozen schema for revision 90b517b1f5da. Keep future changes in later revisions."""

import sqlalchemy as sa


def index_tables(metadata: sa.MetaData) -> tuple[sa.Table, ...]:
    indices = sa.Table(
        "market_indices",
        metadata,
        sa.Column("segment", sa.String(1), primary_key=True),
        sa.Column("period", sa.Date, primary_key=True),
        sa.Column("monthly_pct", sa.Numeric(10, 6), nullable=False),
        sa.Column("source_url", sa.Text, nullable=False),
        sa.Column("published_on", sa.Date, nullable=False),
        sa.CheckConstraint("segment IN ('B','C','D','E')"),
        sa.CheckConstraint("monthly_pct > -100 AND published_on > period"),
    )
    segments = sa.Table(
        "vehicle_segments",
        metadata,
        sa.Column("brand", sa.String(100), primary_key=True),
        sa.Column("series", sa.String(100), primary_key=True),
        sa.Column("segment", sa.String(1), nullable=False),
        sa.CheckConstraint("segment IN ('B','C','D','E')"),
    )
    history = sa.Table(
        "price_adjustment_history",
        metadata,
        sa.Column("digest", sa.String(64), primary_key=True),
        sa.Column("brand", sa.String(100), nullable=False),
        sa.Column("series", sa.String(100), nullable=False),
        sa.Column("year", sa.Integer, nullable=False),
        sa.Column("segment", sa.String(1), nullable=False),
        sa.Column("base_period", sa.Date, nullable=False),
        sa.Column("base_price", sa.Integer, nullable=False),
        sa.Column("sample_count", sa.Integer, nullable=False),
        sa.Column("target_period", sa.Date, nullable=False),
        sa.Column("estimated_price", sa.BigInteger, nullable=False),
        sa.Column("steps", sa.JSON, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("target_period > base_period AND sample_count >= 3"),
        sa.CheckConstraint("estimated_price > 0 AND base_price > 0"),
    )
    current = sa.Table(
        "adjusted_prices",
        metadata,
        sa.Column("brand", sa.String(100), primary_key=True),
        sa.Column("series", sa.String(100), primary_key=True),
        sa.Column("year", sa.Integer, primary_key=True),
        sa.Column(
            "digest",
            sa.String(64),
            sa.ForeignKey(history.c.digest),
            nullable=False,
            unique=True,
        ),
    )
    return indices, segments, history, current
