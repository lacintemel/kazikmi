"""
Celery Beat scheduler — periodic task scheduling.

Defines the schedule for recurring data collection, feature computation,
model retraining, and cache refresh tasks.
"""

from datetime import timedelta

from celery.schedules import crontab

from kazikmi.queue.broker import app
from kazikmi.config import get_settings

settings = get_settings()

# Periodic task schedule
app.conf.beat_schedule = {
    # ── Data Collection ──────────────────────────────────────────
    "crawl-all-segments-every-3-days": {
        "task": "kazikmi.queue.tasks.crawl_segment",
        "schedule": timedelta(days=3),
        "kwargs": {"max_pages": 100},
        "options": {"queue": "scraping"},
    },
    "crawl-popular-brands-every-3-days": {
        "task": "kazikmi.queue.tasks.crawl_segment",
        "schedule": timedelta(days=3),
        "kwargs": {
            "filters": {"price_min": 200000, "price_max": 5000000},
            "max_pages": 50,
        },
        "options": {"queue": "scraping"},
    },
    "clean-staged-listings-hourly": {
        "task": "kazikmi.queue.tasks.clean_staged_listings",
        "schedule": crontab(minute=15),
        "kwargs": {"batch_size": 2000},
        "options": {"queue": "processing"},
    },
    "sync-external-pipeline-reference": {
        "task": "kazikmi.queue.tasks.sync_external_pipeline_reference",
        "schedule": timedelta(minutes=settings.pipeline.sync_interval_minutes),
        "options": {"queue": "processing"},
    },

    # ── Feature Computation ────────────────────────────────────
    "recompute-features-daily": {
        "task": "kazikmi.queue.tasks.compute_features",
        "schedule": crontab(hour=5, minute=0),  # 5:00 AM daily, after crawl
        "kwargs": {"listing_id": -1},  # -1 = batch all pending
        "options": {"queue": "ml"},
    },

    # ── ML Predictions ─────────────────────────────────────────
    "run-predictions-daily": {
        "task": "kazikmi.queue.tasks.run_predictions",
        "schedule": crontab(hour=6, minute=0),  # 6:00 AM daily, after features
        "kwargs": {"listing_ids": []},  # Empty = all unpredicted
        "options": {"queue": "ml"},
    },
    "retrain-valuation-weekly": {
        "task": "kazikmi.queue.tasks.train_valuation_model",
        "schedule": crontab(hour=3, minute=0, day_of_week="sunday"),
        "kwargs": {"minimum_rows": 100},
        "options": {"queue": "ml"},
    },
    "check-price-alerts-every-6-hours": {
        "task": "kazikmi.queue.tasks.check_price_alerts",
        "schedule": crontab(minute=30, hour="*/6"),
        "kwargs": {"limit": 100},
        "options": {"queue": "scraping"},
    },
}
