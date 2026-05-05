"""Stealth Playwright browser with persistent context and human simulation."""

import asyncio
import json
import random
from pathlib import Path
from playwright.async_api import async_playwright, BrowserContext, Page, Response
import structlog

from kazikmi.config import get_settings

logger = structlog.get_logger()

# Directory for persistent browser profile (cookies, localStorage, etc.)
PROFILE_DIR = Path("./data/browser_profile")
SNAPSHOT_DIR = Path("./data/debug_snapshots")

class StealthBrowser:
    def __init__(self):
        self._playwright = None
        self._context: BrowserContext | None = None
        self._intercepted_data: dict = {}  # Captured API responses

    async def _launch(self) -> BrowserContext:
        """Launch Playwright with stealth configuration."""
        if self._context:
            return self._context

        PROFILE_DIR.mkdir(parents=True, exist_ok=True)
        self._playwright = await async_playwright().start()

        self._context = await self._playwright.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False,  # START WITH headed — switch to headless after it works
            channel="chromium",
            locale="tr-TR",
            timezone_id="Europe/Istanbul",
            viewport={"width": 1366, "height": 768},
            screen={"width": 1366, "height": 768},
            color_scheme="light",
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            extra_http_headers={
                "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8",
                "sec-ch-ua": '"Chromium";v="124", "Google Chrome";v="124"',
                "sec-ch-ua-mobile": "?0",
                "sec-ch-ua-platform": '"macOS"',
            },
            args=[
                "--disable-blink-features=AutomationControlled",
                "--disable-dev-shm-usage",
                "--no-sandbox",
            ],
            ignore_default_args=["--enable-automation"],
            java_script_enabled=True,
            permissions=["geolocation"],
            geolocation={"latitude": 41.0082, "longitude": 28.9784},  # Istanbul
        )

        # Remove webdriver flag from every page
        await self._context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            // Overwrite plugins to look real
            Object.defineProperty(navigator, 'plugins', {
                get: () => [1, 2, 3, 4, 5],
            });
            // Chrome runtime
            window.chrome = { runtime: {} };
        """)

        return self._context

    async def fetch(self, url: str, wait_selector: str | None = None) -> str:
        """Navigate to URL with human-like behavior, return HTML."""
        ctx = await self._launch()
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        # Register API interceptor BEFORE navigation
        self._intercepted_data = {}
        page.on("response", lambda resp: asyncio.ensure_future(
            self._capture_api(resp)
        ))

        # Human-like: random delay before navigation
        await asyncio.sleep(random.uniform(1.0, 3.0))

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        except Exception as e:
            logger.error("stealth.goto_failed", url=url, error=str(e))
            await self._save_snapshot(page, "goto_failed")
            raise

        # Wait for content
        if wait_selector:
            try:
                await page.wait_for_selector(wait_selector, timeout=15000)
            except Exception:
                pass  # Fallback to time-based wait

        # Wait for JS challenges to resolve
        await self._wait_for_challenge(page)

        # Human simulation: scroll down
        await self._human_scroll(page)

        html = await page.content()

        # Block detection
        if self._is_blocked(html):
            await self._save_snapshot(page, "blocked")
            raise BlockedError(f"Blocked at: {url}")

        return html

    def get_intercepted_data(self) -> dict:
        """Return any JSON data captured from API calls during navigation."""
        return self._intercepted_data

    async def _capture_api(self, response: Response):
        """Intercept XHR/fetch JSON responses during page load."""
        url = response.url
        # Marketplace internal API patterns
        interesting = [
            "/api/", "/rest/", "classified/detail",
            "listing/detail", "/ajax/", "getDetail",
        ]
        if any(p in url for p in interesting):
            try:
                if "json" in (response.headers.get("content-type", "")):
                    body = await response.json()
                    self._intercepted_data[url] = body
                    logger.info("stealth.api_captured", api_url=url)
            except Exception:
                pass

    async def _wait_for_challenge(self, page: Page, max_wait: int = 20):
        """Poll until JS challenge (Cloudflare/custom) resolves."""
        for _ in range(max_wait // 2):
            title = await page.title()
            lower = title.lower()
            challenge_markers = ["just a moment", "yükleniyor", "loading",
                                 "bir dakika", "checking"]
            if not any(m in lower for m in challenge_markers):
                return  # Challenge resolved
            await asyncio.sleep(2)

    async def _human_scroll(self, page: Page):
        """Simulate human scrolling behavior."""
        for _ in range(random.randint(1, 3)):
            scroll_y = random.randint(200, 600)
            await page.mouse.wheel(0, scroll_y)
            await asyncio.sleep(random.uniform(0.3, 0.8))

    def _is_blocked(self, html: str) -> bool:
        if len(html) < 1000:
            return True
        markers = ["captcha", "olağan dışı", "güvenlik kontrolü",
                   "robot", "doğrulama"]
        lower = html.lower()
        return any(m in lower for m in markers)

    async def _save_snapshot(self, page: Page, label: str):
        """Save HTML + screenshot for debugging."""
        SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
        from datetime import datetime
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        try:
            html = await page.content()
            (SNAPSHOT_DIR / f"{label}_{ts}.html").write_text(html)
            await page.screenshot(path=str(SNAPSHOT_DIR / f"{label}_{ts}.png"))
            logger.info("stealth.snapshot_saved", label=label)
        except Exception:
            pass

    async def close(self):
        if self._context:
            await self._context.close()
            self._context = None
        if self._playwright:
            await self._playwright.stop()
            self._playwright = None

class BlockedError(Exception):
    pass
