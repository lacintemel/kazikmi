"""
Celery task definitions.

Each task represents a unit of work in the data pipeline.
Tasks are designed to be idempotent — safe to retry on failure.

Pipeline flow:
  crawl_segment → [scrape_listing × N] → process_listing → compute_features → run_predictions
"""

from __future__ import annotations

import asyncio
from datetime import datetime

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
    name="kazikmi.queue.tasks.crawl_segment",
    queue="scraping",
    max_retries=2,
)
def crawl_segment(self, filters: dict | None = None, max_pages: int = 50):
    """
    Crawl search result pages for a segment and enqueue individual listings.

    This is the entry point: a scheduled task calls crawl_segment()
    which discovers URLs and creates scrape_listing() tasks.
    """
    from kazikmi.config import get_settings

    if not get_settings().scrape.automated_access_enabled:
        return {"status": "disabled", "reason": "manual_mvp"}

    async def _crawl():
        from datetime import datetime

        from kazikmi.db import get_session_factory
        from kazikmi.ingestion.crawler import ListingCrawler
        from kazikmi.models.operations import PipelineRun

        factory = get_session_factory()
        async with factory() as session:
            run = PipelineRun(
                job_type="crawl_segment",
                status="running",
                scope={"filters": filters, "max_pages": max_pages},
            )
            session.add(run)
            await session.commit()
            run_id = run.id

        crawler = ListingCrawler()
        try:
            urls = await crawler.crawl(filters=filters, max_pages=max_pages)
            logger.info("task.crawl_segment.complete", urls_found=len(urls), filters=filters)

            # Enqueue each URL for scraping
            for url in urls:
                scrape_listing.delay(url, run_id)

            async with factory() as session:
                stored_run = await session.get(PipelineRun, run_id)
                if stored_run:
                    stored_run.status = "completed"
                    stored_run.counters = {"urls_found": len(urls)}
                    stored_run.finished_at = datetime.now()
                    await session.commit()

            return {"run_id": run_id, "urls_found": len(urls), "filters": filters}
        except Exception as exc:
            async with factory() as session:
                stored_run = await session.get(PipelineRun, run_id)
                if stored_run:
                    stored_run.status = "failed"
                    stored_run.error = str(exc)
                    stored_run.finished_at = datetime.now()
                    await session.commit()
            raise
        finally:
            await crawler.close()

    try:
        return _run_async(_crawl())
    except Exception as exc:
        logger.error("task.crawl_segment.failed", error=str(exc), filters=filters)
        raise self.retry(exc=exc, countdown=60) from exc


@app.task(
    bind=True,
    name="kazikmi.queue.tasks.scrape_listing",
    queue="scraping",
    max_retries=3,
    rate_limit="60/m",
)
def scrape_listing(self, url: str, pipeline_run_id: int | None = None):
    """
    Scrape a single listing URL and pass to processing.

    Fetches HTML → parses → validates → sends to process_listing.
    """
    from kazikmi.config import get_settings
    from kazikmi.ingestion.parser import ListingParser, ParsingError
    from kazikmi.ingestion.scraper import BlockedError, Scraper

    if not get_settings().scrape.automated_access_enabled:
        return {"status": "disabled", "reason": "manual_mvp"}

    async def _scrape():
        scraper = Scraper()
        parser = ListingParser()
        try:
            html = await scraper.fetch(url)
            raw_data = parser.parse(html, url)

            logger.info(
                "task.scrape_listing.parsed",
                url=url,
                external_id=raw_data.external_id,
            )

            # Persist raw data first; trusted insertion happens after batch cleaning.
            stage_listing.delay(raw_data.__dict__, pipeline_run_id)

            return {"status": "parsed", "external_id": raw_data.external_id}

        except BlockedError as exc:
            logger.error("task.scrape_listing.blocked", url=url)
            raise self.retry(countdown=300) from exc  # Wait 5 min if blocked

        except ParsingError as e:
            logger.warning("task.scrape_listing.parse_failed", url=url, error=str(e))
            return {"status": "parse_failed", "url": url}

        finally:
            await scraper.close()

    try:
        return _run_async(_scrape())
    except Exception as exc:
        logger.error("task.scrape_listing.failed", url=url, error=str(exc))
        raise self.retry(exc=exc, countdown=30) from exc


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
    from kazikmi.ml.reference_market import pipeline_reference_path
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
            pipeline_reference_path(settings.reference_data.path),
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


@app.task(
    name="kazikmi.queue.tasks.check_price_alerts",
    queue="scraping",
    rate_limit="30/m",
)
def check_price_alerts(limit: int = 100):
    """Refresh active alerts and deliver thresholds through configured SMTP."""

    from kazikmi.config import get_settings

    if not get_settings().scrape.automated_access_enabled:
        return {"status": "disabled", "reason": "manual_mvp"}

    async def _check():

        from sqlalchemy import select

        from kazikmi.db import get_session_factory
        from kazikmi.ingestion.parser import ListingParser
        from kazikmi.ingestion.scraper import Scraper
        from kazikmi.models.operations import PriceAlert
        from kazikmi.notifications import send_price_alert_email
        from kazikmi.processing.validator import validate_raw_listing

        factory = get_session_factory()
        checked = triggered = 0
        scraper = Scraper()
        try:
            async with factory() as session:
                alerts = list(
                    (
                        await session.execute(
                            select(PriceAlert)
                            .where(PriceAlert.is_active.is_(True))
                            .order_by(PriceAlert.last_checked_at.asc().nullsfirst())
                            .limit(limit)
                        )
                    )
                    .scalars()
                    .all()
                )
                parser = ListingParser()
                for alert in alerts:
                    try:
                        html = await scraper.fetch(alert.listing_url)
                        raw = parser.parse(html, alert.listing_url)
                        validated = validate_raw_listing(raw)
                        if validated is None:
                            continue
                        current_price = validated.price
                        alert.last_seen_price = current_price
                        alert.last_checked_at = datetime.now()
                        checked += 1
                        if current_price <= alert.target_price:
                            delivered = send_price_alert_email(
                                recipient=alert.email,
                                listing_url=alert.listing_url,
                                current_price=current_price,
                                target_price=alert.target_price,
                            )
                            if delivered:
                                alert.triggered_at = datetime.now()
                                alert.is_active = False
                                triggered += 1
                    except Exception as exc:
                        logger.warning(
                            "task.price_alert.failed", alert_id=alert.id, error=str(exc)
                        )
                await session.commit()
        finally:
            await scraper.close()
        return {"checked": checked, "triggered": triggered}

    return _run_async(_check())
