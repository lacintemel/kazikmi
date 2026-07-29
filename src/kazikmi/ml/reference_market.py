"""Select transparent comparables from the imported offline reference market."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from math import exp, log
from pathlib import Path

import numpy as np
import pandas as pd
from rapidfuzz import fuzz, process
from sklearn.linear_model import HuberRegressor

REQUIRED_COLUMNS = {
    "reference_id",
    "brand",
    "series",
    "package",
    "year",
    "km",
    "transmission",
    "fuel_type",
    "damage_level",
    "price",
    "source_confidence",
    "reference_period",
}
CONFIDENCE_WEIGHT = {"Yüksek": 1.0, "Orta": 0.75, "Düşük": 0.45}


class ReferenceMarketUnavailableError(RuntimeError):
    """Raised when the local reference artifact has not been generated."""


class ReferenceVehicleNotFoundError(ValueError):
    """Raised when no sufficiently similar vehicle group exists."""


@dataclass(frozen=True)
class ReferenceVehicle:
    brand: str
    series: str
    package: str | None
    year: int
    km: int
    fuel_type: str | None = None
    transmission: str | None = None
    damage_level: int = 0


@dataclass(frozen=True)
class ReferencePeer:
    reference_id: int
    title: str
    price: int
    km_adjusted_price: int
    year: int
    km: int
    damage_level: int
    similarity: float
    source_confidence: str


@dataclass(frozen=True)
class ReferenceMatch:
    peers: tuple[ReferencePeer, ...]
    matched_brand: str
    matched_series: str
    matched_package: str | None
    pool_size: int
    reference_period: str
    source_reliability: float
    km_adjustment_pct_per_10k: float
    filters_used: tuple[str, ...]


def normalize_name(value: object) -> str:
    """Normalize Turkish labels for safe local matching."""
    if value is None or pd.isna(value):
        return ""
    value = str(value)
    if not value:
        return ""
    value = value.replace("ı", "i").replace("İ", "I")
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_like = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(ascii_like.casefold().split())


@lru_cache(maxsize=4)
def load_reference_market(path_text: str) -> pd.DataFrame:
    """Load and normalize one immutable local artifact per process."""
    path = Path(path_text)
    if not path.is_file():
        raise ReferenceMarketUnavailableError(
            "Çevrimdışı referans veri hazır değil. Önce içe aktarma komutunu çalıştırın."
        )
    frame = pd.read_csv(path, compression="infer", low_memory=False)
    missing = sorted(REQUIRED_COLUMNS - set(frame.columns))
    if missing:
        raise ReferenceMarketUnavailableError(
            f"Referans veri şeması geçersiz; eksik sütunlar: {', '.join(missing)}"
        )
    if len(frame) < 3:
        raise ReferenceMarketUnavailableError("Referans veri en az üç kayıt içermelidir.")

    for column in ["brand", "series", "package", "fuel_type", "transmission"]:
        frame[f"_{column}_norm"] = frame[column].map(normalize_name)
    for column in ["reference_id", "year", "km", "damage_level", "price"]:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame.dropna(subset=["reference_id", "brand", "series", "year", "km", "price"])
    return frame


def _best_label(query: str, labels: list[str], *, cutoff: float) -> str | None:
    normalized_to_label = {normalize_name(label): label for label in labels if normalize_name(label)}
    normalized_query = normalize_name(query)
    if normalized_query in normalized_to_label:
        return normalized_to_label[normalized_query]
    result = process.extractOne(
        normalized_query,
        normalized_to_label.keys(),
        scorer=fuzz.WRatio,
        score_cutoff=cutoff,
    )
    return normalized_to_label[result[0]] if result else None


def _filter_when_populated(
    frame: pd.DataFrame,
    mask: pd.Series,
    *,
    minimum: int,
) -> tuple[pd.DataFrame, bool]:
    filtered = frame.loc[mask]
    return (filtered, True) if len(filtered) >= minimum else (frame, False)


def _compatible_fuel(value: str) -> set[str]:
    normalized = normalize_name(value)
    aliases = {normalized}
    if normalized == "lpg":
        aliases.add("lpg & benzin")
    return aliases


def _compatible_transmission(value: str) -> set[str]:
    normalized = normalize_name(value)
    aliases = {normalized}
    if normalized == "manuel":
        aliases.add("duz")
    return aliases


def _estimate_km_slope(frame: pd.DataFrame, target_year: int) -> float:
    """Estimate robust log-price change per 10,000 km while controlling for year."""
    usable = frame.loc[
        frame["km"].between(0, 2_000_000)
        & frame["price"].gt(0)
        & frame["year"].sub(target_year).abs().le(4)
    ].copy()
    if len(usable) < 30:
        usable = frame.loc[
            frame["km"].between(0, 2_000_000)
            & frame["price"].gt(0)
            & frame["year"].sub(target_year).abs().le(8)
        ].copy()
    if len(usable) < 20 or usable["km"].quantile(0.8) - usable["km"].quantile(0.2) < 40_000:
        return 0.0

    features = np.column_stack(
        [usable["km"].to_numpy(dtype=float) / 10_000, usable["year"] - target_year]
    )
    target = np.log(usable["price"].to_numpy(dtype=float))
    try:
        model = HuberRegressor(epsilon=1.35, max_iter=500).fit(features, target)
    except ValueError:
        return 0.0

    # A positive or implausibly steep relationship is not applied. The lower
    # guardrail limits adjustment to at most 5% per 10,000 km.
    return float(np.clip(model.coef_[0], log(0.95), 0.0))


def _km_adjusted_price(price: int, peer_km: int, target_km: int, slope: float) -> int:
    delta_10k = (target_km - peer_km) / 10_000
    factor = float(np.clip(exp(slope * delta_10k), 0.70, 1.30))
    return max(1_000, int(round(price * factor / 1_000) * 1_000))


def find_reference_peers(
    path: Path,
    target: ReferenceVehicle,
    *,
    min_peers: int = 3,
    max_peers: int = 15,
) -> ReferenceMatch:
    """Return the closest rows without making any network request."""
    frame = load_reference_market(str(path.resolve()))

    matched_brand = _best_label(target.brand, frame["brand"].dropna().unique().tolist(), cutoff=85)
    if matched_brand is None:
        suggestions = process.extract(
            normalize_name(target.brand),
            frame["_brand_norm"].dropna().unique().tolist(),
            scorer=fuzz.WRatio,
            limit=3,
        )
        suffix = ", ".join(item[0] for item in suggestions)
        raise ReferenceVehicleNotFoundError(
            f"'{target.brand}' markası referans veride bulunamadı"
            + (f". Yakın değerler: {suffix}" if suffix else "")
        )
    candidates = frame.loc[frame["_brand_norm"].eq(normalize_name(matched_brand))].copy()

    matched_series = _best_label(
        target.series,
        candidates["series"].dropna().unique().tolist(),
        cutoff=72,
    )
    if matched_series is None:
        examples = ", ".join(
            candidates["series"].value_counts().head(5).index.astype(str).tolist()
        )
        raise ReferenceVehicleNotFoundError(
            f"'{matched_brand}' için '{target.series}' serisi bulunamadı. Örnekler: {examples}"
        )
    candidates = candidates.loc[
        candidates["_series_norm"].eq(normalize_name(matched_series))
    ].copy()
    series_candidates = candidates.copy()
    filters_used = ["marka", "seri"]

    matched_package: str | None = None
    if target.package:
        package_labels = candidates["package"].dropna().unique().tolist()
        package_match = _best_label(target.package, package_labels, cutoff=68)
        if package_match:
            narrowed, used = _filter_when_populated(
                candidates,
                candidates["_package_norm"].eq(normalize_name(package_match)),
                minimum=min_peers,
            )
            if used:
                candidates = narrowed
                matched_package = package_match
                filters_used.append("paket")

    if target.fuel_type:
        aliases = _compatible_fuel(target.fuel_type)
        candidates, used = _filter_when_populated(
            candidates,
            candidates["_fuel_type_norm"].isin(aliases),
            minimum=min_peers,
        )
        if used:
            filters_used.append("yakıt")

    if target.transmission:
        aliases = _compatible_transmission(target.transmission)
        candidates, used = _filter_when_populated(
            candidates,
            candidates["_transmission_norm"].isin(aliases),
            minimum=min_peers,
        )
        if used:
            filters_used.append("vites")

    # Estimate the km curve on a broader but still vehicle-specific scope so a
    # sparse nearest-neighbour set cannot produce an unstable adjustment.
    slope_candidates = series_candidates
    if matched_package:
        package_scope = slope_candidates.loc[
            slope_candidates["_package_norm"].eq(normalize_name(matched_package))
        ]
        if len(package_scope) >= 30:
            slope_candidates = package_scope
    if target.fuel_type:
        fuel_scope = slope_candidates.loc[
            slope_candidates["_fuel_type_norm"].isin(_compatible_fuel(target.fuel_type))
        ]
        if len(fuel_scope) >= 30:
            slope_candidates = fuel_scope
    if target.transmission:
        transmission_scope = slope_candidates.loc[
            slope_candidates["_transmission_norm"].isin(
                _compatible_transmission(target.transmission)
            )
        ]
        if len(transmission_scope) >= 30:
            slope_candidates = transmission_scope
    km_slope = _estimate_km_slope(slope_candidates, target.year)

    reliable = candidates["source_confidence"].isin(["Yüksek", "Orta"])
    candidates, reliability_filter_used = _filter_when_populated(
        candidates,
        reliable,
        minimum=min_peers,
    )
    if reliability_filter_used:
        filters_used.append("yüksek/orta kaynak güveni")

    for year_window in (2, 4, 7, 15):
        narrowed = candidates.loc[candidates["year"].sub(target.year).abs().le(year_window)]
        if len(narrowed) >= min_peers:
            candidates = narrowed
            filters_used.append(f"±{year_window} yıl")
            break

    if len(candidates) < min_peers:
        raise ReferenceVehicleNotFoundError(
            f"{matched_brand} {matched_series} için en az {min_peers} güvenli emsal bulunamadı"
        )

    year_score = (1 - candidates["year"].sub(target.year).abs() / 8).clip(lower=0)
    km_score = (1 - candidates["km"].sub(target.km).abs() / 250_000).clip(lower=0)
    damage_score = (
        1 - candidates["damage_level"].sub(target.damage_level).abs() / 4
    ).clip(lower=0)
    source_score = candidates["source_confidence"].map(CONFIDENCE_WEIGHT).fillna(0.45)
    candidates["_source_score"] = source_score
    candidates["_similarity"] = (
        0.40 * year_score + 0.35 * km_score + 0.15 * damage_score + 0.10 * source_score
    )
    selected = candidates.sort_values(
        ["_similarity", "_source_score", "reference_id"],
        ascending=[False, False, True],
    ).head(max_peers)

    peers: list[ReferencePeer] = []
    for _, row in selected.iterrows():
        title_parts = [str(row["brand"]), str(row["series"])]
        if pd.notna(row["package"]) and str(row["package"]).strip():
            title_parts.append(str(row["package"]))
        peers.append(
            ReferencePeer(
                reference_id=int(row["reference_id"]),
                title=" ".join(title_parts),
                price=int(row["price"]),
                km_adjusted_price=_km_adjusted_price(
                    int(row["price"]), int(row["km"]), target.km, km_slope
                ),
                year=int(row["year"]),
                km=int(row["km"]),
                damage_level=int(row["damage_level"]),
                similarity=round(float(row["_similarity"]), 3),
                source_confidence=str(row["source_confidence"]),
            )
        )

    periods = selected["reference_period"].dropna().astype(str).unique().tolist()
    reliability = selected["source_confidence"].map(CONFIDENCE_WEIGHT).fillna(0.45).mean()
    return ReferenceMatch(
        peers=tuple(peers),
        matched_brand=matched_brand,
        matched_series=matched_series,
        matched_package=matched_package,
        pool_size=len(candidates),
        reference_period=periods[0] if len(periods) == 1 else "karma",
        source_reliability=round(float(reliability), 3),
        km_adjustment_pct_per_10k=round((exp(km_slope) - 1) * 100, 2),
        filters_used=tuple(filters_used),
    )
