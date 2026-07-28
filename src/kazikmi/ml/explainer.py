"""
SHAP-based model explainability.

Generates human-readable explanations for each prediction by
identifying the top contributing features and translating them
into natural language reasons in Turkish.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
import shap
import structlog

from kazikmi.ml.training import TrainedModel

if TYPE_CHECKING:
    from kazikmi.ml.predictor import PredictionResult

logger = structlog.get_logger()


@dataclass
class Explanation:
    """Human-readable explanation of a prediction."""

    predicted_price: int
    actual_price: int
    verdict: str
    confidence: float
    top_factors: list[dict] = field(default_factory=list)   # [{"feature": "km", "impact": -45000}]
    reasons: list[str] = field(default_factory=list)         # Human-readable
    reasons_tr: list[str] = field(default_factory=list)      # Turkish versions


# Feature → human-readable description templates
FEATURE_DESCRIPTIONS = {
    "km": {
        "negative": "{km:,} km yüksek kilometre, değeri ~{impact:,.0f} TL düşürüyor",
        "positive": "{km:,} km düşük kilometre, değeri ~{impact:,.0f} TL artırıyor",
        "en_negative": "High mileage ({km:,} km) reduces value by ~{impact:,.0f} TL",
        "en_positive": "Low mileage ({km:,} km) increases value by ~{impact:,.0f} TL",
    },
    "year": {
        "negative": "Eski model yılı ({year}) değeri ~{impact:,.0f} TL düşürüyor",
        "positive": "Yeni model yılı ({year}) değeri ~{impact:,.0f} TL artırıyor",
        "en_negative": "Older model year ({year}) reduces value by ~{impact:,.0f} TL",
        "en_positive": "Recent model year ({year}) increases value by ~{impact:,.0f} TL",
    },
    "vehicle_age": {
        "negative": "Araç yaşı ({age:.1f} yıl) değeri düşürüyor",
        "positive": "Genç araç yaşı değeri artırıyor",
        "en_negative": "Vehicle age ({age:.1f} years) reduces value",
        "en_positive": "Young vehicle age increases value",
    },
    "damage_level": {
        "negative": "Hasar kaydı değeri ~{impact:,.0f} TL düşürüyor",
        "positive": "Hasarsız geçmiş değeri artırıyor",
        "en_negative": "Damage history reduces value by ~{impact:,.0f} TL",
        "en_positive": "Clean damage record increases value",
    },
    "city": {
        "negative": "Bulunduğu şehir ({city}) fiyatı etkiliyor (−{impact:,.0f} TL)",
        "positive": "Bulunduğu şehir ({city}) fiyatı olumlu etkiliyor (+{impact:,.0f} TL)",
        "en_negative": "City location ({city}) reduces value by ~{impact:,.0f} TL",
        "en_positive": "City location ({city}) increases value by ~{impact:,.0f} TL",
    },
    "km_per_year": {
        "negative": "Yıllık yüksek kullanım (km/yıl) değeri düşürüyor",
        "positive": "Yıllık düşük kullanım değeri artırıyor",
        "en_negative": "High annual mileage reduces value",
        "en_positive": "Low annual mileage increases value",
    },
    "transmission": {
        "negative": "Vites tipi değeri etkiliyor",
        "positive": "Vites tipi değeri olumlu etkiliyor",
        "en_negative": "Transmission type affects value negatively",
        "en_positive": "Transmission type increases value",
    },
    "fuel_type": {
        "negative": "Yakıt tipi değeri etkiliyor",
        "positive": "Yakıt tipi değeri olumlu etkiliyor",
        "en_negative": "Fuel type reduces value",
        "en_positive": "Fuel type increases value",
    },
    "positive_signal_count": {
        "positive": "İlan açıklamasındaki olumlu sinyaller değeri artırıyor",
        "en_positive": "Positive signals in description increase value",
    },
    "negative_signal_count": {
        "negative": "İlan açıklamasındaki olumsuz sinyaller değeri düşürüyor",
        "en_negative": "Negative signals in description reduce value",
    },
}


class PredictionExplainer:
    """
    Generates SHAP-based explanations for ML predictions.

    Translates raw SHAP values into human-understandable reasons
    in both English and Turkish.
    """

    def __init__(self, model: TrainedModel) -> None:
        self.model = model
        self._explainer: shap.TreeExplainer | None = None

    @property
    def explainer(self) -> shap.TreeExplainer:
        """Lazy-init SHAP explainer."""
        if self._explainer is None:
            self._explainer = shap.TreeExplainer(self.model.model)
        return self._explainer

    def explain(
        self,
        listing: dict,
        feature_vector: pd.DataFrame,
        prediction_result: PredictionResult,
        top_n: int = 5,
    ) -> Explanation:
        """
        Generate explanation for a single prediction.

        Args:
            listing: Raw listing data dict
            feature_vector: Single-row DataFrame used for prediction
            prediction_result: The prediction result to explain
            top_n: Number of top contributing features to include

        Returns:
            Explanation with human-readable factors and reasons.
        """
        # Compute SHAP values
        shap_values = self.explainer.shap_values(feature_vector)
        if isinstance(shap_values, list):
            shap_values = shap_values[0]  # Regression: single output
        shap_values = shap_values.flatten()

        feature_names = self.model.feature_columns

        # Get top N factors by absolute impact
        indices = np.argsort(np.abs(shap_values))[::-1][:top_n]

        top_factors = []
        reasons_en = []
        reasons_tr = []

        for idx in indices:
            feature = feature_names[idx]
            impact = float(shap_values[idx])

            top_factors.append({
                "feature": feature,
                "impact": round(impact),
                "value": feature_vector.iloc[0].get(feature),
            })

            # Generate human-readable reason
            en_reason, tr_reason = self._generate_reason(
                feature, impact, listing
            )
            if en_reason:
                reasons_en.append(en_reason)
            if tr_reason:
                reasons_tr.append(tr_reason)

        return Explanation(
            predicted_price=prediction_result.predicted_price,
            actual_price=listing["price"],
            verdict=prediction_result.verdict,
            confidence=prediction_result.confidence_score,
            top_factors=top_factors,
            reasons=reasons_en,
            reasons_tr=reasons_tr,
        )

    def _generate_reason(
        self, feature: str, impact: float, listing: dict
    ) -> tuple[str, str]:
        """Generate human-readable reason for a feature's contribution."""
        templates = FEATURE_DESCRIPTIONS.get(feature)
        if not templates:
            # Generic fallback
            direction = "increases" if impact > 0 else "reduces"
            return (
                f"{feature} {direction} value by ~{abs(impact):,.0f} TL",
                f"{feature} değeri ~{abs(impact):,.0f} TL {'artırıyor' if impact > 0 else 'düşürüyor'}",
            )

        direction = "positive" if impact > 0 else "negative"
        en_key = f"en_{direction}"
        tr_key = direction

        format_kwargs = {
            "impact": abs(impact),
            "km": listing.get("km", 0),
            "year": listing.get("year", 0),
            "age": listing.get("vehicle_age", 0),
            "city": listing.get("city", ""),
        }

        en_reason = templates.get(en_key, "").format(**format_kwargs) if templates.get(en_key) else ""
        tr_reason = templates.get(tr_key, "").format(**format_kwargs) if templates.get(tr_key) else ""

        return en_reason, tr_reason
