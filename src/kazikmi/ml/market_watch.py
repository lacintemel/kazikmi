"""Build a stock-board style vehicle market snapshot from local reference data.

The reference artifact contains paired 2025 and 2026-06 prices for the same
vehicles.  This module aggregates those pairs with robust medians.  It never
describes the result as live market data: the percentage is a 2025-to-2026
estimated change, not an intraday or monthly quote.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

import pandas as pd

from kazikmi.ml.reference_market import (
    ReferenceMarketUnavailableError,
    load_reference_market,
    normalize_name,
    reference_market_version,
)

POPULAR_BRANDS_2025 = (
    "Fiat",
    "Renault",
    "Volkswagen",
    "Ford",
    "Opel",
    "Hyundai",
    "Peugeot",
    "Toyota",
    "BMW",
    "Citroen",
)

BRAND_CODES = {
    "Fiat": "FIA",
    "Renault": "RNO",
    "Volkswagen": "VW",
    "Ford": "FRD",
    "Opel": "OPL",
    "Hyundai": "HYU",
    "Peugeot": "PGT",
    "Toyota": "TYT",
    "BMW": "BMW",
    "Citroen": "CTR",
    "Mercedes - Benz": "MB",
}

POPULARITY_SOURCE_NAME = "Dünya · 2025 ilan sıralaması"
POPULARITY_SOURCE_URL = (
    "https://www.dunya.com/foto-galeri/otomotiv/"
    "ikinci-el-otomobil-pazarinin-gozdeleri-belli-oldu-"
    "iste-2025te-en-cok-ilan-verilen-modeller-galeri-807438"
)


@dataclass(frozen=True)
class MarketInstrument:
    """One brand or model quote shown on the market board."""

    kind: str
    symbol: str
    brand: str
    model: str | None
    current_price: int
    previous_price: int
    change_amount: int
    change_pct: float
    direction: str
    sample_count: int
    cohort_count: int
    reference_year: int
    reference_km: int
    reference_period: str


@dataclass(frozen=True)
class MarketBrandGroup:
    """A popular brand and its three densest model groups."""

    rank: int
    brand: MarketInstrument
    models: tuple[MarketInstrument, ...]


@dataclass(frozen=True)
class MarketSnapshot:
    """Immutable cached response material for the market endpoints."""

    brands: tuple[MarketBrandGroup, ...]
    searchable: tuple[MarketInstrument, ...]
    reference_period: str
    baseline_period: str
    total_records: int
    total_brands: int
    total_models: int


@dataclass(frozen=True)
class MarketDiscoveryOption:
    """One budget-matched model group with an explainable ranking."""

    category: Literal["cheaper", "best_fit", "stretch"]
    instrument: MarketInstrument
    price_delta: int
    price_delta_pct: float
    fuel_type: str
    transmission: str
    body_type: str
    score: float
    reason: str


@dataclass(frozen=True)
class MarketHistoryPoint:
    """One real reference period used by the model-price chart."""

    period: str
    price: int
    change_pct: float | None
    source: str


def _rounded_median(series: pd.Series) -> int:
    return int(round(float(series.median()) / 1_000) * 1_000)


def _brand_code(brand: str) -> str:
    known = BRAND_CODES.get(brand)
    if known:
        return known
    letters = "".join(char for char in normalize_name(brand).upper() if char.isalnum())
    return letters[:3] or "CAR"


def _symbol(brand: str, model: str | None) -> str:
    code = _brand_code(brand)
    if not model:
        return code
    model_code = "".join(
        char for char in normalize_name(model).upper().replace(" ", "") if char.isalnum()
    )
    return f"{code}.{model_code[:8]}"


def _representative_model_rows(frame: pd.DataFrame, *, minimum: int) -> pd.DataFrame:
    """Use the latest sufficiently populated model year as the visible quote."""
    year_counts = frame["year"].dropna().astype(int).value_counts()
    eligible = year_counts[year_counts >= minimum]
    reference_year = (
        int(year_counts.index[0]) if eligible.empty else int(eligible.index.max())
    )
    return frame.loc[frame["year"].astype(int).eq(reference_year)]


def _instrument(
    frame: pd.DataFrame,
    *,
    brand: str,
    model: str | None,
    kind: str,
    reference_period: str,
    model_year_minimum: int,
) -> MarketInstrument:
    scoped = frame
    if model is not None:
        scoped = _representative_model_rows(frame, minimum=model_year_minimum)

    paired = scoped.loc[
        scoped["price"].gt(0)
        & scoped["previous_price"].gt(0)
        & scoped["km"].between(0, 2_000_000)
    ]
    if paired.empty:
        raise ReferenceMarketUnavailableError(
            f"{brand} {model or ''} için eşlenmiş fiyat verisi bulunamadı".strip()
        )

    current_price = _rounded_median(paired["price"])
    previous_price = _rounded_median(paired["previous_price"])
    change_amount = current_price - previous_price
    change_pct = round(change_amount / previous_price * 100, 2)
    direction = "up" if change_amount > 0 else "down" if change_amount < 0 else "flat"
    return MarketInstrument(
        kind=kind,
        symbol=_symbol(brand, model),
        brand=brand,
        model=model,
        current_price=current_price,
        previous_price=previous_price,
        change_amount=change_amount,
        change_pct=change_pct,
        direction=direction,
        sample_count=len(frame),
        cohort_count=len(paired),
        reference_year=int(round(float(paired["year"].median()))),
        reference_km=int(round(float(paired["km"].median()) / 1_000) * 1_000),
        reference_period=reference_period,
    )


def _canonical_brand(frame: pd.DataFrame, requested: str) -> str | None:
    normalized = normalize_name(requested)
    labels = frame[["brand", "_brand_norm"]].drop_duplicates()
    match = labels.loc[labels["_brand_norm"].eq(normalized), "brand"]
    return str(match.iloc[0]) if not match.empty else None


def _prepared_market_frame(path_text: str) -> pd.DataFrame:
    """Load and validate columns shared by market discovery and snapshots."""
    path = Path(path_text).resolve()
    frame = load_reference_market(str(path)).copy()
    if "previous_price" not in frame.columns:
        raise ReferenceMarketUnavailableError(
            "Piyasa değişimi verisi hazır değil. Referans veri yeniden içe aktarılmalıdır."
        )

    for column in ("previous_price", "price", "year", "km"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    return frame.dropna(
        subset=["brand", "series", "price", "previous_price", "year", "km"]
    )


@lru_cache(maxsize=8)
def _build_market_snapshot_cached(
    path_text: str,
    minimum_group_size: int,
    _version: tuple[tuple[int, int], tuple[int, int] | None],
) -> MarketSnapshot:
    """Aggregate the local paired-price artifact into board and search records."""
    frame = _prepared_market_frame(path_text)
    if len(frame) < minimum_group_size:
        raise ReferenceMarketUnavailableError("Piyasa ekranı için yeterli referans veri yok")

    periods = sorted(frame["reference_period"].dropna().astype(str).unique().tolist())
    reference_period = periods[0] if len(periods) == 1 else "karma"
    model_year_minimum = max(5, minimum_group_size)

    brand_instruments: list[MarketInstrument] = []
    model_instruments: list[MarketInstrument] = []
    models_by_brand: dict[str, list[MarketInstrument]] = {}

    for brand, brand_frame in frame.groupby("brand", sort=False):
        brand_label = str(brand)
        brand_instruments.append(
            _instrument(
                brand_frame,
                brand=brand_label,
                model=None,
                kind="brand",
                reference_period=reference_period,
                model_year_minimum=model_year_minimum,
            )
        )
        model_counts = brand_frame["series"].dropna().astype(str).value_counts()
        # Search covers the whole catalog. Sparse groups remain visible with their
        # sample count so the UI can communicate limited coverage explicitly.
        eligible_models = model_counts.index.tolist()
        items: list[MarketInstrument] = []
        for model in eligible_models:
            model_frame = brand_frame.loc[brand_frame["series"].astype(str).eq(model)]
            item = _instrument(
                model_frame,
                brand=brand_label,
                model=str(model),
                kind="model",
                reference_period=reference_period,
                model_year_minimum=model_year_minimum,
            )
            items.append(item)
            model_instruments.append(item)
        models_by_brand[normalize_name(brand_label)] = items

    groups: list[MarketBrandGroup] = []
    brand_lookup = {normalize_name(item.brand): item for item in brand_instruments}
    for rank, requested_brand in enumerate(POPULAR_BRANDS_2025, start=1):
        canonical = _canonical_brand(frame, requested_brand)
        if canonical is None:
            continue
        brand_item = brand_lookup[normalize_name(canonical)]
        top_models = sorted(
            models_by_brand.get(normalize_name(canonical), []),
            key=lambda item: item.sample_count,
            reverse=True,
        )[:3]
        groups.append(
            MarketBrandGroup(rank=rank, brand=brand_item, models=tuple(top_models))
        )

    searchable = tuple(
        sorted(
            [*brand_instruments, *model_instruments],
            key=lambda item: (
                normalize_name(item.brand),
                item.kind != "brand",
                normalize_name(item.model or ""),
            ),
        )
    )
    return MarketSnapshot(
        brands=tuple(groups),
        searchable=searchable,
        reference_period=reference_period,
        baseline_period="2025",
        total_records=len(frame),
        total_brands=int(frame["brand"].nunique()),
        total_models=len(model_instruments),
    )


def build_market_snapshot(
    path_text: str, minimum_group_size: int = 3
) -> MarketSnapshot:
    """Build a snapshot and invalidate it when either local artifact changes."""
    return _build_market_snapshot_cached(
        path_text,
        minimum_group_size,
        reference_market_version(path_text),
    )


build_market_snapshot.cache_clear = _build_market_snapshot_cached.cache_clear  # type: ignore[attr-defined]


def search_market_snapshot(
    snapshot: MarketSnapshot,
    query: str,
    *,
    limit: int = 12,
) -> tuple[MarketInstrument, ...]:
    """Search every brand/model pair with Turkish-insensitive normalization."""
    normalized_query = normalize_name(query)
    if not normalized_query:
        return ()

    matches: list[tuple[int, int, str, MarketInstrument]] = []
    for item in snapshot.searchable:
        brand = normalize_name(item.brand)
        model = normalize_name(item.model or "")
        label = " ".join(part for part in [brand, model] if part)
        if normalized_query in (label, model):
            score = 0
        elif label.startswith(normalized_query) or model.startswith(normalized_query):
            score = 1
        elif brand.startswith(normalized_query):
            score = 2
        elif normalized_query in label:
            score = 3
        else:
            continue
        matches.append((score, item.kind == "brand", label, item))

    matches.sort(key=lambda match: (match[0], match[1], match[2]))
    return tuple(match[3] for match in matches[:limit])


def market_filter_options(path_text: str) -> dict[str, list[str]]:
    """Return only filter values that are present in the local artifact."""
    frame = _prepared_market_frame(path_text)
    return {
        "fuel_types": sorted(frame["fuel_type"].dropna().astype(str).unique().tolist()),
        "transmissions": sorted(
            frame["transmission"].dropna().astype(str).unique().tolist()
        ),
        "body_types": sorted(
            value
            for value in frame["body_type"].dropna().astype(str).unique().tolist()
            if value != "-"
        ),
    }


def _apply_text_filter(
    frame: pd.DataFrame,
    column: str,
    requested: str | None,
) -> pd.DataFrame:
    if not requested:
        return frame
    normalized = normalize_name(requested)
    return frame.loc[
        frame[column].astype(str).map(normalize_name).eq(normalized)
    ]


def _dominant_value(frame: pd.DataFrame, column: str) -> str:
    values = frame[column].dropna().astype(str)
    return str(values.mode().iloc[0]) if not values.empty else "Belirtilmemiş"


def discover_market_options(
    path_text: str,
    *,
    budget: int,
    minimum_group_size: int = 3,
    min_year: int | None = None,
    max_km: int | None = None,
    fuel_type: str | None = None,
    transmission: str | None = None,
    body_type: str | None = None,
    per_category: int = 4,
) -> tuple[MarketDiscoveryOption, ...]:
    """Rank real model groups around a budget using explicit, modest signals."""
    frame = _prepared_market_frame(path_text)
    if min_year is not None:
        frame = frame.loc[frame["year"].ge(min_year)]
    if max_km is not None:
        frame = frame.loc[frame["km"].le(max_km)]
    frame = _apply_text_filter(frame, "fuel_type", fuel_type)
    frame = _apply_text_filter(frame, "transmission", transmission)
    frame = _apply_text_filter(frame, "body_type", body_type)
    if frame.empty:
        return ()

    reference_periods = frame["reference_period"].dropna().astype(str).unique().tolist()
    reference_period = reference_periods[0] if len(reference_periods) == 1 else "karma"
    candidates: list[MarketDiscoveryOption] = []

    for (brand, model), group in frame.groupby(["brand", "series"], sort=False):
        if len(group) < minimum_group_size:
            continue
        try:
            instrument = _instrument(
                group,
                brand=str(brand),
                model=str(model),
                kind="model",
                reference_period=reference_period,
                model_year_minimum=max(5, minimum_group_size),
            )
        except ReferenceMarketUnavailableError:
            continue

        ratio = instrument.current_price / budget
        if ratio < 0.60 or ratio > 1.30:
            continue
        category: Literal["cheaper", "best_fit", "stretch"]
        if ratio < 0.92:
            category = "cheaper"
        elif ratio <= 1.08:
            category = "best_fit"
        else:
            category = "stretch"

        price_delta = instrument.current_price - budget
        price_delta_pct = round(price_delta / budget * 100, 2)
        proximity = max(0.0, 1 - abs(price_delta_pct) / 40)
        sample_strength = min(1.0, instrument.cohort_count / 25)
        recency = min(1.0, max(0.0, (instrument.reference_year - 2005) / 20))
        mileage = min(1.0, max(0.0, 1 - instrument.reference_km / 300_000))
        score = round(
            proximity * 55 + sample_strength * 20 + recency * 15 + mileage * 10,
            1,
        )
        relation = (
            f"bütçeden %{abs(price_delta_pct):.1f} daha düşük"
            if price_delta < 0
            else f"bütçenin %{price_delta_pct:.1f} üzerinde"
            if price_delta > 0
            else "bütçeyle aynı seviyede"
        )
        reason = (
            f"{instrument.reference_year} model, yaklaşık "
            f"{instrument.reference_km:,} km; {relation}. "
            f"{instrument.cohort_count} eşlenmiş araçla hesaplandı."
        ).replace(",", ".")
        candidates.append(
            MarketDiscoveryOption(
                category=category,
                instrument=instrument,
                price_delta=price_delta,
                price_delta_pct=price_delta_pct,
                fuel_type=_dominant_value(group, "fuel_type"),
                transmission=_dominant_value(group, "transmission"),
                body_type=_dominant_value(group, "body_type"),
                score=score,
                reason=reason,
            )
        )

    selected: list[MarketDiscoveryOption] = []
    for category in ("cheaper", "best_fit", "stretch"):
        ranked = sorted(
            (item for item in candidates if item.category == category),
            key=lambda item: (-item.score, abs(item.price_delta_pct), -item.instrument.cohort_count),
        )
        selected.extend(ranked[:per_category])
    return tuple(selected)


def find_market_instruments(
    snapshot: MarketSnapshot,
    symbols: list[str],
) -> tuple[MarketInstrument, ...]:
    """Resolve stored watch-list symbols without accepting arbitrary records."""
    wanted = {symbol.strip().upper() for symbol in symbols if symbol.strip()}
    return tuple(item for item in snapshot.searchable if item.symbol.upper() in wanted)


def market_instrument_history(
    snapshot: MarketSnapshot,
    *,
    brand: str,
    model: str | None,
    history_path_text: str | None = None,
) -> tuple[MarketInstrument, tuple[MarketHistoryPoint, ...]]:
    """Return persisted real periods, falling back to the current paired artifact."""
    brand_norm = normalize_name(brand)
    model_norm = normalize_name(model or "")
    item = next(
        (
            candidate
            for candidate in snapshot.searchable
            if normalize_name(candidate.brand) == brand_norm
            and normalize_name(candidate.model or "") == model_norm
        ),
        None,
    )
    if item is None:
        raise ReferenceMarketUnavailableError("Araç piyasa kataloğunda bulunamadı")
    if history_path_text:
        history_path = Path(history_path_text).resolve()
        if history_path.is_file():
            history = pd.read_csv(history_path)
            required = {
                "brand",
                "model",
                "period",
                "price",
                "change_pct",
                "source",
            }
            if required.issubset(history.columns):
                scoped = history.loc[
                    history["brand"].astype(str).map(normalize_name).eq(brand_norm)
                    & history["model"].fillna("").astype(str).map(normalize_name).eq(model_norm)
                ].copy()
                scoped["price"] = pd.to_numeric(scoped["price"], errors="coerce")
                scoped = scoped.dropna(subset=["period", "price"]).drop_duplicates(
                    subset=["period"], keep="last"
                )
                if not scoped.empty:
                    persisted_points = tuple(
                        MarketHistoryPoint(
                            period=str(row.period),
                            price=int(round(float(row.price))),
                            change_pct=(
                                None
                                if pd.isna(row.change_pct)
                                else round(float(row.change_pct), 2)
                            ),
                            source=str(row.source),
                        )
                        for row in scoped.sort_values("period").itertuples()
                    )
                    return item, persisted_points
    return item, (
        MarketHistoryPoint(
            period=snapshot.baseline_period,
            price=item.previous_price,
            change_pct=None,
            source="paired_reference",
        ),
        MarketHistoryPoint(
            period=item.reference_period,
            price=item.current_price,
            change_pct=item.change_pct,
            source="paired_reference",
        ),
    )


def rank_market_snapshot(
    snapshot: MarketSnapshot,
    brand_counts: list[tuple[str, int]],
    model_counts: dict[str, list[tuple[str, int]]],
    *,
    limit: int = 10,
) -> tuple[MarketBrandGroup, ...]:
    """Place observed user interest first and fill an incomplete top ten safely."""
    brand_items = {
        normalize_name(item.brand): item
        for item in snapshot.searchable
        if item.kind == "brand"
    }
    model_items: dict[str, list[MarketInstrument]] = {}
    for item in snapshot.searchable:
        if item.kind == "model":
            model_items.setdefault(normalize_name(item.brand), []).append(item)

    ordered_brands: list[str] = []
    for brand, _count in brand_counts:
        normalized = normalize_name(brand)
        if normalized in brand_items and normalized not in ordered_brands:
            ordered_brands.append(normalized)
    for fallback in snapshot.brands:
        normalized = normalize_name(fallback.brand.brand)
        if normalized not in ordered_brands:
            ordered_brands.append(normalized)

    groups: list[MarketBrandGroup] = []
    for rank, brand_norm in enumerate(ordered_brands[:limit], start=1):
        available = model_items.get(brand_norm, [])
        by_name = {normalize_name(item.model or ""): item for item in available}
        selected: list[MarketInstrument] = []
        canonical_brand = brand_items[brand_norm].brand
        for model, _count in model_counts.get(normalize_name(canonical_brand), []):
            observed_item = by_name.get(normalize_name(model))
            if observed_item is not None and observed_item not in selected:
                selected.append(observed_item)
        for fallback_item in sorted(
            available,
            key=lambda candidate: candidate.sample_count,
            reverse=True,
        ):
            if fallback_item not in selected:
                selected.append(fallback_item)
        groups.append(
            MarketBrandGroup(
                rank=rank,
                brand=brand_items[brand_norm],
                models=tuple(selected[:3]),
            )
        )
    return tuple(groups)
