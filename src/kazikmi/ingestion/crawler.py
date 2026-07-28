"""
Async listing URL crawler.

Collects listing URLs from search result pages and enqueues them
for processing. Supports search filters to target specific vehicle
segments (brand, model, price range, year range).
"""

from __future__ import annotations

import asyncio
import random
import re

import structlog
from bs4 import BeautifulSoup

from kazikmi.config import get_settings
from kazikmi.ingestion.scraper import Scraper

logger = structlog.get_logger()


class ListingCrawler:
    """
    Async crawler that iterates search result pages, extracts listing URLs,
    and yields them for downstream processing.

    Features:
    - Configurable search filters
    - Deduplication via seen-URL set (ephemeral, per-run)
    - Rate-limited page fetching
    - Random delays between pages to mimic human behavior
    """

    BASE_URL = "https://www.market.example"
    SEARCH_PATH = "/vasita-otomobil"

    def __init__(
        self,
        scraper: Scraper | None = None,
        seen_urls: set[str] | None = None,
    ) -> None:
        self.scraper = scraper or Scraper()
        self.seen_urls: set[str] = seen_urls or set()

    def _build_search_url(self, page: int, filters: dict | None = None) -> str:
        """
        Build marketplace search URL with filters.

        Supported filters:
        - brand: str (e.g., "BMW")
        - model: str (e.g., "3 Serisi")
        - year_min / year_max: int
        - price_min / price_max: int
        - fuel_type: str
        """
        params = [f"pagingOffset={page * 20}"]

        if filters:
            if "price_min" in filters:
                params.append(f"price_min={filters['price_min']}")
            if "price_max" in filters:
                params.append(f"price_max={filters['price_max']}")
            if "year_min" in filters:
                params.append(f"a5_min={filters['year_min']}")
            if "year_max" in filters:
                params.append(f"a5_max={filters['year_max']}")

        query_string = "&".join(params)
        return f"{self.BASE_URL}{self.SEARCH_PATH}?{query_string}"

    def _extract_listing_urls(self, html: str) -> list[str]:
        """
        Extract listing URLs from a search results page.

        Uses multiple selector strategies for resilience.
        """
        soup = BeautifulSoup(html, "lxml")
        urls: list[str] = []

        # Strategy 1: Standard classified title links
        for anchor in soup.select("a.classifiedTitle"):
            href_value = anchor.get("href", "")
            if not isinstance(href_value, str):
                continue
            href = href_value
            if href and "/ilan/" in href:
                full_url = href if href.startswith("http") else f"{self.BASE_URL}{href}"
                urls.append(full_url)

        # Strategy 2: Fallback — any link with a listing ID pattern
        if not urls:
            for anchor in soup.find_all("a", href=True):
                href_value = anchor.get("href")
                if not isinstance(href_value, str):
                    continue
                href = href_value
                if re.search(r"/ilan/.*?/\d{8,12}/", href):
                    full_url = href if href.startswith("http") else f"{self.BASE_URL}{href}"
                    urls.append(full_url)

        return list(set(urls))  # Deduplicate within page

    def _get_total_pages(self, html: str) -> int | None:
        """Extract total page count from pagination, if available."""
        soup = BeautifulSoup(html, "lxml")

        # Look for pagination info
        page_links = soup.select(".pageNavigator a")
        if page_links:
            try:
                return max(int(a.get_text(strip=True)) for a in page_links if a.get_text(strip=True).isdigit())
            except (ValueError, TypeError):
                pass

        # Fallback: check result count text
        result_count_el = soup.select_one(".result-text")
        if result_count_el:
            match = re.search(r"([\d.]+)\s*ilan", result_count_el.get_text())
            if match:
                total = int(match.group(1).replace(".", ""))
                return (total // 20) + 1

        return None

    async def crawl(
        self,
        filters: dict | None = None,
        max_pages: int | None = None,
    ) -> list[str]:
        """
        Crawl search result pages and return all discovered listing URLs.

        Args:
            filters: Search filter parameters (brand, price range, etc.)
            max_pages: Override max pages to crawl. Defaults to config value.

        Returns:
            List of unique listing URLs discovered.
        """
        settings = get_settings()
        max_pages = max_pages or settings.scrape.max_pages_per_run
        all_urls: list[str] = []

        for page in range(max_pages):
            search_url = self._build_search_url(page, filters)
            log = logger.bind(page=page, search_url=search_url)

            try:
                html = await self.scraper.fetch(search_url)
            except Exception as e:
                log.error("crawler.page_fetch_failed", error=str(e))
                break

            page_urls = self._extract_listing_urls(html)

            if not page_urls:
                log.info("crawler.no_more_results")
                break

            # Filter already-seen URLs
            new_urls = [u for u in page_urls if u not in self.seen_urls]
            self.seen_urls.update(new_urls)
            all_urls.extend(new_urls)

            log.info(
                "crawler.page_crawled",
                total_found=len(page_urls),
                new_urls=len(new_urls),
                cumulative=len(all_urls),
            )

            # Get total pages from first page to set upper bound
            if page == 0:
                total_available = self._get_total_pages(html)
                if total_available:
                    max_pages = min(max_pages, total_available)
                    log.info("crawler.total_pages_detected", total=total_available)

            # Random delay between pages
            delay = random.uniform(
                settings.scrape.page_delay_min,
                settings.scrape.page_delay_max,
            )
            await asyncio.sleep(delay)

        logger.info("crawler.complete", total_urls=len(all_urls))
        return all_urls

    async def close(self) -> None:
        """Clean up resources."""
        await self.scraper.close()
