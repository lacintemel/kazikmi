"""
Duplicate detection across listings.

Three-tier deduplication:
- Tier 1 (Exact): Same external_id → handled by DB unique constraint
- Tier 2 (Near-exact): Same brand + model + year + km + price + city → fingerprint match
- Tier 3 (Fuzzy): Same brand + model + year, km within 500, price within 5% → flagged for review
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from enum import Enum

import structlog
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kazikmi.models.listing import Listing

logger = structlog.get_logger()


class DuplicateType(str, Enum):
    EXACT = "exact"           # Same external_id
    NEAR_EXACT = "near_exact"  # Same fingerprint
    FUZZY = "fuzzy"           # Similar enough to be suspicious


@dataclass
class DuplicateMatch:
    """A detected duplicate with metadata."""

    existing_listing_id: int
    duplicate_type: DuplicateType
    confidence: float  # 0–1
    details: str


def compute_fingerprint(
    brand_id: int | None,
    model_id: int | None,
    year: int,
    km: int | None,
    price: int,
    city: str | None,
) -> str:
    """
    Compute a deterministic fingerprint for near-exact duplicate detection.

    Two listings with identical fingerprints are almost certainly the same car.
    """
    components = f"{brand_id}:{model_id}:{year}:{km}:{price}:{city}"
    return hashlib.md5(components.encode()).hexdigest()


class Deduplicator:
    """
    Detects duplicate and near-duplicate listings.

    Usage:
        dedup = Deduplicator(session)
        matches = await dedup.find_duplicates(listing_data)
        if matches:
            # Handle duplicates (update existing, skip, or flag)
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def find_duplicates(
        self,
        brand_id: int | None,
        model_id: int | None,
        year: int,
        km: int | None,
        price: int,
        city: str | None,
        external_id: str,
    ) -> list[DuplicateMatch]:
        """
        Check for duplicates across all three tiers.

        Returns list of matches sorted by confidence (highest first).
        """
        matches: list[DuplicateMatch] = []

        # Tier 1: Exact external_id match
        exact = await self._check_exact(external_id)
        if exact:
            matches.append(exact)
            return matches  # No need to check further

        # Tier 2: Near-exact fingerprint
        near = await self._check_near_exact(brand_id, model_id, year, km, price, city)
        matches.extend(near)

        # Tier 3: Fuzzy — same vehicle, similar specs
        if brand_id and model_id:
            fuzzy = await self._check_fuzzy(brand_id, model_id, year, km, price)
            matches.extend(fuzzy)

        # Sort by confidence
        matches.sort(key=lambda m: m.confidence, reverse=True)
        return matches

    async def _check_exact(self, external_id: str) -> DuplicateMatch | None:
        """Tier 1: Check for exact external_id match."""
        stmt = select(Listing.id).where(Listing.external_id == external_id)
        result = await self.session.execute(stmt)
        existing_id = result.scalar_one_or_none()

        if existing_id:
            return DuplicateMatch(
                existing_listing_id=existing_id,
                duplicate_type=DuplicateType.EXACT,
                confidence=1.0,
                details=f"Same external_id: {external_id}",
            )
        return None

    async def _check_near_exact(
        self,
        brand_id: int | None,
        model_id: int | None,
        year: int,
        km: int | None,
        price: int,
        city: str | None,
    ) -> list[DuplicateMatch]:
        """Tier 2: Near-exact match via composite match."""
        if not brand_id or not model_id:
            return []

        conditions = [
            Listing.brand_id == brand_id,
            Listing.model_id == model_id,
            Listing.year == year,
            Listing.price == price,
            Listing.status == "active",
        ]

        if km is not None:
            conditions.append(Listing.km == km)
        if city:
            conditions.append(Listing.city == city)

        stmt = select(Listing.id).where(and_(*conditions)).limit(5)
        result = await self.session.execute(stmt)
        ids = result.scalars().all()

        return [
            DuplicateMatch(
                existing_listing_id=lid,
                duplicate_type=DuplicateType.NEAR_EXACT,
                confidence=0.95,
                details="Identical brand, model, year, km, price, city",
            )
            for lid in ids
        ]

    async def _check_fuzzy(
        self,
        brand_id: int,
        model_id: int,
        year: int,
        km: int | None,
        price: int,
    ) -> list[DuplicateMatch]:
        """
        Tier 3: Fuzzy match — same car, slightly different listing.

        Catches: dealer re-listings, minor price changes, odometer rounding.
        """
        conditions = [
            Listing.brand_id == brand_id,
            Listing.model_id == model_id,
            Listing.year == year,
            Listing.status == "active",
            # Price within ±5%
            Listing.price.between(int(price * 0.95), int(price * 1.05)),
        ]

        if km is not None and km > 0:
            # KM within ±500
            conditions.append(
                Listing.km.between(km - 500, km + 500)
            )

        stmt = select(Listing.id).where(and_(*conditions)).limit(10)
        result = await self.session.execute(stmt)
        ids = result.scalars().all()

        return [
            DuplicateMatch(
                existing_listing_id=lid,
                duplicate_type=DuplicateType.FUZZY,
                confidence=0.7,
                details=f"Similar: same model/year, price ±5%, km ±500",
            )
            for lid in ids
        ]
