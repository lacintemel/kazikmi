"""
Quartile-based market data filtering.

Background crawls collect both useful market observations and bad training examples:
inflated anchor prices, bait listings, damaged cars priced far below their segment, and
occasionally parser mistakes. This module turns raw scraped rows into the "ground truth"
market baseline used by downstream median calculations and ML training.

Important product decision:
The project requirement is to keep only the realistic middle 50% of prices. That means
we keep prices between Q1 and Q3 for comparable peer groups. This differs from the
classic Tukey 1.5 * IQR outlier fence, which keeps many more observations.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import structlog

logger = structlog.get_logger()


@dataclass(frozen=True)
class IQRFilterConfig:
    """
    Configuration for the market-baseline cleaner.

    The default grouping targets used cars. For other categories, pass category-specific
    comparable columns, e.g. ("brand", "cpu", "ram_gb", "storage_gb") for laptops.
    """

    price_column: str = "price"
    url_column: str = "url"
    primary_group_columns: tuple[str, ...] = (
        "brand_id",
        "model_id",
        "year",
        "fuel_type",
        "transmission",
    )
    fallback_group_columns: tuple[str, ...] = ("brand_id", "model_id")
    fallback_group_levels: tuple[tuple[str, ...], ...] = (
        ("category", "brand_id"),
        ("category",),
    )
    dedupe_column: str | None = "external_id"
    critical_columns: tuple[str, ...] = ("url",)
    near_duplicate_columns: tuple[str, ...] = (
        "raw_title",
        "title",
        "price",
        "city",
        "year",
        "km",
        "brand_id",
        "model_id",
    )
    numeric_columns: tuple[str, ...] = (
        "year",
        "km",
        "mileage",
        "engine_cc",
        "engine_hp",
        "horsepower",
        "square_meters",
        "room_count",
        "building_age",
        "floor",
        "ram_gb",
        "storage_gb",
        "cpu_score",
        "gpu_score",
        "screen_size",
    )
    lower_quantile: float = 0.25
    upper_quantile: float = 0.75
    minimum_group_size: int = 8
    keep_middle_50: bool = True
    keep_boundary_prices: bool = True

    def __post_init__(self) -> None:
        if not 0 <= self.lower_quantile < self.upper_quantile <= 1:
            raise ValueError("Quantiles must satisfy 0 <= lower < upper <= 1.")
        if self.minimum_group_size < 1:
            raise ValueError("minimum_group_size must be at least 1.")


@dataclass(frozen=True)
class MarketCleaningReport:
    """Human-readable summary of what the cleaner removed."""

    rows_in: int
    missing_critical_rows_removed: int
    duplicate_rows_removed: int
    near_duplicate_rows_removed: int
    missing_price_rows_removed: int
    invalid_price_rows_removed: int
    rows_after_price_validation: int
    rows_kept: int
    rows_rejected_by_iqr: int
    low_outlier_rows_removed: int
    high_outlier_rows_removed: int
    group_columns_used: tuple[str, ...]
    fallback_rows: int
    reason_counts: dict[str, int]

    @property
    def rejection_rate(self) -> float:
        """Share of valid, de-duplicated rows rejected by the quartile filter."""
        denominator = max(self.rows_after_price_validation, 1)
        return self.rows_rejected_by_iqr / denominator

    @property
    def retained_percentage(self) -> float:
        """Share of raw rows retained as trusted ground-truth market data."""
        return (self.rows_kept / self.rows_in * 100.0) if self.rows_in else 0.0

    @property
    def final_clean_rows(self) -> int:
        """Alias used by API/reporting layers."""
        return self.rows_kept

    def to_dict(self) -> dict:
        """Return a JSON-serializable report for API responses, logs, and jobs."""
        return {
            "total_raw_rows": self.rows_in,
            "dropped_missing_critical": self.missing_critical_rows_removed,
            "dropped_missing_price": self.missing_price_rows_removed,
            "dropped_invalid_price": self.invalid_price_rows_removed,
            "dropped_duplicate_url": self.duplicate_rows_removed,
            "dropped_near_duplicates": self.near_duplicate_rows_removed,
            "dropped_low_outliers": self.low_outlier_rows_removed,
            "dropped_high_outliers": self.high_outlier_rows_removed,
            "dropped_iqr_total": self.rows_rejected_by_iqr,
            "final_clean_rows": self.rows_kept,
            "retained_percentage": round(self.retained_percentage, 2),
            "group_columns_used": list(self.group_columns_used),
            "fallback_rows": self.fallback_rows,
            "reason_counts": self.reason_counts,
        }


@dataclass(frozen=True)
class CleanedMarketData:
    """Result object returned by `clean_market_data`."""

    cleaned: pd.DataFrame
    rejected: pd.DataFrame
    report: MarketCleaningReport


def clean_market_data(
    raw_data: pd.DataFrame | Iterable[dict],
    config: IQRFilterConfig | None = None,
) -> CleanedMarketData:
    """
    Clean raw scraped market data before database insertion.

    Steps:
    1. Make a defensive copy so callers can safely reuse their raw DataFrame.
    2. De-duplicate by marketplace listing id when available.
    3. Coerce prices to numeric and remove missing / non-positive prices.
    4. Compute Q1/Q3 by comparable peer group using Pandas groupby operations.
    5. Keep only the middle 50% of prices for each group.

    Args:
        raw_data: Raw listings as a DataFrame or iterable of dictionaries.
        config: Optional category-specific filter configuration.

    Returns:
        CleanedMarketData with database-ready rows, rejected rows, and a report.
    """

    config = config or IQRFilterConfig()
    df = _standardize_column_names(_to_dataframe(raw_data))
    rows_in = len(df)

    if df.empty:
        report = _build_report(rows_in=0)
        return CleanedMarketData(cleaned=df.copy(), rejected=df.copy(), report=report)

    _require_columns(df, [config.price_column])

    rejected_parts: list[pd.DataFrame] = []

    prepared = _coerce_numeric_columns(df, config.numeric_columns)
    prepared, critical_rejects = _drop_missing_critical(prepared, config.critical_columns)
    rejected_parts.append(critical_rejects)

    deduped, duplicate_rejects = _deduplicate(
        prepared,
        url_column=config.url_column,
        fallback_column=config.dedupe_column,
    )
    rejected_parts.append(duplicate_rejects)

    near_deduped, near_duplicate_rejects = _drop_near_duplicates(
        deduped,
        config.near_duplicate_columns,
    )
    rejected_parts.append(near_duplicate_rejects)

    priced, price_rejects = _validate_prices(near_deduped, config.price_column)
    rejected_parts.append(price_rejects)

    if priced.empty:
        rejected = _concat_rejections(rejected_parts)
        report = _build_report(
            rows_in=rows_in,
            missing_critical_rows_removed=len(critical_rejects),
            duplicate_rows_removed=len(duplicate_rejects),
            near_duplicate_rows_removed=len(near_duplicate_rejects),
            missing_price_rows_removed=_count_reason(price_rejects, "missing_price"),
            invalid_price_rows_removed=_count_reason(price_rejects, "invalid_price"),
            rows_after_price_validation=0,
            rows_kept=0,
            rejected=rejected,
        )
        return CleanedMarketData(cleaned=priced.copy(), rejected=rejected, report=report)

    primary_columns = _available_group_columns(priced, config.primary_group_columns)
    group_levels = _group_levels_for_config(priced, config)
    fallback_columns = group_levels[1] if len(group_levels) > 1 else ()
    group_columns = primary_columns or fallback_columns

    scored = _attach_quartile_bounds(
        priced,
        price_column=config.price_column,
        group_levels=group_levels,
        lower_quantile=config.lower_quantile,
        upper_quantile=config.upper_quantile,
        minimum_group_size=config.minimum_group_size,
        keep_middle_50=config.keep_middle_50,
    )

    if config.keep_boundary_prices:
        keep_mask = (
            (scored[config.price_column] >= scored["_market_q1"])
            & (scored[config.price_column] <= scored["_market_q3"])
        )
    else:
        keep_mask = (
            (scored[config.price_column] > scored["_market_q1"])
            & (scored[config.price_column] < scored["_market_q3"])
        )

    metadata_columns = [
        "_market_q1",
        "_market_q3",
        "_market_median",
        "_market_peer_count",
        "_market_filter_scope",
        "_market_group_key",
    ]
    cleaned = scored.loc[keep_mask].drop(columns=metadata_columns).reset_index(drop=True)
    iqr_rejected = scored.loc[~keep_mask].copy()
    iqr_rejected["_removal_reason"] = np.where(
        iqr_rejected[config.price_column] < iqr_rejected["_market_q1"],
        "low_outlier_below_q1",
        "high_outlier_above_q3",
    )
    rejected = _concat_rejections([*rejected_parts, iqr_rejected])

    report = _build_report(
        rows_in=rows_in,
        missing_critical_rows_removed=len(critical_rejects),
        duplicate_rows_removed=len(duplicate_rejects),
        near_duplicate_rows_removed=len(near_duplicate_rejects),
        missing_price_rows_removed=_count_reason(price_rejects, "missing_price"),
        invalid_price_rows_removed=_count_reason(price_rejects, "invalid_price"),
        rows_after_price_validation=len(priced),
        rows_kept=len(cleaned),
        rows_rejected_by_iqr=len(iqr_rejected),
        low_outlier_rows_removed=_count_reason(iqr_rejected, "low_outlier_below_q1"),
        high_outlier_rows_removed=_count_reason(iqr_rejected, "high_outlier_above_q3"),
        group_columns_used=group_columns,
        fallback_rows=int((scored["_market_filter_scope"] == "fallback").sum()),
        rejected=rejected,
    )

    logger.info(
        "market_cleaning.iqr_complete",
        rows_in=report.rows_in,
        rows_kept=report.rows_kept,
        rows_rejected=report.rows_rejected_by_iqr,
        rejection_rate=round(report.rejection_rate, 4),
        group_columns=report.group_columns_used,
        fallback_rows=report.fallback_rows,
    )

    return CleanedMarketData(cleaned=cleaned, rejected=rejected, report=report)


def clean_market_data_with_iqr(
    df: pd.DataFrame,
    price_col: str = "price",
    group_cols: list[str] | None = None,
    keep_middle_50: bool = True,
    min_group_size: int = 20,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """
    Spec-compatible tuple API for category-aware IQR cleaning.

    This function intentionally delegates to `clean_market_data` so the project has one
    implementation of de-duplication, price coercion, fallback grouping, and reporting.
    `group_cols` can be category-specific, e.g. cars can pass
    ["category", "brand", "model", "year_bucket"] while laptops can pass
    ["category", "brand", "cpu", "ram_gb"].
    """

    primary_group = tuple(group_cols or IQRFilterConfig().primary_group_columns)
    fallback_levels = _fallback_prefixes(primary_group)
    result = clean_market_data(
        df,
        IQRFilterConfig(
            price_column=price_col,
            primary_group_columns=primary_group,
            fallback_group_columns=fallback_levels[0] if fallback_levels else (),
            fallback_group_levels=fallback_levels[1:],
            minimum_group_size=min_group_size,
            keep_middle_50=keep_middle_50,
        ),
    )
    return result.cleaned, result.rejected, result.report.to_dict()


def clean_market_csv(
    input_path: str | Path,
    output_path: str | Path,
    rejected_output_path: str | Path | None = None,
    config: IQRFilterConfig | None = None,
) -> MarketCleaningReport:
    """
    File-oriented helper for cron jobs and local backfills.

    The reusable `clean_market_data` function should be used from Celery tasks and tests.
    This wrapper exists for operational scripts that receive a raw CSV export.
    """

    raw_df = pd.read_csv(input_path)
    result = clean_market_data(raw_df, config=config)
    result.cleaned.to_csv(output_path, index=False)

    if rejected_output_path is not None:
        result.rejected.to_csv(rejected_output_path, index=False)

    return result.report


def _to_dataframe(raw_data: pd.DataFrame | Iterable[dict]) -> pd.DataFrame:
    """Return a defensive DataFrame copy with stable row ordering."""
    if isinstance(raw_data, pd.DataFrame):
        return raw_data.copy()
    return pd.DataFrame(list(raw_data))


def _standardize_column_names(df: pd.DataFrame) -> pd.DataFrame:
    """
    Normalize scraper-specific column names into snake_case.

    This is intentionally conservative: it fixes casing, whitespace, punctuation, and a
    few common aliases without guessing domain semantics.
    """

    renamed = df.copy()
    normalized_columns = (
        pd.Index(renamed.columns)
        .astype(str)
        .str.strip()
        .str.lower()
        .str.replace(r"[^0-9a-zA-Z_]+", "_", regex=True)
        .str.strip("_")
    )
    renamed.columns = normalized_columns
    alias_map = {
        "listing_url": "url",
        "link": "url",
        "href": "url",
        "listing_title": "title",
        "raw_title": "raw_title",
        "asking_price": "price",
        "price_try": "price",
        "mileage": "km",
    }
    return renamed.rename(columns={k: v for k, v in alias_map.items() if k in renamed.columns})


def _coerce_numeric_columns(df: pd.DataFrame, numeric_columns: tuple[str, ...]) -> pd.DataFrame:
    """Coerce known numeric spec columns using vectorized Pandas operations."""
    coerced = df.copy()
    for column in numeric_columns:
        if column in coerced.columns:
            coerced[column] = _numeric_series(coerced[column])
    return coerced


def _require_columns(df: pd.DataFrame, columns: list[str]) -> None:
    """Fail early with a useful error if an upstream scraper changed its schema."""
    missing = [column for column in columns if column not in df.columns]
    if missing:
        raise ValueError(f"Missing required column(s): {', '.join(missing)}")


def _drop_missing_critical(
    df: pd.DataFrame,
    critical_columns: tuple[str, ...],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Drop rows missing configured critical fields such as URL/category/title."""
    available = [column for column in critical_columns if column in df.columns]
    if not available:
        return df.copy(), _empty_like(df)

    missing_mask = df[available].isna().any(axis=1)
    for column in available:
        if pd.api.types.is_string_dtype(df[column]) or df[column].dtype == object:
            missing_mask = missing_mask | df[column].astype("string").str.strip().eq("")

    removed = _with_reason(df.loc[missing_mask], "missing_critical")
    kept = df.loc[~missing_mask].reset_index(drop=True)
    return kept, removed


def _deduplicate(
    df: pd.DataFrame,
    *,
    url_column: str,
    fallback_column: str | None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Keep the latest occurrence of each URL, falling back to external id if needed."""
    dedupe_column = url_column if url_column in df.columns else fallback_column
    if not dedupe_column or dedupe_column not in df.columns:
        return df.copy(), _empty_like(df)

    duplicate_mask = df.duplicated(subset=[dedupe_column], keep="last") & df[dedupe_column].notna()
    reason = "duplicate_url" if dedupe_column == url_column else "duplicate_external_id"
    removed = _with_reason(df.loc[duplicate_mask], reason)
    deduped = df.loc[~duplicate_mask].reset_index(drop=True)
    return deduped, removed


def _drop_near_duplicates(
    df: pd.DataFrame,
    near_duplicate_columns: tuple[str, ...],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Drop repeated rows that look like re-posted copies of the same listing.

    Exact URL duplicates are handled earlier. This catches repeated title/spec/location
    fingerprints while preserving the most recent row in the batch.
    """

    available = [column for column in near_duplicate_columns if column in df.columns]
    if len(available) < 3:
        return df.copy(), _empty_like(df)

    duplicate_mask = df.duplicated(subset=available, keep="last")
    removed = _with_reason(df.loc[duplicate_mask], "near_duplicate")
    deduped = df.loc[~duplicate_mask].reset_index(drop=True)
    return deduped, removed


def _validate_prices(df: pd.DataFrame, price_column: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Coerce prices and remove rows that can never become useful training examples.

    `errors="coerce"` converts parser mistakes like "Fiyat yok" to NaN. The boolean mask
    is fully vectorized and avoids row-by-row Python loops.
    """

    priced = df.copy()
    original = priced[price_column]
    missing_mask = original.isna()
    if pd.api.types.is_string_dtype(original) or original.dtype == object:
        missing_mask = missing_mask | original.astype("string").str.strip().eq("")

    priced[price_column] = _numeric_series(original)
    invalid_mask = priced[price_column].isna() | (priced[price_column] <= 0)
    invalid_not_missing_mask = invalid_mask & ~missing_mask
    valid_price_mask = ~invalid_mask

    missing = _with_reason(priced.loc[missing_mask], "missing_price")
    invalid = _with_reason(priced.loc[invalid_not_missing_mask], "invalid_price")
    rejected = _concat_rejections([missing, invalid])
    return priced.loc[valid_price_mask].reset_index(drop=True), rejected


def _numeric_series(series: pd.Series) -> pd.Series:
    """Convert localized numeric text such as '1.500.000 TL' to numbers."""
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce")

    normalized = (
        series.astype("string")
        .str.strip()
        .str.replace(r"[^\d,.\-]", "", regex=True)
        .str.replace(".", "", regex=False)
        .str.replace(",", ".", regex=False)
    )
    return pd.to_numeric(normalized, errors="coerce")


def _available_group_columns(df: pd.DataFrame, columns: tuple[str, ...]) -> tuple[str, ...]:
    """Use only grouping columns present in the current category schema."""
    return tuple(column for column in columns if column in df.columns)


def _group_levels_for_config(df: pd.DataFrame, config: IQRFilterConfig) -> list[tuple[str, ...]]:
    """Build de-duplicated, available group levels from detailed to broad."""
    raw_levels = [
        config.primary_group_columns,
        config.fallback_group_columns,
        *config.fallback_group_levels,
        (),
    ]
    levels: list[tuple[str, ...]] = []
    for level in raw_levels:
        available = _available_group_columns(df, level)
        if available not in levels:
            levels.append(available)
    return levels


def _fallback_prefixes(group_columns: tuple[str, ...]) -> tuple[tuple[str, ...], ...]:
    """Generate broad fallback groups from a caller-supplied detailed group."""
    prefixes = []
    for size in range(len(group_columns) - 1, 0, -1):
        prefixes.append(group_columns[:size])
    return tuple(prefixes)


def _attach_quartile_bounds(
    df: pd.DataFrame,
    *,
    price_column: str,
    group_levels: list[tuple[str, ...]],
    lower_quantile: float,
    upper_quantile: float,
    minimum_group_size: int,
    keep_middle_50: bool,
) -> pd.DataFrame:
    """
    Attach Q1/Q3/median/peer-count columns used for filtering.

    Detailed peer groups are preferred. If a detailed group is too small, we use a broader
    fallback group. If that is also unavailable, we use global quartiles so the function
    stays deterministic during early cold-start crawls.
    """

    scored = df.copy()
    effective_minimum_group_size = max(minimum_group_size, 4)
    if len(scored) >= effective_minimum_group_size:
        global_q1 = scored[price_column].quantile(lower_quantile)
        global_q3 = scored[price_column].quantile(upper_quantile)
    else:
        # With fewer than four observations, Q1/Q3 can reject every row. During early
        # cold starts, keeping valid rows is safer than fabricating a brittle baseline.
        global_q1 = scored[price_column].min()
        global_q3 = scored[price_column].max()
    global_median = scored[price_column].median()
    global_count = len(scored)

    scored["_market_q1"] = global_q1
    scored["_market_q3"] = global_q3
    scored["_market_median"] = global_median
    scored["_market_peer_count"] = global_count
    scored["_market_filter_scope"] = "global"
    scored["_market_group_key"] = "global"

    stat_columns_to_drop: list[str] = []
    # Iterate from broadest to most specific so detailed usable groups win last.
    for level_index, group_columns in reversed(list(enumerate(group_levels))):
        if not group_columns:
            continue

        prefix = f"_g{level_index}"
        stats = _quartile_stats(
            scored,
            price_column=price_column,
            group_columns=group_columns,
            lower_quantile=lower_quantile,
            upper_quantile=upper_quantile,
            prefix=prefix,
        )
        scored = _merge_stats(scored, stats, group_columns)
        usable_mask = scored[f"{prefix}_peer_count"] >= effective_minimum_group_size
        scope = "primary" if level_index == 0 else "fallback"

        scored.loc[usable_mask, "_market_q1"] = scored.loc[usable_mask, f"{prefix}_q1"]
        scored.loc[usable_mask, "_market_q3"] = scored.loc[usable_mask, f"{prefix}_q3"]
        scored.loc[usable_mask, "_market_median"] = scored.loc[usable_mask, f"{prefix}_median"]
        scored.loc[usable_mask, "_market_peer_count"] = scored.loc[
            usable_mask, f"{prefix}_peer_count"
        ]
        scored.loc[usable_mask, "_market_filter_scope"] = scope
        scored.loc[usable_mask, "_market_group_key"] = _row_group_key(
            scored.loc[usable_mask],
            group_columns,
        )
        stat_columns_to_drop.extend(
            [
                f"{prefix}_q1",
                f"{prefix}_q3",
                f"{prefix}_median",
                f"{prefix}_peer_count",
            ]
        )

    if not keep_middle_50:
        iqr = scored["_market_q3"] - scored["_market_q1"]
        scored["_market_q1"] = scored["_market_q1"] - 1.5 * iqr
        scored["_market_q3"] = scored["_market_q3"] + 1.5 * iqr

    return scored.drop(columns=stat_columns_to_drop)


def _quartile_stats(
    df: pd.DataFrame,
    *,
    price_column: str,
    group_columns: tuple[str, ...],
    lower_quantile: float,
    upper_quantile: float,
    prefix: str,
) -> pd.DataFrame:
    """Compute grouped quartile statistics in one Pandas aggregation pass."""
    if not group_columns:
        return pd.DataFrame(
            {
                f"{prefix}_q1": [df[price_column].quantile(lower_quantile)],
                f"{prefix}_q3": [df[price_column].quantile(upper_quantile)],
                f"{prefix}_median": [df[price_column].median()],
                f"{prefix}_peer_count": [len(df)],
            }
        )

    grouped = df.groupby(list(group_columns), dropna=False)[price_column]
    quantiles = grouped.quantile([lower_quantile, upper_quantile]).unstack()
    quantiles = quantiles.rename(
        columns={
            lower_quantile: f"{prefix}_q1",
            upper_quantile: f"{prefix}_q3",
        }
    )
    quantiles[f"{prefix}_median"] = grouped.median()
    quantiles[f"{prefix}_peer_count"] = grouped.size()
    return quantiles.reset_index()


def _row_group_key(df: pd.DataFrame, group_columns: tuple[str, ...]) -> pd.Series:
    """Create an auditable market group key for removed outliers."""
    return df.loc[:, list(group_columns)].astype("string").agg("|".join, axis=1)


def _merge_stats(
    df: pd.DataFrame,
    stats: pd.DataFrame,
    group_columns: tuple[str, ...],
) -> pd.DataFrame:
    """Merge group-level stats back to row-level data."""
    if not group_columns:
        for column in stats.columns:
            df[column] = stats[column].iloc[0]
        return df

    return df.merge(stats, on=list(group_columns), how="left")


def _empty_like(df: pd.DataFrame) -> pd.DataFrame:
    """Return an empty rejected-row frame with the expected reason column."""
    empty = df.head(0).copy()
    empty["_removal_reason"] = pd.Series(dtype="string")
    return empty


def _with_reason(df: pd.DataFrame, reason: str) -> pd.DataFrame:
    """Attach a single removal reason to rejected rows."""
    rejected = df.copy()
    rejected["_removal_reason"] = reason
    return rejected


def _concat_rejections(parts: list[pd.DataFrame]) -> pd.DataFrame:
    """Combine rejected row frames while tolerating empty intermediate stages."""
    non_empty = [part for part in parts if part is not None and not part.empty]
    if not non_empty:
        return pd.DataFrame({"_removal_reason": pd.Series(dtype="string")})
    return pd.concat(non_empty, ignore_index=True, sort=False)


def _count_reason(rejected: pd.DataFrame, reason: str) -> int:
    """Count rows tagged with a specific removal reason."""
    if rejected.empty or "_removal_reason" not in rejected.columns:
        return 0
    return int((rejected["_removal_reason"] == reason).sum())


def _build_report(
    *,
    rows_in: int,
    missing_critical_rows_removed: int = 0,
    duplicate_rows_removed: int = 0,
    near_duplicate_rows_removed: int = 0,
    missing_price_rows_removed: int = 0,
    invalid_price_rows_removed: int = 0,
    rows_after_price_validation: int = 0,
    rows_kept: int = 0,
    rows_rejected_by_iqr: int = 0,
    low_outlier_rows_removed: int = 0,
    high_outlier_rows_removed: int = 0,
    group_columns_used: tuple[str, ...] = (),
    fallback_rows: int = 0,
    rejected: pd.DataFrame | None = None,
) -> MarketCleaningReport:
    """Build the report object and derive reason counts from rejected rows."""
    reason_counts = {}
    if rejected is not None and not rejected.empty and "_removal_reason" in rejected.columns:
        reason_counts = {
            str(reason): int(count)
            for reason, count in rejected["_removal_reason"].value_counts().sort_index().items()
        }

    return MarketCleaningReport(
        rows_in=rows_in,
        missing_critical_rows_removed=missing_critical_rows_removed,
        duplicate_rows_removed=duplicate_rows_removed,
        near_duplicate_rows_removed=near_duplicate_rows_removed,
        missing_price_rows_removed=missing_price_rows_removed,
        invalid_price_rows_removed=invalid_price_rows_removed,
        rows_after_price_validation=rows_after_price_validation,
        rows_kept=rows_kept,
        rows_rejected_by_iqr=rows_rejected_by_iqr,
        low_outlier_rows_removed=low_outlier_rows_removed,
        high_outlier_rows_removed=high_outlier_rows_removed,
        group_columns_used=group_columns_used,
        fallback_rows=fallback_rows,
        reason_counts=reason_counts,
    )
