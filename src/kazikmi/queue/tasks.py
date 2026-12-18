"""
Celery task definitions.

Each task represents a unit of work in the data pipeline.
Tasks are designed to be idempotent — safe to retry on failure.
"""

from __future__ import annotations

import asyncio

import structlog

from kazikmi.queue.broker import app

logger = structlog.get_logger()


def _run_async(coro):
    """Run an async function from synchronous Celery task context."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


@app.task(
    bind=True,
    name="kazikmi.queue.tasks.stage_listing",
    queue="processing",
    max_retries=2,
)
def stage_listing(self, raw_data: dict, pipeline_run_id: int | None = None):
    """Write one parsed observation to the raw staging table."""

    async def _stage():
        from kazikmi.db import get_session_factory
        from kazikmi.processing.pipeline import stage_raw_listing

        factory = get_session_factory()
        async with factory() as session:
            staged = await stage_raw_listing(
                session, raw_data, pipeline_run_id=pipeline_run_id
            )
            await session.commit()
            return {"status": "staged", "staging_id": staged.id}

    try:
        return _run_async(_stage())
    except Exception as exc:
        logger.error("task.stage_listing.failed", error=str(exc))
        raise self.retry(exc=exc, countdown=30) from exc


@app.task(
    bind=True,
    name="kazikmi.queue.tasks.process_listing",
    queue="processing",
    max_retries=2,
)
def process_listing(self, raw_data: dict):
    """Backward-compatible alias that now routes through staging."""
    try:
        return stage_listing.run(raw_data)
    except Exception as exc:
        raise self.retry(exc=exc, countdown=30) from exc


@app.task(
    bind=True,
    name="kazikmi.queue.tasks.clean_staged_listings",
    queue="processing",
    max_retries=1,
)
def clean_staged_listings(self, batch_size: int = 2000):
    """Batch-clean staged rows, audit rejections and promote trusted rows."""

    async def _clean():
        from datetime import datetime

        from kazikmi.db import get_session_factory
        from kazikmi.models.operations import PipelineRun
        from kazikmi.processing.pipeline import clean_staged_batch

        factory = get_session_factory()
        async with factory() as session:
            try:
                result = await clean_staged_batch(session, batch_size=batch_size)
                await session.commit()
            except Exception as exc:
                await session.rollback()
                session.add(
                    PipelineRun(
                        job_type="clean_staged",
                        status="failed",
                        scope={"batch_size": batch_size},
                        error=str(exc),
                        finished_at=datetime.now(),
                    )
                )
                await session.commit()
                raise

        from kazikmi.config import get_settings
        from kazikmi.ml.reference_market import pipeline_reference_path
        from kazikmi.processing.reference_sync import sync_pipeline_reference

        reference_settings = get_settings().reference_data
        if reference_settings.pipeline_sync_enabled:
            async with factory() as session:
                result["reference_sync"] = await sync_pipeline_reference(
                    session,
                    pipeline_reference_path(reference_settings.path),
                    minimum_quality=reference_settings.pipeline_min_quality,
                )
        return result

    try:
        return _run_async(_clean())
    except Exception as exc:
        logger.error("task.clean_staged.failed", error=str(exc))
        raise self.retry(exc=exc, countdown=120) from exc


@app.task(
    bind=True,
    name="kazikmi.queue.tasks.sync_external_pipeline_reference",
    queue="processing",
    max_retries=2,
)
def sync_external_pipeline_reference(self):
    """Refresh the separate reference sidecar from external PostgreSQL."""
    from kazikmi.config import get_settings
    from kazikmi.processing.external_pipeline import import_pipeline_database

    settings = get_settings()
    pipeline_settings = settings.pipeline
    if not pipeline_settings.sync_enabled:
        return {"status": "disabled", "reason": "pipeline_sync_disabled"}
    if not pipeline_settings.configured:
        return {"status": "disabled", "reason": "pipeline_database_not_configured"}

    try:
        return import_pipeline_database(
            pipeline_settings.connection_kwargs(),
            settings.reference_data.external_output,
        )
    except Exception as exc:
        logger.error("task.pipeline_reference_sync.failed", error=str(exc))
        raise self.retry(exc=exc, countdown=60) from exc


@app.task(
    name="kazikmi.queue.tasks.compute_features",
    queue="ml",
)
def compute_features(listing_id: int):
    """
    Compute derived features for a single listing.

    Called after processing, or as a batch backfill job.
    """
    async def _compute():
        from kazikmi.db import get_session_factory
        from kazikmi.ml.jobs import recompute_listing_features

        factory = get_session_factory()
        async with factory() as session:
            result = await recompute_listing_features(session, listing_id)
            await session.commit()
            return result

    logger.info("task.compute_features", listing_id=listing_id)
    return _run_async(_compute())


@app.task(
    name="kazikmi.queue.tasks.run_predictions",
    queue="ml",
)
def run_predictions(listing_ids: list[int]):
    """
    Run ML predictions for a batch of listings.

    Called periodically or on-demand for new listings.
    """
    async def _predict():
        from kazikmi.db import get_session_factory
        from kazikmi.ml.jobs import predict_active_listings

        factory = get_session_factory()
        async with factory() as session:
            result = await predict_active_listings(session, listing_ids or None)
            await session.commit()
            return result

    logger.info("task.run_predictions", count=len(listing_ids))
    return _run_async(_predict())


@app.task(
    bind=True,
    name="kazikmi.queue.tasks.train_valuation_model",
    queue="ml",
    max_retries=0,
    time_limit=7200,
    soft_time_limit=7000,
)
def train_valuation_model(
    self,
    version: str | None = None,
    minimum_rows: int = 100,
):
    """Train and register the active leakage-safe valuation model."""

    async def _train():
        from kazikmi.db import get_session_factory
        from kazikmi.ml.jobs import train_active_model

        factory = get_session_factory()
        async with factory() as session:
            try:
                result = await train_active_model(
                    session, version=version, minimum_rows=minimum_rows
                )
                await session.commit()
                return result
            except Exception:
                # Preserve the failed registry entry for operational diagnosis.
                await session.commit()
                raise

    return _run_async(_train())
