"""
Celery application broker configuration.

Defines the Celery app instance, task routing, and serialization settings.
All workers import from this module to ensure consistent configuration.
"""

from celery import Celery

from kazikmi.config import get_settings

settings = get_settings()

app = Celery(
    "kazikmi",
    broker=settings.celery.broker_url,
    backend=settings.celery.result_backend,
    include=["kazikmi.queue.tasks"],
)

# Celery configuration
app.conf.update(
    # Serialization
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],

    # Timezone
    timezone="Europe/Istanbul",
    enable_utc=True,

    # Task routing — separate queues for different workloads
    task_routes={
        "kazikmi.queue.tasks.scrape_listing": {"queue": "scraping"},
        "kazikmi.queue.tasks.process_listing": {"queue": "processing"},
        "kazikmi.queue.tasks.stage_listing": {"queue": "processing"},
        "kazikmi.queue.tasks.clean_staged_listings": {"queue": "processing"},
        "kazikmi.queue.tasks.sync_external_pipeline_reference": {
            "queue": "processing"
        },
        "kazikmi.queue.tasks.compute_features": {"queue": "ml"},
        "kazikmi.queue.tasks.run_predictions": {"queue": "ml"},
        "kazikmi.queue.tasks.train_valuation_model": {"queue": "ml"},
        "kazikmi.queue.tasks.check_price_alerts": {"queue": "scraping"},
        "kazikmi.queue.tasks.crawl_segment": {"queue": "scraping"},
    },

    # Rate limiting per task type
    task_annotations={
        "kazikmi.queue.tasks.scrape_listing": {
            "rate_limit": "60/m",  # Max 60 scrapes per minute
        },
    },

    # Worker settings
    worker_prefetch_multiplier=1,       # Fair scheduling
    worker_max_tasks_per_child=200,     # Restart worker after 200 tasks (memory leak protection)
    worker_max_memory_per_child=512000, # 512MB max per worker

    # Task behavior
    task_acks_late=True,                # Acknowledge after completion (not on receipt)
    task_reject_on_worker_lost=True,    # Requeue if worker crashes
    task_time_limit=300,                # Hard kill after 5 minutes
    task_soft_time_limit=240,           # Soft limit: raise SoftTimeLimitExceeded after 4 min

    # Result expiry
    result_expires=3600,                # Results expire after 1 hour

    # Retry
    task_default_retry_delay=30,
    task_max_retries=3,
)

# Celery Beat loads this module as the application entry point. Importing the
# schedule after `app` is fully configured registers all periodic jobs without
# creating an initialization cycle.
from kazikmi.queue import scheduler as _scheduler  # noqa: E402,F401
