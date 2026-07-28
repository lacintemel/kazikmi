"""
Tests for kazikmi.processing.validator module.

Covers:
- ValidatedListing Pydantic model validation
- clean_int utility function
- Cross-field validation rules (km/year ratio, price/year sanity)
- Quality score computation
- validate_raw_listing function
"""

import pytest
from pydantic import ValidationError

from kazikmi.processing.validator import (
    CURRENT_YEAR,
    ValidatedListing,
    clean_int,
)

# ── clean_int tests ─────────────────────────────────────────

class TestCleanInt:
    """Tests for the clean_int utility function."""

    def test_normal_number(self):
        assert clean_int("45000") == 45000

    def test_number_with_dots(self):
        assert clean_int("1.500.000") == 1500000

    def test_number_with_currency(self):
        assert clean_int("1.500.000 TL") == 1500000

    def test_number_with_unit(self):
        assert clean_int("45.000 km") == 45000

    def test_number_with_spaces(self):
        assert clean_int("  1 998 cc  ") == 1998

    def test_none_input(self):
        assert clean_int(None) is None

    def test_empty_string(self):
        assert clean_int("") is None

    def test_no_digits(self):
        assert clean_int("abc") is None

    def test_zero(self):
        assert clean_int("0") == 0

    def test_single_digit(self):
        assert clean_int("5") == 5


# ── ValidatedListing model tests ────────────────────────────

class TestValidatedListing:
    """Tests for the ValidatedListing Pydantic model."""

    def test_valid_listing(self):
        listing = ValidatedListing(
            external_id="123",
            url="https://example.com",
            raw_title="BMW 320i",
            price=1_500_000,
            year=2021,
            km=45_000,
            fuel_type="Benzin",
            transmission="Otomatik",
        )
        assert listing.price == 1_500_000
        assert listing.year == 2021
        assert listing.quality_score > 0.5

    def test_price_too_low_raises(self):
        """Price must be > 0."""
        with pytest.raises(ValidationError):
            ValidatedListing(
                external_id="123",
                url="https://example.com",
                raw_title="Test",
                price=0,
                year=2021,
            )

    def test_price_too_high_raises(self):
        """Price must be < 100_000_000."""
        with pytest.raises(ValidationError):
            ValidatedListing(
                external_id="123",
                url="https://example.com",
                raw_title="Test",
                price=100_000_000,
                year=2021,
            )

    def test_year_too_old_raises(self):
        """Year must be >= 1970."""
        with pytest.raises(ValidationError):
            ValidatedListing(
                external_id="123",
                url="https://example.com",
                raw_title="Test",
                price=500_000,
                year=1960,
            )

    def test_year_future_raises(self):
        """Year must be <= CURRENT_YEAR + 1."""
        with pytest.raises(ValidationError):
            ValidatedListing(
                external_id="123",
                url="https://example.com",
                raw_title="Test",
                price=500_000,
                year=CURRENT_YEAR + 2,
            )

    def test_missing_km_reduces_quality(self):
        """Missing km should add flag and reduce quality."""
        listing = ValidatedListing(
            external_id="123",
            url="https://example.com",
            raw_title="Test",
            price=500_000,
            year=2015,
            km=None,
        )
        assert "missing_km" in listing.validation_flags
        assert listing.quality_score < 1.0

    def test_missing_multiple_fields_reduces_quality(self):
        """Missing fuel, transmission, city should each reduce quality."""
        listing = ValidatedListing(
            external_id="123",
            url="https://example.com",
            raw_title="Test",
            price=500_000,
            year=2015,
            km=None,
            fuel_type=None,
            transmission=None,
            city=None,
        )
        assert "missing_km" in listing.validation_flags
        assert "missing_fuel_type" in listing.validation_flags
        assert "missing_transmission" in listing.validation_flags
        assert "missing_city" in listing.validation_flags
        assert listing.quality_score <= 0.7

    def test_suspicious_km_per_year(self):
        """km/year > 150k should be flagged."""
        listing = ValidatedListing(
            external_id="123",
            url="https://example.com",
            raw_title="Test",
            price=500_000,
            year=CURRENT_YEAR - 1,  # 1 year old
            km=200_000,  # 200k km in 1 year = suspicious
        )
        assert "suspicious_km_per_year" in listing.validation_flags

    def test_price_too_low_for_new_car(self):
        """2020+ car with price < 150k should be flagged."""
        listing = ValidatedListing(
            external_id="123",
            url="https://example.com",
            raw_title="Test",
            price=100_000,
            year=2022,
            km=10_000,
        )
        assert "price_too_low_for_year" in listing.validation_flags

    def test_price_too_high_for_old_car(self):
        """Pre-2000 car with price > 10M should be flagged."""
        listing = ValidatedListing(
            external_id="123",
            url="https://example.com",
            raw_title="Test",
            price=15_000_000,
            year=1998,
            km=300_000,
        )
        assert "price_too_high_for_year" in listing.validation_flags

    def test_valid_zero_km(self):
        """0 km should be valid (brand new car)."""
        listing = ValidatedListing(
            external_id="123",
            url="https://example.com",
            raw_title="Test",
            price=2_000_000,
            year=CURRENT_YEAR,
            km=0,
        )
        assert listing.km == 0

    def test_quality_score_never_negative(self):
        """Quality score should never go below 0."""
        listing = ValidatedListing(
            external_id="123",
            url="https://example.com",
            raw_title="Test",
            price=100_000,
            year=2022,  # price too low for year
            km=None,    # missing km
            fuel_type=None,
            transmission=None,
            city=None,
        )
        assert listing.quality_score >= 0.0
