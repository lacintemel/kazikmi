"""Budget and segment recommendations derived only from the local reference market."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd

from kazikmi.ml.reference_market import (
    load_reference_market,
    normalize_name,
    reference_market_version,
)
from kazikmi.recommendation.segment_map import (
    get_segment,
    get_segment_label,
    get_upper_segment,
)

RecommendationType = Literal[
    "same_budget_better",
    "cheaper_same_segment",
    "upper_segment_upgrade",
]


@dataclass(frozen=True)
class OfflineRecommendationTarget:
    brand: str
    series: str
    year: int
    km: int
    price: int
    damage_level: int = 0


@dataclass(frozen=True)
class OfflineMarketAlternative:
    reference_id: int
    title: str
    brand: str
    series: str
    package: str | None
    price: int
    year: int
    km: int
    damage_level: int
    source_confidence: str
    recommendation_type: RecommendationType
    segment: str
    segment_label: str
    price_delta: int
    score: float
    reason: str


@dataclass(frozen=True)
class OfflineMarketRecommendations:
    target_segment: str | None
    target_segment_label: str | None
    segment_median_price: int | None
    segment_listing_count: int
    alternatives: tuple[OfflineMarketAlternative, ...]


@lru_cache(maxsize=8)
def _load_segmented_reference_market_cached(
    path_text: str,
    _version: tuple[tuple[int, int], tuple[int, int] | None],
) -> pd.DataFrame:
    """Attach the maintained market segment to every recognized catalog row."""
    frame = load_reference_market(path_text).copy()
    unique_pairs = frame[["brand", "series"]].drop_duplicates()
    pair_segments = {
        (str(row.brand), str(row.series)): get_segment(str(row.brand), str(row.series))
        for row in unique_pairs.itertuples(index=False)
    }
    frame["_market_segment"] = [
        pair_segments.get((str(brand), str(series)))
        for brand, series in zip(frame["brand"], frame["series"], strict=True)
    ]
    return frame


def load_segmented_reference_market(path_text: str) -> pd.DataFrame:
    """Load segmented rows and refresh them when either artifact changes."""
    return _load_segmented_reference_market_cached(
        path_text,
        reference_market_version(path_text),
    )


load_segmented_reference_market.cache_clear = (  # type: ignore[attr-defined]
    _load_segmented_reference_market_cached.cache_clear
)


def _confidence_score(value: object) -> float:
    return {"Yüksek": 1.0, "Orta": 0.75}.get(str(value), 0.45)


def _safe_km_advantage(target_km: int, candidate_km: int) -> float:
    if target_km <= 0:
        return 0.0
    return float(np.clip((target_km - candidate_km) / max(target_km, 50_000), -1, 1))


def _title(row: pd.Series) -> str:
    brand = str(row["brand"])
    series = str(row["series"])
    parts = [brand, series]
    if pd.notna(row["package"]) and str(row["package"]).strip():
        package = str(row["package"])
        if normalize_name(package).startswith(f"{normalize_name(series)} "):
            parts = [brand, package]
        else:
            parts.append(package)
    return " ".join(parts)


def _reason(
    row: pd.Series,
    target: OfflineRecommendationTarget,
    recommendation_type: RecommendationType,
    segment_label: str,
) -> str:
    price = int(row["price"])
    year = int(row["year"])
    km = int(row["km"])
    delta = price - target.price
    facts: list[str] = []
    if year > target.year:
        facts.append(f"{year - target.year} yıl daha yeni")
    elif year < target.year:
        facts.append(f"{target.year - year} yıl daha eski")
    if km < target.km:
        facts.append(f"{target.km - km:,} km daha düşük")
    elif km > target.km:
        facts.append(f"{km - target.km:,} km daha yüksek")
    if int(row["damage_level"]) < target.damage_level:
        facts.append("hasar seviyesi daha düşük")

    if recommendation_type == "cheaper_same_segment":
        prefix = f"Aynı segmentte {abs(delta):,} TL daha ucuz"
    elif recommendation_type == "upper_segment_upgrade":
        if delta > 0:
            pct = delta / target.price * 100
            prefix = f"{delta:,} TL (%{pct:.0f}) ek bütçeyle {segment_label}"
        else:
            prefix = f"Benzer bütçeyle {segment_label}"
    else:
        prefix = "Aynı segment ve benzer bütçede değerlendirilebilir"

    detail = f"; {', '.join(facts)}" if facts else ""
    return (
        f"{prefix}{detail}. Daha düşük kullanım riski yalnızca yıl/km/hasar "
        "göstergelerine dayanır; bakım geçmişi ve ekspertiz ayrıca doğrulanmalı."
    )


def _score_row(
    row: pd.Series,
    target: OfflineRecommendationTarget,
    recommendation_type: RecommendationType,
) -> float:
    price = int(row["price"])
    price_ratio = price / target.price
    year_advantage = float(np.clip((int(row["year"]) - target.year) / 4, -1, 1))
    km_advantage = _safe_km_advantage(target.km, int(row["km"]))
    damage_advantage = float(
        np.clip((target.damage_level - int(row["damage_level"])) / 2, -1, 1)
    )
    confidence = _confidence_score(row["source_confidence"])

    if recommendation_type == "cheaper_same_segment":
        budget_score = float(np.clip((1 - price_ratio) / 0.35, 0, 1))
    elif recommendation_type == "upper_segment_upgrade":
        budget_score = float(np.clip(1 - abs(price_ratio - 1.12) / 0.22, 0, 1))
    else:
        budget_score = float(np.clip(1 - abs(price_ratio - 0.98) / 0.18, 0, 1))

    quality_score = 0.45 * year_advantage + 0.45 * km_advantage + 0.10 * damage_advantage
    return round(0.45 * budget_score + 0.45 * quality_score + 0.10 * confidence, 4)


def _top_per_vehicle(
    frame: pd.DataFrame,
    target: OfflineRecommendationTarget,
    recommendation_type: RecommendationType,
    *,
    limit: int,
) -> list[OfflineMarketAlternative]:
    best_by_vehicle: dict[tuple[str, str], tuple[float, pd.Series]] = {}
    for _, row in frame.iterrows():
        identity = (normalize_name(row["brand"]), normalize_name(row["series"]))
        if identity == (normalize_name(target.brand), normalize_name(target.series)):
            continue
        score = _score_row(row, target, recommendation_type)
        current = best_by_vehicle.get(identity)
        if current is None or score > current[0]:
            best_by_vehicle[identity] = (score, row)

    ranked = sorted(best_by_vehicle.values(), key=lambda item: item[0], reverse=True)[:limit]
    alternatives: list[OfflineMarketAlternative] = []
    for score, row in ranked:
        segment = str(row["_market_segment"])
        segment_label = get_segment_label(segment) or segment
        package = str(row["package"]) if pd.notna(row["package"]) else None
        alternatives.append(
            OfflineMarketAlternative(
                reference_id=int(row["reference_id"]),
                title=_title(row),
                brand=str(row["brand"]),
                series=str(row["series"]),
                package=package,
                price=int(row["price"]),
                year=int(row["year"]),
                km=int(row["km"]),
                damage_level=int(row["damage_level"]),
                source_confidence=str(row["source_confidence"]),
                recommendation_type=recommendation_type,
                segment=segment,
                segment_label=segment_label,
                price_delta=int(row["price"]) - target.price,
                score=score,
                reason=_reason(row, target, recommendation_type, segment_label),
            )
        )
    return alternatives


def find_offline_market_alternatives(
    path: Path,
    target: OfflineRecommendationTarget,
    *,
    limit_per_group: int = 3,
) -> OfflineMarketRecommendations:
    """Recommend same-segment values and a nearby upper-segment step-up."""
    target_segment = get_segment(target.brand, target.series)
    target_label = get_segment_label(target_segment)
    if target_segment is None or target.price <= 0:
        return OfflineMarketRecommendations(None, None, None, 0, ())

    frame = load_segmented_reference_market(str(path.resolve()))
    reliable = frame.loc[
        frame["source_confidence"].isin(["Yüksek", "Orta"])
        & frame["price"].gt(0)
        & frame["km"].between(0, 2_000_000)
        & frame["damage_level"].le(max(target.damage_level, 1))
    ].copy()
    vehicle_counts = reliable.groupby(["brand", "series"])["reference_id"].transform("count")
    reliable = reliable.loc[vehicle_counts.ge(3)].copy()
    same_segment = reliable.loc[reliable["_market_segment"].eq(target_segment)].copy()
    near_generation = same_segment.loc[
        same_segment["year"].between(target.year - 3, target.year + 5)
    ]
    segment_scope = near_generation if len(near_generation) >= 3 else same_segment
    segment_median = (
        int(round(segment_scope["price"].median() / 1_000) * 1_000)
        if not segment_scope.empty
        else None
    )

    reasonable_km_ceiling = max(int(target.km * 1.75), target.km + 80_000, 100_000)
    material_improvement = (
        segment_scope["year"].gt(target.year)
        | segment_scope["km"].lt(max(0, target.km - 10_000))
        | segment_scope["damage_level"].lt(target.damage_level)
    )

    same_budget = segment_scope.loc[
        segment_scope["price"].between(target.price * 0.85, target.price * 1.10)
        & segment_scope["year"].ge(target.year - 2)
        & segment_scope["km"].le(reasonable_km_ceiling)
        & material_improvement
    ]
    cheaper = segment_scope.loc[
        segment_scope["price"].between(target.price * 0.55, target.price * 0.94)
        & segment_scope["year"].ge(target.year - 3)
        & segment_scope["km"].le(reasonable_km_ceiling)
    ]

    alternatives: list[OfflineMarketAlternative] = []
    alternatives.extend(
        _top_per_vehicle(
            same_budget,
            target,
            "same_budget_better",
            limit=limit_per_group,
        )
    )
    alternatives.extend(
        _top_per_vehicle(
            cheaper,
            target,
            "cheaper_same_segment",
            limit=limit_per_group,
        )
    )

    upper_segment = get_upper_segment(target_segment)
    if upper_segment:
        upgrade_scope = reliable.loc[
            reliable["_market_segment"].eq(upper_segment)
            & reliable["price"].between(target.price * 0.95, target.price * 1.30)
            & reliable["year"].between(target.year - 4, target.year + 5)
            & reliable["km"].le(reasonable_km_ceiling)
        ]
        alternatives.extend(
            _top_per_vehicle(
                upgrade_scope,
                target,
                "upper_segment_upgrade",
                limit=limit_per_group,
            )
        )

    return OfflineMarketRecommendations(
        target_segment=target_segment,
        target_segment_label=target_label,
        segment_median_price=segment_median,
        segment_listing_count=len(segment_scope),
        alternatives=tuple(alternatives),
    )
