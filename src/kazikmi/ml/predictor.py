"""
ML inference engine for vehicle price prediction.

Loads a trained model and computes predictions for individual listings.
Produces predicted price, confidence score, and verdict (underpriced/fair/overpriced).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
import structlog

from kazikmi.config import get_settings
from kazikmi.ml.features import FeatureEngine
from kazikmi.ml.training import TrainedModel, ValuationTrainer

logger = structlog.get_logger()


@dataclass
class PredictionResult:
    """Result of a single price prediction."""

    predicted_price: int
    lower_bound: int          # 10th percentile
    upper_bound: int          # 90th percentile
    confidence_score: float   # 0.0–1.0
    deviation_pct: float      # (actual - predicted) / predicted * 100
    verdict: str              # "underpriced", "fair", "overpriced"


class Predictor:
    """
    Inference engine for vehicle valuation.

    Loads a trained CatBoost model (with quantile models for confidence)
    and predicts the fair market price for a listing.
    """

    def __init__(self, model: TrainedModel | None = None, version: str | None = None) -> None:
        if model:
            self.model = model
        else:
            v = version or get_settings().ml.current_model_version
            self.model = ValuationTrainer.load(v)

        self.feature_engine = FeatureEngine()

    def predict(self, listing: dict, market_stats: dict) -> PredictionResult:
        """
        Predict the fair market price for a single listing.

        Args:
            listing: Dict with listing data (from DB or freshly parsed)
            market_stats: Pre-computed market statistics for the listing's peer group

        Returns:
            PredictionResult with predicted price, confidence, and verdict.
        """
        # Compute features
        features = self.feature_engine.compute_single(listing, market_stats)

        # Build feature vector in the correct order
        feature_vector = self._build_feature_vector(features)

        # Main prediction
        predicted_price = float(self.model.model.predict(feature_vector)[0])
        predicted_price = max(1, int(round(predicted_price)))

        # Quantile predictions for confidence interval
        lower_bound = predicted_price
        upper_bound = predicted_price
        if self.model.lower_bound_model:
            lower_bound = max(1, int(self.model.lower_bound_model.predict(feature_vector)[0]))
        if self.model.upper_bound_model:
            upper_bound = max(1, int(self.model.upper_bound_model.predict(feature_vector)[0]))

        # Ensure lower < predicted < upper
        lower_bound = min(lower_bound, predicted_price)
        upper_bound = max(upper_bound, predicted_price)

        # Compute confidence
        confidence = self._compute_confidence(
            predicted_price, lower_bound, upper_bound,
            market_stats.get("peer_count", 0),
            listing.get("quality_score", 0.5),
        )

        # Compute deviation and verdict
        actual_price = listing["price"]
        deviation_pct = ((actual_price - predicted_price) / predicted_price) * 100
        verdict = self._determine_verdict(deviation_pct, confidence)

        result = PredictionResult(
            predicted_price=predicted_price,
            lower_bound=lower_bound,
            upper_bound=upper_bound,
            confidence_score=round(confidence, 3),
            deviation_pct=round(deviation_pct, 1),
            verdict=verdict,
        )

        logger.info(
            "predictor.result",
            actual=actual_price,
            predicted=predicted_price,
            deviation=f"{deviation_pct:.1f}%",
            confidence=f"{confidence:.2f}",
            verdict=verdict,
        )

        return result

    def predict_batch(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Run predictions for a batch of listings.

        Returns the DataFrame with additional prediction columns.
        """
        features_df = df[self.model.feature_columns].copy()

        # Fill NaN in categorical features
        for col in self.model.cat_features:
            if col in features_df.columns:
                features_df[col] = features_df[col].fillna("missing").astype(str)

        predictions = self.model.model.predict(features_df)
        df["predicted_price"] = np.maximum(1, np.round(predictions)).astype(int)

        # Deviation
        df["deviation_pct"] = ((df["price"] - df["predicted_price"]) / df["predicted_price"]) * 100

        # Batch confidence (simplified — no per-listing quantile)
        df["confidence_score"] = 0.7  # Placeholder for batch
        df["verdict"] = df["deviation_pct"].apply(
            lambda d: self._determine_verdict(d, 0.7)
        )

        return df

    def _build_feature_vector(self, features: dict) -> pd.DataFrame:
        """Build a single-row DataFrame with features in the correct order."""
        row: dict[str, Any] = {}
        for col in self.model.feature_columns:
            val = features.get(col)
            if col in self.model.cat_features:
                row[col] = str(val) if val is not None else "missing"
            else:
                row[col] = val

        return pd.DataFrame([row])

    def _compute_confidence(
        self,
        predicted: int,
        lower: int,
        upper: int,
        peer_count: int,
        quality_score: float,
    ) -> float:
        """
        Compute prediction confidence from multiple signals.

        Confidence = f(prediction_interval_width, peer_count, data_quality)
        Narrow interval + many peers + high quality = high confidence.
        """
        # Interval width component (narrower = better)
        if predicted > 0:
            interval_width = (upper - lower) / predicted
            interval_confidence = max(0.0, 1.0 - interval_width)
        else:
            interval_confidence = 0.0

        # Peer count component (more peers = better, saturates at 20)
        peer_confidence = min(peer_count / 20.0, 1.0)

        # Quality component
        quality_confidence = quality_score if quality_score else 0.5

        # Weighted combination
        confidence = (
            interval_confidence * 0.50
            + peer_confidence * 0.30
            + quality_confidence * 0.20
        )

        return max(0.0, min(1.0, confidence))

    def _determine_verdict(self, deviation_pct: float, confidence: float) -> str:
        """
        Determine pricing verdict based on deviation and confidence.

        The "fair" band widens when confidence is low, to avoid
        making strong claims with insufficient data.
        """
        settings = get_settings()
        base_band = settings.ml.fair_band_base_pct  # 10%

        # Widen fair band for low confidence
        fair_band = base_band + (1.0 - confidence) * 15.0  # 10–25%

        if deviation_pct < -fair_band:
            return "underpriced"
        elif deviation_pct > fair_band:
            return "overpriced"
        else:
            return "fair"
