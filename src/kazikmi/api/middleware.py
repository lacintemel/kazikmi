"""Small application-level safeguards for expensive public endpoints."""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict, deque

from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request


class AnalysisRateLimitMiddleware(BaseHTTPMiddleware):
    """Per-process fixed-window guard for analysis routes."""

    def __init__(self, app, *, requests_per_minute: int) -> None:
        super().__init__(app)
        self.limit = requests_per_minute
        self.requests: dict[str, deque[float]] = defaultdict(deque)
        self.lock = asyncio.Lock()

    async def dispatch(self, request: Request, call_next):
        if request.method != "POST" or request.url.path not in {
            "/api/v1/analyze",
            "/api/v1/manual-analysis",
            "/api/v1/reference-analysis",
        }:
            return await call_next(request)

        client = request.client.host if request.client else "unknown"
        now = time.monotonic()
        async with self.lock:
            timestamps = self.requests[client]
            while timestamps and timestamps[0] <= now - 60:
                timestamps.popleft()
            if len(timestamps) >= self.limit:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Çok fazla analiz isteği. Bir dakika sonra tekrar deneyin."},
                )
            timestamps.append(now)
            if len(self.requests) > 10_000:
                self.requests = defaultdict(
                    deque,
                    {key: values for key, values in self.requests.items() if values},
                )
        return await call_next(request)
