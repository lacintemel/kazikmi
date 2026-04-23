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
    from kazikmi.ingestion.crawler import ListingCrawler

    async def _crawl():
        crawler = ListingCrawler()
        try:
            urls = await crawler.crawl(filters=filters, max_pages=max_pages)
            logger.info("task.crawl_segment.complete", urls_found=len(urls), filters=filters)

            # Enqueue each URL for scraping
            for url in urls:
                scrape_listing.delay(url)

            return {"urls_found": len(urls), "filters": filters}
        finally:
            await crawler.close()

    try:
        return _run_async(_crawl())
    except Exception as exc:
        logger.error("task.crawl_segment.failed", error=str(exc), filters=filters)
        raise self.retry(exc=exc, countdown=60)


@app.task(
    bind=True,
    name="kazikmi.queue.tasks.scrape_listing",
    queue="scraping",
    max_retries=3,
    rate_limit="60/m",
)
def scrape_listing(self, url: str):
    """
    Scrape a single listing URL and pass to processing.

    Fetches HTML → parses → validates → sends to process_listing.
    """
    from kazikmi.ingestion.parser import ListingParser, ParsingError
    from kazikmi.ingestion.scraper import BlockedError, Scraper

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

            # Send to processing pipeline
            process_listing.delay(raw_data.__dict__)

            return {"status": "parsed", "external_id": raw_data.external_id}

        except BlockedError:
            logger.error("task.scrape_listing.blocked", url=url)
            raise self.retry(countdown=300)  # Wait 5 min if blocked

        except ParsingError as e:
            logger.warning("task.scrape_listing.parse_failed", url=url, error=str(e))
            return {"status": "parse_failed", "url": url}

        finally:
            await scraper.close()

    try:
        return _run_async(_scrape())
    except Exception as exc:
        logger.error("task.scrape_listing.failed", url=url, error=str(exc))
        raise self.retry(exc=exc, countdown=30)


@app.task(
    bind=True,
    name="kazikmi.queue.tasks.process_listing",
    queue="processing",
    max_retries=2,
)
def process_listing(self, raw_data: dict):
    """
    Full processing pipeline for a single listing:
    1. Validate (Pydantic)
    2. Clean (canonical mappings)
    3. Normalize (brand/model resolution)
    4. NLP analysis (description signals)
    5. Deduplicate check
    6. Store in database
    """
    from kazikmi.ingestion.parser import RawListingData
    from kazikmi.processing.cleaner import clean_listing
    from kazikmi.processing.nlp_extractor import DescriptionAnalyzer
    from kazikmi.processing.normalizer import VehicleNormalizer
    from kazikmi.processing.validator import validate_raw_listing

    external_id = raw_data.get("external_id", "unknown")
    log = logger.bind(external_id=external_id)

    try:
        # Step 1: Reconstruct raw data
        raw = RawListingData(**raw_data)

        # Step 2: Validate
        validated = validate_raw_listing(raw)
        if validated is None:
            log.warning("task.process.validation_failed")
            return {"status": "validation_failed", "external_id": external_id}

        # Step 3: Clean
        listing_data = clean_listing(validated.model_dump())

        # Step 4: Normalize brand/model
        normalizer = VehicleNormalizer.from_json()
        vehicle = normalizer.normalize(listing_data["raw_title"])
        listing_data["brand_id"] = vehicle.brand_id
        listing_data["model_id"] = vehicle.model_id
        listing_data["package_id"] = vehicle.package_id
        listing_data["raw_brand"] = vehicle.brand_name
        listing_data["raw_model"] = vehicle.model_name
        listing_data["raw_package"] = vehicle.package_name

        # Step 5: NLP analysis
        nlp = DescriptionAnalyzer()
        nlp_result = nlp.analyze(listing_data.get("description"))
        listing_data["nlp_signals"] = nlp_result.signals
        listing_data["quality_score"] = min(
            listing_data.get("quality_score", 1.0),
            nlp_result.trust_score,
        )

        # Update damage level with text-based detection
        text_damage = nlp.detect_damage_from_text(listing_data.get("description"))
        listing_data["damage_level"] = max(
            listing_data.get("damage_level", 0),
            text_damage,
        )

        # Step 6: Store in DB (async)
        async def _store():
            from sqlalchemy import text as sql_text

            from kazikmi.db import get_session_factory
            from kazikmi.models.listing import Listing

            factory = get_session_factory()
            async with factory() as session:
                # Upsert: insert or update on conflict
                listing = Listing(
                    external_id=listing_data["external_id"],
                    url=listing_data["url"],
                    raw_title=listing_data["raw_title"],
                    raw_brand=listing_data.get("raw_brand"),
                    raw_model=listing_data.get("raw_model"),
                    raw_package=listing_data.get("raw_package"),
                    brand_id=listing_data.get("brand_id"),
                    model_id=listing_data.get("model_id"),
                    package_id=listing_data.get("package_id"),
                    year=listing_data["year"],
                    km=listing_data.get("km"),
                    fuel_type=listing_data.get("fuel_type"),
                    transmission=listing_data.get("transmission"),
                    traction=listing_data.get("traction"),
                    engine_cc=listing_data.get("engine_cc"),
                    engine_hp=listing_data.get("engine_hp"),
                    body_type=listing_data.get("body_type"),
                    color=listing_data.get("color"),
                    price=listing_data["price"],
                    city=listing_data.get("city"),
                    district=listing_data.get("district"),
                    damage_level=listing_data.get("damage_level", 0),
                    damage_details=listing_data.get("damage_details", {}),
                    nlp_signals=listing_data.get("nlp_signals", {}),
                    description_raw=listing_data.get("description"),
                    seller_type=listing_data.get("seller_type"),
                    quality_score=listing_data.get("quality_score"),
                    validation_flags=listing_data.get("validation_flags", []),
                )
                session.add(listing)

                try:
                    await session.commit()
                    log.info("task.process.stored", listing_id=listing.id)
                except Exception:
                    await session.rollback()
                    # Handle duplicate — update last_seen_at instead
                    await session.execute(
                        sql_text("""
                            UPDATE listings
                            SET last_seen_at = NOW(), price = :price
                            WHERE external_id = :external_id
                        """),
                        {"price": listing_data["price"], "external_id": external_id},
                    )
                    await session.commit()
                    log.info("task.process.updated_existing")

        _run_async(_store())
        return {"status": "stored", "external_id": external_id}

    except Exception as exc:
        log.error("task.process.failed", error=str(exc))
        raise self.retry(exc=exc, countdown=30)


@app.task(
    name="kazikmi.queue.tasks.compute_features",
    queue="ml",
)
def compute_features(listing_id: int):
    """
    Compute derived features for a single listing.

    Called after processing, or as a batch backfill job.
    """
    logger.info("task.compute_features", listing_id=listing_id)
    # Implementation will be added in Phase 4
    return {"status": "computed", "listing_id": listing_id}


@app.task(
    name="kazikmi.queue.tasks.run_predictions",
    queue="ml",
)
def run_predictions(listing_ids: list[int]):
    """
    Run ML predictions for a batch of listings.

    Called periodically or on-demand for new listings.
    """
    logger.info("task.run_predictions", count=len(listing_ids))
    # Implementation will be added in Phase 5
    return {"status": "predicted", "count": len(listing_ids)}
