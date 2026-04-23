"""
Feature engineering pipeline for vehicle valuation.

Computes derived features from raw listing data, including:
- Core derived features (vehicle age, km/year, price/km)
- Market-relative features (z-scores, percentiles)
- Temporal features (listing age, price changes, market trends)
- NLP-derived features (signal counts, trust score)

Features are designed specifically for the Turkish used car market.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd
import structlog

logger = structlog.get_logger()

CURRENT_YEAR = datetime.now().year
CURRENT_MONTH = datetime.now().month

# Feature columns for CatBoost training
CATEGORICAL_FEATURES = [
    "brand_id", "model_id", "fuel_type", "transmission",
    "traction", "body_type", "city", "segment",
    "seller_type", "damage_level",
]

NUMERICAL_FEATURES = [
    "year", "vehicle_age", "km", "km_per_year",
    "engine_cc", "engine_hp",
    "price_zscore", "km_zscore",
    "price_percentile", "km_percentile",
    "peer_count",
    "positive_signal_count", "negative_signal_count",
    "listing_age_days", "price_change_count", "total_price_drop_pct",
    "city_price_ratio",
    "month", "market_trend_30d",
    "description_length", "trust_score",
]

TARGET = "price"
ALL_FEATURES = CATEGORICAL_FEATURES + NUMERICAL_FEATURES


@dataclass
class FeatureConfig:
    """Configuration for feature computation."""

    max_km_per_year: float = 150_000
    min_peer_count: int = 3
    city_median_min_listings: int = 10
    market_trend_window_days: int = 30


class FeatureEngine:
    """
    Computes derived features for vehicle valuation ML models.

    Two modes:
    1. Batch: Compute features for all listings (training data preparation)
    2. Single: Compute features for one listing (real-time inference)
    """

    def __init__(self, config: FeatureConfig | None = None) -> None:
        self.config = config or FeatureConfig()

    def compute_batch(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Compute all features for a DataFrame of listings.

        Used for training data preparation and batch backfill.

        Args:
            df: DataFrame with raw listing data (columns from listings table)

        Returns:
            DataFrame with additional feature columns.
        """
        logger.info("features.batch_start", rows=len(df))

        # Core derived features
        df = self._add_core_features(df)

        # Market-relative features (require aggregation)
        df = self._add_market_features(df)

        # Temporal features
        df = self._add_temporal_features(df)

        # NLP-derived features
        df = self._add_nlp_features(df)

        # Clean up infinities and extreme values
        df = self._clip_and_clean(df)

        logger.info("features.batch_complete", rows=len(df), features=len(df.columns))
        return df

    def compute_single(self, listing: dict, market_stats: dict) -> dict:
        """
        Compute features for a single listing during real-time inference.

        Args:
            listing: Dict with listing data
            market_stats: Pre-computed market statistics for the listing's segment/model

        Returns:
            Dict with computed feature values
        """
        features = {}

        # Core features
        features["vehicle_age"] = self._compute_vehicle_age(listing.get("year"))
        features["km_per_year"] = self._compute_km_per_year(
            listing.get("km"), features["vehicle_age"]
        )
        features["price_per_km"] = (
            listing["price"] / max(listing.get("km", 1), 1)
            if listing.get("km")
            else None
        )

        # Market-relative (from pre-computed stats)
        if market_stats.get("price_mean") and market_stats.get("price_std"):
            features["price_zscore"] = (
                (listing["price"] - market_stats["price_mean"]) / market_stats["price_std"]
            )
        else:
            features["price_zscore"] = 0.0

        if market_stats.get("km_mean") and market_stats.get("km_std") and listing.get("km"):
            features["km_zscore"] = (
                (listing["km"] - market_stats["km_mean"]) / market_stats["km_std"]
            )
        else:
            features["km_zscore"] = 0.0

        features["peer_count"] = market_stats.get("peer_count", 0)
        features["price_percentile"] = market_stats.get("price_percentile", 50)
        features["km_percentile"] = market_stats.get("km_percentile", 50)

        # City ratio
        features["city_price_ratio"] = market_stats.get("city_price_ratio", 1.0)

        # NLP
        features["positive_signal_count"] = listing.get("positive_signal_count", 0)
        features["negative_signal_count"] = listing.get("negative_signal_count", 0)
        features["description_length"] = len(listing.get("description_raw", "") or "")
        features["trust_score"] = listing.get("trust_score", 1.0)

        # Temporal
        features["listing_age_days"] = market_stats.get("listing_age_days", 0)
        features["price_change_count"] = market_stats.get("price_change_count", 0)
        features["total_price_drop_pct"] = market_stats.get("total_price_drop_pct", 0.0)
        features["month"] = CURRENT_MONTH
        features["market_trend_30d"] = market_stats.get("market_trend_30d", 0.0)

        # Pass-through features
        for col in CATEGORICAL_FEATURES:
            features[col] = listing.get(col)

        features["year"] = listing.get("year")
        features["km"] = listing.get("km")
        features["engine_cc"] = listing.get("engine_cc")
        features["engine_hp"] = listing.get("engine_hp")
        features["segment"] = listing.get("segment") or market_stats.get("segment")

        return features

    # ── Private methods ──────────────────────────────────────────

    def _add_core_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add vehicle age, km/year, price/km."""
        df["vehicle_age"] = df["year"].apply(self._compute_vehicle_age)

        df["km_per_year"] = df.apply(
            lambda r: self._compute_km_per_year(r.get("km"), r["vehicle_age"]),
            axis=1,
        )

        df["price_per_km"] = np.where(
            df["km"].notna() & (df["km"] > 0),
            df["price"] / df["km"],
            np.nan,
        )

        df["is_high_km"] = (df["km_per_year"] > 25_000).astype(int)

        return df

    def _add_market_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add z-scores, percentiles, and peer counts relative to segment+year."""
        # Define peer groups: same segment + year ±1
        if "segment" not in df.columns:
            df["segment"] = "unknown"

        # Group by model_id + year_bucket for granular peer groups
        df["year_bucket"] = (df["year"] // 2) * 2  # 2-year buckets

        for group_col in ["model_id"]:
            if group_col not in df.columns:
                continue

            # Compute group-level stats
            group_stats = df.groupby(group_col).agg(
                price_mean=("price", "mean"),
                price_std=("price", "std"),
                price_median=("price", "median"),
                km_mean=("km", "mean"),
                km_std=("km", "std"),
                peer_count=("price", "count"),
            ).reset_index()

            df = df.merge(group_stats, on=group_col, how="left", suffixes=("", "_group"))

            # Z-scores
            df["price_zscore"] = np.where(
                df["price_std"] > 0,
                (df["price"] - df["price_mean"]) / df["price_std"],
                0.0,
            )
            df["km_zscore"] = np.where(
                df["km_std"].notna() & (df["km_std"] > 0),
                (df["km"] - df["km_mean"]) / df["km_std"],
                0.0,
            )

            # Percentiles (rank within group)
            df["price_percentile"] = df.groupby(group_col)["price"].rank(pct=True) * 100
            df["km_percentile"] = df.groupby(group_col)["km"].rank(pct=True) * 100

        # City-level price ratio
        city_medians = df.groupby("city")["price"].median()
        overall_median = df["price"].median()
        df["city_price_ratio"] = df.apply(
            lambda r: (
                r["price"] / city_medians.get(r.get("city"), overall_median)
                if r.get("city") and city_medians.get(r.get("city"))
                else 1.0
            ),
            axis=1,
        )

        # Clean up temporary columns
        for col in ["year_bucket", "price_mean", "price_std", "price_median",
                     "km_mean", "km_std"]:
            if col in df.columns:
                df.drop(columns=[col], inplace=True)

        return df

    def _add_temporal_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add time-based features."""
        now = pd.Timestamp.now()

        if "first_seen_at" in df.columns:
            df["listing_age_days"] = (now - pd.to_datetime(df["first_seen_at"])).dt.days
        else:
            df["listing_age_days"] = 0

        if "listing_date" in df.columns and df["listing_date"].notna().any():
            df["month"] = pd.to_datetime(df["listing_date"]).dt.month
        else:
            df["month"] = CURRENT_MONTH

        # Placeholder for price change features (requires price_history join)
        if "price_change_count" not in df.columns:
            df["price_change_count"] = 0
        if "total_price_drop_pct" not in df.columns:
            df["total_price_drop_pct"] = 0.0
        if "market_trend_30d" not in df.columns:
            df["market_trend_30d"] = 0.0

        return df

    def _add_nlp_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add NLP-derived numeric features."""
        if "positive_signal_count" not in df.columns:
            df["positive_signal_count"] = 0
        if "negative_signal_count" not in df.columns:
            df["negative_signal_count"] = 0
        if "description_length" not in df.columns:
            df["description_length"] = df.get("description_raw", pd.Series(dtype=str)).fillna("").str.len()
        if "trust_score" not in df.columns:
            df["trust_score"] = 1.0

        return df

    def _clip_and_clean(self, df: pd.DataFrame) -> pd.DataFrame:
        """Replace infinities and clip extreme values."""
        numeric_cols = df.select_dtypes(include=[np.number]).columns
        df[numeric_cols] = df[numeric_cols].replace([np.inf, -np.inf], np.nan)

        # Clip z-scores to ±5
        for col in ["price_zscore", "km_zscore"]:
            if col in df.columns:
                df[col] = df[col].clip(-5, 5)

        return df

    @staticmethod
    def _compute_vehicle_age(year: int | None) -> float:
        """Compute fractional vehicle age."""
        if year is None:
            return 0.0
        return CURRENT_YEAR - year + (CURRENT_MONTH / 12.0)

    @staticmethod
    def _compute_km_per_year(km: int | None, vehicle_age: float) -> float | None:
        """Compute km per year, handling edge cases."""
        if km is None:
            return None
        age = max(vehicle_age, 0.5)  # Floor at 0.5 to avoid extreme values for new cars
        return km / age
