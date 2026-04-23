"""
Multi-strategy listing parser.

Implements a chain-of-responsibility pattern: tries CSS-based parsing first,
falls back to JSON-LD structured data, then to regex extraction.
This ensures the system degrades gracefully when the target site changes its HTML.

Each strategy returns a RawListingData if it can parse the page, or None
to signal that the next strategy should be tried.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Protocol

import structlog
from bs4 import BeautifulSoup

logger = structlog.get_logger()


@dataclass
class RawListingData:
    """Raw parsed data before validation. All fields are optional strings."""

    external_id: str
    url: str
    raw_title: str
    price_text: str | None = None
    year_text: str | None = None
    km_text: str | None = None
    fuel_type: str | None = None
    transmission: str | None = None
    traction: str | None = None
    engine_cc_text: str | None = None
    engine_hp_text: str | None = None
    body_type: str | None = None
    color: str | None = None
    city: str | None = None
    district: str | None = None
    seller_type: str | None = None
    seller_id: str | None = None
    description: str | None = None
    listing_date_text: str | None = None

    def has_minimum_fields(self) -> bool:
        """Check if we have enough data to be useful."""
        return bool(self.raw_title and self.price_text and self.year_text)


class ParsingStrategy(Protocol):
    """Protocol for parsing strategy implementations."""

    @property
    def name(self) -> str: ...

    def parse(self, html: str, url: str) -> RawListingData | None: ...


class CSSParsingStrategy:
    """
    Primary strategy: CSS selector-based parsing.

    Targets market.example's known HTML structure. This is the fastest
    and most precise strategy, but also the most fragile to HTML changes.
    """

    name = "css"

    # Known detail field mappings (Turkish label → field name)
    FIELD_MAP: dict[str, str] = {
        "Yıl": "year_text",
        "Kilometre": "km_text",
        "Yakıt Tipi": "fuel_type",
        "Vites": "transmission",
        "Çekiş": "traction",
        "Motor Hacmi": "engine_cc_text",
        "Motor Gücü": "engine_hp_text",
        "Kasa Tipi": "body_type",
        "Renk": "color",
        "İl / İlçe": "_location",
        "Kimden": "seller_type",
    }

    def parse(self, html: str, url: str) -> RawListingData | None:
        soup = BeautifulSoup(html, "lxml")

        # Extract external ID from URL
        # URL format: /ilan/otomobil/.../1234567890/detay
        external_id = self._extract_id(url)
        if not external_id:
            return None

        # Title
        title_el = soup.select_one("h1.classifiedDetailTitle")
        if title_el is None:
            title_el = soup.select_one("h1")
        if title_el is None:
            return None
        raw_title = title_el.get_text(strip=True)

        # Price
        price_el = soup.select_one(".classifiedInfo h3")
        if price_el is None:
            price_el = soup.select_one("[class*='price']")
        price_text = price_el.get_text(strip=True) if price_el else None

        # Detail fields from the info list
        data = RawListingData(
            external_id=external_id,
            url=url,
            raw_title=raw_title,
            price_text=price_text,
        )

        # Parse the classified info list
        for li in soup.select(".classifiedInfoList li"):
            label_el = li.select_one("strong")
            value_el = li.select_one("span")
            if label_el is None or value_el is None:
                continue

            label = label_el.get_text(strip=True)
            value = value_el.get_text(strip=True)

            field_name = self.FIELD_MAP.get(label)
            if field_name == "_location":
                # Split "İstanbul / Kadıköy" into city + district
                parts = value.split("/")
                data.city = parts[0].strip() if parts else None
                data.district = parts[1].strip() if len(parts) > 1 else None
            elif field_name and hasattr(data, field_name):
                setattr(data, field_name, value)

        # Description
        desc_el = soup.select_one("#classifiedDescription")
        if desc_el is None:
            desc_el = soup.select_one("[id*='description']")
        if desc_el:
            data.description = desc_el.get_text(separator="\n", strip=True)

        # Listing date
        date_el = soup.select_one(".classifiedInfoList .dateInfo span")
        if date_el:
            data.listing_date_text = date_el.get_text(strip=True)

        return data if data.has_minimum_fields() else None

    def _extract_id(self, url: str) -> str | None:
        """Extract listing ID from URL path segments."""
        # Try path-based: /ilan/.../1234567890/detay
        match = re.search(r"/(\d{8,12})(?:/|$)", url)
        return match.group(1) if match else None


class JsonLdParsingStrategy:
    """
    Secondary strategy: extract data from JSON-LD structured data.

    Many classified sites embed Schema.org Product/Vehicle markup.
    This is more stable than CSS selectors as it's a standardized format.
    """

    name = "json_ld"

    def parse(self, html: str, url: str) -> RawListingData | None:
        soup = BeautifulSoup(html, "lxml")

        # Find JSON-LD script tags
        for script in soup.select('script[type="application/ld+json"]'):
            try:
                ld_data = json.loads(script.string or "")
            except (json.JSONDecodeError, TypeError):
                continue

            # Handle both single objects and arrays
            items = ld_data if isinstance(ld_data, list) else [ld_data]

            for item in items:
                if item.get("@type") in ("Product", "Vehicle", "Car"):
                    return self._from_json_ld(item, url)

        return None

    def _from_json_ld(self, item: dict, url: str) -> RawListingData | None:
        """Map JSON-LD fields to RawListingData."""
        name = item.get("name", "")
        if not name:
            return None

        # Price
        offers = item.get("offers", {})
        if isinstance(offers, list):
            offers = offers[0] if offers else {}
        price_text = str(offers.get("price", ""))

        # Extract ID from URL
        match = re.search(r"/(\d{8,12})(?:/|$)", url)
        external_id = match.group(1) if match else url.split("/")[-1]

        data = RawListingData(
            external_id=external_id,
            url=url,
            raw_title=name,
            price_text=price_text,
        )

        # Vehicle-specific fields from JSON-LD
        if "mileageFromOdometer" in item:
            mileage = item["mileageFromOdometer"]
            if isinstance(mileage, dict):
                data.km_text = str(mileage.get("value", ""))
            else:
                data.km_text = str(mileage)

        if "vehicleModelDate" in item or "modelDate" in item:
            data.year_text = str(item.get("vehicleModelDate") or item.get("modelDate", ""))

        if "fuelType" in item:
            data.fuel_type = str(item["fuelType"])

        if "vehicleTransmission" in item:
            data.transmission = str(item["vehicleTransmission"])

        if "description" in item:
            data.description = str(item["description"])

        return data if data.has_minimum_fields() else None


class RegexFallbackStrategy:
    """
    Tertiary strategy: regex-based extraction from raw HTML.

    Last resort when both CSS and JSON-LD parsing fail.
    Less precise but more resilient to HTML structural changes.
    """

    name = "regex"

    def parse(self, html: str, url: str) -> RawListingData | None:
        match = re.search(r"/(\d{8,12})(?:/|$)", url)
        external_id = match.group(1) if match else None
        if not external_id:
            return None

        # Title from <h1>
        title_match = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.DOTALL)
        raw_title = re.sub(r"<[^>]+>", "", title_match.group(1)).strip() if title_match else None
        if not raw_title:
            return None

        # Price: look for TL-formatted numbers
        price_match = re.search(r"([\d.]+)\s*TL", html)
        price_text = price_match.group(1) if price_match else None

        # Year: 4-digit number between 1990-2027
        year_match = re.search(r"\b(19[9]\d|20[012]\d)\b", html)
        year_text = year_match.group(1) if year_match else None

        # Km: labeled "Kilometre" followed by a number
        km_match = re.search(r"Kilometre.*?([\d.]+)", html, re.DOTALL)
        km_text = km_match.group(1) if km_match else None

        data = RawListingData(
            external_id=external_id,
            url=url,
            raw_title=raw_title,
            price_text=price_text,
            year_text=year_text,
            km_text=km_text,
        )

        return data if data.has_minimum_fields() else None


class ListingParser:
    """
    Orchestrates multi-strategy parsing with fallthrough.

    Tries strategies in order: CSS → JSON-LD → Regex.
    The first strategy that returns a valid result wins.
    """

    def __init__(self, strategies: list[ParsingStrategy] | None = None) -> None:
        self.strategies: list[ParsingStrategy] = strategies or [
            CSSParsingStrategy(),
            JsonLdParsingStrategy(),
            RegexFallbackStrategy(),
        ]

    def parse(self, html: str, url: str) -> RawListingData:
        """
        Parse HTML into raw listing data using the first successful strategy.

        Raises:
            ParsingError: If all strategies fail.
        """
        for strategy in self.strategies:
            try:
                result = strategy.parse(html, url)
                if result and result.has_minimum_fields():
                    logger.info(
                        "parser.success",
                        strategy=strategy.name,
                        external_id=result.external_id,
                    )
                    return result
                logger.debug("parser.strategy_insufficient", strategy=strategy.name)
            except Exception as e:
                logger.warning(
                    "parser.strategy_error",
                    strategy=strategy.name,
                    error=str(e),
                )
                continue

        raise ParsingError(f"All {len(self.strategies)} parsing strategies failed for {url}")


class ParsingError(Exception):
    """Raised when no parsing strategy can extract data from the HTML."""
