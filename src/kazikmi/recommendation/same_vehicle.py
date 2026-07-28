"""
Same-vehicle recommendation engine.

Finds better deals for the exact same vehicle type (brand + model).
"Better" = lower price AND/OR lower km AND/OR less damage
for a similar year.
"""

from __future__ import annotations

import structlog
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from kazikmi.models.listing import Listing
from kazikmi.recommendation.scoring import ScoredRecommendation, ValueScorer

logger = structlog.get_logger()


class SameVehicleRecommender:
    """
    Finds better alternatives for the same vehicle (brand + model).

    Searches for active listings matching the same brand and model,
    within ±1 year, and scores them to find genuinely better deals.
    """

    def __init__(
        self,
        session: AsyncSession,
        scorer: ValueScorer | None = None,
    ) -> None:
        self.session = session
        self.scorer = scorer or ValueScorer()

    async def recommend(
        self,
        listing: dict,
        limit: int = 5,
        year_tolerance: int = 1,
        min_quality: float = 0.5,
    ) -> list[ScoredRecommendation]:
        """
        Find same-vehicle alternatives that are better value.

        Args:
            listing: The reference listing data (dict)
            limit: Max number of recommendations
            year_tolerance: ± years to search
            min_quality: Minimum quality_score for candidates

        Returns:
            List of scored recommendations, sorted by score descending.
            Only returns candidates with positive scores (genuinely better).
        """
        brand_id = listing.get("brand_id")
        model_id = listing.get("model_id")
        year = listing.get("year")
        listing_id = listing.get("id")

        raw_brand = listing.get("raw_brand") or listing.get("brand")
        raw_model = listing.get("raw_model") or listing.get("model")
        if not year or (not model_id and not (raw_brand and raw_model)):
            logger.warning("same_vehicle.missing_identity", listing_id=listing_id)
            return []

        identity_conditions = []
        if brand_id and model_id:
            identity_conditions.append(
                and_(Listing.brand_id == brand_id, Listing.model_id == model_id)
            )
        if raw_brand and raw_model:
            identity_conditions.append(
                and_(
                    func.lower(Listing.raw_brand) == str(raw_brand).lower(),
                    func.lower(Listing.raw_model) == str(raw_model).lower(),
                )
            )

        # Query candidates
        stmt = (
            select(Listing)
            .where(
                and_(
                    or_(*identity_conditions),
                    Listing.year.between(year - year_tolerance, year + year_tolerance),
                    Listing.status == "active",
                    Listing.quality_score >= min_quality,
                )
            )
            .limit(200)  # Cap candidates for performance
        )

        if listing_id:
            stmt = stmt.where(Listing.id != listing_id)

        result = await self.session.execute(stmt)
        candidates = result.scalars().all()

        if not candidates:
            logger.info("same_vehicle.no_candidates", listing_id=listing_id)
            return []

        # Score each candidate
        scored = []
        for candidate in candidates:
            cand_dict = {
                "id": candidate.id,
                "price": candidate.price,
                "km": candidate.km,
                "year": candidate.year,
                "damage_level": candidate.damage_level,
                "city": candidate.city,
                "first_seen_at": candidate.first_seen_at,
                "url": candidate.url,
                "raw_title": candidate.raw_title,
            }

            rec = self.scorer.score(listing, cand_dict)

            # Only include genuinely better alternatives
            if rec.score > 0:
                scored.append(rec)

        # Sort by score, return top N
        scored.sort(key=lambda r: r.score, reverse=True)
        top = scored[:limit]

        logger.info(
            "same_vehicle.results",
            listing_id=listing_id,
            candidates_found=len(candidates),
            positive_recs=len(scored),
            returned=len(top),
        )

        return top
