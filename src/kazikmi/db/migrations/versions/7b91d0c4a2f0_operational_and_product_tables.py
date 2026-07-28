"""operational and product tables

Revision ID: 7b91d0c4a2f0
Revises: ebcf55e8bb13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "7b91d0c4a2f0"
down_revision: str | None = "ebcf55e8bb13"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "pipeline_runs",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("job_type", sa.String(50), nullable=False),
        sa.Column("status", sa.String(20), server_default="running", nullable=False),
        sa.Column("scope", postgresql.JSONB(), nullable=True),
        sa.Column("counters", postgresql.JSONB(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(), server_default="now()", nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_pipeline_runs_type_started", "pipeline_runs", ["job_type", "started_at"]
    )
    op.create_table(
        "model_runs",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("version", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), server_default="training", nullable=False),
        sa.Column("metrics", postgresql.JSONB(), nullable=True),
        sa.Column("feature_columns", postgresql.ARRAY(sa.Text()), nullable=True),
        sa.Column("sample_count", sa.Integer(), nullable=True),
        sa.Column("artifact_path", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("trained_at", sa.DateTime(), nullable=True),
        sa.Column("activated_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default="now()", nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("version"),
    )
    op.create_table(
        "raw_listings",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("pipeline_run_id", sa.BigInteger(), nullable=True),
        sa.Column("processing_run_id", sa.BigInteger(), nullable=True),
        sa.Column("external_id", sa.String(80), nullable=True),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("source", sa.String(40), server_default="import", nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(20), server_default="staged", nullable=False),
        sa.Column("rejection_reason", sa.String(80), nullable=True),
        sa.Column("staged_at", sa.DateTime(), server_default="now()", nullable=False),
        sa.Column("processed_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["pipeline_run_id"], ["pipeline_runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["processing_run_id"], ["pipeline_runs.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_raw_listings_external", "raw_listings", ["external_id"])
    op.create_index(
        "idx_raw_listings_status_staged", "raw_listings", ["status", "staged_at"]
    )
    op.create_table(
        "rejected_listings",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("raw_listing_id", sa.BigInteger(), nullable=True),
        sa.Column("pipeline_run_id", sa.BigInteger(), nullable=True),
        sa.Column("reason", sa.String(80), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("rejected_at", sa.DateTime(), server_default="now()", nullable=False),
        sa.ForeignKeyConstraint(["pipeline_run_id"], ["pipeline_runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["raw_listing_id"], ["raw_listings.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_rejected_listings_reason", "rejected_listings", ["reason", "rejected_at"]
    )
    op.create_table(
        "analysis_events",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("visitor_id", sa.String(64), nullable=True),
        sa.Column("external_id", sa.String(80), nullable=True),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("actual_price", sa.BigInteger(), nullable=False),
        sa.Column("predicted_price", sa.BigInteger(), nullable=False),
        sa.Column("verdict", sa.String(20), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("valuation_method", sa.String(30), nullable=False),
        sa.Column("peer_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default="now()", nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_analysis_events_created", "analysis_events", ["created_at"])
    op.create_index(
        "idx_analysis_events_verdict", "analysis_events", ["verdict", "created_at"]
    )
    op.create_table(
        "analysis_feedback",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("visitor_id", sa.String(64), nullable=False),
        sa.Column("analysis_event_id", sa.BigInteger(), nullable=True),
        sa.Column("listing_url", sa.Text(), nullable=False),
        sa.Column("useful", sa.Boolean(), nullable=False),
        sa.Column("expected_verdict", sa.String(20), nullable=True),
        sa.Column("rating", sa.SmallInteger(), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default="now()", nullable=False),
        sa.ForeignKeyConstraint(["analysis_event_id"], ["analysis_events.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_analysis_feedback_created", "analysis_feedback", ["created_at"])
    op.create_table(
        "price_alerts",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("visitor_id", sa.String(64), nullable=False),
        sa.Column("listing_url", sa.Text(), nullable=False),
        sa.Column("external_id", sa.String(80), nullable=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("target_price", sa.BigInteger(), nullable=False),
        sa.Column("last_seen_price", sa.BigInteger(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("last_checked_at", sa.DateTime(), nullable=True),
        sa.Column("triggered_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default="now()", nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_price_alerts_active_checked", "price_alerts", ["is_active", "last_checked_at"]
    )


def downgrade() -> None:
    op.drop_index("idx_price_alerts_active_checked", table_name="price_alerts")
    op.drop_table("price_alerts")
    op.drop_index("idx_analysis_feedback_created", table_name="analysis_feedback")
    op.drop_table("analysis_feedback")
    op.drop_index("idx_analysis_events_verdict", table_name="analysis_events")
    op.drop_index("idx_analysis_events_created", table_name="analysis_events")
    op.drop_table("analysis_events")
    op.drop_index("idx_rejected_listings_reason", table_name="rejected_listings")
    op.drop_table("rejected_listings")
    op.drop_index("idx_raw_listings_status_staged", table_name="raw_listings")
    op.drop_index("idx_raw_listings_external", table_name="raw_listings")
    op.drop_table("raw_listings")
    op.drop_table("model_runs")
    op.drop_index("idx_pipeline_runs_type_started", table_name="pipeline_runs")
    op.drop_table("pipeline_runs")
