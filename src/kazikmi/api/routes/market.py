"""Vehicle market tools backed by the offline paired-price dataset."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from starlette.concurrency import run_in_threadpool
from sqlalchemy import desc, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from kazikmi.api.schemas import (
    MarketDiscoveryOptionResponse,
    MarketDiscoveryResponse,
    MarketEventRequest,
    MarketEventResponse,
    MarketFilterOptionsResponse,
    MarketHistoryResponse,
    MarketInstrumentResponse,
    MarketOverviewResponse,
    MarketPopularityResponse,
    MarketQuotesResponse,
    MarketSearchResponse,
)
from kazikmi.config import get_settings
from kazikmi.db import get_session
from kazikmi.db.market_indices import published_estimate
from kazikmi.db.local_market import get_local_market_activity_store
from kazikmi.ml.market_watch import (
    POPULARITY_SOURCE_NAME,
    POPULARITY_SOURCE_URL,
    build_market_snapshot,
    discover_market_options,
    find_market_instruments,
    market_filter_options,
    market_instrument_history,
    market_insights,
    rank_market_snapshot,
    search_market_snapshot,
)
from kazikmi.ml.reference_market import (
    ReferenceMarketUnavailableError,
    normalize_name,
)
from kazikmi.ml.vehicle_catalog import (
    normalize_vehicle_brand,
    normalize_vehicle_series_query,
)
from kazikmi.models.operations import MarketInteraction

router = APIRouter()
SessionDep = Annotated[AsyncSession, Depends(get_session)]
VISITOR_ID_PATTERN = re.compile(r"^[A-Za-z0-9:_-]{1,64}$")
POPULARITY_WINDOW_DAYS = 30
POPULARITY_MINIMUM_EVENTS = 10


def _local_activity_store():
    path = get_settings().reference_data.market_activity_path.resolve()
    return get_local_market_activity_store(str(path))


def _market_snapshot():
    settings = get_settings().reference_data
    if not settings.enabled:
        raise HTTPException(status_code=503, detail="Çevrimdışı piyasa verisi kapalıdır")
    try:
        return build_market_snapshot(
            str(settings.path.resolve()),
            minimum_group_size=settings.min_peers,
        )
    except ReferenceMarketUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def _group_payload(groups) -> list[dict]:
    return [
        {
            "rank": group.rank,
            "brand": asdict(group.brand),
            "models": [asdict(model) for model in group.models],
        }
        for group in groups
    ]


@router.get("/market/overview", response_model=MarketOverviewResponse)
def market_overview() -> MarketOverviewResponse:
    """Return popular brands and their top three locally represented models."""
    snapshot = _market_snapshot()
    models = [q for q in snapshot.searchable if q.model]
    changing = sorted((q for q in models if q.change_pct is not None), key=lambda q: q.change_pct)
    return MarketOverviewResponse.model_validate(
        {
            "top_brands": _group_payload(snapshot.brands),
            "reference_period": snapshot.reference_period,
            "baseline_period": snapshot.baseline_period,
            "data_source": "neon" if snapshot.neon else "reference",
            "change_basis": (
                "Son iki gözlem ayının ilan medyanları karşılaştırılır. Her ayda en az üç ilan gerekir. "
                "İlanlar farklı olabilir ve son ay henüz tamamlanmamış olabilir."
            ) if snapshot.neon else (
                "Aynı araç kayıtlarının 2025 fiyatı ile 2026-06 tahmini fiyatı "
                "arasındaki medyan değişim"
            ),
            "popularity_basis": "Neon ilan sayısına göre ilk 10 marka" if snapshot.neon else (
                "Yeterli gerçek kullanım oluşana kadar 2025 Türkiye ikinci el ilan "
                "yoğunluğu; ardından son 30 günlük seçimler"
            ),
            "popularity_source_name": "Neon" if snapshot.neon else POPULARITY_SOURCE_NAME,
            "popularity_source_url": "" if snapshot.neon else POPULARITY_SOURCE_URL,
            "listing_records": snapshot.listing_records,
            "total_records": snapshot.total_records,
            "last_observed": snapshot.last_observed,
            "most_listed": [asdict(q) for q in sorted(models, key=lambda q: -q.listing_count)[:5] if q.listing_count],
            "losers": [asdict(q) for q in changing if q.change_pct < 0][:5],
            "gainers": [asdict(q) for q in reversed(changing) if q.change_pct > 0][:5],
            "total_brands": snapshot.total_brands,
            "total_models": snapshot.total_models,
            "total_series": snapshot.total_models,
            "total_variants": snapshot.total_variants,
            "records_with_series": snapshot.records_with_series,
        }
    )


@router.get("/market/search", response_model=MarketSearchResponse)
def market_search(
    q: str = Query(min_length=1, max_length=100),
    limit: int = Query(default=12, ge=1, le=30),
) -> MarketSearchResponse:
    """Search every eligible brand and model in the offline vehicle catalog."""
    query = " ".join(q.split())
    snapshot = _market_snapshot()
    results = search_market_snapshot(snapshot, query, limit=limit)
    return MarketSearchResponse(
        query=query,
        results=[
            MarketInstrumentResponse.model_validate(asdict(item)) for item in results
        ],
    )


@router.get("/market/filters", response_model=MarketFilterOptionsResponse)
def market_filters() -> MarketFilterOptionsResponse:
    """Expose artifact-backed options for the budget finder."""
    settings = get_settings().reference_data
    try:
        options = market_filter_options(str(settings.path.resolve()))
    except ReferenceMarketUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return MarketFilterOptionsResponse.model_validate(options)


@router.get("/market/discover", response_model=MarketDiscoveryResponse)
def market_discover(
    budget: int = Query(ge=100_000, le=100_000_000),
    min_year: int | None = Query(default=None, ge=1950, le=2100),
    max_km: int | None = Query(default=None, ge=0, le=2_000_000),
    fuel_type: str | None = Query(default=None, max_length=40),
    transmission: str | None = Query(default=None, max_length=40),
    body_type: str | None = Query(default=None, max_length=40),
    profile: str = Query(default="", pattern="^(family|first|city|sport|)$"),
) -> MarketDiscoveryResponse:
    """Find cheaper, close-budget and modest-stretch model alternatives."""
    settings = get_settings().reference_data
    try:
        options = discover_market_options(
            str(settings.path.resolve()),
            budget=budget,
            minimum_group_size=settings.min_peers,
            min_year=min_year,
            max_km=max_km,
            fuel_type=fuel_type,
            transmission=transmission,
            body_type=body_type,
            profile=profile,
        )
    except ReferenceMarketUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    grouped: dict[str, list[MarketDiscoveryOptionResponse]] = {
        "cheaper": [],
        "best_fit": [],
        "stretch": [],
    }
    for item in options:
        grouped[item.category].append(
            MarketDiscoveryOptionResponse.model_validate(asdict(item))
        )
    return MarketDiscoveryResponse(
        budget=budget,
        result_count=len(options),
        cheaper=grouped["cheaper"],
        best_fit=grouped["best_fit"],
        stretch=grouped["stretch"],
    )


@router.get("/market/quotes", response_model=MarketQuotesResponse)
def market_quotes(
    symbols: str = Query(min_length=1, max_length=500),
) -> MarketQuotesResponse:
    """Refresh up to 30 browser-local watch-list records."""
    requested = list(dict.fromkeys(part.strip() for part in symbols.split(",")))[:30]
    results = find_market_instruments(_market_snapshot(), requested)
    return MarketQuotesResponse(
        results=[
            MarketInstrumentResponse.model_validate(asdict(item)) for item in results
        ]
    )


@router.get("/market/insights")
async def market_detail(
    symbol: str = Query(min_length=1, max_length=100),
    year: int | None = Query(default=None, ge=1970, le=2100),
) -> dict:
    snapshot = await run_in_threadpool(_market_snapshot)
    matches = find_market_instruments(snapshot, [symbol])
    if len(matches) != 1:
        raise HTTPException(status_code=404, detail="Model bulunamadı")
    item = matches[0]
    detail = await run_in_threadpool(
        market_insights, str(get_settings().reference_data.path.resolve()), item, year
    )
    detail["index_estimate"] = None
    if snapshot.neon and item.model:
        detail["index_estimate"] = await published_estimate(
            item.brand, item.model, year or item.reference_year, detail
        )
    return detail


@router.get("/market/history", response_model=MarketHistoryResponse)
def market_history(
    brand: str = Query(min_length=1, max_length=100),
    model: str | None = Query(default=None, max_length=100),
) -> MarketHistoryResponse:
    """Return only genuine reference periods; never interpolate fake prices."""
    try:
        item, points = market_instrument_history(
            _market_snapshot(),
            brand=brand,
            model=model,
            reference_path=str(get_settings().reference_data.path.resolve()),
            history_path_text=str(
                get_settings().reference_data.market_history_path.resolve()
            ),
        )
    except ReferenceMarketUnavailableError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return MarketHistoryResponse.model_validate(
        {"instrument": asdict(item), "points": [asdict(point) for point in points]}
    )


def _canonical_event_vehicle(payload: MarketEventRequest):
    snapshot = _market_snapshot()
    canonical_brand = normalize_vehicle_brand(payload.brand) or payload.brand
    canonical_model = normalize_vehicle_series_query(
        canonical_brand, payload.model
    ) or (payload.model or "")
    brand = normalize_name(canonical_brand)
    model = normalize_name(canonical_model)
    return next(
        (
            item
            for item in snapshot.searchable
            if normalize_name(item.brand) == brand
            and normalize_name(item.model or "") == model
        ),
        None,
    )


@router.post("/market/events", response_model=MarketEventResponse)
async def market_event(
    payload: MarketEventRequest,
    session: SessionDep,
    x_visitor_id: Annotated[str | None, Header()] = None,
) -> MarketEventResponse:
    """Persist a catalog-backed interaction without blocking the UI on DB failure."""
    item = _canonical_event_vehicle(payload)
    if item is None:
        raise HTTPException(status_code=422, detail="Araç piyasa kataloğunda bulunamadı")
    visitor_id = (
        x_visitor_id
        if x_visitor_id is not None and VISITOR_ID_PATTERN.fullmatch(x_visitor_id)
        else None
    )
    try:
        session.add(
            MarketInteraction(
                visitor_id=visitor_id,
                event_type=payload.event_type,
                brand=item.brand,
                model=item.model,
            )
        )
        await session.flush()
    except SQLAlchemyError:
        await session.rollback()
        if get_settings().reference_data.neon_only:
            return MarketEventResponse(accepted=False)
        try:
            _local_activity_store().record(
                visitor_id=visitor_id,
                event_type=payload.event_type,
                brand=item.brand,
                model=item.model,
            )
        except (OSError, sqlite3.Error):
            return MarketEventResponse(accepted=False)
        return MarketEventResponse(accepted=True)
    return MarketEventResponse(accepted=True)


@router.get("/market/popularity", response_model=MarketPopularityResponse)
async def market_popularity(session: SessionDep) -> MarketPopularityResponse:
    """Rank vehicles by the trailing 30 days once the sample is meaningful."""
    since = datetime.now(UTC).replace(tzinfo=None) - timedelta(
        days=POPULARITY_WINDOW_DAYS
    )
    try:
        event_count = int(
            await session.scalar(
                select(func.count(MarketInteraction.id)).where(
                    MarketInteraction.created_at >= since
                )
            )
            or 0
        )
        database_brand_rows = (
            await session.execute(
                select(MarketInteraction.brand, func.count(MarketInteraction.id).label("n"))
                .where(MarketInteraction.created_at >= since)
                .group_by(MarketInteraction.brand)
                .order_by(desc("n"))
            )
        ).all()
        database_model_rows = (
            await session.execute(
                select(
                    MarketInteraction.brand,
                    MarketInteraction.model,
                    func.count(MarketInteraction.id).label("n"),
                )
                .where(
                    MarketInteraction.created_at >= since,
                    MarketInteraction.model.is_not(None),
                )
                .group_by(MarketInteraction.brand, MarketInteraction.model)
                .order_by(desc("n"))
            )
        ).all()
        brand_counts = [
            (str(row[0]), int(row[1])) for row in database_brand_rows
        ]
        model_counts: dict[str, list[tuple[str, int]]] = {}
        for brand, model, count in database_model_rows:
            if model is not None:
                model_counts.setdefault(normalize_name(str(brand)), []).append(
                    (str(model), int(count))
                )
    except SQLAlchemyError:
        await session.rollback()
        if get_settings().reference_data.neon_only:
            return MarketPopularityResponse(
                mode="reference", event_count=0, window_days=POPULARITY_WINDOW_DAYS,
                minimum_events=POPULARITY_MINIMUM_EVENTS, basis="İlan sayısına göre sıralama"
            )
        local = _local_activity_store().popularity_since(
            since.replace(tzinfo=UTC)
        )
        event_count = local.event_count
        brand_counts = local.brand_counts
        model_counts = {
            normalize_name(brand): counts
            for brand, counts in local.model_counts.items()
        }

    enough_data = (
        event_count >= POPULARITY_MINIMUM_EVENTS and len(brand_counts) >= 3
    )
    if not enough_data:
        return MarketPopularityResponse(
            mode="reference",
            event_count=event_count,
            window_days=POPULARITY_WINDOW_DAYS,
            minimum_events=POPULARITY_MINIMUM_EVENTS,
            basis=(
                f"Gerçek sıralama için en az {POPULARITY_MINIMUM_EVENTS} seçim ve "
                "3 farklı marka gerekir; o zamana kadar referans sıra korunur."
            ),
        )

    groups = rank_market_snapshot(
        _market_snapshot(),
        brand_counts,
        model_counts,
    )
    return MarketPopularityResponse.model_validate(
        {
            "mode": "observed",
            "event_count": event_count,
            "window_days": POPULARITY_WINDOW_DAYS,
            "minimum_events": POPULARITY_MINIMUM_EVENTS,
            "top_brands": _group_payload(groups),
            "basis": "Son 30 gündeki gerçek arama seçimi, görüntüleme, takip ve karşılaştırmalar.",
        }
    )
