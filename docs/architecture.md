# kazikmi.com Architecture

KazikMi protects users from inflated listings by keeping a cleaned market baseline in the
database and only live-scraping the single URL the user wants to evaluate.

```text
kazikmi/
├── data/
│   ├── brand_aliases.json
│   └── segment_mapping.json
├── docs/
│   └── architecture.md
├── scripts/
│   └── clean_market_data.py
├── src/kazikmi/
│   ├── api/
│   │   ├── app.py
│   │   ├── routes/
│   │   │   ├── analyze.py          # Live URL analysis endpoint
│   │   │   ├── product.py          # Feedback and price-alert endpoints
│   │   │   ├── admin.py            # Protected operational overview
│   │   │   ├── health.py
│   │   │   └── listings.py
│   │   └── schemas.py
│   ├── db/
│   │   ├── migrations/
│   │   └── session.py
│   ├── frontend/
│   │   ├── index.html              # Current frontend shell
│   │   ├── css/
│   │   └── js/
│   ├── ingestion/
│   │   ├── crawler.py              # Background search/result-page discovery
│   │   ├── stealth_browser.py      # Playwright stealth browser setup
│   │   ├── browser_scraper.py      # Browser-driven scraping
│   │   ├── scraper.py              # Single listing fetcher
│   │   └── parser.py               # Raw listing extraction
│   ├── ml/
│   │   ├── features.py             # Batch and live feature engineering
│   │   ├── predictor.py            # Runtime valuation
│   │   └── training.py             # Model training and persistence
│   ├── models/
│   │   ├── listing.py              # Listing and feature SQLAlchemy models
│   │   ├── prediction.py
│   │   ├── price_history.py
│   │   └── vehicle.py
│   │   └── operations.py            # Staging, runs, feedback and alerts
│   ├── processing/
│   │   ├── cleaner.py              # Scalar listing normalization
│   │   ├── iqr_filter.py           # Market-baseline quartile filter
│   │   ├── normalizer.py
│   │   ├── validator.py
│   │   └── nlp_extractor.py
│   ├── queue/
│   │   ├── broker.py               # Celery app and queues
│   │   ├── scheduler.py            # Periodic crawl / feature / ML schedule
│   │   └── tasks.py
│   └── recommendation/
│       ├── same_vehicle.py         # Similar cheaper alternatives
│       ├── cross_vehicle.py
│       └── scoring.py
└── tests/
    └── test_iqr_filter.py
```

## Data Flow

1. **Background update, every 3 days**
   - Celery Beat or cron triggers segment crawls.
   - Playwright stealth collects general market listings.
   - Raw listings are validated and normalized.
   - `iqr_filter.py` keeps the realistic middle 50% of comparable peer groups.
   - Only cleaned ground-truth rows are inserted or made eligible for training.

2. **Model training**
   - The ML pipeline trains on the cleaned baseline.
   - Features such as year, mileage, engine, fuel, transmission, city, and damage signals
     are transformed in `ml/features.py`.
   - Trained valuation artifacts are saved and loaded by the prediction layer.

3. **Live user analysis**
   - The API receives a single listing URL.
   - The system live-scrapes only that URL.
   - The scraped asking price is compared against model prediction and cleaned median.
   - The API returns `Kazık`, `Normal`, or `Fırsat`, plus three better alternatives from
     the cleaned database.

## Current Implementation Status

Implemented:
- FastAPI app with `/api/v1/analyze`, `/api/v1/listings`, `/api/v1/stats`, and health routes.
- Static frontend served by FastAPI with URL input, loading state, verdict UI, and alternatives UI.
- Celery/Redis worker and beat configuration with scraping, processing, and ML queues.
- HTTP scraper with rate limiting/retry and browser fallback.
- Nodriver browser scraper and Playwright stealth browser helper.
- Multi-strategy listing parser, Pydantic validation, scalar cleaning, vehicle normalization, and NLP signals.
- SQLAlchemy models/migration for vehicles, listings, listing features, predictions, price history, and recommendations.
- Server-side marketplace allowlisting, redirect validation and analysis rate limiting.
- Live comparable lookup with model-first, robust-median fallback valuation.
- Leakage-safe model feature contract: the listing asking price and its derivatives are
  excluded from training and inference inputs.
- Full alternative listing details in live recommendation responses.
- `raw_listings → batch clean → listings` trusted-data promotion flow.
- Persistent rejected rows, pipeline runs, model registry and analysis audit events.
- Working feature, prediction, training and price-alert Celery jobs.
- Candidate models must beat a temporal model-median baseline before activation.
- Local saved analyses and comparison UI, anonymous feedback and SMTP price alerts.
- API-key protected operational overview.

Market cleaning includes:
- `processing/iqr_filter.py` now supports production market cleaning:
  - conservative column-name standardization
  - localized numeric price/spec coercion
  - exact URL/external-id duplicate removal
  - near-duplicate fingerprint removal
  - grouped Q1/Q3 filtering that keeps the middle 50%
  - fallback group levels for sparse segments
  - removed-row reasons such as `missing_price`, `duplicate_url`, `near_duplicate`,
    `low_outlier_below_q1`, and `high_outlier_above_q3`
  - cleaned dataframe, rejected dataframe, and JSON-serializable cleaning report
- `clean_market_data_with_iqr(...)` tuple API for category-specific cleaning calls.
- `scripts/clean_market_data.py` for CSV backfills and cron-style runs.
- Celery background crawl schedules now run approximately every 3 days.

Deliberately deferred:
- User accounts and cross-device saved analyses. Saved data is local until an authentication
  and privacy model is selected.
- Additional marketplaces and categories. Vehicle reliability should be measured in
  production before generalizing schemas and feature contracts.
- A human review UI for rejected rows; the audit data and admin summary are already present.

## Operational Commands

Start infrastructure and API:

```bash
docker compose up --build
```

Run the API locally from the project virtualenv:

```bash
.venv/bin/uvicorn kazikmi.api.app:app --host 0.0.0.0 --port 8000 --reload
```

Run a Celery worker:

```bash
.venv/bin/celery -A kazikmi.queue.broker worker --loglevel=info --queues=scraping,processing,ml
```

Run Celery Beat for the 3-day background scraping schedule:

```bash
.venv/bin/celery -A kazikmi.queue.broker beat --loglevel=info
```

Trigger one background crawl manually:

```bash
.venv/bin/celery -A kazikmi.queue.broker call kazikmi.queue.tasks.crawl_segment --kwargs='{"max_pages": 100}'
```

Clean a raw CSV export before inserting trusted market data:

```bash
.venv/bin/python scripts/clean_market_data.py raw.csv cleaned.csv --rejected rejected.csv
```

Run tests:

```bash
.venv/bin/python -m pytest
```

Example analysis request:

```bash
curl -X POST http://localhost:8000/api/v1/analyze \
  -H "Content-Type: application/json" \
  -d '{"url": "https://www.market.example/ilan/vasita-otomobil-demo/1234567890/detay"}'
```

Example response shape:

```json
{
  "listing": {
    "url": "https://www.market.example/ilan/...",
    "raw_title": "BMW 3 Serisi 320i Sport Line 2021",
    "price": 1500000,
    "year": 2021,
    "km": 45000
  },
  "valuation": {
    "predicted_price": 1620000,
    "actual_price": 1500000,
    "deviation_pct": -7.4,
    "verdict": "underpriced",
    "confidence": 0.87
  },
  "same_vehicle_alternatives": [],
  "cross_vehicle_alternatives": [],
  "market_context": {
    "peer_count": 156,
    "model_median_price": 1620000
  }
}
```
