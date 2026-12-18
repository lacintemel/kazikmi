"""Read the approved projection only while its Neon baseline still matches."""

import asyncio
from datetime import date

import sqlalchemy as sa
from sqlalchemy.exc import SQLAlchemyError

from kazikmi.db import get_session_factory
from kazikmi.models.indices import current, history


def projection_query(brand: str, series: str, year: int, detail: dict):
    latest = detail.get("latest")
    if not latest:
        return None
    month = latest[:7]
    base = next((v for v in detail["months"] if v["label"] == month), None)
    if not base or base["count"] < 3:
        return None
    return (
        sa.select(
            history.c.base_period,
            history.c.target_period,
            history.c.segment,
            history.c.base_price,
            history.c.sample_count,
            history.c.estimated_price,
            history.c.steps,
        )
        .select_from(current.join(history))
        .where(
            current.c.brand == brand,
            current.c.series == series,
            current.c.year == year,
            history.c.base_period == date.fromisoformat(month + "-01"),
            history.c.base_price == base["price"],
            history.c.sample_count == base["count"],
        )
    )


async def published_estimate(
    brand: str, series: str, year: int, detail: dict
) -> dict | None:
    query = projection_query(brand, series, year, detail)
    if query is None:
        return None
    try:
        async with asyncio.timeout(3), get_session_factory()() as session:
            row = (await session.execute(query)).mappings().one_or_none()
            return dict(row) if row else None
    except (SQLAlchemyError, TimeoutError, OSError):
        # The local Neon observations remain usable during an index database outage.
        return None
