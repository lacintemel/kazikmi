"""Manual comparable analysis endpoints for the local MVP."""

from __future__ import annotations

import re
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from kazikmi.api.schemas import (
    AlternativeDetail,
    AnalysisResponse,
    AnalyzeRequest,
    ListingDetail,
    ManualAnalysisRequest,
    ManualComparableInput,
    MarketContext,
    ValuationResult,
)
from kazikmi.db import get_session
from kazikmi.ml.manual_valuation import ManualVehicle, valuate_manual_comparables
from kazikmi.models.operations import AnalysisEvent
from kazikmi.recommendation.segment_map import get_segment, get_segment_info

router = APIRouter()
VISITOR_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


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
    )


def _comparable_similarity(
    target,
    comparable: ManualComparableInput,
) -> tuple[float, dict[str, float | int]]:
    year_gap = abs(comparable.year - target.year)
    km_gap = abs(comparable.km - target.km) if comparable.km is not None else 150_000
    damage_gap = abs(comparable.damage_level - target.damage_level)
    year_score = max(0.0, 1.0 - year_gap / 5)
    km_score = max(0.0, 1.0 - km_gap / 150_000)
    damage_score = max(0.0, 1.0 - damage_gap / 4)
    score = round((year_score + km_score + damage_score) / 3, 3)
    return score, {
        "year_gap": year_gap,
        "km_gap": km_gap,
        "damage_gap": damage_gap,
    }


def _build_manual_response(
    request: ManualAnalysisRequest,
    *,
    analysis_key: str,
) -> AnalysisResponse:
    target = request.target
    decision = valuate_manual_comparables(
        _vehicle_input(target),
        [_vehicle_input(item) for item in request.comparables],
    )

    title_parts = [target.brand, target.model, target.package, str(target.year)]
    title = " ".join(part for part in title_parts if part)
    listing = ListingDetail(
        id=0,
        external_id=analysis_key,
        url=f"manual://{analysis_key}",
        reference_url=target.reference_url,
        raw_title=title,
        brand=target.brand,
        model=target.model,
        package=target.package,
        year=target.year,
        km=target.km,
        fuel_type=target.fuel_type,
        transmission=target.transmission,
        price=target.price,
        city=target.city,
        damage_level=target.damage_level,
        seller_type="Manuel giriş",
        quality_score=decision.confidence,
    )

    alternatives: list[AlternativeDetail] = []
    for index in decision.accepted_indexes:
        comparable = request.comparables[index]
        score, breakdown = _comparable_similarity(target, comparable)
        median_delta = (comparable.price - decision.predicted_price) / decision.predicted_price * 100
        direction = "üstünde" if median_delta >= 0 else "altında"
        alternatives.append(
            AlternativeDetail(
                listing_id=index + 1,
                url=comparable.reference_url,
                title=comparable.title or f"Manuel emsal {index + 1}",
                price=comparable.price,
                year=comparable.year,
                km=comparable.km,
                city=comparable.city,
                damage_level=comparable.damage_level,
                recommendation_score=score,
                score_breakdown=breakdown,
                why=f"Emsal medyanının %{abs(median_delta):.1f} {direction}",
            )
        )
    alternatives.sort(key=lambda item: item.recommendation_score, reverse=True)

    segment = get_segment(target.brand, target.model)
    segment_info = get_segment_info(segment) if segment else None
    valuation = ValuationResult(
        predicted_price=decision.predicted_price,
        actual_price=target.price,
        deviation_pct=decision.deviation_pct,
        verdict=decision.verdict,
        confidence=decision.confidence,
        lower_bound=decision.lower_bound,
        upper_bound=decision.upper_bound,
        explanation_tr=list(decision.explanation_tr),
        method="manual_comparable_median",
    )
    market_context = MarketContext(
        segment=segment,
        segment_label=segment_info.get("label") if segment_info else None,
        peer_count=len(decision.accepted_indexes),
        segment_price_range=(decision.lower_bound, decision.upper_bound),
        model_median_price=decision.predicted_price,
        model_listing_count=len(decision.accepted_indexes),
    )
    return AnalysisResponse(
        listing=listing,
        valuation=valuation,
        same_vehicle_alternatives=alternatives,
        market_context=market_context,
    )


@router.post("/manual-analysis", response_model=AnalysisResponse)
async def analyze_manual_comparables(
    request: ManualAnalysisRequest,
    http_request: Request,
    session: AsyncSession = Depends(get_session),
) -> AnalysisResponse:
    """Analyze only the values supplied in the request; perform no remote fetch."""
    analysis_key = f"manual-{uuid4().hex}"
    response = _build_manual_response(request, analysis_key=analysis_key)

    visitor_id = http_request.headers.get("x-visitor-id")
    if visitor_id and not VISITOR_PATTERN.fullmatch(visitor_id):
        visitor_id = None
    event = AnalysisEvent(
        visitor_id=visitor_id,
        external_id=analysis_key,
        url=response.listing.url,
        actual_price=response.valuation.actual_price,
        predicted_price=response.valuation.predicted_price,
        verdict=response.valuation.verdict,
        confidence=response.valuation.confidence,
        valuation_method=response.valuation.method,
        peer_count=response.market_context.peer_count,
    )
    session.add(event)
    await session.flush()
    response.analysis_id = event.id
    return response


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
                "price": 1_500_000,
                "city": "İstanbul",
                "fuel_type": "Benzin",
                "transmission": "Otomatik",
                "damage_level": 0,
            },
            "comparables": [
                {"title": "BMW 320i Emsal 1", "price": 1_550_000, "year": 2021, "km": 52_000, "city": "İstanbul"},
                {"title": "BMW 320i Emsal 2", "price": 1_620_000, "year": 2022, "km": 38_000, "city": "Ankara"},
                {"title": "BMW 320i Emsal 3", "price": 1_580_000, "year": 2021, "km": 47_000, "city": "İzmir"},
                {"title": "BMW 320i Emsal 4", "price": 1_675_000, "year": 2022, "km": 30_000, "city": "İstanbul"},
                {"title": "BMW 320i Emsal 5", "price": 1_590_000, "year": 2020, "km": 61_000, "city": "Bursa"},
            ],
        }
    )
    return _build_manual_response(request, analysis_key="demo-1234567890")
