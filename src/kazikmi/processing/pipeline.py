"""Staging, market cleaning and trusted-listing promotion services."""

from __future__ import annotations

from dataclasses import asdict
from datetime import date, datetime
from typing import Any

import pandas as pd
import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kazikmi.ingestion.parser import RawListingData
from kazikmi.models.listing import Listing
from kazikmi.models.operations import PipelineRun, RawListing, RejectedListing
from kazikmi.models.price_history import PriceHistory
from kazikmi.models.vehicle import Brand, Model
from kazikmi.processing.cleaner import clean_listing
from kazikmi.processing.iqr_filter import IQRFilterConfig, clean_market_data
from kazikmi.processing.nlp_extractor import DescriptionAnalyzer
from kazikmi.processing.normalizer import VehicleNormalizer
from kazikmi.processing.validator import validate_raw_listing

logger = structlog.get_logger()


async def stage_raw_listing(
    session: AsyncSession,
    payload: dict[str, Any],
    *,
    pipeline_run_id: int | None = None,
) -> RawListing:
    """Persist a parsed observation without declaring it trusted."""
    raw = RawListingData(**payload)
    staged = RawListing(
        source="import",
        pipeline_run_id=pipeline_run_id,
        external_id=raw.external_id,
        url=raw.url,
        payload=asdict(raw),
        status="staged",
    )
    session.add(staged)
    await session.flush()
    return staged


def prepare_for_cleaning(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Validate, normalize and enrich one raw payload for batch filtering."""
    raw = RawListingData(**payload)
    validated = validate_raw_listing(raw)
    if validated is None:
        return None

    listing = clean_listing(validated.model_dump())
    vehicle = VehicleNormalizer.from_json().normalize(listing["raw_title"])
    listing.update(
        {
            # JSON IDs are matching hints only; trusted FK IDs are resolved from DB.
            "brand_id": None,
            "model_id": None,
            "package_id": None,
            "raw_brand": vehicle.brand_name,
            "raw_model": vehicle.model_name,
            "raw_package": vehicle.package_name,
        }
    )

    nlp = DescriptionAnalyzer().analyze(listing.get("description"))
    listing["nlp_signals"] = {**nlp.signals, "trust_score": nlp.trust_score}
    listing["positive_signal_count"] = nlp.positive_count
    listing["negative_signal_count"] = nlp.negative_count
    listing["quality_score"] = min(
        float(listing.get("quality_score") or 1.0), nlp.trust_score
    )
    listing["damage_level"] = max(
        int(listing.get("damage_level") or 0),
        DescriptionAnalyzer().detect_damage_from_text(listing.get("description")),
    )
    return listing


async def _resolve_taxonomy_ids(
    session: AsyncSession,
    brand_name: str | None,
    model_name: str | None,
) -> tuple[int | None, int | None]:
    if not brand_name:
        return None, None
    brand = (
        await session.execute(select(Brand).where(Brand.name == brand_name))
    ).scalar_one_or_none()
    if brand is None:
        return None, None
    if not model_name:
        return brand.id, None
    model = (
        await session.execute(
            select(Model).where(Model.brand_id == brand.id, Model.name == model_name)
        )
    ).scalar_one_or_none()
    return brand.id, model.id if model else None


async def promote_listing(session: AsyncSession, data: dict[str, Any]) -> Listing:
    """Upsert one cleaned row and append a price observation when it changed."""
    brand_id, model_id = await _resolve_taxonomy_ids(
        session, data.get("raw_brand"), data.get("raw_model")
    )
    existing = (
        await session.execute(
            select(Listing).where(Listing.external_id == data["external_id"])
        )
    ).scalar_one_or_none()

    fields = {
        "url": data["url"],
        "raw_title": data["raw_title"],
        "raw_brand": data.get("raw_brand"),
        "raw_model": data.get("raw_model"),
        "raw_package": data.get("raw_package"),
        "brand_id": brand_id,
        "model_id": model_id,
        "year": data["year"],
        "km": data.get("km"),
        "fuel_type": data.get("fuel_type"),
        "transmission": data.get("transmission"),
        "traction": data.get("traction"),
        "engine_cc": data.get("engine_cc"),
        "engine_hp": data.get("engine_hp"),
        "body_type": data.get("body_type"),
        "color": data.get("color"),
        "price": data["price"],
        "city": data.get("city"),
        "district": data.get("district"),
        "damage_level": data.get("damage_level", 0),
        "nlp_signals": data.get("nlp_signals", {}),
        "description_raw": data.get("description"),
        "seller_type": data.get("seller_type"),
        "seller_id": data.get("seller_id"),
        "quality_score": data.get("quality_score"),
        "validation_flags": data.get("validation_flags", []),
    }

    price_changed = existing is None or existing.price != data["price"]
    if existing is None:
        listing = Listing(external_id=data["external_id"], **fields)
        session.add(listing)
    else:
        listing = existing
        for name, value in fields.items():
            setattr(listing, name, value)
        listing.last_seen_at = datetime.now()
        listing.scraped_at = datetime.now()
        listing.status = "active"

    await session.flush()
    if price_changed:
        session.add(PriceHistory(listing_id=listing.id, price=listing.price))
    return listing


async def clean_staged_batch(
    session: AsyncSession,
    *,
    batch_size: int = 2000,
) -> dict[str, Any]:
    """Clean staged rows in a batch and promote only accepted observations."""
    run = PipelineRun(job_type="clean_staged", status="running", counters={})
    session.add(run)
    await session.flush()

    staged_rows = list(
        (
            await session.execute(
                select(RawListing)
                .where(RawListing.status == "staged")
                .order_by(RawListing.staged_at)
                .limit(batch_size)
            )
        )
        .scalars()
        .all()
    )
    prepared: list[dict[str, Any]] = []
    invalid: list[RawListing] = []
    by_id = {row.id: row for row in staged_rows}

    for row in staged_rows:
        data = prepare_for_cleaning(row.payload)
        if data is None:
            invalid.append(row)
            continue
        data["_staging_id"] = row.id
        prepared.append(data)

    promoted = 0
    rejected_count = 0
    report: dict[str, Any] = {}
    try:
        for row in invalid:
            await _reject(session, row, run.id, "validation_failed", row.payload)
            rejected_count += 1

        if prepared:
            config = IQRFilterConfig(
                primary_group_columns=(
                    "raw_brand",
                    "raw_model",
                    "year",
                    "fuel_type",
                    "transmission",
                ),
                fallback_group_columns=("raw_brand", "raw_model"),
                fallback_group_levels=(("raw_brand",),),
            )
            result = clean_market_data(pd.DataFrame(prepared), config)
            report = result.report.to_dict()

            for data in result.cleaned.to_dict(orient="records"):
                staging_id = int(data.pop("_staging_id"))
                data = _json_safe(data)
                row = by_id[staging_id]
                await promote_listing(session, data)
                row.status = "promoted"
                row.processed_at = datetime.now()
                row.processing_run_id = run.id
                promoted += 1

            for rejected in result.rejected.to_dict(orient="records"):
                staging_value = rejected.pop("_staging_id", None)
                if pd.isna(staging_value):
                    continue
                row = by_id[int(staging_value)]
                reason = str(rejected.pop("_removal_reason", "market_filter_rejected"))
                await _reject(session, row, run.id, reason, _json_safe(rejected))
                rejected_count += 1

        run.status = "completed"
        run.counters = {
            "staged": len(staged_rows),
            "promoted": promoted,
            "rejected": rejected_count,
            **report,
        }
        run.finished_at = datetime.now()
        await session.flush()
        return {"run_id": run.id, **run.counters}
    except Exception as exc:
        run.status = "failed"
        run.error = str(exc)
        run.finished_at = datetime.now()
        await session.flush()
        logger.exception("pipeline.clean_failed", run_id=run.id)
        raise


async def _reject(
    session: AsyncSession,
    row: RawListing,
    run_id: int,
    reason: str,
    payload: dict[str, Any],
) -> None:
    row.status = "rejected"
    row.rejection_reason = reason
    row.processed_at = datetime.now()
    row.processing_run_id = run_id
    session.add(
        RejectedListing(
            raw_listing_id=row.id,
            pipeline_run_id=run_id,
            reason=reason,
            payload=payload,
        )
    )


def _json_safe(value: Any) -> Any:
    """Convert Pandas/NumPy values to JSONB-safe Python primitives."""
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if hasattr(value, "item"):
        return value.item()
    return value
