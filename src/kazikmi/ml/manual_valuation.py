"""Transparent valuation for manually entered comparable listings."""

from __future__ import annotations

from dataclasses import dataclass
from math import floor
from statistics import median
from typing import Literal


@dataclass(frozen=True)
class ManualVehicle:
    """The numeric attributes needed for comparable quality checks."""

    price: int
    year: int
    km: int | None
    damage_level: int = 0


@dataclass(frozen=True)
class ManualValuation:
    """A robust market summary with an auditable confidence score."""

    predicted_price: int
    lower_bound: int
    upper_bound: int
    deviation_pct: float
    verdict: Literal["underpriced", "fair", "overpriced"]
    confidence: float
    accepted_indexes: tuple[int, ...]
    rejected_indexes: tuple[int, ...]
    explanation_tr: tuple[str, ...]


def _percentile(values: list[int], fraction: float) -> float:
    """Return a linearly interpolated percentile for sorted integer prices."""
    if not values:
        raise ValueError("En az bir değer gereklidir")
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = floor(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def valuate_manual_comparables(
    target: ManualVehicle,
    comparables: list[ManualVehicle],
) -> ManualValuation:
    """Value a target from user-entered peers without any external network access."""
    if len(comparables) < 3:
        raise ValueError("En az üç emsal gereklidir")

    all_prices = [item.price for item in comparables]
    accepted_indexes = list(range(len(comparables)))

    # Tukey fences remove only obvious price outliers. If filtering would leave
    # fewer than three observations, retain the full user-entered set.
    if len(comparables) >= 4:
        raw_q1 = _percentile(all_prices, 0.25)
        raw_q3 = _percentile(all_prices, 0.75)
        raw_iqr = raw_q3 - raw_q1
        if raw_iqr > 0:
            low_fence = raw_q1 - 1.5 * raw_iqr
            high_fence = raw_q3 + 1.5 * raw_iqr
            filtered = [
                index
                for index, item in enumerate(comparables)
                if low_fence <= item.price <= high_fence
            ]
            if len(filtered) >= 3:
                accepted_indexes = filtered

    accepted = [comparables[index] for index in accepted_indexes]
    rejected_indexes = tuple(
        index for index in range(len(comparables)) if index not in accepted_indexes
    )
    prices = [item.price for item in accepted]
    predicted_price = round(median(prices))
    q1 = round(_percentile(prices, 0.25))
    q3 = round(_percentile(prices, 0.75))

    # Identical or nearly identical peer prices still need a visible fair band.
    minimum_half_band = round(predicted_price * 0.05)
    lower_bound = min(q1, predicted_price - minimum_half_band)
    upper_bound = max(q3, predicted_price + minimum_half_band)

    deviation_pct = round(
        (target.price - predicted_price) / predicted_price * 100,
        1,
    )
    verdict: Literal["underpriced", "fair", "overpriced"]
    if target.price < lower_bound:
        verdict = "underpriced"
    elif target.price > upper_bound:
        verdict = "overpriced"
    else:
        verdict = "fair"

    quantity_score = min(1.0, max(0.0, (len(accepted) - 2) / 8))
    spread_ratio = (q3 - q1) / predicted_price if predicted_price else 1.0
    consistency_score = max(0.0, 1.0 - spread_ratio / 0.35)

    similarity_scores: list[float] = []
    for item in accepted:
        year_score = max(0.0, 1.0 - abs(item.year - target.year) / 5)
        if item.km is None or target.km is None:
            km_score = 0.5
        else:
            km_score = max(0.0, 1.0 - abs(item.km - target.km) / 150_000)
        damage_score = max(
            0.0,
            1.0 - abs(item.damage_level - target.damage_level) / 4,
        )
        similarity_scores.append((year_score + km_score + damage_score) / 3)
    similarity_score = sum(similarity_scores) / len(similarity_scores)

    confidence = round(
        min(
            0.95,
            0.20
            + 0.45 * quantity_score
            + 0.20 * consistency_score
            + 0.15 * similarity_score,
        ),
        2,
    )

    explanation = [
        f"{len(accepted)} manuel emsalin medyanı kullanıldı",
        f"Emsal fiyat aralığı {lower_bound:,}–{upper_bound:,} TL",
        "Harici bir siteye otomatik ağ isteği yapılmadı",
    ]
    if rejected_indexes:
        explanation.append(
            f"{len(rejected_indexes)} belirgin fiyat aykırısı hesaplamadan çıkarıldı"
        )
    if len(accepted) < 5:
        explanation.append("Daha güvenilir sonuç için en az 5 benzer emsal ekleyin")

    return ManualValuation(
        predicted_price=predicted_price,
        lower_bound=lower_bound,
        upper_bound=upper_bound,
        deviation_pct=deviation_pct,
        verdict=verdict,
        confidence=confidence,
        accepted_indexes=tuple(accepted_indexes),
        rejected_indexes=rejected_indexes,
        explanation_tr=tuple(explanation),
    )
