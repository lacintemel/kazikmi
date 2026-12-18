"""Manual comparable analysis endpoints for the local MVP."""

from __future__ import annotations

import re
from uuid import uuid4

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from kazikmi.api.schemas import (
    AlternativeDetail,
    AnalysisResponse,
    AnalyzeRequest,
    ListingDetail,
    ManualAnalysisRequest,
    ManualComparableInput,
    ManualVehicleInput,
    MarketContext,
    ReferenceAnalysisRequest,
    ReferenceOptionsResponse,
    ValuationResult,
)
from kazikmi.config import get_settings
from kazikmi.db import get_session
from kazikmi.ml.manual_valuation import ManualVehicle, valuate_manual_comparables
from kazikmi.ml.reference_market import (
    ReferenceMarketUnavailableError,
    ReferenceVehicle,
    ReferenceVehicleNotFoundError,
    find_reference_peers,
    get_reference_options,
    validate_reference_vehicle,
)
from kazikmi.ml.vehicle_condition import effective_damage_level
from kazikmi.models.operations import AnalysisEvent
from kazikmi.recommendation.offline_market import (
    OfflineMarketRecommendations,
    OfflineRecommendationTarget,
    find_offline_market_alternatives,
)
from kazikmi.recommendation.segment_map import get_segment, get_segment_label

router = APIRouter()
VISITOR_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
logger = structlog.get_logger()


@router.post("/analyze", status_code=410)
async def disabled_automatic_analysis(_request: AnalyzeRequest) -> None:
    """Keep the old contract explicit while guaranteeing that no fetch occurs."""
    raise HTTPException(
        status_code=410,
        detail=(
            "Otomatik pazar yeri erişimi bu MVP'de kapalıdır. "
            "/api/v1/manual-analysis uç noktasını kullanın."
        ),
    )


def _vehicle_input(item) -> ManualVehicle:
    return ManualVehicle(
        price=item.price,
        year=item.year,
        km=item.km,
        damage_level=item.damage_level,
        heavy_damage=getattr(item, "heavy_damage", False),
        body_condition=getattr(item, "body_condition", None),
        tramer_record=getattr(item, "tramer_record", False),
        tramer_amount=getattr(item, "tramer_amount", None),
    )


def _effective_damage_level(item) -> int:
    return effective_damage_level(
        getattr(item, "heavy_damage", False),
        getattr(item, "body_condition", None),
        legacy_level=item.damage_level,
    )


def _catalog_validated_target(target: ManualVehicleInput) -> ManualVehicleInput:
    """Reject API requests that bypass the catalog-constrained form controls."""
    settings = get_settings().reference_data
    if not settings.enabled:
        raise HTTPException(status_code=503, detail="Araç seçenekleri kataloğu kapalıdır")
    try:
        validated = validate_reference_vehicle(
            settings.path,
            ReferenceVehicle(
                brand=target.brand,
                series=target.model,
                variant=target.variant,
                package=target.package,
                year=target.year,
                km=target.km,
                fuel_type=target.fuel_type,
                transmission=target.transmission,
                damage_level=_effective_damage_level(target),
            ),
            minimum_group_size=settings.min_peers,
        )
    except ReferenceMarketUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ReferenceVehicleNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return target.model_copy(
        update={
            "brand": validated.brand,
            "model": validated.series,
            "variant": validated.variant,
            "package": validated.package,
            "fuel_type": validated.fuel_type,
            "transmission": validated.transmission,
        }
    )


def _comparable_similarity(
    target,
    comparable: ManualComparableInput,
) -> tuple[float, dict[str, float | int]]:
    year_gap = abs(comparable.year - target.year)
    km_gap = abs(comparable.km - target.km)
    damage_gap = abs(_effective_damage_level(comparable) - _effective_damage_level(target))
    year_score = max(0.0, 1.0 - year_gap / 5)
    km_score = max(0.0, 1.0 - km_gap / 150_000)
    damage_score = max(0.0, 1.0 - damage_gap / 4)
    score = round((year_score + km_score + damage_score) / 3, 3)
    return score, {
        "year_gap": year_gap,
        "km_gap": km_gap,
        "damage_gap": damage_gap,
    }


def _market_recommendations(target: ManualVehicleInput) -> OfflineMarketRecommendations:
    settings = get_settings().reference_data
    return find_offline_market_alternatives(
        settings.path,
        OfflineRecommendationTarget(
            brand=target.brand,
            series=target.model,
            year=target.year,
            km=target.km,
            price=target.price,
            damage_level=_effective_damage_level(target),
        ),
    )


def _recommendation_details(
    recommendations: OfflineMarketRecommendations | None,
) -> list[AlternativeDetail]:
    if recommendations is None:
        return []
    return [
        AlternativeDetail(
            listing_id=item.reference_id,
            title=f"{item.title} · Referans #{item.reference_id}",
            price=item.price,
            year=item.year,
            km=item.km,
            damage_level=item.damage_level,
            recommendation_score=item.score,
            score_breakdown={
                "price_delta": item.price_delta,
                "candidate_year": item.year,
                "candidate_km": item.km,
                "source_confidence": item.source_confidence,
            },
            why=item.reason,
            recommendation_type=item.recommendation_type,
            segment=item.segment,
            segment_label=item.segment_label,
            price_delta=item.price_delta,
            source_confidence=item.source_confidence,
        )
        for item in recommendations.alternatives
    ]


def _build_manual_response(
    request: ManualAnalysisRequest,
    *,
    analysis_key: str,
    method: str = "manual_comparable_median",
    seller_type: str = "Manuel giriş",
    extra_explanations: list[str] | None = None,
    confidence_cap: float | None = None,
    display_comparables: list[ManualComparableInput] | None = None,
    market_recommendations: OfflineMarketRecommendations | None = None,
    normalize_comparable_km: bool = True,
    km_adjustment_pct_per_10k: float | None = None,
) -> AnalysisResponse:
    target = request.target
    decision = valuate_manual_comparables(
        _vehicle_input(target),
        [_vehicle_input(item) for item in request.comparables],
        normalize_km=normalize_comparable_km,
    )

    title_parts = [
        target.brand,
        target.model,
        target.variant,
        target.package,
        str(target.year),
    ]
    title = " ".join(part for part in title_parts if part)
    listing = ListingDetail(
        id=0,
        external_id=analysis_key,
        url=f"manual://{analysis_key}",
        reference_url=target.reference_url,
        raw_title=title,
        brand=target.brand,
        model=target.model,
        variant=target.variant,
        package=target.package,
        year=target.year,
        km=target.km,
        fuel_type=target.fuel_type,
        transmission=target.transmission,
        price=target.price,
        city=target.city,
        heavy_damage=target.heavy_damage,
        tramer_record=target.tramer_record,
        tramer_amount=target.tramer_amount,
        body_condition={key: str(value) for key, value in target.body_condition.items()},
        damage_level=_effective_damage_level(target),
        seller_type=seller_type,
        quality_score=decision.confidence,
    )

    alternatives: list[AlternativeDetail] = []
    for index in decision.accepted_indexes:
        comparable = request.comparables[index]
        display_comparable = (
            display_comparables[index] if display_comparables is not None else comparable
        )
        score, breakdown = _comparable_similarity(target, display_comparable)
        adjusted_comparable_price = decision.adjusted_prices[index]
        median_delta = (
            (adjusted_comparable_price - decision.predicted_price)
            / decision.predicted_price
            * 100
        )
        direction = "üstünde" if median_delta >= 0 else "altında"
        alternatives.append(
            AlternativeDetail(
                listing_id=index + 1,
                url=display_comparable.reference_url,
                title=display_comparable.title or f"Manuel emsal {index + 1}",
                price=display_comparable.price,
                km_adjusted_price=(
                    adjusted_comparable_price
                    if adjusted_comparable_price != display_comparable.price
                    else None
                ),
                year=display_comparable.year,
                km=display_comparable.km,
                city=display_comparable.city,
                damage_level=display_comparable.damage_level,
                recommendation_score=score,
                score_breakdown=breakdown,
                why=f"Emsal medyanına göre {direction}",
            )
        )
    alternatives.sort(key=lambda item: item.recommendation_score, reverse=True)

    segment = (
        market_recommendations.target_segment
        if market_recommendations is not None
        else get_segment(target.brand, target.model)
    )
    explanation_tr = list(decision.explanation_tr)
    if method == "offline_reference_median":
        explanation_tr = [
            text.replace("manuel emsalin", "çevrimdışı emsalin") for text in explanation_tr
        ]
    if extra_explanations:
        explanation_tr = [*extra_explanations, *explanation_tr]
    confidence = decision.confidence
    if confidence_cap is not None:
        confidence = min(confidence, confidence_cap)
    listing.quality_score = confidence
    valuation = ValuationResult(
        predicted_price=decision.predicted_price,
        actual_price=target.price,
        deviation_pct=decision.deviation_pct,
        verdict=decision.verdict,
        confidence=confidence,
        lower_bound=decision.lower_bound,
        upper_bound=decision.upper_bound,
        undamaged_predicted_price=decision.undamaged_predicted_price,
        damage_adjustment_pct=decision.damage_adjustment_pct,
        tramer_adjustment_pct=decision.tramer_adjustment_pct,
        tramer_amount_ratio_pct=decision.tramer_amount_ratio_pct,
        km_adjustment_pct_per_10k=(
            decision.km_adjustment_pct_per_10k
            if km_adjustment_pct_per_10k is None
            else km_adjustment_pct_per_10k
        ),
        suspicious_price_threshold=decision.suspicious_price_threshold,
        risk_level=decision.risk_level,
        risk_flags=list(decision.risk_flags),
        explanation_tr=explanation_tr,
        method=method,
    )
    market_context = MarketContext(
        segment=segment,
        segment_label=get_segment_label(segment),
        peer_count=len(decision.accepted_indexes),
        segment_median_price=(
            market_recommendations.segment_median_price
            if market_recommendations is not None
            else None
        ),
        segment_listing_count=(
            market_recommendations.segment_listing_count
            if market_recommendations is not None
            else 0
        ),
        segment_price_range=(decision.lower_bound, decision.upper_bound),
        model_median_price=decision.predicted_price,
        model_listing_count=len(decision.accepted_indexes),
    )
    return AnalysisResponse(
        listing=listing,
        valuation=valuation,
        same_vehicle_alternatives=alternatives,
        cross_vehicle_alternatives=_recommendation_details(market_recommendations),
        market_context=market_context,
    )


async def _record_analysis(
    response: AnalysisResponse,
    http_request: Request,
    session: AsyncSession,
) -> AnalysisResponse:
    visitor_id = http_request.headers.get("x-visitor-id")
    if visitor_id and not VISITOR_PATTERN.fullmatch(visitor_id):
        visitor_id = None
    event = AnalysisEvent(
        visitor_id=visitor_id,
        external_id=response.listing.external_id,
        url=response.listing.url,
        actual_price=response.valuation.actual_price,
        predicted_price=response.valuation.predicted_price,
        verdict=response.valuation.verdict,
        confidence=response.valuation.confidence,
        valuation_method=response.valuation.method,
        peer_count=response.market_context.peer_count,
    )
    try:
        session.add(event)
        await session.flush()
    except SQLAlchemyError as exc:
        await session.rollback()
        logger.warning(
            "analysis.persistence_skipped",
            error=str(exc),
            external_id=response.listing.external_id,
        )
        return response
    response.analysis_id = event.id
    return response


@router.post("/manual-analysis", response_model=AnalysisResponse)
async def analyze_manual_comparables(
    request: ManualAnalysisRequest,
    http_request: Request,
    session: AsyncSession = Depends(get_session),
) -> AnalysisResponse:
    """Analyze only the values supplied in the request; perform no remote fetch."""
    request = request.model_copy(update={"target": _catalog_validated_target(request.target)})
    analysis_key = f"manual-{uuid4().hex}"
    response = _build_manual_response(
        request,
        analysis_key=analysis_key,
        market_recommendations=_market_recommendations(request.target),
    )

    return await _record_analysis(response, http_request, session)


@router.post("/reference-analysis", response_model=AnalysisResponse)
async def analyze_offline_reference(
    request: ReferenceAnalysisRequest,
    http_request: Request,
    session: AsyncSession = Depends(get_session),
) -> AnalysisResponse:
    """Analyze against the imported local dataset without external access."""
    settings = get_settings().reference_data
    if not settings.enabled:
        raise HTTPException(status_code=503, detail="Çevrimdışı referans analizi kapalıdır")
    target = _catalog_validated_target(request.target)
    try:
        match = find_reference_peers(
            settings.path,
            ReferenceVehicle(
                brand=target.brand,
                series=target.model,
                variant=target.variant,
                package=target.package,
                year=target.year,
                km=target.km,
                fuel_type=target.fuel_type,
                transmission=target.transmission,
                damage_level=_effective_damage_level(target),
            ),
            min_peers=settings.min_peers,
            max_peers=settings.max_peers,
        )
    except ReferenceMarketUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ReferenceVehicleNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    display_comparables = [
        ManualComparableInput(
            title=f"{peer.title} · Referans #{peer.reference_id}",
            price=peer.price,
            year=peer.year,
            km=peer.km,
            damage_level=peer.damage_level,
        )
        for peer in match.peers
    ]
    comparables = [
        comparable.model_copy(update={"price": peer.km_adjusted_price})
        for comparable, peer in zip(display_comparables, match.peers, strict=True)
    ]
    manual_request = ManualAnalysisRequest(target=target, comparables=comparables)
    analysis_key = f"reference-{uuid4().hex}"
    matched_name = " ".join(
        value
        for value in [
            match.matched_brand,
            match.matched_series,
            match.matched_variant,
            match.matched_package,
        ]
        if value
    )
    confidence_cap = min(0.82, 0.55 + 0.30 * match.source_reliability)
    km_explanation = (
        "Emsal kilometreleri hedef araca göre normalize edildi"
        if match.km_adjustment_pct_per_10k < 0
        else "Bu araç grubunda güvenilir kilometre eğrisi oluşmadı; yalnızca en yakın kilometreli emsaller kullanıldı"
    )
    if match.data_origins == ("neon",):
        source_explanation = (
            f"Referans dönemi {match.reference_period}. Yalnızca Neon’daki ilan fiyatları kullanıldı. "
            "Gerçekleşmiş satış fiyatları farklı olabilir."
        )
    elif match.data_origins == ("data_pipeline",):
        source_explanation = (
            f"Referans dönemi {match.reference_period}; fiyatlar pipeline'da gözlenmiş "
            "ilan fiyatlarıdır, gerçekleşmiş satış fiyatı değildir"
        )
    elif "data_pipeline" in match.data_origins:
        source_explanation = (
            f"Referans dönemi {match.reference_period}; emsaller gözlenmiş pipeline "
            "ilanları ile içe aktarılmış referans verisini birlikte içerir"
        )
    else:
        source_explanation = (
            f"Referans dönemi {match.reference_period}; fiyatlar canlı ilan değil, "
            "içe aktarılmış tahmin verisidir"
        )
    response = _build_manual_response(
        manual_request,
        analysis_key=analysis_key,
        method="offline_reference_median",
        seller_type="Neon ilanları" if settings.neon_only else "Çevrimdışı referans veri",
        confidence_cap=round(confidence_cap, 2),
        display_comparables=display_comparables,
        market_recommendations=_market_recommendations(target),
        normalize_comparable_km=False,
        km_adjustment_pct_per_10k=match.km_adjustment_pct_per_10k,
        extra_explanations=[
            f"{matched_name} için en yakın emsaller seçildi",
            source_explanation,
            km_explanation,
            f"Kullanılan filtreler: {', '.join(match.filters_used)}",
        ],
    )
    return await _record_analysis(response, http_request, session)


@router.get("/reference-options", response_model=ReferenceOptionsResponse)
async def reference_options(
    brand: str | None = Query(default=None, max_length=100),
    series: str | None = Query(default=None, max_length=100),
    variant: str | None = Query(default=None, max_length=150),
    package: str | None = Query(default=None, max_length=200),
    year: int | None = Query(default=None, ge=1950, le=2100),
    fuel_type: str | None = Query(default=None, max_length=50),
) -> ReferenceOptionsResponse:
    """Return catalog values for dependent writable selection controls."""
    settings = get_settings().reference_data
    if not settings.enabled:
        raise HTTPException(status_code=503, detail="Çevrimdışı referans analizi kapalıdır")
    if series and not brand:
        raise HTTPException(status_code=422, detail="Seri seçimi için önce marka gereklidir")
    if variant and not series:
        raise HTTPException(status_code=422, detail="Motor/model seçimi için önce seri gereklidir")
    if package and not series:
        raise HTTPException(status_code=422, detail="Paket seçimi için önce seri gereklidir")
    try:
        options = get_reference_options(
            settings.path,
            brand=brand,
            series=series,
            variant=variant,
            package=package,
            year=year,
            fuel_type=fuel_type,
            minimum_group_size=settings.min_peers,
        )
    except ReferenceMarketUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ReferenceVehicleNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return ReferenceOptionsResponse(
        brands=list(options.brands),
        series=list(options.series),
        variants=list(options.variants),
        packages=list(options.packages),
        years=list(options.years),
        fuel_types=list(options.fuel_types),
        transmissions=list(options.transmissions),
        selected_brand=options.selected_brand,
        selected_series=options.selected_series,
        selected_variant=options.selected_variant,
        selected_package=options.selected_package,
    )


@router.get("/demo", response_model=AnalysisResponse)
async def demo_analysis() -> AnalysisResponse:
    """Return a realistic manual-comparable example without external access."""
    request = ManualAnalysisRequest.model_validate(
        {
            "target": {
                "brand": "BMW",
                "model": "3 Serisi",
                "package": "320i Sport Line",
            "year": 2021,
            "km": 45_000,
            "price": 3_200_000,
                "city": "İstanbul",
                "fuel_type": "Benzin",
                "transmission": "Otomatik",
                "damage_level": 0,
            },
            "comparables": [
                {"title": "BMW 320i Emsal 1", "price": 2_819_000, "year": 2021, "km": 76_500, "city": "İstanbul"},
                {"title": "BMW 320i Emsal 2", "price": 2_679_900, "year": 2021, "km": 65_000, "city": "İstanbul"},
                {"title": "BMW 320i Emsal 3", "price": 3_058_000, "year": 2022, "km": 88_000, "city": "İstanbul"},
                {"title": "BMW 320i Emsal 4", "price": 3_249_000, "year": 2023, "km": 50_000, "city": "İstanbul"},
                {"title": "BMW 320i Emsal 5", "price": 2_870_000, "year": 2021, "km": 30_000, "city": "İstanbul"},
            ],
        }
    )
    return _build_manual_response(request, analysis_key="demo-1234567890")
