"""
Tests for kazikmi.processing.cleaner module.

Covers:
- normalize_text (Turkish text handling, unicode NFC)
- Enum-like field cleaners (fuel, transmission, traction, body type)
- clean_city (Turkish İstanbul capitalization)
- clean_listing (full pipeline)
"""

import pytest
from kazikmi.processing.cleaner import (
    normalize_text,
    clean_fuel_type,
    clean_transmission,
    clean_traction,
    clean_body_type,
    clean_city,
    clean_listing,
)


# ── normalize_text tests ─────────────────────────────────────

class TestNormalizeText:
    """Tests for Turkish text normalization."""

    def test_basic_strip(self):
        assert normalize_text("  hello  ") == "hello"

    def test_collapse_whitespace(self):
        assert normalize_text("BMW  3   Serisi") == "BMW 3 Serisi"

    def test_none_input(self):
        assert normalize_text(None) is None

    def test_empty_string(self):
        assert normalize_text("") is None

    def test_only_spaces(self):
        assert normalize_text("   ") is None

    def test_turkish_characters_preserved(self):
        result = normalize_text("Çok güzel araç, değişensiz, şahane")
        assert "ç" in result.lower()
        assert "ğ" in result.lower()
        assert "ş" in result.lower()

    def test_tabs_and_newlines(self):
        result = normalize_text("BMW\t320i\nSport")
        assert result == "BMW 320i Sport"


# ── Enum cleaner tests ───────────────────────────────────────

class TestCleanFuelType:
    """Tests for fuel type canonicalization."""

    def test_benzin(self):
        assert clean_fuel_type("benzin") == "Benzin"

    def test_dizel(self):
        assert clean_fuel_type("dizel") == "Dizel"

    def test_diesel_english(self):
        assert clean_fuel_type("diesel") == "Dizel"

    def test_lpg(self):
        assert clean_fuel_type("lpg") == "LPG"

    def test_benzin_lpg(self):
        assert clean_fuel_type("benzin & lpg") == "Benzin & LPG"

    def test_hybrid(self):
        assert clean_fuel_type("hybrid") == "Hybrid"

    def test_elektrik(self):
        assert clean_fuel_type("elektrik") == "Elektrik"

    def test_electric_english(self):
        assert clean_fuel_type("electric") == "Elektrik"

    def test_none(self):
        assert clean_fuel_type(None) is None

    def test_unknown_passthrough(self):
        assert clean_fuel_type("hydrogen") == "hydrogen"

    def test_with_whitespace(self):
        assert clean_fuel_type("  benzin  ") == "Benzin"


class TestCleanTransmission:
    """Tests for transmission canonicalization."""

    def test_otomatik(self):
        assert clean_transmission("otomatik") == "Otomatik"

    def test_manuel(self):
        assert clean_transmission("manuel") == "Manuel"

    def test_duz(self):
        assert clean_transmission("düz") == "Manuel"

    def test_yari_otomatik(self):
        assert clean_transmission("yarı otomatik") == "Yarı Otomatik"

    def test_none(self):
        assert clean_transmission(None) is None


class TestCleanTraction:
    """Tests for traction type canonicalization."""

    def test_onden_cekis(self):
        assert clean_traction("önden çekiş") == "Önden Çekiş"

    def test_4wd(self):
        assert clean_traction("4wd") == "4WD"

    def test_4x4(self):
        assert clean_traction("4x4") == "4WD"

    def test_awd(self):
        assert clean_traction("awd") == "AWD"

    def test_none(self):
        assert clean_traction(None) is None


class TestCleanBodyType:
    """Tests for body type canonicalization."""

    def test_sedan(self):
        assert clean_body_type("sedan") == "Sedan"

    def test_hatchback(self):
        assert clean_body_type("hatchback") == "Hatchback"

    def test_hb_alias(self):
        assert clean_body_type("hb") == "Hatchback"

    def test_suv(self):
        assert clean_body_type("suv") == "SUV"

    def test_none(self):
        assert clean_body_type(None) is None


# ── clean_city tests ─────────────────────────────────────────

class TestCleanCity:
    """Tests for city name normalization with Turkish rules."""

    def test_istanbul_lowercase(self):
        assert clean_city("istanbul") == "İstanbul"

    def test_istanbul_uppercase(self):
        # "Istanbul" → lowered to "istanbul" → "İstanbul"
        assert clean_city("Istanbul") == "İstanbul"

    def test_ankara(self):
        assert clean_city("ankara") == "Ankara"

    def test_izmir(self):
        # Note: clean_city uses .title() which doesn't handle Turkish İ
        # Only İstanbul is special-cased. This documents current behavior.
        assert clean_city("izmir") == "Izmir"

    def test_none(self):
        assert clean_city(None) is None


# ── clean_listing integration tests ──────────────────────────

class TestCleanListing:
    """Tests for the full listing cleaning pipeline."""

    def test_cleans_all_fields(self, sample_listing_data):
        cleaned = clean_listing(sample_listing_data)

        # Fuel type should be canonicalized
        assert cleaned["fuel_type"] == "Benzin"
        assert cleaned["transmission"] == "Otomatik"
        assert cleaned["city"] == "İstanbul"

    def test_price_clamping(self):
        data = {
            "price": 999_999_999,
            "external_id": "test",
        }
        cleaned = clean_listing(data)
        assert cleaned["price"] == 99_999_999

    def test_km_clamping(self):
        data = {
            "km": 5_000_000,
            "external_id": "test",
        }
        cleaned = clean_listing(data)
        assert cleaned["km"] == 1_999_999

    def test_none_fields_preserved(self):
        data = {
            "fuel_type": None,
            "transmission": None,
            "external_id": "test",
        }
        cleaned = clean_listing(data)
        assert cleaned["fuel_type"] is None
        assert cleaned["transmission"] is None

    def test_does_not_modify_input(self, sample_listing_data):
        original_price = sample_listing_data["price"]
        _ = clean_listing(sample_listing_data)
        assert sample_listing_data["price"] == original_price
