FROM python:3.11-slim

WORKDIR /app

# System dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy source code BEFORE install (needed for editable install)
COPY pyproject.toml .
COPY src/ src/
COPY data/ data/
COPY alembic.ini .

# Install Python dependencies
RUN pip install --no-cache-dir -e ".[dev]"

# Default command
CMD ["uvicorn", "kazikmi.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
