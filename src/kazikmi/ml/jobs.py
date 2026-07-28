"""Database-backed feature, training and prediction jobs."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from typing import Any

import pandas as pd
import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kazikmi.config import get_settings
from kazikmi.ml.features import FeatureEngine
from kazikmi.ml.predictor import Predictor
from kazikmi.ml.training import ValuationTrainer
from kazikmi.models.listing import Listing, ListingFeatures
from kazikmi.models.operations import ModelRun
from kazikmi.models.prediction import Prediction

logger = structlog.get_logger()


def listing_record(listing: Listing) -> dict[str, Any]:
    """Flatten the trusted ORM row into the feature-engine contract."""
    signals = listing.nlp_signals or {}
    return {
        "id": listing.id,
        "price": listing.price,
        "year": listing.year,
        "km": listing.km,
        "brand_id": listing.brand_id,
        "model_id": listing.model_id,
        "raw_brand": listing.raw_brand,
        "raw_model": listing.raw_model,
        "raw_package": listing.raw_package,
        "fuel_type": listing.fuel_type,
        "transmission": listing.transmission,
        "traction": listing.traction,
        "body_type": listing.body_type,
        "city": listing.city,
        "seller_type": listing.seller_type,
        "damage_level": listing.damage_level,
        "engine_cc": listing.engine_cc,
        "engine_hp": listing.engine_hp,
        "first_seen_at": listing.first_seen_at,
        "listing_date": listing.listing_date,
        "scraped_at": listing.scraped_at,
        "quality_score": listing.quality_score,
        "description_raw": listing.description_raw,
        "positive_signal_count": sum(
            bool(signals.get(name))
            for name in (
                "boyasız",
                "tramersiz",
                "kazasız",
                "değişensiz",
                "bakımlı",
            )
        ),
        "negative_signal_count": sum(
            bool(signals.get(name))
            for name in ("ağır_hasar", "hasarlı", "boya_var", "değişen_var")
        ),
        "trust_score": float(signals.get("trust_score", 1.0)),
    }


async def recompute_listing_features(
    session: AsyncSession,
    listing_id: int = -1,
) -> dict[str, int]:
    stmt = select(Listing).where(Listing.status == "active")
    if listing_id > 0:
        stmt = stmt.where(Listing.id == listing_id)
    listings = list((await session.execute(stmt.limit(20_000))).scalars().all())
    if not listings:
        return {"computed": 0}

    frame = FeatureEngine().compute_batch(
        pd.DataFrame([listing_record(item) for item in listings])
    )
    for row in frame.to_dict(orient="records"):
        existing = await session.get(ListingFeatures, int(row["id"]))
        features = existing or ListingFeatures(listing_id=int(row["id"]))
        features.vehicle_age = _optional_float(row.get("vehicle_age"))
        features.km_per_year = _optional_float(row.get("km_per_year"))
        features.price_per_km = _optional_float(row.get("price_per_km"))
        features.price_zscore = _optional_float(row.get("price_zscore"))
        features.km_zscore = _optional_float(row.get("km_zscore"))
        features.segment_listing_count = _optional_int(row.get("peer_count"))
        features.positive_signal_count = int(row.get("positive_signal_count") or 0)
        features.negative_signal_count = int(row.get("negative_signal_count") or 0)
        features.description_length = _optional_int(row.get("description_length"))
        features.computed_at = datetime.now()
        session.add(features)
    await session.flush()
    return {"computed": len(listings)}


async def train_active_model(
    session: AsyncSession,
    *,
    version: str | None = None,
    minimum_rows: int = 100,
) -> dict[str, Any]:
    version = version or get_settings().ml.current_model_version
    registry = (
        await session.execute(select(ModelRun).where(ModelRun.version == version))
    ).scalar_one_or_none()
    if registry is None:
        registry = ModelRun(version=version, status="training")
        session.add(registry)
    else:
        registry.status = "training"
        registry.error = None
    await session.flush()

    listings = list(
        (
            await session.execute(
                select(Listing).where(
                    Listing.status == "active",
                    Listing.quality_score >= 0.3,
                )
            )
        )
        .scalars()
        .all()
    )
    if len(listings) < minimum_rows:
        registry.status = "insufficient_data"
        registry.sample_count = len(listings)
        registry.error = f"At least {minimum_rows} trusted rows are required"
        await session.flush()
        return {"status": registry.status, "sample_count": len(listings)}

    frame = FeatureEngine().compute_batch(
        pd.DataFrame([listing_record(item) for item in listings])
    )
    try:
        trained = ValuationTrainer().train(frame, version=version)
        if (
            trained.metrics
            and trained.metrics.baseline_mape > 0
            and trained.metrics.mape >= trained.metrics.baseline_mape
        ):
            registry.status = "rejected"
            registry.metrics = asdict(trained.metrics)
            registry.feature_columns = trained.feature_columns
            registry.sample_count = len(listings)
            registry.error = "Candidate did not beat the temporal model-median baseline"
            await session.flush()
            return {
                "status": registry.status,
                "version": version,
                "sample_count": len(listings),
                "metrics": registry.metrics,
            }
        artifact_path = ValuationTrainer().save(trained, version)
    except Exception as exc:
        registry.status = "failed"
        registry.error = str(exc)
        await session.flush()
        raise

    registry.status = (
        "active" if version == get_settings().ml.current_model_version else "ready"
    )
    registry.metrics = asdict(trained.metrics) if trained.metrics else None
    registry.feature_columns = trained.feature_columns
    registry.sample_count = len(listings)
    registry.artifact_path = str(artifact_path)
    registry.trained_at = trained.trained_at
    if registry.status == "active":
        registry.activated_at = datetime.now()
    await session.flush()
    return {
        "status": registry.status,
        "version": version,
        "sample_count": len(listings),
        "metrics": registry.metrics,
    }


async def predict_active_listings(
    session: AsyncSession,
    listing_ids: list[int] | None = None,
) -> dict[str, int]:
    stmt = select(Listing).where(Listing.status == "active")
    if listing_ids:
        stmt = stmt.where(Listing.id.in_(listing_ids))
    listings = list((await session.execute(stmt.limit(20_000))).scalars().all())
    if not listings:
        return {"predicted": 0}

    frame = FeatureEngine().compute_batch(
        pd.DataFrame([listing_record(item) for item in listings])
    )
    predictor = Predictor()
    predicted = predictor.predict_batch(frame)
    version = predictor.model.version or get_settings().ml.current_model_version

    for row in predicted.to_dict(orient="records"):
        listing_id = int(row["id"])
        existing = (
            await session.execute(
                select(Prediction).where(
                    Prediction.listing_id == listing_id,
                    Prediction.model_version == version,
                )
            )
        ).scalar_one_or_none()
        prediction = existing or Prediction(
            listing_id=listing_id,
            model_version=version,
            predicted_price=int(row["predicted_price"]),
            deviation_pct=float(row["deviation_pct"]),
            confidence_score=float(row["confidence_score"]),
            verdict=str(row["verdict"]),
        )
        prediction.predicted_price = int(row["predicted_price"])
        prediction.deviation_pct = float(row["deviation_pct"])
        prediction.confidence_score = float(row["confidence_score"])
        prediction.verdict = str(row["verdict"])
        prediction.predicted_at = datetime.now()
        session.add(prediction)
    await session.flush()
    return {"predicted": len(listings)}


def _optional_float(value: Any) -> float | None:
    return None if value is None or pd.isna(value) else float(value)


def _optional_int(value: Any) -> int | None:
    return None if value is None or pd.isna(value) else int(value)
