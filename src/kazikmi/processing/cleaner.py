"""
Data cleaning and standardization.

Handles type coercion, range enforcement, and text normalization
for consistent data quality. Operates on validated data —
this is the second stage after Pydantic validation.
"""

import re
import unicodedata

import structlog

logger = structlog.get_logger()

# Fuel type canonical mapping
FUEL_MAP: dict[str, str] = {
    "benzin": "Benzin",
    "dizel": "Dizel",
    "diesel": "Dizel",
    "lpg": "LPG",
    "benzin & lpg": "Benzin & LPG",
    "hybrid": "Hybrid",
    "elektrik": "Elektrik",
    "electric": "Elektrik",
}

# Transmission canonical mapping
TRANSMISSION_MAP: dict[str, str] = {
    "otomatik": "Otomatik",
    "manuel": "Manuel",
    "düz": "Manuel",
    "yarı otomatik": "Yarı Otomatik",
    "semi-automatic": "Yarı Otomatik",
}

# Traction canonical mapping
TRACTION_MAP: dict[str, str] = {
    "önden çekiş": "Önden Çekiş",
    "arkadan itiş": "Arkadan İtiş",
    "4wd": "4WD",
    "4x4": "4WD",
    "awd": "AWD",
}

# Body type canonical mapping
BODY_TYPE_MAP: dict[str, str] = {
    "sedan": "Sedan",
    "hatchback": "Hatchback",
    "hb": "Hatchback",
    "station wagon": "Station Wagon",
    "suv": "SUV",
    "cabrio": "Cabrio",
    "coupe": "Coupe",
    "mpv": "MPV",
    "pickup": "Pickup",
    "minivan": "Minivan",
    "crossover": "Crossover",
}


def normalize_text(text: str | None) -> str | None:
    """
    Normalize Turkish text: strip, collapse whitespace, normalize unicode.

    Preserves Turkish characters (ç, ğ, ı, ö, ş, ü) but normalizes
    various unicode representations to NFC form.
    """
    if not text:
        return None
    # NFC normalization for consistent Turkish character representation
    text = unicodedata.normalize("NFC", text)
    # Collapse whitespace
    text = re.sub(r"\s+", " ", text).strip()
    return text if text else None


def clean_fuel_type(raw: str | None) -> str | None:
    """Map raw fuel type to canonical value."""
    if not raw:
        return None
    return FUEL_MAP.get(raw.strip().lower(), raw.strip())


def clean_transmission(raw: str | None) -> str | None:
    """Map raw transmission to canonical value."""
    if not raw:
        return None
    return TRANSMISSION_MAP.get(raw.strip().lower(), raw.strip())


def clean_traction(raw: str | None) -> str | None:
    """Map raw traction type to canonical value."""
    if not raw:
        return None
    return TRACTION_MAP.get(raw.strip().lower(), raw.strip())


def clean_body_type(raw: str | None) -> str | None:
    """Map raw body type to canonical value."""
    if not raw:
        return None
    return BODY_TYPE_MAP.get(raw.strip().lower(), raw.strip())


def clean_city(raw: str | None) -> str | None:
    """Normalize city name — capitalize, strip, handle common variants."""
    if not raw:
        return None
    city = normalize_text(raw)
    if city:
        # Handle "istanbul" → "İstanbul" (Turkish İ capitalization)
        if city.lower() == "istanbul":
            return "İstanbul"
        # Title case for other cities
        return city.title()
    return None


def clean_listing(data: dict) -> dict:
    """
    Apply all cleaning transformations to a listing data dict.

    Returns a new dict with cleaned values. Does not modify the input.
    """
    cleaned = dict(data)

    # Text normalization
    for field in ("raw_title", "description"):
        if field in cleaned:
            cleaned[field] = normalize_text(cleaned.get(field))

    # Enum-like field normalization
    cleaned["fuel_type"] = clean_fuel_type(cleaned.get("fuel_type"))
    cleaned["transmission"] = clean_transmission(cleaned.get("transmission"))
    cleaned["traction"] = clean_traction(cleaned.get("traction"))
    cleaned["body_type"] = clean_body_type(cleaned.get("body_type"))
    cleaned["city"] = clean_city(cleaned.get("city"))

    # Price sanity clamping (already validated, but extra safety)
    if "price" in cleaned and cleaned["price"]:
        cleaned["price"] = max(1, min(cleaned["price"], 99_999_999))

    # Km clamping
    if "km" in cleaned and cleaned["km"] is not None:
        cleaned["km"] = max(0, min(cleaned["km"], 1_999_999))

    logger.debug("cleaner.cleaned", external_id=cleaned.get("external_id"))
    return cleaned
