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
        "schedule": crontab(hour=5, minute=0),  # 5:00 AM daily, after data refresh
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
}
