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

import re
from dataclasses import asdict

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request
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
from kazikmi.ml.market import MarketService
from kazikmi.ml.valuation import ValuationService
from kazikmi.models.operations import AnalysisEvent
from kazikmi.processing.cleaner import clean_listing
from kazikmi.processing.nlp_extractor import DescriptionAnalyzer
from kazikmi.processing.normalizer import VehicleNormalizer
from kazikmi.processing.pipeline import stage_raw_listing
from kazikmi.processing.validator import validate_raw_listing
from kazikmi.recommendation.cross_vehicle import CrossVehicleRecommender
from kazikmi.recommendation.same_vehicle import SameVehicleRecommender
from kazikmi.recommendation.segment_map import get_segment, get_segment_info
from kazikmi.security import UnsafeUrlError, validate_marketplace_url

logger = structlog.get_logger()
router = APIRouter()


@router.post("/analyze", response_model=AnalysisResponse)
async def analyze_listing(
    request: AnalyzeRequest,
    http_request: Request,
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
    try:
        listing_url = validate_marketplace_url(request.url, require_listing=True)
    except UnsafeUrlError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    log = logger.bind(url=listing_url)
    log.info("analyze.start")

    # ── Step 1-2: Scrape and Parse ──────────────────────────
    scraper = Scraper()
    try:
        parser = ListingParser()

        html = await scraper.fetch(listing_url)
        raw = parser.parse(html, listing_url)

    except ScrapingError as e:
        error_msg = str(e)
        if "login" in error_msg.lower() or "giriş" in error_msg.lower():
            raise HTTPException(
                status_code=502,
                detail="İlan detayları için giriş gerekli. .env dosyasına SCRAPE_MARKETPLACE_EMAIL ve SCRAPE_MARKETPLACE_PASSWORD ekleyip container'ı yeniden başlatın."
            ) from e
        raise HTTPException(status_code=502, detail=f"İlan sayfası alınamadı: {e}") from e
    except ParsingError as e:
        raise HTTPException(status_code=422, detail=f"İlan verisi ayrıştırılamadı: {e}") from e
    except Exception as e:
        log.error("analyze.scrape_failed", error=str(e))
        error_msg = str(e)
        if "403" in error_msg:
            raise HTTPException(
                status_code=502,
                detail="market.example bot koruması aktif. Headless browser fallback denendi. .env'ye login bilgilerini ekleyin veya Demo modunu kullanın."
            ) from e
        raise HTTPException(status_code=500, detail=f"Beklenmeyen hata: {error_msg}") from e
    finally:
        await scraper.close()

    # ── Step 3: Validate and Clean ──────────────────────────
    validated = validate_raw_listing(raw)
    if validated is None:
        raise HTTPException(status_code=422, detail="Listing data failed validation")

    listing_data = clean_listing(validated.model_dump())

    # ── Step 4: Normalize ───────────────────────────────────
    normalizer = VehicleNormalizer.from_json()
    vehicle = normalizer.normalize(listing_data["raw_title"])
    listing_data.update({
        # JSON taxonomy IDs are matcher-local. Database foreign keys are resolved
        # only during trusted promotion; live inference uses canonical names.
        "brand_id": None,
        "model_id": None,
        "package_id": None,
        "raw_brand": vehicle.brand_name,
        "raw_model": vehicle.model_name,
        "raw_package": vehicle.package_name,
    })

    # ── Step 5: NLP Analysis ────────────────────────────────
    nlp = DescriptionAnalyzer()
    nlp_result = nlp.analyze(listing_data.get("description"))
    listing_data["nlp_signals"] = nlp_result.signals
    listing_data["nlp_signals"]["trust_score"] = nlp_result.trust_score
    listing_data["trust_score"] = nlp_result.trust_score
    listing_data["positive_signal_count"] = nlp_result.positive_count
    listing_data["negative_signal_count"] = nlp_result.negative_count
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
        nlp_signals=listing_data.get("nlp_signals", {}),
    )

    # ── Step 7: ML Prediction ───────────────────────────────
    market = await MarketService(session).snapshot(listing_data)
    decision = ValuationService().valuate(listing_data, market)
    valuation = ValuationResult(
        predicted_price=decision.predicted_price,
        actual_price=decision.actual_price,
        deviation_pct=decision.deviation_pct,
        verdict=decision.verdict,
        confidence=decision.confidence,
        lower_bound=decision.lower_bound,
        upper_bound=decision.upper_bound,
        explanation=decision.explanation,
        explanation_tr=decision.explanation_tr,
        shap_factors=decision.shap_factors,
        method=decision.method,
    )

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
                url=r.url,
                title=r.title,
                price=r.price,
                year=r.year,
                km=r.km,
                city=r.city,
                damage_level=r.damage_level,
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
                    url=r.url,
                    title=r.title,
                    price=r.price,
                    year=r.year,
                    km=r.km,
                    city=r.city,
                    damage_level=r.damage_level,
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
        peer_count=market.peer_count,
        segment_median_price=market.median_price if market.scope == "segment" else None,
        segment_price_range=(market.q1_price, market.q3_price)
        if market.q1_price and market.q3_price
        else None,
        model_median_price=market.median_price
        if market.scope in {"model", "model_name"}
        else None,
        model_listing_count=market.peer_count
        if market.scope in {"model", "model_name"}
        else 0,
    )

    # Keep an auditable product event and feed the raw observation into the
    # staging pipeline. No IP address or browser fingerprint is stored.
    visitor_id = http_request.headers.get("x-visitor-id")
    if visitor_id and not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", visitor_id):
        visitor_id = None
    event = AnalysisEvent(
        visitor_id=visitor_id,
        external_id=listing_data.get("external_id"),
        url=listing_url,
        actual_price=decision.actual_price,
        predicted_price=decision.predicted_price,
        verdict=decision.verdict,
        confidence=decision.confidence,
        valuation_method=decision.method,
        peer_count=market.peer_count,
    )
    session.add(event)
    await stage_raw_listing(session, asdict(raw))
    await session.flush()

    log.info("analyze.complete", verdict=valuation.verdict)

    return AnalysisResponse(
        listing=listing_detail,
        valuation=valuation,
        same_vehicle_alternatives=same_alts,
        cross_vehicle_alternatives=cross_alts,
        market_context=market_context,
        analysis_id=event.id,
    )


@router.get("/demo")
async def demo_analysis():
    """
    Demo analysis with realistic mock data.

    Use this to preview the full analysis UI when scraping
    is blocked by market.example.
    """

    listing = ListingDetail(
        id=0,
        external_id="demo-1234567890",
        url="https://www.market.example/ilan/demo",
        raw_title="BMW 3 Serisi 320i Sport Line 2021",
        brand="BMW",
        model="3 Serisi",
        package="320i Sport Line",
        year=2021,
        km=45000,
        fuel_type="Benzin",
        transmission="Otomatik",
        traction="Arkadan İtiş",
        engine_cc=1998,
        engine_hp=170,
        body_type="Sedan",
        color="Beyaz",
        price=1_500_000,
        city="İstanbul",
        district="Kadıköy",
        damage_level=0,
        seller_type="Bireysel",
        quality_score=0.92,
    )

    # Simulate NLP signals on the listing (not a schema field,
    # but we'll pass it via the frontend's data.listing path)
    nlp_signals = {
        "boyasız": True,
        "tramersiz": True,
        "garaj_arabası": True,
        "ilk_sahibi": True,
        "servis_bakımlı": True,
        "full_donanım": True,
        "kazasız": True,
        "değişensiz": True,
        "az_kullanılmış": False,
        "orjinal": True,
        "bakımlı": True,
        "ağır_hasar": False,
        "motor_arızası": False,
        "hasarlı": False,
        "sel_baskını": False,
        "boya_var": False,
        "değişen_var": False,
        "lpg_var": False,
        "çürük_var": False,
        "takas_olur": False,
        "acil_satılık": False,
        "nakit_satılık": True,
        "opsiyon_yok": False,
        "trust_score": 0.95,
    }

    valuation = ValuationResult(
        predicted_price=1_620_000,
        actual_price=1_500_000,
        deviation_pct=-7.4,
        verdict="underpriced",
        confidence=0.87,
        lower_bound=1_480_000,
        upper_bound=1_720_000,
        explanation=[
            "Price is 7.4% below predicted market value",
            "Low mileage for age contributes positively",
            "İstanbul location adds premium",
        ],
        explanation_tr=[
            "Fiyat, tahmini piyasa değerinin %7.4 altında",
            "Yaşına göre düşük kilometre pozitif katkı sağlıyor",
            "İstanbul konumu fiyata prim ekliyor",
        ],
        shap_factors=[
            {"feature": "km", "contribution": -0.08, "label": "Düşük km"},
            {"feature": "year", "contribution": 0.05, "label": "2021 model"},
            {"feature": "city", "contribution": 0.03, "label": "İstanbul"},
        ],
    )

    same_alts = [
        AlternativeDetail(
            listing_id=101,
            url="https://www.market.example/ilan/demo-alt-1",
            title="BMW 320i Sport Line 2020",
            price=1_350_000,
            year=2020,
            km=62000,
            city="Ankara",
            damage_level=0,
            recommendation_score=0.78,
            score_breakdown={"price": 0.2, "km": -0.1, "age": -0.15},
            why="10% daha ucuz, 17.000 km fazla",
        ),
        AlternativeDetail(
            listing_id=102,
            url="https://www.market.example/ilan/demo-alt-2",
            title="BMW 320i M Sport 2022",
            price=1_750_000,
            year=2022,
            km=18000,
            city="İzmir",
            damage_level=0,
            recommendation_score=0.65,
            score_breakdown={"price": -0.15, "km": 0.3, "age": 0.1},
            why="1 yaş yeni, 27.000 km az — %17 daha pahalı",
        ),
    ]

    cross_alts = [
        AlternativeDetail(
            listing_id=201,
            url="https://www.market.example/ilan/demo-alt-3",
            title="Mercedes C180 AMG 2021",
            price=1_480_000,
            year=2021,
            km=38000,
            city="İstanbul",
            damage_level=0,
            recommendation_score=0.72,
            score_breakdown={"price": 0.02, "km": 0.05, "segment": 0.1},
            why="Aynı segment, %1 daha ucuz, 7.000 km az",
        ),
    ]

    market_context = MarketContext(
        segment="D-sedan",
        segment_label="D Segmenti Sedan",
        peer_count=156,
        segment_median_price=1_580_000,
        model_median_price=1_620_000,
        model_listing_count=42,
    )

    # Build response with nlp_signals injected into listing dict
    response = AnalysisResponse(
        listing=listing,
        valuation=valuation,
        same_vehicle_alternatives=same_alts,
        cross_vehicle_alternatives=cross_alts,
        market_context=market_context,
    )

    # Inject nlp_signals into the serialized response
    response_dict = response.model_dump()
    response_dict["listing"]["nlp_signals"] = nlp_signals
    return response_dict
