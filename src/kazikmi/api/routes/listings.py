"""
CRUD endpoints for listings.

Provides read access to stored listings with filtering, pagination,
and basic statistics.
"""

from __future__ import annotations

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kazikmi.api.schemas import ListingDetail
from kazikmi.db import get_session
from kazikmi.models.listing import Listing

logger = structlog.get_logger()
router = APIRouter()


@router.get("/listings", response_model=list[ListingDetail])
async def list_listings(
    brand: str | None = None,
    model: str | None = None,
    year_min: int | None = None,
    year_max: int | None = None,
    price_min: int | None = None,
    price_max: int | None = None,
    city: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
):
    """List listings with optional filters and pagination."""
    stmt = select(Listing).where(Listing.status == "active")

    if brand:
        stmt = stmt.where(Listing.raw_brand.ilike(f"%{brand}%"))
    if model:
        stmt = stmt.where(Listing.raw_model.ilike(f"%{model}%"))
    if year_min:
        stmt = stmt.where(Listing.year >= year_min)
    if year_max:
        stmt = stmt.where(Listing.year <= year_max)
    if price_min:
        stmt = stmt.where(Listing.price >= price_min)
    if price_max:
        stmt = stmt.where(Listing.price <= price_max)
    if city:
        stmt = stmt.where(Listing.city.ilike(f"%{city}%"))

    stmt = stmt.order_by(Listing.scraped_at.desc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)

    result = await session.execute(stmt)
    listings = result.scalars().all()

    return [
        ListingDetail(
            id=listing.id,
            external_id=listing.external_id,
            url=listing.url,
            raw_title=listing.raw_title,
            brand=listing.raw_brand,
            model=listing.raw_model,
            package=listing.raw_package,
            year=listing.year,
            km=listing.km,
            fuel_type=listing.fuel_type,
            transmission=listing.transmission,
            price=listing.price,
            city=listing.city,
            damage_level=listing.damage_level,
            quality_score=listing.quality_score,
            status=listing.status,
            first_seen_at=listing.first_seen_at,
        )
        for listing in listings
    ]


@router.get("/listings/{listing_id}", response_model=ListingDetail)
async def get_listing(
    listing_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get a single listing by ID."""
    stmt = select(Listing).where(Listing.id == listing_id)
    result = await session.execute(stmt)
    listing = result.scalar_one_or_none()

    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found")

    return ListingDetail(
        id=listing.id,
        external_id=listing.external_id,
        url=listing.url,
        raw_title=listing.raw_title,
        brand=listing.raw_brand,
        model=listing.raw_model,
        package=listing.raw_package,
        year=listing.year,
        km=listing.km,
        fuel_type=listing.fuel_type,
        transmission=listing.transmission,
        traction=listing.traction,
        engine_cc=listing.engine_cc,
        engine_hp=listing.engine_hp,
        body_type=listing.body_type,
        color=listing.color,
        price=listing.price,
        city=listing.city,
        district=listing.district,
        damage_level=listing.damage_level,
        seller_type=listing.seller_type,
        quality_score=listing.quality_score,
        status=listing.status,
        first_seen_at=listing.first_seen_at,
    )


@router.get("/stats")
async def get_stats(session: AsyncSession = Depends(get_session)):
    """Get aggregate statistics about the listing database."""
    total = await session.execute(select(func.count(Listing.id)))
    active = await session.execute(
        select(func.count(Listing.id)).where(Listing.status == "active")
    )
    avg_quality = await session.execute(
        select(func.avg(Listing.quality_score)).where(Listing.quality_score.isnot(None))
    )

    return {
        "total_listings": total.scalar_one(),
        "active_listings": active.scalar_one(),
        "average_quality_score": round(float(avg_quality.scalar_one() or 0), 3),
    }
