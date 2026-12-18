"""
Pydantic schemas for API request and response models.

Defines the contract between the API and its consumers.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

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
    variant: str | None = Field(default=None, max_length=150)
    package: str | None = Field(default=None, max_length=200)
    year: int = Field(ge=1950, le=2100)
    km: int = Field(ge=0, le=2_000_000)
    price: int = Field(gt=0, le=100_000_000)
    city: str | None = Field(default=None, max_length=100)
    fuel_type: str | None = Field(default=None, max_length=30)
    transmission: str | None = Field(default=None, max_length=30)
    heavy_damage: bool = False
    tramer_record: bool = False
    tramer_amount: int | None = Field(default=None, gt=0, le=100_000_000)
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

    @field_validator("variant", "package", "city", "fuel_type", "transmission")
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

    @model_validator(mode="after")
    def validate_tramer_fields(self) -> Self:
        if not self.tramer_record and self.tramer_amount is not None:
            raise ValueError("Tramer tutarı için Tramer kaydı 'Var' seçilmelidir")
        return self


class ManualComparableInput(BaseModel):
    """One comparable listing copied manually by the user."""

    title: str | None = Field(default=None, max_length=250)
    price: int = Field(gt=0, le=100_000_000)
    year: int = Field(ge=1950, le=2100)
    km: int = Field(ge=0, le=2_000_000)
    city: str | None = Field(default=None, max_length=100)
    heavy_damage: bool = False
    tramer_record: bool = False
    tramer_amount: int | None = Field(default=None, gt=0, le=100_000_000)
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

    @model_validator(mode="after")
    def validate_tramer_fields(self) -> Self:
        if not self.tramer_record and self.tramer_amount is not None:
            raise ValueError("Tramer tutarı için Tramer kaydı 'Var' seçilmelidir")
        return self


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
    variants: list[str] = Field(default_factory=list)
    packages: list[str] = Field(default_factory=list)
    years: list[int] = Field(default_factory=list)
    fuel_types: list[str] = Field(default_factory=list)
    transmissions: list[str] = Field(default_factory=list)
    selected_brand: str | None = None
    selected_series: str | None = None
    selected_variant: str | None = None
    selected_package: str | None = None


class MarketInstrumentResponse(BaseModel):
    """One aggregate quote on the vehicle market board."""

    kind: Literal["brand", "model"]
    symbol: str
    brand: str
    model: str | None = None
    current_price: int
    previous_price: int | None
    comparison_price: int | None
    paired_count: int
    baseline_period: str | None
    comparison_period: str | None
    previous_count: int
    comparison_count: int
    change_amount: int | None
    change_pct: float | None
    direction: Literal["up", "down", "flat", "unknown"]
    listing_count: int
    sample_count: int
    cohort_count: int
    reference_year: int
    reference_km: int
    reference_period: str
    last_observed: str | None = None


class MarketBrandGroupResponse(BaseModel):
    """One ranked brand row and the three model rows it expands into."""

    rank: int
    brand: MarketInstrumentResponse
    models: list[MarketInstrumentResponse] = Field(default_factory=list)


class MarketOverviewResponse(BaseModel):
    """Initial payload for the stock-board style vehicle market screen."""

    top_brands: list[MarketBrandGroupResponse] = Field(default_factory=list)
    reference_period: str
    baseline_period: str
    data_source: str
    change_basis: str
    popularity_basis: str
    popularity_source_name: str
    popularity_source_url: str
    listing_records: int
    total_records: int
    total_brands: int
    total_models: int
    total_series: int
    total_variants: int
    records_with_series: int
    last_observed: str | None
    gainers: list[MarketInstrumentResponse]
    losers: list[MarketInstrumentResponse]
    most_listed: list[MarketInstrumentResponse]


class MarketSearchResponse(BaseModel):
    """Catalog-wide market instrument search results."""

    query: str
    results: list[MarketInstrumentResponse] = Field(default_factory=list)


class MarketFilterOptionsResponse(BaseModel):
    """Only discovery filters that exist in the active reference artifact."""

    fuel_types: list[str] = Field(default_factory=list)
    transmissions: list[str] = Field(default_factory=list)
    body_types: list[str] = Field(default_factory=list)


class MarketDiscoveryOptionResponse(BaseModel):
    """One explainable result around the user's target budget."""

    category: Literal["cheaper", "best_fit", "stretch"]
    instrument: MarketInstrumentResponse
    price_delta: int
    price_delta_pct: float
    fuel_type: str
    transmission: str
    body_type: str
    engine_hp: int | None
    engine_cc: int | None
    score: float
    reason: str


class MarketDiscoveryResponse(BaseModel):
    """Budget discovery results split into three decision-friendly lanes."""

    budget: int
    result_count: int
    cheaper: list[MarketDiscoveryOptionResponse] = Field(default_factory=list)
    best_fit: list[MarketDiscoveryOptionResponse] = Field(default_factory=list)
    stretch: list[MarketDiscoveryOptionResponse] = Field(default_factory=list)


class MarketQuotesResponse(BaseModel):
    """Current quotes used to refresh a browser-local watch list."""

    results: list[MarketInstrumentResponse] = Field(default_factory=list)


class MarketHistoryPointResponse(BaseModel):
    """One genuine period in a vehicle's local reference history."""

    period: str
    price: int
    change_pct: float | None = None
    source: Literal["paired_reference", "snapshot", "neon"]


class MarketHistoryResponse(BaseModel):
    """Price history contract that can accept later monthly snapshots."""

    instrument: MarketInstrumentResponse
    points: list[MarketHistoryPointResponse] = Field(default_factory=list)


class MarketEventRequest(BaseModel):
    """Privacy-light market interaction; no free-form query is persisted."""

    event_type: Literal["search", "view", "compare", "watch"]
    brand: str = Field(min_length=1, max_length=100)
    model: str | None = Field(default=None, max_length=100)

    @field_validator("brand")
    @classmethod
    def normalize_market_event_brand(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Marka boş bırakılamaz")
        return value

    @field_validator("model")
    @classmethod
    def normalize_market_event_model(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class MarketEventResponse(BaseModel):
    """Whether an interaction could be added to the durable counter."""

    accepted: bool


class MarketPopularityResponse(BaseModel):
    """Observed ranking when enough activity exists, otherwise a safe fallback."""

    mode: Literal["observed", "reference"]
    event_count: int
    window_days: int
    minimum_events: int
    top_brands: list[MarketBrandGroupResponse] = Field(default_factory=list)
    basis: str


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
    variant: str | None = None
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
    tramer_record: bool = False
    tramer_amount: int | None = None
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
    tramer_adjustment_pct: float = 0.0
    tramer_amount_ratio_pct: float | None = None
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
