"""
Token bucket rate limiter with adaptive backoff.

Ensures the scraper stays within safe request rates to avoid IP bans.
Supports both per-second rate limiting and adaptive throttling based
on server response codes (429, 503).
"""

import asyncio
import time
from dataclasses import dataclass, field

import structlog

logger = structlog.get_logger()


@dataclass
class RateLimiter:
    """
    Token bucket rate limiter.

    Allows burst up to `capacity` requests, refills at `rate` tokens/second.
    When a 429/503 is received, the rate is temporarily halved via adaptive_slowdown().

    Usage:
        limiter = RateLimiter(rate=1.0, capacity=5)
        await limiter.acquire()
        # ... make request ...
        limiter.on_response(status_code=200)
    """

    rate: float = 1.0         # Tokens per second
    capacity: int = 5         # Max burst size
    _tokens: float = field(init=False)
    _last_refill: float = field(init=False)
    _lock: asyncio.Lock = field(init=False, default_factory=asyncio.Lock)
    _base_rate: float = field(init=False)
    _slowdown_until: float = field(init=False, default=0.0)

    def __post_init__(self) -> None:
        self._tokens = float(self.capacity)
        self._last_refill = time.monotonic()
        self._base_rate = self.rate

    def _refill(self) -> None:
        """Add tokens based on elapsed time since last refill."""
        now = time.monotonic()
        elapsed = now - self._last_refill
        self._tokens = min(self.capacity, self._tokens + elapsed * self.rate)
        self._last_refill = now

    async def acquire(self) -> None:
        """
        Wait until a token is available, then consume one.

        If the bucket is empty, sleeps until the next token is available.
        Also respects slowdown periods triggered by server errors.
        """
        async with self._lock:
            # Wait out any active slowdown period
            now = time.monotonic()
            if now < self._slowdown_until:
                wait_time = self._slowdown_until - now
                logger.info("rate_limiter.slowdown_wait", wait_seconds=round(wait_time, 1))
                await asyncio.sleep(wait_time)

            self._refill()

            if self._tokens < 1.0:
                # Calculate wait time for next token
                wait_time = (1.0 - self._tokens) / self.rate
                logger.debug("rate_limiter.wait", wait_seconds=round(wait_time, 2))
                await asyncio.sleep(wait_time)
                self._refill()

            self._tokens -= 1.0

    def on_response(self, status_code: int) -> None:
        """
        Adaptively adjust rate based on server responses.

        - 429 (Too Many Requests): Half the rate, pause for 30s
        - 503 (Service Unavailable): Half the rate, pause for 60s
        - 200: Gradually restore rate toward original
        """
        if status_code == 429:
            self.rate = max(self.rate * 0.5, 0.1)
            self._slowdown_until = time.monotonic() + 30.0
            logger.warning(
                "rate_limiter.throttled",
                new_rate=self.rate,
                pause_seconds=30,
                status=status_code,
            )
        elif status_code == 503:
            self.rate = max(self.rate * 0.5, 0.1)
            self._slowdown_until = time.monotonic() + 60.0
            logger.warning(
                "rate_limiter.throttled",
                new_rate=self.rate,
                pause_seconds=60,
                status=status_code,
            )
        elif status_code == 200 and self.rate < self._base_rate:
            # Gradually restore rate
            self.rate = min(self.rate * 1.1, self._base_rate)
            logger.debug("rate_limiter.restoring", new_rate=round(self.rate, 3))

    def reset(self) -> None:
        """Reset rate limiter to original settings."""
        self.rate = self._base_rate
        self._tokens = float(self.capacity)
        self._slowdown_until = 0.0
