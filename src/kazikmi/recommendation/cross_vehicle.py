"""
Cross-vehicle recommendation engine.

Finds alternatives from DIFFERENT vehicles in the same segment.
Example: User is looking at a BMW X5 (luxury SUV) →
suggest Range Rover Sport, Audi Q7, Mercedes GLE, Volvo XC90
within ±400,000 TL.

Picks the best representative per competing model, then ranks
across models for segment-wide best-value recommendations.
"""

from __future__ import annotations

from collections import defaultdict

import structlog
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from kazikmi.models.listing import Listing
from kazikmi.models.vehicle import Model
from kazikmi.recommendation.scoring import ScoredRecommendation, ValueScorer
from kazikmi.recommendation.segment_map import get_competing_models

logger = structlog.get_logger()

# Default price tolerance for cross-vehicle searches (in TL)
DEFAULT_PRICE_TOLERANCE = 400_000


class CrossVehicleRecommender:
    """
    Finds alternatives from different vehicles in the same segment.

    Groups candidates by model, picks the best representative
    per model, then ranks across models.
    """

    def __init__(
        self,
        session: AsyncSession,
        scorer: ValueScorer | None = None,
        price_tolerance: int = DEFAULT_PRICE_TOLERANCE,
    ) -> None:
        self.session = session
        self.scorer = scorer or ValueScorer()
        self.price_tolerance = price_tolerance

    async def recommend(
        self,
        listing: dict,
        segment: str,
        limit: int = 5,
        min_quality: float = 0.5,
    ) -> list[ScoredRecommendation]:
        """
        Find cross-vehicle alternatives within the same segment.

        Args:
            listing: The reference listing data
            segment: Vehicle segment (e.g., "suv_luxury")
            limit: Max number of recommendations (one per model)
            min_quality: Minimum quality_score for candidates

        Returns:
            List of scored recommendations, one per competing model,
            sorted by score descending.
        """
        listing_id = listing.get("id")
        model_id = listing.get("model_id")
        price = listing.get("price", 0)

        if not segment or not price:
            logger.warning("cross_vehicle.missing_data", listing_id=listing_id)
            return []

        # Get model IDs in the same segment (excluding current model)
        model_conditions: list[ColumnElement[bool]] = [Model.segment == segment]
        if model_id:
            model_conditions.append(Model.id != int(model_id))
        model_stmt = select(Model.id).where(*model_conditions)
        model_result = await self.session.execute(model_stmt)
        segment_model_ids = model_result.scalars().all()

        candidate_identity: list[ColumnElement[bool]] = []
        if segment_model_ids:
            candidate_identity.append(Listing.model_id.in_(segment_model_ids))

        current_brand = listing.get("raw_brand") or listing.get("brand")
        current_model = listing.get("raw_model") or listing.get("model")
        competing_pairs = [
            item.split(":", 1)
            for item in get_competing_models(segment)
            if ":" in item
        ]
        for brand_name, model_name in competing_pairs:
            if (
                current_brand
                and current_model
                and brand_name.casefold() == str(current_brand).casefold()
                and model_name.casefold() == str(current_model).casefold()
            ):
                continue
            candidate_identity.append(
                and_(
                    func.lower(Listing.raw_brand) == brand_name.lower(),
                    func.lower(Listing.raw_model) == model_name.lower(),
                )
            )

        if not candidate_identity:
            logger.info("cross_vehicle.no_segment_models", segment=segment)
            return []

        # Query candidates within price tolerance
        stmt = (
            select(Listing)
            .where(
                and_(
                    or_(*candidate_identity),
                    Listing.price.between(
                        price - self.price_tolerance,
                        price + self.price_tolerance,
                    ),
                    Listing.status == "active",
                    Listing.quality_score >= min_quality,
                )
            )
            .limit(500)
        )

        result = await self.session.execute(stmt)
        candidates = result.scalars().all()

        if not candidates:
            logger.info("cross_vehicle.no_candidates", listing_id=listing_id)
            return []

        # Group by model, pick best per model
        by_model: dict[int, list] = defaultdict(list)
        for c in candidates:
            by_model[c.model_id or 0].append(c)

        best_per_model: list[ScoredRecommendation] = []

        for model_candidates in by_model.values():
            scored = []
            for c in model_candidates:
                cand_dict = {
                    "id": c.id,
                    "price": c.price,
                    "km": c.km,
                    "year": c.year,
                    "damage_level": c.damage_level,
                    "city": c.city,
                    "first_seen_at": c.first_seen_at,
                    "url": c.url,
                    "raw_title": c.raw_title,
                }
                rec = self.scorer.score(listing, cand_dict)
                scored.append(rec)

            # Pick the best representative per model
            if scored:
                best = max(scored, key=lambda r: r.score)
                if best.score > -0.1:  # Allow slight negatives for cross-vehicle
                    best_per_model.append(best)

        # Rank across models
        best_per_model.sort(key=lambda r: r.score, reverse=True)
        top = best_per_model[:limit]

        logger.info(
            "cross_vehicle.results",
            listing_id=listing_id,
            segment=segment,
            total_candidates=len(candidates),
            models_found=len(by_model),
            returned=len(top),
        )

        return top
