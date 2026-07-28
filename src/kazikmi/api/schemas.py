"""
Pydantic schemas for API request and response models.

Defines the contract between the API and its consumers.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# ── Request Schemas ──────────────────────────────────────────

class AnalyzeRequest(BaseModel):
    """Request to analyze a listing URL."""
    url: str = Field(..., description="Listing URL to analyze")


class ListingFilterRequest(BaseModel):
    """Filters for listing search."""
    brand: str | None = None
    model: str | None = None
    year_min: int | None = None
    year_max: int | None = None
    price_min: int | None = None
    price_max: int | None = None
    city: str | None = None
    segment: str | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


# ── Response Schemas ─────────────────────────────────────────

class ListingDetail(BaseModel):
    """Detailed listing information."""
    id: int
    external_id: str
    url: str
    raw_title: str
    brand: str | None = None
    model: str | None = None
    package: str | None = None
    year: int
    km: int | None = None
    fuel_type: str | None = None
    transmission: str | None = None
    traction: str | None = None
    engine_cc: int | None = None
    engine_hp: int | None = None
    body_type: str | None = None
    color: str | None = None
    price: int
    city: str | None = None
    district: str | None = None
    damage_level: int = 0
    seller_type: str | None = None
    status: str = "active"
    quality_score: float | None = None
    first_seen_at: datetime | None = None
    nlp_signals: dict[str, object] = Field(default_factory=dict)


class ValuationResult(BaseModel):
    """ML valuation prediction result."""
    predicted_price: int
    actual_price: int
    deviation_pct: float = Field(description="+15.3 means 15.3% overpriced")
    verdict: Literal["underpriced", "fair", "overpriced"]
    confidence: float = Field(ge=0.0, le=1.0)
    lower_bound: int
    upper_bound: int
    explanation: list[str] = Field(default_factory=list, description="Human-readable reasons (EN)")
    explanation_tr: list[str] = Field(default_factory=list, description="Human-readable reasons (TR)")
    shap_factors: list[dict] = Field(default_factory=list, description="Top SHAP feature contributions")
    method: str = Field(default="market_median", description="Valuation method used")


class AlternativeDetail(BaseModel):
    """A recommended alternative listing."""
    listing_id: int
    url: str | None = None
    title: str | None = None
    price: int
    year: int
    km: int | None = None
    city: str | None = None
    damage_level: int = 0
    recommendation_score: float
    score_breakdown: dict
    why: str  # Human-readable reason


class MarketContext(BaseModel):
    """Market context information for the listing."""
    segment: str | None = None
    segment_label: str | None = None
    peer_count: int = 0
    segment_median_price: int | None = None
    segment_price_range: tuple[int, int] | None = None
    model_median_price: int | None = None
    model_listing_count: int = 0


class AnalysisResponse(BaseModel):
    """Full analysis response combining all components."""
    listing: ListingDetail
    valuation: ValuationResult
    same_vehicle_alternatives: list[AlternativeDetail] = Field(default_factory=list)
    cross_vehicle_alternatives: list[AlternativeDetail] = Field(default_factory=list)
    market_context: MarketContext
    analysis_id: int | None = None
    analyzed_at: datetime = Field(default_factory=datetime.now)


class HealthResponse(BaseModel):
    """Health check response."""
    status: str = "healthy"
    version: str
    database: str = "unknown"
    redis: str = "unknown"
    model_version: str | None = None
    timestamp: datetime = Field(default_factory=datetime.now)


class ErrorResponse(BaseModel):
    """Standard error response."""
    error: str
    detail: str | None = None
    code: str | None = None


class FeedbackRequest(BaseModel):
    """Anonymous product feedback tied to a browser visitor ID."""

    visitor_id: str = Field(min_length=8, max_length=64)
    analysis_id: int | None = None
    listing_url: str
    useful: bool
    expected_verdict: Literal["underpriced", "fair", "overpriced"] | None = None
    rating: int | None = Field(default=None, ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1000)


class PriceAlertRequest(BaseModel):
    """A requested threshold alert for one marketplace listing."""

    visitor_id: str = Field(min_length=8, max_length=64)
    listing_url: str
    external_id: str | None = Field(default=None, max_length=80)
    email: str = Field(min_length=5, max_length=320)
    target_price: int = Field(gt=0, le=100_000_000)


class PriceAlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    listing_url: str
    email: str
    target_price: int
    last_seen_price: int | None = None
    is_active: bool
    triggered_at: datetime | None = None
    created_at: datetime
