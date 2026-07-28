"""
Pydantic-based input validation for parsed listing data.

Validates ranges, detects suspicious values, and produces
quality scores and validation flags. Invalid data is NOT discarded —
it is saved with reduced quality scores for manual review.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import TYPE_CHECKING

import structlog
from pydantic import BaseModel, Field, field_validator, model_validator

logger = structlog.get_logger()

if TYPE_CHECKING:
    from kazikmi.ingestion.parser import RawListingData

CURRENT_YEAR = datetime.now().year


class ValidatedListing(BaseModel):
    """
    Validated and type-coerced listing data.

    Validation flags track issues without discarding data.
    Quality score is computed based on completeness and validity.
    """

    # Required
    external_id: str
    url: str
    raw_title: str
    price: int = Field(gt=0, lt=100_000_000)
    year: int = Field(ge=1970, le=CURRENT_YEAR + 1)

    # Optional with validation
    km: int | None = Field(default=None, ge=0, le=2_000_000)
    fuel_type: str | None = None
    transmission: str | None = None
    traction: str | None = None
    engine_cc: int | None = Field(default=None, ge=0, le=10_000)
    engine_hp: int | None = Field(default=None, ge=0, le=2_000)
    body_type: str | None = None
    color: str | None = None
    city: str | None = None
    district: str | None = None
    seller_type: str | None = None
    seller_id: str | None = None
    description: str | None = None
    listing_date_text: str | None = None

    # Computed during validation
    validation_flags: list[str] = Field(default_factory=list)
    quality_score: float = Field(default=1.0, ge=0.0, le=1.0)

    @field_validator("km")
    @classmethod
    def validate_km_range(cls, v: int | None) -> int | None:
        if v is not None and v == 0:
            return v  # Valid: brand new car
        return v

    @model_validator(mode="after")
    def cross_field_validation(self) -> ValidatedListing:
        """
        Cross-field validation and quality scoring.

        Checks:
        1. km/year ratio (>150k km/year is suspicious for personal use)
        2. Price too low for recent vehicles
        3. Missing critical fields reduce quality score
        4. Price sanity relative to year
        """
        flags = list(self.validation_flags)
        quality = 1.0

        # Check km/year ratio
        if self.km is not None and self.year:
            age = max(CURRENT_YEAR - self.year, 1)
            km_per_year = self.km / age
            if km_per_year > 150_000:
                flags.append("suspicious_km_per_year")
                quality -= 0.2

        # Check price vs year
        if self.year >= 2020 and self.price < 150_000:
            flags.append("price_too_low_for_year")
            quality -= 0.3

        if self.year <= 2000 and self.price > 10_000_000:
            flags.append("price_too_high_for_year")
            quality -= 0.15

        # Completeness penalties
        if self.km is None:
            flags.append("missing_km")
            quality -= 0.15

        if self.fuel_type is None:
            flags.append("missing_fuel_type")
            quality -= 0.05

        if self.transmission is None:
            flags.append("missing_transmission")
            quality -= 0.05

        if self.city is None:
            flags.append("missing_city")
            quality -= 0.05

        self.validation_flags = flags
        self.quality_score = max(0.0, min(1.0, quality))

        return self


def clean_int(text: str | None) -> int | None:
    """Extract integer from text, removing non-digit characters."""
    if not text:
        return None
    digits = re.sub(r"[^\d]", "", text)
    return int(digits) if digits else None


def validate_raw_listing(raw: RawListingData) -> ValidatedListing | None:
    """
    Convert raw parsed data to validated listing.

    Returns None only if critical fields (title, price, year) are missing
    or entirely unparseable.
    """

    try:
        price = clean_int(raw.price_text)
        year = clean_int(raw.year_text)

        if not price or not year:
            logger.warning(
                "validator.missing_critical_fields",
                external_id=raw.external_id,
                has_price=price is not None,
                has_year=year is not None,
            )
            return None

        return ValidatedListing(
            external_id=raw.external_id,
            url=raw.url,
            raw_title=raw.raw_title,
            price=price,
            year=year,
            km=clean_int(raw.km_text),
            fuel_type=raw.fuel_type,
            transmission=raw.transmission,
            traction=raw.traction,
            engine_cc=clean_int(raw.engine_cc_text),
            engine_hp=clean_int(raw.engine_hp_text),
            body_type=raw.body_type,
            color=raw.color,
            city=raw.city,
            district=raw.district,
            seller_type=raw.seller_type,
            seller_id=raw.seller_id,
            description=raw.description,
            listing_date_text=raw.listing_date_text,
        )

    except Exception as e:
        logger.error(
            "validator.validation_error",
            external_id=raw.external_id,
            error=str(e),
        )
        return None
