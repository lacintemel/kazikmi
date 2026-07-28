"""
Undetected browser scraper using nodriver with session persistence.

Bypasses market.example's multi-layer bot protection:
1. Binary-level Chrome patching (no webdriver flags)
2. JS challenge auto-resolution
3. Session cookie persistence (login once, reuse for hours)

Environment variables:
  SCRAPE_MARKETPLACE_EMAIL    — Marketplace login email
  SCRAPE_MARKETPLACE_PASSWORD — Marketplace login password
"""

import asyncio
import json
import random
from contextlib import suppress
from pathlib import Path

import structlog

from kazikmi.config import get_settings
from kazikmi.ingestion.scraper import BlockedError, ScrapingError

logger = structlog.get_logger()

# Loading markers used by marketplace during page transitions
_LOADING_MARKERS = ["yükleniyor", "loading", "just a moment", "bir dakika"]
_BLOCK_MARKERS = ["olağan dışı", "captcha", "doğrulama"]


class BrowserScraper:
    """
    Headless browser scraper using nodriver with login support.

    Flow:
    1. Launch undetected Chrome
    2. If credentials available → login and save cookies
    3. If cookies exist → restore session
    4. Navigate to target page
    5. Wait for JS challenges to resolve
    6. Extract rendered HTML
    """

    def __init__(self):
        self._browser = None
        self._logged_in = False

    async def _ensure_browser(self):
        """Launch undetected Chrome if not already running."""
        if self._browser is None:
            import nodriver as uc

            self._browser = await uc.start(
                headless=True,
                lang="tr-TR",
                browser_args=[
                    "--disable-dev-shm-usage",
                    "--no-sandbox",
                    "--disable-gpu",
                ],
            )

            # Try to restore session from saved cookies
            await self._restore_cookies()

        return self._browser

    # ── Cookie Persistence ─────────────────────────────────────

    async def _save_cookies(self) -> None:
        """Save browser cookies to disk for session reuse."""
        if self._browser is None:
            return

        settings = get_settings()
        cookie_path = Path(settings.scrape.cookie_path)

        try:
            if self._browser is None:
                return
            page = self._browser.main_tab
            if page is None:
                return

            cookies = await page.send(
                "Network.getCookies",
                {"urls": ["https://www.market.example", "https://secure.market.example"]},
            )

            cookie_list = cookies.get("cookies", [])
            if cookie_list:
                cookie_path.parent.mkdir(parents=True, exist_ok=True)
                cookie_path.write_text(json.dumps(cookie_list, ensure_ascii=False, indent=2))
                logger.info("browser_scraper.cookies_saved", count=len(cookie_list))

        except Exception as e:
            logger.warning("browser_scraper.cookie_save_failed", error=str(e))

    async def _restore_cookies(self) -> None:
        """Load saved cookies into the browser."""
        settings = get_settings()
        cookie_path = Path(settings.scrape.cookie_path)

        if not cookie_path.exists():
            logger.debug("browser_scraper.no_saved_cookies")
            return

        try:
            cookie_list = json.loads(cookie_path.read_text())
            if not cookie_list:
                return

            if self._browser is None:
                return
            page = self._browser.main_tab
            if page is None:
                return

            # Navigate to marketplace first to set cookie domain
            await page.get("https://www.market.example")
            await asyncio.sleep(2)

            # Set cookies via CDP
            for cookie in cookie_list:
                # Clean up cookie fields for setCookie
                clean = {
                    "name": cookie["name"],
                    "value": cookie["value"],
                    "domain": cookie.get("domain", ".market.example"),
                    "path": cookie.get("path", "/"),
                }
                if "expires" in cookie and cookie["expires"] > 0:
                    clean["expires"] = cookie["expires"]
                if cookie.get("secure"):
                    clean["secure"] = True
                if cookie.get("httpOnly"):
                    clean["httpOnly"] = True

                with suppress(Exception):
                    await page.send("Network.setCookie", clean)

            self._logged_in = True
            logger.info("browser_scraper.cookies_restored", count=len(cookie_list))

        except Exception as e:
            logger.warning("browser_scraper.cookie_restore_failed", error=str(e))

    # ── Login ──────────────────────────────────────────────────

    async def _login(self) -> bool:
        """
        Login to market.example using nodriver.

        Returns True if login was successful.
        """
        settings = get_settings()
        email = settings.scrape.marketplace_email
        password = settings.scrape.marketplace_password

        if not email or not password:
            logger.info("browser_scraper.no_credentials")
            return False

        log = logger.bind(email=email[:3] + "***")
        log.info("browser_scraper.login_starting")

        try:
            browser = await self._ensure_browser()
            page = await browser.get("https://secure.market.example/login")

            # Wait for login page to load
            await self._wait_for_page_load(page, max_seconds=20)
            await asyncio.sleep(2)

            # Find and fill email field
            email_input = await page.find("input[name='username']", timeout=10)
            if email_input is None:
                email_input = await page.find("input[type='email']", timeout=5)
            if email_input is None:
                email_input = await page.find("#username", timeout=5)

            if email_input is None:
                log.error("browser_scraper.login_email_field_not_found")
                return False

            await email_input.click()
            await asyncio.sleep(0.5)
            await email_input.send_keys(email)
            await asyncio.sleep(random.uniform(0.5, 1.5))

            # Find and fill password field
            pw_input = await page.find("input[name='password']", timeout=5)
            if pw_input is None:
                pw_input = await page.find("input[type='password']", timeout=5)

            if pw_input is None:
                log.error("browser_scraper.login_password_field_not_found")
                return False

            await pw_input.click()
            await asyncio.sleep(0.3)
            await pw_input.send_keys(password)
            await asyncio.sleep(random.uniform(0.5, 1.0))

            # Submit
            submit_btn = await page.find("button[type='submit']", timeout=5)
            if submit_btn is None:
                submit_btn = await page.find("#loginBtn", timeout=5)

            if submit_btn:
                await submit_btn.click()
            else:
                # Fallback: press Enter
                await pw_input.send_keys("\n")

            # Wait for login to complete
            await asyncio.sleep(5)

            # Check if we landed on the main page
            current_url = await page.evaluate("window.location.href")
            if "login" not in current_url:
                self._logged_in = True
                await self._save_cookies()
                log.info("browser_scraper.login_success")
                return True

            log.warning("browser_scraper.login_failed", url=current_url)
            return False

        except Exception as e:
            log.error("browser_scraper.login_error", error=str(e))
            return False

    # ── Page Fetching ──────────────────────────────────────────

    async def fetch(self, url: str) -> str:
        """
        Fetch a URL using an undetected Chrome browser.

        Flow:
        1. Ensure browser is running
        2. Login if needed and credentials available
        3. Navigate to URL
        4. Wait for JS challenges to resolve
        5. Return rendered HTML

        Returns:
            HTML content as string.

        Raises:
            ScrapingError: If the page fails to load.
            BlockedError: If CAPTCHA/block is detected.
        """
        log = logger.bind(url=url)
        log.info("browser_scraper.fetching")

        settings = get_settings()

        try:
            browser = await self._ensure_browser()

            # Login if not yet done and credentials are available
            if not self._logged_in and settings.scrape.marketplace_email:
                await self._login()

            # Random pre-navigation delay
            delay = random.uniform(
                settings.scrape.page_delay_min,
                settings.scrape.page_delay_max,
            )
            await asyncio.sleep(delay)

            # Navigate
            page = await browser.get(url)

            # Wait for page to fully load
            html = await self._wait_for_page_load(page, max_seconds=30)

            if not html:
                html = await page.get_content()

            if not html or len(html) < 1000:
                raise ScrapingError(f"Empty or too short response from: {url}")

            # Check for login redirect
            try:
                current_url = await page.evaluate("window.location.href")
                if "secure.market.example/login" in current_url:
                    if not self._logged_in and settings.scrape.marketplace_email:
                        # Try to login and retry
                        log.info("browser_scraper.login_redirect_retrying")
                        success = await self._login()
                        if success:
                            page = await browser.get(url)
                            await self._wait_for_page_load(page, max_seconds=30)
                            html = await page.get_content()
                        else:
                            raise BlockedError(
                                "Marketplace login gerekli. .env dosyasına "
                                "SCRAPE_MARKETPLACE_EMAIL ve SCRAPE_MARKETPLACE_PASSWORD ekleyin."
                            )
                    else:
                        raise BlockedError(
                            "İlan detayları için giriş gerekli. "
                            "SCRAPE_MARKETPLACE_EMAIL ve SCRAPE_MARKETPLACE_PASSWORD ayarlayın."
                        )
            except BlockedError:
                raise
            except Exception:
                pass  # URL check failed, continue with existing HTML

            # Final content validation
            html_lower = html.lower()
            if any(m in html_lower for m in ["captcha", "olağan dışı erişim"]):
                raise BlockedError(f"Block/CAPTCHA detected: {url}")

            log.info("browser_scraper.success", html_length=len(html))
            return html

        except (ScrapingError, BlockedError):
            raise

        except Exception as e:
            log.error("browser_scraper.error", error=str(e))
            raise ScrapingError(f"Browser error: {e}") from e

    async def _wait_for_page_load(self, page, max_seconds: int = 30) -> str:
        """
        Poll until the page finishes loading (JS challenges resolve).

        Returns the HTML content when ready.
        """
        for _i in range(max_seconds // 2):
            await asyncio.sleep(2)

            try:
                title = await page.evaluate("document.title")
            except Exception:
                continue

            title_lower = title.lower()

            # Check for permanent blocks
            if any(m in title_lower for m in _BLOCK_MARKERS):
                raise BlockedError(f"Bot detection triggered: {title}")

            # Check if still loading
            if not any(m in title_lower for m in _LOADING_MARKERS):
                # Loaded — get content
                await asyncio.sleep(1)
                return await page.get_content()

        # Timeout — return whatever we have
        return await page.get_content()

    async def close(self) -> None:
        """Shut down the browser and save cookies."""
        if self._browser is not None:
            await self._save_cookies()
            with suppress(Exception):
                self._browser.stop()
            self._browser = None
