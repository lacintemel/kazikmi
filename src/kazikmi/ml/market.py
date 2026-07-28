"""Comparable-market lookup and robust statistics for live valuation."""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import mean, median, pstdev
from typing import Any

import numpy as np
import structlog
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from kazikmi.models.listing import Listing
from kazikmi.recommendation.segment_map import get_competing_models, get_segment

logger = structlog.get_logger()


@dataclass
class MarketSnapshot:
    """Robust peer statistics calculated from trusted active listings."""

    scope: str = "none"
    peers: list[Listing] = field(default_factory=list)
    median_price: int | None = None
    q1_price: int | None = None
    q3_price: int | None = None
    mean_price: float | None = None
    price_std: float | None = None
    km_mean: float | None = None
    km_std: float | None = None

    @property
    def peer_count(self) -> int:
        return len(self.peers)

    @classmethod
    def from_peers(cls, peers: list[Listing], *, scope: str) -> MarketSnapshot:
        prices = [int(peer.price) for peer in peers if peer.price and peer.price > 0]
        kms = [float(peer.km) for peer in peers if peer.km is not None and peer.km >= 0]
        if not prices:
            return cls(scope=scope, peers=[])

        return cls(
            scope=scope,
            peers=peers,
            median_price=int(round(median(prices))),
            q1_price=int(round(float(np.percentile(prices, 25)))),
            q3_price=int(round(float(np.percentile(prices, 75)))),
            mean_price=mean(prices),
            price_std=pstdev(prices) if len(prices) > 1 else 0.0,
            km_mean=mean(kms) if kms else None,
            km_std=pstdev(kms) if len(kms) > 1 else 0.0,
        )

    def feature_stats(self, listing: dict[str, Any]) -> dict[str, Any]:
        """Return inference statistics that do not reveal the asking price."""
        km_percentile = 50.0
        listing_km = listing.get("km")
        peer_kms = sorted(peer.km for peer in self.peers if peer.km is not None)
        if listing_km is not None and peer_kms:
            km_percentile = 100 * sum(km <= listing_km for km in peer_kms) / len(peer_kms)
        return {
            "peer_count": self.peer_count,
            "km_mean": self.km_mean,
            "km_std": self.km_std,
            "km_percentile": km_percentile,
            "segment": listing.get("segment"),
            "listing_age_days": 0,
            "price_change_count": 0,
            "market_trend_30d": 0.0,
        }


class MarketService:
    """Find the narrowest sufficiently populated comparable peer group."""

    def __init__(self, session: AsyncSession, *, minimum_peers: int = 5) -> None:
        self.session = session
        self.minimum_peers = minimum_peers

    async def snapshot(self, listing: dict[str, Any]) -> MarketSnapshot:
        year = int(listing.get("year") or 0)
        brand = listing.get("raw_brand") or listing.get("brand")
        model = listing.get("raw_model") or listing.get("model")
        model_id = listing.get("model_id")

        base = [
            Listing.status == "active",
            Listing.price > 0,
            or_(Listing.quality_score.is_(None), Listing.quality_score >= 0.5),
        ]
        if year:
            base.append(Listing.year.between(year - 2, year + 2))

        scopes: list[tuple[str, Any]] = []
        if model_id:
            scopes.append(("model", Listing.model_id == model_id))
        if brand and model:
            scopes.append(
                (
                    "model_name",
                    and_(
                        func.lower(Listing.raw_brand) == str(brand).lower(),
                        func.lower(Listing.raw_model) == str(model).lower(),
                    ),
                )
            )

        segment = get_segment(str(brand) if brand else None, str(model) if model else None)
        competitors = get_competing_models(segment) if segment else []
        competitor_pairs = [item.split(":", 1) for item in competitors if ":" in item]
        if competitor_pairs:
            segment_condition = or_(
                *[
                    and_(
                        func.lower(Listing.raw_brand) == peer_brand.lower(),
                        func.lower(Listing.raw_model) == peer_model.lower(),
                    )
                    for peer_brand, peer_model in competitor_pairs
                ]
            )
            scopes.append(("segment", segment_condition))
        if brand:
            scopes.append(("brand", func.lower(Listing.raw_brand) == str(brand).lower()))

        best = MarketSnapshot()
        for scope, identity_condition in scopes:
            stmt = (
                select(Listing)
                .where(*base, identity_condition)
                .order_by(Listing.scraped_at.desc())
                .limit(1000)
            )
            result = await self.session.execute(stmt)
            snapshot = MarketSnapshot.from_peers(list(result.scalars().all()), scope=scope)
            if snapshot.peer_count > best.peer_count:
                best = snapshot
            if snapshot.peer_count >= self.minimum_peers:
                logger.info("market.snapshot", scope=scope, peers=snapshot.peer_count)
                return snapshot

        logger.info("market.snapshot_sparse", scope=best.scope, peers=best.peer_count)
        return best
