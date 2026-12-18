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

from kazikmi.config import NEON_MARKET_FILE
from kazikmi.ml.vehicle_catalog import (
    UNSPECIFIED_VARIANT,
    normalize_vehicle_catalog_entry,
    normalize_vehicle_brand,
    normalize_vehicle_series_query,
    split_vehicle_package,
)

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
    variant: str | None = None
    fuel_type: str | None = None
    transmission: str | None = None
    damage_level: int = 0


@dataclass(frozen=True)
class ReferenceOptions:
    brands: tuple[str, ...]
    series: tuple[str, ...]
    variants: tuple[str, ...]
    packages: tuple[str, ...]
    years: tuple[int, ...]
    fuel_types: tuple[str, ...]
    transmissions: tuple[str, ...]
    selected_brand: str | None = None
    selected_series: str | None = None
    selected_variant: str | None = None
    selected_package: str | None = None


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
    matched_variant: str | None
    matched_package: str | None
    pool_size: int
    reference_period: str
    source_reliability: float
    km_adjustment_pct_per_10k: float
    filters_used: tuple[str, ...]
    data_origins: tuple[str, ...]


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


def _file_signature(path: Path) -> tuple[int, int] | None:
    if not path.is_file():
        return None
    stat = path.stat()
    return stat.st_mtime_ns, stat.st_size


def _display_brand(value):
    if isinstance(value, str) and value.isupper() and value not in {
        "BMW", "MG", "BYD", "DS", "MINI", "GMC", "KIA", "TOGG", "DODGE RAM"
    }:
        return value.replace("İ", "I").title()
    return value


def _display_series(value):
    if not isinstance(value, str) or not value.isupper():
        return value
    if value.endswith((" SERİSİ", " SERISI")):
        return value.rsplit(" ", 1)[0] + " Serisi"
    if len(value) >= 4 and value.isalpha():
        return value.replace("İ", "I").title()
    return value


def pipeline_reference_path(path: Path) -> Path:
    """Return the pipeline artifact colocated with the imported reference file."""
    return path.with_name("pipeline_reference.csv.gz")


def reference_market_version(
    path_text: str,
) -> tuple[tuple[int, int], tuple[int, int] | None]:
    """Return a cache key that changes when either reference artifact changes."""
    path = Path(path_text)
    primary_signature = _file_signature(path)
    if primary_signature is None:
        if path.name == NEON_MARKET_FILE:
            raise ReferenceMarketUnavailableError("Neon ilanları henüz yüklenmedi. Tekrar deneyin.")
        raise ReferenceMarketUnavailableError(
            "Çevrimdışı referans veri hazır değil. Önce içe aktarma komutunu çalıştırın."
        )
    if path.name == NEON_MARKET_FILE:
        return primary_signature, None
    return primary_signature, _file_signature(pipeline_reference_path(path))


@lru_cache(maxsize=8)
def _load_reference_market_cached(
    path_text: str,
    primary_signature: tuple[int, int],
    sidecar_signature: tuple[int, int] | None,
) -> pd.DataFrame:
    path = Path(path_text)
    neon = path.name == NEON_MARKET_FILE
    frame = pd.read_csv(path, compression="infer", low_memory=False,
                        dtype={"variant": "str", "series": "str", "package": "str"} if neon else None)
    if neon:
        if "data_origin" not in frame or not frame["data_origin"].fillna("").eq("neon").all():
            raise ReferenceMarketUnavailableError("Neon verisi doğrulanamadı.")
        frame["brand"] = frame["brand"].map(_display_brand)
        frame["series"] = frame["series"].map(_display_series)
        frame["variant"] = frame["variant"].fillna(UNSPECIFIED_VARIANT).str.replace(r"^(\d{3})I$", r"\1i", regex=True)
        frame["package"] = frame["package"].replace({"SPORT LINE": "Sport Line"})
    if "data_origin" not in frame.columns:
        frame["data_origin"] = "imported_reference"
    else:
        frame["data_origin"] = frame["data_origin"].fillna("imported_reference")
    sidecar = pipeline_reference_path(path)
    if sidecar_signature is not None:
        pipeline_frame = pd.read_csv(sidecar, compression="infer", low_memory=False)
        frame = pd.concat([frame, pipeline_frame], ignore_index=True, sort=False)
        frame = frame.drop_duplicates(subset=["reference_id"], keep="last")
    missing = sorted(REQUIRED_COLUMNS - set(frame.columns))
    if missing:
        raise ReferenceMarketUnavailableError(
            f"Referans veri şeması geçersiz; eksik sütunlar: {', '.join(missing)}"
        )
    if len(frame) < 3:
        raise ReferenceMarketUnavailableError("Referans veri en az üç kayıt içermelidir.")

    frame["brand"] = frame["brand"].map(normalize_vehicle_brand)
    if neon:
        frame["_variant"] = frame["variant"]
        frame["_trim"] = frame["package"]
    else:
        explicit_variants = (
            frame["variant"] if "variant" in frame.columns else [None] * len(frame)
        )
        catalog_entries = [
            normalize_vehicle_catalog_entry(
                brand,
                series,
                package,
                variant=variant,
            )
            for brand, series, package, variant in zip(
                frame["brand"],
                frame["series"],
                frame["package"],
                explicit_variants,
                strict=True,
            )
        ]
        valid_catalog_rows = [entry is not None for entry in catalog_entries]
        frame = frame.loc[valid_catalog_rows].copy()
        valid_entries = [entry for entry in catalog_entries if entry is not None]
        frame["series"] = [entry.series for entry in valid_entries]
        frame["_variant"] = [entry.variant for entry in valid_entries]
        frame["_trim"] = [entry.package for entry in valid_entries]
    for column in ["brand", "series", "package", "fuel_type", "transmission"]:
        frame[f"_{column}_norm"] = frame[column].map(normalize_name)
    # Merge "DS 3" and "DS3" (also i 20 and i20) within the same brand.
    compact = frame["_series_norm"].str.replace(" ", "", regex=False)
    frame["_series_norm"] = frame.groupby([frame["_brand_norm"], compact], sort=False)["_series_norm"].transform("first")
    # Prefer the catalog spelling when sources use different capitalization.
    for label, keys in (("brand", ["_brand_norm"]), ("series", ["_brand_norm", "_series_norm"])):
        frame[label] = frame.groupby(keys, sort=False)[label].transform("first")
    frame["_variant_norm"] = frame["_variant"].map(normalize_name)
    frame["_trim_norm"] = frame["_trim"].map(normalize_name)
    for column in ["reference_id", "year", "km", "damage_level", "price"]:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame.dropna(subset=["reference_id", "brand", "year", "km", "price"])
    if not neon:
        frame = frame.dropna(subset=["series"])
    if "series_unknown" in frame:
        unknown = frame["series_unknown"].eq(True) | frame["series"].str.match(r"^\d[.,]\d(?: |$)")
        # These rows count toward brand medians only, never model estimates.
        frame.loc[unknown, ["series", "_series_norm"]] = pd.NA
    return frame


def load_reference_market(path_text: str) -> pd.DataFrame:
    """Load imported data plus a freshness-aware trusted-pipeline sidecar."""
    path = Path(path_text)
    primary_signature, sidecar_signature = reference_market_version(path_text)
    return _load_reference_market_cached(
        str(path), primary_signature, sidecar_signature
    )


load_reference_market.cache_clear = _load_reference_market_cached.cache_clear  # type: ignore[attr-defined]


def _exact_label(query: str, labels: list[str]) -> str | None:
    """Resolve spelling/case normalization but never accept a different catalog value."""
    normalized_to_label = {normalize_name(label): label for label in labels if normalize_name(label)}
    return normalized_to_label.get(normalize_name(query))


def _closest_labels(query: str, labels: list[str], *, limit: int = 5) -> list[str]:
    normalized_to_label = {normalize_name(label): label for label in labels if normalize_name(label)}
    matches = process.extract(
        normalize_name(query),
        normalized_to_label.keys(),
        scorer=fuzz.WRatio,
        limit=limit,
    )
    return [normalized_to_label[item[0]] for item in matches]


def _eligible_labels(series: pd.Series, *, minimum: int) -> tuple[str, ...]:
    labels = series.dropna().astype(str)
    if labels.empty:
        return ()
    normalized = labels.map(normalize_name)
    counts = normalized.value_counts()
    eligible = set(counts[counts >= minimum].index.tolist())
    # Imported and observed sources can spell the same label with different
    # casing. Keep the first catalog spelling while counting them together.
    canonical: dict[str, str] = {}
    for label, normalized_label in zip(labels, normalized, strict=True):
        if normalized_label in eligible:
            canonical.setdefault(normalized_label, label)
    return tuple(sorted(canonical.values(), key=normalize_name))


def get_reference_options(
    path: Path,
    *,
    brand: str | None = None,
    series: str | None = None,
    variant: str | None = None,
    package: str | None = None,
    year: int | None = None,
    fuel_type: str | None = None,
    minimum_group_size: int = 3,
) -> ReferenceOptions:
    """Return dependent combobox values and reject non-catalog selections."""
    frame = load_reference_market(str(path.resolve()))
    # Catalog availability and minimum sample size for valuation are separate.
    if path.name == NEON_MARKET_FILE:
        minimum_group_size = 1
    brands = _eligible_labels(frame["brand"], minimum=minimum_group_size)
    if brand is None:
        return ReferenceOptions(
            brands=brands,
            series=(),
            variants=(),
            packages=(),
            years=(),
            fuel_types=(),
            transmissions=(),
        )

    brand_query = normalize_vehicle_brand(brand) or brand
    selected_brand = _exact_label(brand_query, list(brands))
    if selected_brand is None:
        suggestions = ", ".join(_closest_labels(brand, list(brands)))
        raise ReferenceVehicleNotFoundError(
            f"'{brand}' marka seçeneklerinde yok"
            + (f". Yakın seçenekler: {suggestions}" if suggestions else "")
        )
    scoped = frame.loc[frame["_brand_norm"].eq(normalize_name(selected_brand))]
    catalog_minimum = 1 if normalize_name(selected_brand) == "maserati" else minimum_group_size
    series_options = _eligible_labels(scoped["series"], minimum=catalog_minimum)
    if series is None:
        return ReferenceOptions(
            brands=brands,
            series=series_options,
            variants=(),
            packages=(),
            years=(),
            fuel_types=(),
            transmissions=(),
            selected_brand=selected_brand,
        )

    series_query = series if path.name == NEON_MARKET_FILE else normalize_vehicle_series_query(selected_brand, series) or series
    selected_series = _exact_label(series_query, list(series_options))
    if selected_series is None:
        suggestions = ", ".join(_closest_labels(series, list(series_options)))
        raise ReferenceVehicleNotFoundError(
            f"'{selected_brand}' için '{series}' seri seçeneklerinde yok"
            + (f". Yakın seçenekler: {suggestions}" if suggestions else "")
        )
    scoped = scoped.loc[scoped["_series_norm"].eq(normalize_name(selected_series))]
    variant_options = _eligible_labels(scoped["_variant"], minimum=catalog_minimum)
    selected_variant: str | None = None
    selected_package: str | None = None
    legacy_package = bool(package and not variant)
    if variant:
        selected_variant = _exact_label(variant, list(variant_options))
        if selected_variant is None:
            suggestions = ", ".join(_closest_labels(variant, list(variant_options)))
            raise ReferenceVehicleNotFoundError(
                f"'{selected_series}' için '{variant}' motor/model seçeneklerinde yok"
                + (f". Yakın seçenekler: {suggestions}" if suggestions else "")
            )
        scoped = scoped.loc[
            scoped["_variant_norm"].eq(normalize_name(selected_variant))
        ]

    package_column = "package" if legacy_package else "_trim"
    package_norm_column = "_package_norm" if legacy_package else "_trim_norm"
    package_options = (
        _eligible_labels(scoped[package_column], minimum=catalog_minimum)
        if variant or legacy_package
        else ()
    )
    if package:
        selected_package = _exact_label(package, list(package_options))
        if selected_package is None:
            suggestions = ", ".join(_closest_labels(package, list(package_options)))
            raise ReferenceVehicleNotFoundError(
                f"'{selected_variant or selected_series}' için '{package}' paket seçeneklerinde yok"
                + (f". Yakın seçenekler: {suggestions}" if suggestions else "")
            )
        scoped = scoped.loc[
            scoped[package_norm_column].eq(normalize_name(selected_package))
        ]

    years = tuple(sorted(scoped["year"].dropna().astype(int).unique().tolist(), reverse=True))
    if year is not None:
        scoped = scoped.loc[scoped["year"].eq(year)]
    fuels = _eligible_labels(scoped["fuel_type"], minimum=minimum_group_size)
    if fuel_type:
        scoped = scoped.loc[scoped["_fuel_type_norm"].eq(normalize_name(fuel_type))]
    return ReferenceOptions(
        brands=brands,
        series=series_options,
        variants=variant_options,
        packages=package_options,
        years=years,
        fuel_types=fuels,
        transmissions=_eligible_labels(scoped["transmission"], minimum=minimum_group_size),
        selected_brand=selected_brand,
        selected_series=selected_series,
        selected_variant=selected_variant,
        selected_package=selected_package,
    )


def validate_reference_vehicle(
    path: Path,
    target: ReferenceVehicle,
    *,
    minimum_group_size: int = 3,
) -> ReferenceVehicle:
    """Canonicalize a target only when every supplied category exists in the catalog."""
    options = get_reference_options(
        path,
        brand=target.brand,
        series=target.series,
        variant=target.variant,
        package=target.package,
        year=target.year if path.name == NEON_MARKET_FILE else None,
        fuel_type=target.fuel_type if path.name == NEON_MARKET_FILE else None,
        minimum_group_size=minimum_group_size,
    )
    if target.year not in options.years:
        nearby_years = sorted(options.years, key=lambda value: abs(value - target.year))[:5]
        raise ReferenceVehicleNotFoundError(
            f"{options.selected_brand} {options.selected_series} için "
            f"{target.year} yıl seçeneklerinde yok"
            + (
                f". Yakın seçenekler: {', '.join(map(str, nearby_years))}"
                if nearby_years
                else ""
            )
        )

    matched_fuel: str | None = None
    if target.fuel_type:
        matched_fuel = _exact_label(target.fuel_type, list(options.fuel_types))
        if matched_fuel is None:
            valid_fuels = ", ".join(options.fuel_types)
            raise ReferenceVehicleNotFoundError(
                f"'{target.fuel_type}' yakıt seçeneklerinde yok"
                + (f". Geçerli seçenekler: {valid_fuels}" if valid_fuels else "")
            )

    matched_transmission: str | None = None
    if target.transmission:
        matched_transmission = _exact_label(
            target.transmission,
            list(options.transmissions),
        )
        if matched_transmission is None:
            valid_transmissions = ", ".join(options.transmissions)
            raise ReferenceVehicleNotFoundError(
                f"'{target.transmission}' vites seçeneklerinde yok"
                + (
                    f". Geçerli seçenekler: {valid_transmissions}"
                    if valid_transmissions
                    else ""
                )
            )

    selected_variant = options.selected_variant
    selected_package = options.selected_package
    if path.name != NEON_MARKET_FILE and target.package and not target.variant and selected_package:
        legacy_levels = split_vehicle_package(selected_package)
        selected_variant = legacy_levels.variant
        selected_package = legacy_levels.package

    return ReferenceVehicle(
        brand=options.selected_brand or target.brand,
        series=options.selected_series or target.series,
        package=selected_package,
        year=target.year,
        km=target.km,
        variant=selected_variant,
        fuel_type=matched_fuel,
        transmission=matched_transmission,
        damage_level=target.damage_level,
    )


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
    target = validate_reference_vehicle(
        path,
        target,
        minimum_group_size=min_peers,
    )
    frame = load_reference_market(str(path.resolve()))

    option_minimum = 1 if path.name == NEON_MARKET_FILE else min_peers
    brand_options = list(_eligible_labels(frame["brand"], minimum=option_minimum))
    matched_brand = _exact_label(target.brand, brand_options)
    if matched_brand is None:
        suffix = ", ".join(_closest_labels(target.brand, brand_options, limit=3))
        raise ReferenceVehicleNotFoundError(
            f"'{target.brand}' marka seçeneklerinde yok"
            + (f". Yakın seçenekler: {suffix}" if suffix else "")
        )
    candidates = frame.loc[frame["_brand_norm"].eq(normalize_name(matched_brand))].copy()

    catalog_minimum = 1 if normalize_name(matched_brand) == "maserati" else option_minimum
    series_options = list(_eligible_labels(candidates["series"], minimum=catalog_minimum))
    matched_series = _exact_label(target.series, series_options)
    if matched_series is None:
        examples = ", ".join(_closest_labels(target.series, series_options))
        raise ReferenceVehicleNotFoundError(
            f"'{matched_brand}' için '{target.series}' seri seçeneklerinde yok"
            + (f". Yakın seçenekler: {examples}" if examples else "")
        )
    candidates = candidates.loc[
        candidates["_series_norm"].eq(normalize_name(matched_series))
    ].copy()
    series_candidates = candidates.copy()
    filters_used = ["marka", "seri"]

    matched_variant: str | None = None
    if target.variant:
        variant_options = list(
            _eligible_labels(candidates["_variant"], minimum=catalog_minimum)
        )
        variant_match = _exact_label(target.variant, variant_options)
        if variant_match is None:
            suggestions = ", ".join(_closest_labels(target.variant, variant_options))
            raise ReferenceVehicleNotFoundError(
                f"'{matched_series}' için '{target.variant}' motor/model seçeneklerinde yok"
                + (f". Yakın seçenekler: {suggestions}" if suggestions else "")
            )
        candidates = candidates.loc[
            candidates["_variant_norm"].eq(normalize_name(variant_match))
        ]
        matched_variant = variant_match
        filters_used.append("motor/model")

    matched_package: str | None = None
    if target.package:
        package_options = list(
            _eligible_labels(candidates["_trim"], minimum=catalog_minimum)
        )
        package_match = _exact_label(target.package, package_options)
        if package_match is None:
            suggestions = ", ".join(_closest_labels(target.package, package_options))
            raise ReferenceVehicleNotFoundError(
                f"'{matched_series}' için '{target.package}' paket seçeneklerinde yok"
                + (f". Yakın seçenekler: {suggestions}" if suggestions else "")
            )
        candidates = candidates.loc[
            candidates["_trim_norm"].eq(normalize_name(package_match))
        ]
        matched_package = package_match
        filters_used.append("paket")

    available_years = sorted(candidates["year"].dropna().astype(int).unique().tolist())
    if target.year not in available_years:
        nearby_years = sorted(available_years, key=lambda value: abs(value - target.year))[:5]
        raise ReferenceVehicleNotFoundError(
            f"{matched_brand} {matched_series} için {target.year} yıl seçeneklerinde yok"
            + (
                f". Yakın seçenekler: {', '.join(map(str, nearby_years))}"
                if nearby_years
                else ""
            )
        )

    if target.fuel_type:
        fuel_options = list(_eligible_labels(candidates["fuel_type"], minimum=option_minimum))
        matched_fuel = _exact_label(target.fuel_type, fuel_options)
        if matched_fuel is None:
            options = ", ".join(fuel_options)
            raise ReferenceVehicleNotFoundError(
                f"'{target.fuel_type}' yakıt seçeneklerinde yok"
                + (f". Geçerli seçenekler: {options}" if options else "")
            )
        candidates = candidates.loc[
            candidates["_fuel_type_norm"].eq(normalize_name(matched_fuel))
        ]
        filters_used.append("yakıt")

    if target.transmission:
        transmission_options = list(
            _eligible_labels(candidates["transmission"], minimum=option_minimum)
        )
        matched_transmission = _exact_label(target.transmission, transmission_options)
        if matched_transmission is None:
            options = ", ".join(transmission_options)
            raise ReferenceVehicleNotFoundError(
                f"'{target.transmission}' vites seçeneklerinde yok"
                + (f". Geçerli seçenekler: {options}" if options else "")
            )
        candidates = candidates.loc[
            candidates["_transmission_norm"].eq(normalize_name(matched_transmission))
        ]
        filters_used.append("vites")

    # Estimate the km curve on a broader but still vehicle-specific scope so a
    # sparse nearest-neighbour set cannot produce an unstable adjustment.
    slope_candidates = series_candidates
    if matched_variant:
        variant_scope = slope_candidates.loc[
            slope_candidates["_variant_norm"].eq(normalize_name(matched_variant))
        ]
        if len(variant_scope) >= 30:
            slope_candidates = variant_scope
    if matched_package:
        package_scope = slope_candidates.loc[
            slope_candidates["_trim_norm"].eq(normalize_name(matched_package))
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
        if path.name == NEON_MARKET_FILE and row["_variant"] != UNSPECIFIED_VARIANT:
            title_parts.append(str(row["_variant"]))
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
    origins = sorted(selected["data_origin"].dropna().astype(str).unique().tolist())
    reliability = selected["source_confidence"].map(CONFIDENCE_WEIGHT).fillna(0.45).mean()
    return ReferenceMatch(
        peers=tuple(peers),
        matched_brand=matched_brand,
        matched_series=matched_series,
        matched_variant=matched_variant,
        matched_package=matched_package,
        pool_size=len(candidates),
        reference_period=periods[0] if len(periods) == 1 else "karma",
        source_reliability=round(float(reliability), 3),
        km_adjustment_pct_per_10k=round((exp(km_slope) - 1) * 100, 2),
        filters_used=tuple(filters_used),
        data_origins=tuple(origins),
    )
