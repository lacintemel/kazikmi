"""Operational, audit and lightweight product models."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from kazikmi.models import Base


class PipelineRun(Base):
    """Auditable execution record for collection, cleaning and ML jobs."""

    __tablename__ = "pipeline_runs"
    __table_args__ = (Index("idx_pipeline_runs_type_started", "job_type", "started_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    job_type: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="running")
    scope: Mapped[dict | None] = mapped_column(JSONB)
    counters: Mapped[dict | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(server_default="now()", nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column()


class RawListing(Base):
    """Immutable-enough staging observation before market cleaning."""

    __tablename__ = "raw_listings"
    __table_args__ = (
        Index("idx_raw_listings_status_staged", "status", "staged_at"),
        Index("idx_raw_listings_external", "external_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    pipeline_run_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("pipeline_runs.id", ondelete="SET NULL")
    )
    processing_run_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("pipeline_runs.id", ondelete="SET NULL")
    )
    external_id: Mapped[str | None] = mapped_column(String(80))
    url: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(40), nullable=False, server_default="import")
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="staged")
    rejection_reason: Mapped[str | None] = mapped_column(String(80))
    staged_at: Mapped[datetime] = mapped_column(server_default="now()", nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column()


class RejectedListing(Base):
    """Rejected staging row retained for audit and cleaner tuning."""

    __tablename__ = "rejected_listings"
    __table_args__ = (Index("idx_rejected_listings_reason", "reason", "rejected_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    raw_listing_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("raw_listings.id", ondelete="SET NULL")
    )
    pipeline_run_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("pipeline_runs.id", ondelete="SET NULL")
    )
    reason: Mapped[str] = mapped_column(String(80), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    rejected_at: Mapped[datetime] = mapped_column(server_default="now()", nullable=False)


class ModelRun(Base):
    """Model registry entry with metrics and activation state."""

    __tablename__ = "model_runs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    version: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="training")
    metrics: Mapped[dict | None] = mapped_column(JSONB)
    feature_columns: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    sample_count: Mapped[int | None] = mapped_column(Integer)
    artifact_path: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    trained_at: Mapped[datetime | None] = mapped_column()
    activated_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(server_default="now()", nullable=False)


class AnalysisEvent(Base):
    """Privacy-light audit record for product and model monitoring."""

    __tablename__ = "analysis_events"
    __table_args__ = (
        Index("idx_analysis_events_created", "created_at"),
        Index("idx_analysis_events_verdict", "verdict", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    visitor_id: Mapped[str | None] = mapped_column(String(64))
    external_id: Mapped[str | None] = mapped_column(String(80))
    url: Mapped[str] = mapped_column(Text, nullable=False)
    actual_price: Mapped[int] = mapped_column(BigInteger, nullable=False)
    predicted_price: Mapped[int] = mapped_column(BigInteger, nullable=False)
    verdict: Mapped[str] = mapped_column(String(20), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    valuation_method: Mapped[str] = mapped_column(String(30), nullable=False)
    peer_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(server_default="now()", nullable=False)


class MarketInteraction(Base):
    """Privacy-light events used to replace editorial popularity with real use."""

    __tablename__ = "market_interactions"
    __table_args__ = (
        Index("idx_market_interactions_type_created", "event_type", "created_at"),
        Index(
            "idx_market_interactions_vehicle_created",
            "brand",
            "model",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    visitor_id: Mapped[str | None] = mapped_column(String(64))
    event_type: Mapped[str] = mapped_column(String(20), nullable=False)
    brand: Mapped[str] = mapped_column(String(100), nullable=False)
    model: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(server_default="now()", nullable=False)


class AnalysisFeedback(Base):
    """User feedback used to calibrate verdicts and inspect failures."""

    __tablename__ = "analysis_feedback"
    __table_args__ = (Index("idx_analysis_feedback_created", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    visitor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    analysis_event_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("analysis_events.id", ondelete="SET NULL")
    )
    listing_url: Mapped[str] = mapped_column(Text, nullable=False)
    useful: Mapped[bool] = mapped_column(Boolean, nullable=False)
    expected_verdict: Mapped[str | None] = mapped_column(String(20))
    rating: Mapped[int | None] = mapped_column(SmallInteger)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default="now()", nullable=False)


class PriceAlert(Base):
    """Requested price threshold; delivery is handled by a pluggable notifier."""

    __tablename__ = "price_alerts"
    __table_args__ = (
        Index("idx_price_alerts_active_checked", "is_active", "last_checked_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    visitor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    listing_url: Mapped[str] = mapped_column(Text, nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    target_price: Mapped[int] = mapped_column(BigInteger, nullable=False)
    last_seen_price: Mapped[int | None] = mapped_column(BigInteger)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    last_checked_at: Mapped[datetime | None] = mapped_column()
    triggered_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(server_default="now()", nullable=False)
