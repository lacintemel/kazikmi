"""
Analysis endpoint — the core API for vehicle price analysis.

Accepts a listing URL and returns a comprehensive analysis:
- Listing details
- ML-based valuation (predicted price, deviation, verdict)
- SHAP-based explanation
- Same-vehicle alternative recommendations
- Cross-vehicle alternative recommendations
- Market context
"""

from __future__ import annotations

import structlog
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from kazikmi.api.schemas import (
    AlternativeDetail,
    AnalysisResponse,
    AnalyzeRequest,
    ListingDetail,
    MarketContext,
    ValuationResult,
)
from kazikmi.db import get_session
from kazikmi.ingestion.parser import ListingParser, ParsingError
from kazikmi.ingestion.scraper import Scraper, ScrapingError
from kazikmi.processing.cleaner import clean_listing
from kazikmi.processing.nlp_extractor import DescriptionAnalyzer
from kazikmi.processing.normalizer import VehicleNormalizer
from kazikmi.processing.validator import validate_raw_listing
from kazikmi.recommendation.same_vehicle import SameVehicleRecommender
from kazikmi.recommendation.cross_vehicle import CrossVehicleRecommender
from kazikmi.recommendation.segment_map import get_segment, get_segment_info

logger = structlog.get_logger()
router = APIRouter()


@router.post("/analyze", response_model=AnalysisResponse)
async def analyze_listing(
    request: AnalyzeRequest,
    session: AsyncSession = Depends(get_session),
):
    """
    Full analysis pipeline for a single listing URL.

    Pipeline:
    1. Scrape the listing
    2. Parse, validate, normalize
    3. NLP analysis on description
    4. Run ML prediction (if model available)
    5. Find same-vehicle alternatives
    6. Find cross-vehicle alternatives
    7. Return comprehensive analysis
    """
    log = logger.bind(url=request.url)
    log.info("analyze.start")

    # ── Step 1-2: Scrape and Parse ──────────────────────────
    try:
        scraper = Scraper()
        parser = ListingParser()

        html = await scraper.fetch(request.url)
        raw = parser.parse(html, request.url)
        await scraper.close()

    except ScrapingError as e:
        raise HTTPException(status_code=502, detail=f"Failed to fetch listing: {e}")
    except ParsingError as e:
        raise HTTPException(status_code=422, detail=f"Failed to parse listing: {e}")

    # ── Step 3: Validate and Clean ──────────────────────────
    validated = validate_raw_listing(raw)
    if validated is None:
        raise HTTPException(status_code=422, detail="Listing data failed validation")

    listing_data = clean_listing(validated.model_dump())

    # ── Step 4: Normalize ───────────────────────────────────
    normalizer = VehicleNormalizer.from_json()
    vehicle = normalizer.normalize(listing_data["raw_title"])
    listing_data.update({
        "brand_id": vehicle.brand_id,
        "model_id": vehicle.model_id,
        "package_id": vehicle.package_id,
        "raw_brand": vehicle.brand_name,
        "raw_model": vehicle.model_name,
        "raw_package": vehicle.package_name,
    })

    # ── Step 5: NLP Analysis ────────────────────────────────
    nlp = DescriptionAnalyzer()
    nlp_result = nlp.analyze(listing_data.get("description"))
    listing_data["nlp_signals"] = nlp_result.signals
    listing_data["damage_level"] = max(
        listing_data.get("damage_level", 0),
        nlp.detect_damage_from_text(listing_data.get("description")),
    )

    # ── Step 6: Segment resolution ──────────────────────────
    segment = get_segment(vehicle.brand_name, vehicle.model_name)
    segment_info = get_segment_info(segment) if segment else None

    # ── Build Listing Detail ────────────────────────────────
    listing_detail = ListingDetail(
        id=0,  # Not yet in DB
        external_id=listing_data["external_id"],
        url=listing_data["url"],
        raw_title=listing_data["raw_title"],
        brand=vehicle.brand_name,
        model=vehicle.model_name,
        package=vehicle.package_name,
        year=listing_data["year"],
        km=listing_data.get("km"),
        fuel_type=listing_data.get("fuel_type"),
        transmission=listing_data.get("transmission"),
        traction=listing_data.get("traction"),
        engine_cc=listing_data.get("engine_cc"),
        engine_hp=listing_data.get("engine_hp"),
        body_type=listing_data.get("body_type"),
        color=listing_data.get("color"),
        price=listing_data["price"],
        city=listing_data.get("city"),
        district=listing_data.get("district"),
        damage_level=listing_data.get("damage_level", 0),
        seller_type=listing_data.get("seller_type"),
        quality_score=listing_data.get("quality_score"),
    )

    # ── Step 7: ML Prediction ───────────────────────────────
    # Placeholder — requires trained model
    valuation = ValuationResult(
        predicted_price=listing_data["price"],  # Placeholder
        actual_price=listing_data["price"],
        deviation_pct=0.0,
        verdict="fair",
        confidence=0.0,
        lower_bound=listing_data["price"],
        upper_bound=listing_data["price"],
        explanation=["ML model not yet trained — valuation requires model training with sufficient data"],
        explanation_tr=["ML modeli henüz eğitilmedi — değerleme için yeterli veri ile model eğitimi gerekli"],
        shap_factors=[],
    )

    # TODO: Replace with actual prediction when model is trained:
    # predictor = Predictor()
    # prediction = predictor.predict(listing_data, market_stats)
    # explainer = PredictionExplainer(predictor.model)
    # explanation = explainer.explain(listing_data, feature_vector, prediction)

    # ── Step 8: Recommendations ─────────────────────────────
    same_alts: list[AlternativeDetail] = []
    cross_alts: list[AlternativeDetail] = []

    try:
        # Same vehicle
        same_rec = SameVehicleRecommender(session)
        same_results = await same_rec.recommend(listing_data, limit=5)
        same_alts = [
            AlternativeDetail(
                listing_id=r.listing_id,
                price=0,  # Would be filled from DB
                year=0,
                recommendation_score=r.score,
                score_breakdown=r.breakdown.to_dict(),
                why=r.reason,
            )
            for r in same_results
        ]

        # Cross vehicle
        if segment:
            cross_rec = CrossVehicleRecommender(session)
            cross_results = await cross_rec.recommend(listing_data, segment=segment, limit=5)
            cross_alts = [
                AlternativeDetail(
                    listing_id=r.listing_id,
                    price=0,
                    year=0,
                    recommendation_score=r.score,
                    score_breakdown=r.breakdown.to_dict(),
                    why=r.reason,
                )
                for r in cross_results
            ]
    except Exception as e:
        log.warning("analyze.recommendations_failed", error=str(e))

    # ── Build Market Context ────────────────────────────────
    market_context = MarketContext(
        segment=segment,
        segment_label=segment_info.get("label") if segment_info else None,
        peer_count=0,
        segment_median_price=None,
        model_median_price=None,
    )

    log.info("analyze.complete", verdict=valuation.verdict)

    return AnalysisResponse(
        listing=listing_detail,
        valuation=valuation,
        same_vehicle_alternatives=same_alts,
        cross_vehicle_alternatives=cross_alts,
        market_context=market_context,
    )
