"""
Async HTTP scraper with retry logic, proxy rotation, and rate limiting.

Handles the actual HTTP requests for fetching listing pages.
Separated from parsing to isolate network concerns from HTML extraction.

Strategy:
  1. Try fast httpx request first
  2. If blocked (403/CAPTCHA) → fall back to Playwright headless browser
"""

import random
from dataclasses import dataclass, field
from typing import Any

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
from kazikmi.security import UnsafeUrlError, validate_marketplace_url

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
    - Automatic fallback to headless browser on 403/block
    """

    rate_limiter: RateLimiter = field(default_factory=lambda: RateLimiter(rate=1.0, capacity=5))
    use_browser: bool = field(default=False)
    _client: httpx.AsyncClient | None = field(init=False, default=None)
    _browser_scraper: Any = field(init=False, default=None)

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

    async def fetch(self, url: str) -> str:
        """
        Fetch a URL — tries httpx first, falls back to browser on block.

        Returns the HTML body as string.

        Raises:
            ScrapingError: After all retries exhausted.
            BlockedError: If the response indicates a CAPTCHA/ban.
        """
        if not get_settings().scrape.automated_access_enabled:
            raise ScrapingError(
                "Otomatik pazar yeri erişimi yapılandırma tarafından kapatıldı"
            )

        try:
            url = validate_marketplace_url(url)
        except UnsafeUrlError as exc:
            raise ScrapingError(str(exc)) from exc

        if self.use_browser:
            return await self._fetch_with_browser(url)

        try:
            return await self._fetch_with_httpx(url)
        except (BlockedError, httpx.HTTPStatusError) as e:
            error_str = str(e)
            if "403" in error_str or isinstance(e, BlockedError):
                logger.warning(
                    "scraper.httpx_blocked, falling back to browser",
                    url=url,
                    error=error_str,
                )
                return await self._fetch_with_browser(url)
            raise

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=2, max=30),
        retry=retry_if_exception_type((httpx.TransportError, httpx.TimeoutException)),
        reraise=True,
    )
    async def _fetch_with_httpx(self, url: str) -> str:
        """Fast path: httpx HTTP client."""
        await self.rate_limiter.acquire()

        client = await self._get_client()
        log = logger.bind(url=url, method="httpx")

        try:
            response = await client.get(url, headers=self._random_headers())
            try:
                validate_marketplace_url(str(response.url))
            except UnsafeUrlError as exc:
                raise ScrapingError("Güvenli olmayan yönlendirme engellendi") from exc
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

    async def _fetch_with_browser(self, url: str) -> str:
        """Slow path: Playwright headless browser (bypasses bot protection)."""
        log = logger.bind(url=url, method="playwright")
        log.info("scraper.browser_fallback")

        try:
            from kazikmi.ingestion.browser_scraper import BrowserScraper

            if self._browser_scraper is None:
                self._browser_scraper = BrowserScraper()

            html = await self._browser_scraper.fetch(url)
            log.info("scraper.browser_success", length=len(html))
            return html

        except ImportError as exc:
            log.error("scraper.playwright_not_installed")
            raise ScrapingError(
                "Playwright is not installed. Run: pip install playwright && playwright install chromium"
            ) from exc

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
        """Cleanly shut down the HTTP client and browser."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None
        if self._browser_scraper is not None:
            await self._browser_scraper.close()
            self._browser_scraper = None
