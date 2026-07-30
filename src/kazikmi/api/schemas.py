"""
Pydantic schemas for API request and response models.

Defines the contract between the API and its consumers.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

from kazikmi.ml.vehicle_condition import BODY_PANEL_KEYS

# ── Request Schemas ──────────────────────────────────────────

class AnalyzeRequest(BaseModel):
    """Legacy URL-analysis request; automated marketplace access is disabled."""
    url: str = Field(..., description="Listing URL to analyze")


def _validate_reference_url(value: str | None) -> str | None:
    """Validate a user-kept reference without ever fetching it server-side."""
    if value is None or not value.strip():
        return None
    value = value.strip()
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Referans bağlantısı http veya https olmalıdır")
    if parsed.username or parsed.password:
        raise ValueError("Referans bağlantısında kullanıcı bilgisi bulunamaz")
    return value


class ManualVehicleInput(BaseModel):
    """Target vehicle details entered directly by the user."""

    brand: str = Field(min_length=1, max_length=100)
    model: str = Field(min_length=1, max_length=100)
    package: str | None = Field(default=None, max_length=200)
    year: int = Field(ge=1950, le=2100)
    km: int = Field(ge=0, le=2_000_000)
    price: int = Field(gt=0, le=100_000_000)
    city: str | None = Field(default=None, max_length=100)
    fuel_type: str | None = Field(default=None, max_length=30)
    transmission: str | None = Field(default=None, max_length=30)
    heavy_damage: bool = False
    body_condition: dict[
        str, Literal["original", "local_painted", "painted", "replaced"]
    ] = Field(default_factory=dict)
    # Retained for older local clients and imported reference records.
    damage_level: int = Field(default=0, ge=0, le=4)
    reference_url: str | None = Field(default=None, max_length=2048)

    @field_validator("brand", "model")
    @classmethod
    def required_text_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Alan boş bırakılamaz")
        return value

    @field_validator("package", "city", "fuel_type", "transmission")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @field_validator("reference_url")
    @classmethod
    def validate_reference_url(cls, value: str | None) -> str | None:
        return _validate_reference_url(value)

    @field_validator("body_condition")
    @classmethod
    def validate_body_condition(
        cls,
        value: dict[str, str],
    ) -> dict[str, str]:
        unknown = sorted(set(value) - BODY_PANEL_KEYS)
        if unknown:
            raise ValueError(f"Bilinmeyen kaporta parçaları: {', '.join(unknown)}")
        return value


class ManualComparableInput(BaseModel):
    """One comparable listing copied manually by the user."""

    title: str | None = Field(default=None, max_length=250)
    price: int = Field(gt=0, le=100_000_000)
    year: int = Field(ge=1950, le=2100)
    km: int = Field(ge=0, le=2_000_000)
    city: str | None = Field(default=None, max_length=100)
    heavy_damage: bool = False
    damage_level: int = Field(default=0, ge=0, le=4)
    reference_url: str | None = Field(default=None, max_length=2048)

    @field_validator("title", "city")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @field_validator("reference_url")
    @classmethod
    def validate_reference_url(cls, value: str | None) -> str | None:
        return _validate_reference_url(value)


class ManualAnalysisRequest(BaseModel):
    """Local MVP valuation request backed only by user-entered comparables."""

    target: ManualVehicleInput
    comparables: list[ManualComparableInput] = Field(min_length=3, max_length=50)


class ReferenceAnalysisRequest(BaseModel):
    """Local MVP valuation request backed by the imported offline dataset."""

    target: ManualVehicleInput


class ReferenceOptionsResponse(BaseModel):
    """Dependent values for writable but catalog-constrained form controls."""

    brands: list[str] = Field(default_factory=list)
    series: list[str] = Field(default_factory=list)
    packages: list[str] = Field(default_factory=list)
    years: list[int] = Field(default_factory=list)
    fuel_types: list[str] = Field(default_factory=list)
    transmissions: list[str] = Field(default_factory=list)
    selected_brand: str | None = None
    selected_series: str | None = None
    selected_package: str | None = None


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
    reference_url: str | None = None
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
    heavy_damage: bool = False
    body_condition: dict[str, str] = Field(default_factory=dict)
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
    verdict: Literal["suspicious_low", "underpriced", "fair", "overpriced"]
    confidence: float = Field(ge=0.0, le=1.0)
    lower_bound: int
    upper_bound: int
    undamaged_predicted_price: int | None = None
    damage_adjustment_pct: float = 0.0
    km_adjustment_pct_per_10k: float = 0.0
    suspicious_price_threshold: int | None = None
    risk_level: Literal["normal", "caution", "high"] = "normal"
    risk_flags: list[str] = Field(default_factory=list)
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
    km_adjusted_price: int | None = None
    year: int
    km: int | None = None
    city: str | None = None
    damage_level: int = 0
    recommendation_score: float
    score_breakdown: dict
    why: str  # Human-readable reason
    recommendation_type: Literal[
        "same_budget_better",
        "cheaper_same_segment",
        "upper_segment_upgrade",
    ] | None = None
    segment: str | None = None
    segment_label: str | None = None
    price_delta: int | None = None
    source_confidence: str | None = None


class MarketContext(BaseModel):
    """Market context information for the listing."""
    segment: str | None = None
    segment_label: str | None = None
    peer_count: int = 0
    segment_median_price: int | None = None
    segment_listing_count: int = 0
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
    expected_verdict: Literal[
        "suspicious_low",
        "underpriced",
        "fair",
        "overpriced",
    ] | None = None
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
