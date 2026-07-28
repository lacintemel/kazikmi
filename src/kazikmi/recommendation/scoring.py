"""
Multi-objective scoring for vehicle recommendations.

Computes a composite value score by weighing:
- Price advantage/disadvantage
- Mileage (km) advantage/disadvantage
- Age (year) advantage/disadvantage
- Damage level advantage/disadvantage
- Listing freshness (newer listings preferred)

All component scores are normalized to [-1, 1] before weighting.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import structlog

logger = structlog.get_logger()


@dataclass
class ScoreBreakdown:
    """Detailed breakdown of a recommendation score."""

    price_advantage: float = 0.0
    km_advantage: float = 0.0
    age_advantage: float = 0.0
    damage_advantage: float = 0.0
    freshness: float = 0.0
    total: float = 0.0

    def to_dict(self) -> dict:
        return {
            "price_advantage": round(self.price_advantage, 3),
            "km_advantage": round(self.km_advantage, 3),
            "age_advantage": round(self.age_advantage, 3),
            "damage_advantage": round(self.damage_advantage, 3),
            "freshness": round(self.freshness, 3),
            "total": round(self.total, 3),
        }


@dataclass
class ScoredRecommendation:
    """A single scored recommendation."""

    listing_id: int
    score: float
    breakdown: ScoreBreakdown
    reason: str  # Human-readable explanation
    url: str | None = None
    title: str | None = None
    price: int = 0
    year: int = 0
    km: int | None = None
    city: str | None = None
    damage_level: int = 0


# Default weights — calibrated for Turkish market priorities
DEFAULT_WEIGHTS = {
    "price": 0.40,      # Price is the primary factor
    "km": 0.25,         # Mileage is second most important
    "age": 0.15,        # Year/age matters but less than km
    "damage": 0.15,     # Damage history is significant
    "freshness": 0.05,  # Slight preference for fresh listings
}


def clamp(value: float, min_val: float = -1.0, max_val: float = 1.0) -> float:
    """Clamp a value to a range."""
    return max(min_val, min(max_val, value))


class ValueScorer:
    """
    Computes multi-objective value scores for vehicle comparisons.

    Higher score = better value compared to the reference listing.
    Score > 0 means the candidate is a genuinely better deal.
    """

    def __init__(self, weights: dict[str, float] | None = None) -> None:
        self.weights = weights or DEFAULT_WEIGHTS

    def score(
        self,
        reference: dict,
        candidate: dict,
    ) -> ScoredRecommendation:
        """
        Score a candidate listing relative to a reference listing.

        Args:
            reference: The listing being analyzed
            candidate: A potential alternative listing

        Returns:
            ScoredRecommendation with composite score and breakdown.
        """
        breakdown = ScoreBreakdown()

        # Price advantage: positive when candidate is cheaper
        if reference["price"] > 0:
            breakdown.price_advantage = clamp(
                (reference["price"] - candidate["price"]) / reference["price"],
                -0.5, 1.0,
            )

        # KM advantage: positive when candidate has lower mileage
        ref_km = reference.get("km")
        cand_km = candidate.get("km")
        if ref_km and cand_km and ref_km > 0:
            breakdown.km_advantage = clamp(
                (ref_km - cand_km) / max(ref_km, 1),
                -0.5, 1.0,
            )

        # Age advantage: positive when candidate is newer
        ref_year = reference.get("year", 2020)
        cand_year = candidate.get("year", 2020)
        breakdown.age_advantage = clamp(
            (cand_year - ref_year) / 5.0,  # +1 year newer = +0.2
            -0.5, 0.5,
        )

        # Damage advantage: positive when candidate has less damage
        ref_damage = reference.get("damage_level", 0)
        cand_damage = candidate.get("damage_level", 0)
        breakdown.damage_advantage = clamp(
            (ref_damage - cand_damage) / 4.0,
            -0.5, 0.5,
        )

        # Freshness: preference for recently listed
        cand_first_seen = candidate.get("first_seen_at")
        if cand_first_seen:
            if isinstance(cand_first_seen, str):
                cand_first_seen = datetime.fromisoformat(cand_first_seen)
            days_old = (datetime.now() - cand_first_seen).days
            breakdown.freshness = max(0, 1.0 - days_old / 30.0)
        else:
            breakdown.freshness = 0.5

        # Weighted total
        breakdown.total = (
            self.weights["price"] * breakdown.price_advantage
            + self.weights["km"] * breakdown.km_advantage
            + self.weights["age"] * breakdown.age_advantage
            + self.weights["damage"] * breakdown.damage_advantage
            + self.weights["freshness"] * breakdown.freshness
        )

        # Generate human-readable reason
        reason = self._generate_reason(reference, candidate, breakdown)

        return ScoredRecommendation(
            listing_id=candidate.get("id", 0),
            score=round(breakdown.total, 4),
            breakdown=breakdown,
            reason=reason,
            url=candidate.get("url"),
            title=candidate.get("raw_title") or candidate.get("title"),
            price=int(candidate.get("price") or 0),
            year=int(candidate.get("year") or 0),
            km=candidate.get("km"),
            city=candidate.get("city"),
            damage_level=int(candidate.get("damage_level") or 0),
        )

    def _generate_reason(
        self, reference: dict, candidate: dict, breakdown: ScoreBreakdown
    ) -> str:
        """Generate a concise human-readable explanation."""
        parts = []

        if breakdown.price_advantage > 0.05:
            savings = reference["price"] - candidate["price"]
            pct = (savings / reference["price"]) * 100
            parts.append(f"{pct:.0f}% daha ucuz ({savings:,.0f} TL tasarruf)")

        if breakdown.km_advantage > 0.05 and reference.get("km") and candidate.get("km"):
            km_diff = reference["km"] - candidate["km"]
            parts.append(f"{km_diff:,.0f} km daha az")

        if breakdown.age_advantage > 0.1:
            year_diff = candidate.get("year", 0) - reference.get("year", 0)
            parts.append(f"{year_diff} yıl daha yeni")

        if breakdown.damage_advantage > 0.1:
            parts.append("Daha az hasarlı")

        if not parts:
            if breakdown.total > 0:
                parts.append("Genel olarak daha iyi değer")
            else:
                parts.append("Benzer değer")

        return " • ".join(parts)
