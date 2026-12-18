"""Publish trusted pipeline listings as a privacy-light reference sidecar."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Iterable, Mapping
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import fcntl
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kazikmi.models.listing import Listing
from kazikmi.ml.vehicle_catalog import (
    BMW_PACKAGE_ONLY_SERIES,
    normalize_vehicle_brand,
    normalize_vehicle_catalog_entry,
)

PIPELINE_REFERENCE_COLUMNS = [
    "reference_id",
    "brand",
    "series",
    "variant",
    "package",
    "year",
    "km",
    "transmission",
    "fuel_type",
    "body_type",
    "color",
    "engine_cc",
    "engine_hp",
    "painted_count",
    "changed_count",
    "damage_level",
    "damage_known",
    "seller_type",
    "previous_price",
    "price",
    "source_confidence",
    "match_level",
    "reference_period",
    "data_origin",
    "city",
    "observed_at",
    "series_unknown",
]
EXTERNAL_REFERENCE_ID_OFFSET = 1_000_000_000_000


def _confidence_label(quality_score: float) -> str:
    if quality_score >= 0.85:
        return "Yüksek"
    if quality_score >= 0.65:
        return "Orta"
    return "Düşük"


def _reference_period(value: object) -> str:
    if isinstance(value, datetime):
        return value.strftime("%Y-%m")
    parsed = pd.to_datetime(value, errors="coerce")
    return parsed.strftime("%Y-%m") if not pd.isna(parsed) else "bilinmiyor"


def pipeline_rows_to_reference(rows: Iterable[Mapping[str, Any]]) -> pd.DataFrame:
    """Convert selected listing rows to the application's reference contract."""
    converted: list[dict[str, Any]] = []
    for row in rows:
        brand = normalize_vehicle_brand(row["raw_brand"])
        catalog = normalize_vehicle_catalog_entry(
            brand,
            row["raw_model"],
            row.get("raw_package"),
            variant=row.get("variant"),
        )
        if catalog is None:
            continue
        quality = float(row["quality_score"])
        converted.append(
            {
                # Imported reference IDs are positive. Negative DB IDs provide a
                # stable, collision-free identity across repeated synchronizations.
                "reference_id": -abs(int(row["id"])),
                "brand": brand,
                "series": catalog.series,
                "variant": catalog.variant,
                "package": catalog.package,
                "year": int(row["year"]),
                "km": int(row["km"]),
                "transmission": row.get("transmission"),
                "fuel_type": row.get("fuel_type"),
                "body_type": row.get("body_type"),
                "color": row.get("color"),
                "engine_cc": row.get("engine_cc"),
                "engine_hp": row.get("engine_hp"),
                "painted_count": pd.NA,
                "changed_count": pd.NA,
                "damage_level": int(row.get("damage_level") or 0),
                "damage_known": bool((row.get("damage_level") or 0) > 0),
                "seller_type": row.get("seller_type"),
                # A first observation is not a historical price. Keeping this
                # empty prevents a fabricated change from entering market charts.
                "previous_price": pd.NA,
                "price": int(row["price"]),
                "source_confidence": _confidence_label(quality),
                "match_level": "pipeline_verified",
                "reference_period": _reference_period(row.get("last_seen_at")),
                "data_origin": "application_pipeline",
            }
        )
    return pd.DataFrame(converted, columns=PIPELINE_REFERENCE_COLUMNS)


def _write_atomic(frame: pd.DataFrame, output: Path) -> None:
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=f".{output.stem}.",
            suffix=".csv.gz",
            dir=output.parent,
            delete=False,
        ) as temporary:
            temporary_name = temporary.name
        frame.to_csv(
            temporary_name,
            index=False,
            compression={"method": "gzip", "compresslevel": 9, "mtime": 0},
        )
        os.chmod(temporary_name, 0o644)
        os.replace(temporary_name, output)
    finally:
        if temporary_name and os.path.exists(temporary_name):
            os.unlink(temporary_name)


@contextmanager
def _artifact_lock(output: Path):
    """Serialize internal and external partition updates across processes."""
    lock_path = output.resolve().with_name(f".{output.name}.lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a", encoding="utf-8") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def publish_reference_origin(
    frame: pd.DataFrame,
    output: Path,
    *,
    origin: str,
) -> None:
    """Replace the entire Neon snapshot or one legacy sidecar partition."""
    from kazikmi.config import NEON_MARKET_FILE

    if output.name == NEON_MARKET_FILE:
        if origin != "neon" or frame.empty or not frame["data_origin"].eq("neon").all():
            raise ValueError("Neon önbelleği yalnızca doğrulanmış Neon ilanlarıyla yenilenebilir")
        with _artifact_lock(output):
            _write_atomic(frame.drop_duplicates("reference_id", keep="last"), output)
        return
    with _artifact_lock(output):
        if output.is_file():
            existing = pd.read_csv(output, compression="infer", low_memory=False)
            if "data_origin" in existing.columns:
                existing = existing.loc[~existing["data_origin"].eq(origin)]
                frame = pd.concat([existing, frame], ignore_index=True, sort=False)
        frame = frame.drop_duplicates(subset=["reference_id"], keep="last")
        _write_atomic(frame.reindex(columns=PIPELINE_REFERENCE_COLUMNS), output)


def _external_damage_level(row: Mapping[str, Any]) -> int:
    if bool(row.get("heavy_damage")):
        return 4
    changed = max(0, int(row.get("changed_parts") or 0))
    painted = max(0, int(row.get("painted_parts") or 0))
    total = changed + painted
    if total == 0:
        return 0
    if total == 1:
        return 1
    if total <= 3:
        return 2
    if total <= 6:
        return 3
    return 4


def external_pipeline_rows_to_reference(
    rows: Iterable[Mapping[str, Any]],
    *,
    structured: bool = False,
) -> pd.DataFrame:
    """Convert the standalone kazikmi-data-pipeline database contract."""
    converted: list[dict[str, Any]] = []
    for row in rows:
        brand = normalize_vehicle_brand(row["brand"])
        if not brand:
            continue
        if structured:
            # In Neon these are separate source fields. A missing model does
            # not turn a trim into an engine, or an engine into a series.
            series, variant, package = row.get("series"), row.get("model"), row.get("trim")
            label = (series or "").strip().casefold()
            if (brand.casefold() == "bmw" and label in BMW_PACKAGE_ONLY_SERIES) or (
                brand.casefold() == "maserati" and label == "4 serisi"
            ):
                continue
        else:
            catalog = normalize_vehicle_catalog_entry(
                brand,
                row.get("series") or row.get("model"),
                row.get("trim"),
                variant=row.get("variant") or (
                    row.get("model") if row.get("series") and row["series"] != row.get("model") else None
                ),
                title=row.get("title"),
            )
            if catalog is None:
                continue
            series, variant, package = catalog
        converted.append(
            {
                "reference_id": -(EXTERNAL_REFERENCE_ID_OFFSET + int(row["id"])),
                "brand": brand,
                "series": series,
                "variant": variant,
                "package": package,
                "year": int(row["year"]),
                "km": int(row["km"]),
                "transmission": row.get("transmission"),
                "fuel_type": row.get("fuel"),
                "body_type": row.get("body_type"),
                "color": pd.NA,
                "engine_cc": pd.NA,
                "engine_hp": pd.NA,
                "painted_count": row.get("painted_parts"),
                "changed_count": row.get("changed_parts"),
                "damage_level": _external_damage_level(row),
                "damage_known": any(
                    row.get(field) is not None
                    for field in ("heavy_damage", "painted_parts", "changed_parts")
                ),
                "seller_type": pd.NA,
                "previous_price": row.get("previous_price"),
                "price": int(row["price"]),
                # Rows in listings have already passed the standalone
                # pipeline's staging and approval boundary.
                "source_confidence": "Orta",
                "match_level": "pipeline_observed",
                "reference_period": _reference_period(row.get("seen_at")),
                "data_origin": "data_pipeline",
                "city": row.get("city"),
                "series_unknown": bool(row.get("has_series") and not row.get("series")),
                "observed_at": str(row["seen_at"])[:10] if row.get("seen_at") else None,
            }
        )
    return pd.DataFrame(converted, columns=PIPELINE_REFERENCE_COLUMNS)


async def sync_pipeline_reference(
    session: AsyncSession,
    output: Path,
    *,
    minimum_quality: float = 0.65,
) -> dict[str, Any]:
    """Export eligible active listings without mutating the source database."""
    statement = (
        select(
            Listing.id,
            Listing.raw_brand,
            Listing.raw_model,
            Listing.raw_package,
            Listing.year,
            Listing.km,
            Listing.transmission,
            Listing.fuel_type,
            Listing.body_type,
            Listing.color,
            Listing.engine_cc,
            Listing.engine_hp,
            Listing.damage_level,
            Listing.seller_type,
            Listing.price,
            Listing.quality_score,
            Listing.last_seen_at,
        )
        .where(
            Listing.status == "active",
            Listing.raw_brand.isnot(None),
            Listing.raw_model.isnot(None),
            Listing.km.isnot(None),
            Listing.quality_score.isnot(None),
            Listing.quality_score >= minimum_quality,
        )
        .order_by(Listing.id)
    )
    result = await session.execute(statement)
    rows = result.mappings().all()
    frame = pipeline_rows_to_reference(dict(row) for row in rows)
    publish_reference_origin(frame, output, origin="application_pipeline")
    return {
        "status": "completed",
        "eligible_rows": len(frame),
        "minimum_quality": minimum_quality,
        "output": str(output.resolve()),
    }
