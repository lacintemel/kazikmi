FROM python:3.12-slim

WORKDIR /app

# Python services use PostgreSQL and the local catalog.
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libpq-dev libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Copy source code BEFORE install (needed for editable install)
COPY pyproject.toml .
COPY src/ src/
COPY data/brand_aliases.json data/segment_mapping.json data/index_segments.csv data/
COPY alembic.ini .
COPY scripts/check_database.py scripts/market_indices.py scripts/import_pipeline_database.py scripts/

# Install Python dependencies
RUN pip install --no-cache-dir -e ".[worker]" alembic

# Default command
CMD ["uvicorn", "kazikmi.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
