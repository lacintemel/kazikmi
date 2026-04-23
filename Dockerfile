FROM python:3.11-slim

WORKDIR /app

# System dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY pyproject.toml .
RUN pip install --no-cache-dir -e ".[dev]"

# Copy source code
COPY src/ src/
COPY data/ data/
COPY alembic.ini .

# Default command
CMD ["uvicorn", "kazikmi.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
