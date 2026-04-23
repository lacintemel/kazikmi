"""
Async HTTP scraper with retry logic, proxy rotation, and rate limiting.

Handles the actual HTTP requests for fetching listing pages.
Separated from parsing to isolate network concerns from HTML extraction.
"""

import random
from dataclasses import dataclass, field

import httpx
import structlog
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from kazikmi.config import get_settings
from kazikmi.ingestion.rate_limiter import RateLimiter

logger = structlog.get_logger()


class ScrapingError(Exception):
    """Raised when a page cannot be fetched after retries."""


class BlockedError(ScrapingError):
    """Raised when the server blocks our request (CAPTCHA, ban, etc.)."""


@dataclass
class Scraper:
    """
    Async HTML fetcher with built-in fault tolerance.

    Features:
    - Rate limiting via token bucket
    - User-Agent rotation
    - Exponential backoff on transient failures
    - Response validation (detects blocks/CAPTCHAs)
    """

    rate_limiter: RateLimiter = field(default_factory=lambda: RateLimiter(rate=1.0, capacity=5))
    _client: httpx.AsyncClient | None = field(init=False, default=None)

    async def _get_client(self) -> httpx.AsyncClient:
        """Lazy-init the httpx client with connection pooling."""
        if self._client is None:
            settings = get_settings()
            self._client = httpx.AsyncClient(
                http2=True,
                timeout=httpx.Timeout(settings.scrape.request_timeout),
                limits=httpx.Limits(
                    max_connections=settings.scrape.max_concurrent,
                    max_keepalive_connections=settings.scrape.max_concurrent,
                ),
                follow_redirects=True,
            )
        return self._client

    def _random_headers(self) -> dict[str, str]:
        """Generate request headers with a random User-Agent."""
        settings = get_settings()
        ua = random.choice(settings.scrape.user_agents)
        return {
            "User-Agent": ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept-Encoding": "gzip, deflate, br",
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        }

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=2, max=30),
        retry=retry_if_exception_type((httpx.TransportError, httpx.TimeoutException)),
        reraise=True,
    )
    async def fetch(self, url: str) -> str:
        """
        Fetch a URL with rate limiting, retry, and response validation.

        Returns the HTML body as string.

        Raises:
            ScrapingError: After all retries exhausted.
            BlockedError: If the response indicates a CAPTCHA/ban.
        """
        await self.rate_limiter.acquire()

        client = await self._get_client()
        log = logger.bind(url=url)

        try:
            response = await client.get(url, headers=self._random_headers())
            self.rate_limiter.on_response(response.status_code)

            if response.status_code == 404:
                log.info("scraper.not_found")
                raise ScrapingError(f"404 Not Found: {url}")

            if response.status_code == 429:
                log.warning("scraper.rate_limited")
                raise httpx.TransportError("Rate limited (429)")

            if response.status_code >= 500:
                log.warning("scraper.server_error", status=response.status_code)
                raise httpx.TransportError(f"Server error ({response.status_code})")

            response.raise_for_status()

            html = response.text

            # Detect blocking: CAPTCHA pages, empty responses
            if self._is_blocked(html):
                log.error("scraper.blocked_detected")
                raise BlockedError(f"Blocked or CAPTCHA detected: {url}")

            log.info("scraper.success", status=response.status_code, length=len(html))
            return html

        except (httpx.TransportError, httpx.TimeoutException) as e:
            log.warning("scraper.transport_error", error=str(e))
            raise

    def _is_blocked(self, html: str) -> bool:
        """
        Detect if the response is a CAPTCHA/block page instead of real content.

        Heuristics:
        - Very short responses (< 1KB) are suspicious
        - Known CAPTCHA markers in HTML
        """
        if len(html) < 1000:
            return True

        block_markers = [
            "captcha",
            "robot",
            "doğrulama",     # Turkish for "verification"
            "güvenlik kontrolü",  # "security check"
        ]
        html_lower = html.lower()
        return any(marker in html_lower for marker in block_markers)

    async def close(self) -> None:
        """Cleanly shut down the HTTP client."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None
