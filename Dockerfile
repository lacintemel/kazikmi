FROM python:3.11-slim

WORKDIR /app

# System dependencies (including Chrome deps for nodriver + Playwright)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    # Chrome/Chromium dependencies
    wget \
    gnupg \
    libnss3 \
    libnspr4 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libpango-1.0-0 \
    libcairo2 \
    libasound2 \
    libatspi2.0-0 \
    libdbus-1-3 \
    libx11-xcb1 \
    fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

# Install Chrome for nodriver (undetected-chromedriver)
RUN wget -q -O - https://dl.google.com/linux/linux_signing_key.pub | apt-key add - \
    && echo "deb [arch=amd64] http://dl.google.com/linux/chrome/deb/ stable main" >> /etc/apt/sources.list.d/google.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends google-chrome-stable \
    && rm -rf /var/lib/apt/lists/*

# Copy source code BEFORE install (needed for editable install)
COPY pyproject.toml .
COPY src/ src/
COPY data/ data/
COPY alembic.ini .

# Install Python dependencies
RUN pip install --no-cache-dir -e ".[dev]"

# Install Playwright Chromium browser (fallback)
RUN playwright install chromium || true

# Default command
CMD ["uvicorn", "kazikmi.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
