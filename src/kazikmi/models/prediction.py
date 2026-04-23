"""
ML prediction results and recommendation cache.

Stores model outputs with full explainability data (SHAP values)
and pre-computed recommendations for fast API responses.
"""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Float,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from kazikmi.models import Base


class Prediction(Base):
    """
    ML valuation prediction for a single listing.

    Stores predicted price, confidence, verdict, and SHAP feature
    contributions for explainability. Versioned by model_version
    to support A/B testing and model rollback.
    """

    __tablename__ = "predictions"
    __table_args__ = (
        UniqueConstraint("listing_id", "model_version", name="uq_prediction_listing_version"),
        Index("idx_predictions_listing", "listing_id"),
        Index("idx_predictions_verdict", "verdict", "deviation_pct"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    listing_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("listings.id", ondelete="CASCADE"), nullable=False
    )

    # ── Prediction results ──
    predicted_price: Mapped[int] = mapped_column(BigInteger, nullable=False)
    deviation_pct: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    verdict: Mapped[str] = mapped_column(String(20), nullable=False)

    # ── Explainability ──
    shap_values: Mapped[dict | None] = mapped_column(JSONB)
    comparable_ids: Mapped[list[int] | None] = mapped_column(ARRAY(BigInteger))

    # ── Model metadata ──
    model_version: Mapped[str] = mapped_column(String(20), nullable=False)
    predicted_at: Mapped[datetime] = mapped_column(
        server_default="now()", nullable=False
    )

    def __repr__(self) -> str:
        return (
            f"<Prediction(listing_id={self.listing_id}, "
            f"verdict='{self.verdict}', deviation={self.deviation_pct:.1f}%)>"
        )


class Recommendation(Base):
    """
    Pre-computed recommendation linking a source listing to a
    recommended alternative.

    Two types:
    - same_vehicle: same brand/model, better value
    - cross_vehicle: different vehicle in same segment, better value

    Score breakdown provides transparency into why the recommendation
    was made (price advantage, km penalty, etc.).
    """

    __tablename__ = "recommendations"
    __table_args__ = (
        Index("idx_recommendations_source", "source_listing_id", "rec_type", "rank"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    source_listing_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("listings.id"), nullable=False
    )
    target_listing_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("listings.id"), nullable=False
    )
    rec_type: Mapped[str] = mapped_column(String(20), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    score_breakdown: Mapped[dict] = mapped_column(JSONB, nullable=False)
    rank: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    computed_at: Mapped[datetime] = mapped_column(
        server_default="now()", nullable=False
    )

    def __repr__(self) -> str:
        return (
            f"<Recommendation(source={self.source_listing_id}, "
            f"target={self.target_listing_id}, type='{self.rec_type}', "
            f"score={self.score:.3f})>"
        )
