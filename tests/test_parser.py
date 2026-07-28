"""
Tests for kazikmi.ingestion.parser module.
"""

import pytest

from kazikmi.ingestion.parser import (
    CSSParsingStrategy,
    JsonLdParsingStrategy,
    ListingParser,
    ParsingError,
    RawListingData,
    RegexFallbackStrategy,
)


class TestRawListingData:
    def test_has_minimum_fields_true(self):
        d = RawListingData(
            external_id="123", url="http://x", raw_title="BMW",
            price_text="500000", year_text="2020",
        )
        assert d.has_minimum_fields() is True

    def test_has_minimum_fields_missing_price(self):
        d = RawListingData(
            external_id="123", url="http://x", raw_title="BMW",
            price_text=None, year_text="2020",
        )
        assert d.has_minimum_fields() is False

    def test_has_minimum_fields_missing_year(self):
        d = RawListingData(
            external_id="123", url="http://x", raw_title="BMW",
            price_text="500000", year_text=None,
        )
        assert d.has_minimum_fields() is False


class TestCSSParsingStrategy:
    def test_parses_full_listing(self, sample_html_listing):
        strategy = CSSParsingStrategy()
        url = "https://www.market.example/ilan/vasita/1234567890/detay"
        result = strategy.parse(sample_html_listing, url)

        assert result is not None
        assert result.external_id == "1234567890"
        assert result.raw_title == "BMW 3 Serisi 320i Sport Line"
        assert "1.500.000" in result.price_text
        assert result.year_text == "2021"
        assert result.fuel_type == "Benzin"
        assert result.transmission == "Otomatik"
        assert result.city == "İstanbul"
        assert result.district == "Kadıköy"

    def test_returns_none_no_id(self):
        strategy = CSSParsingStrategy()
        result = strategy.parse("<html><h1>Test</h1></html>", "https://example.com/no-id")
        assert result is None

    def test_extract_id_from_url(self):
        strategy = CSSParsingStrategy()
        assert strategy._extract_id("https://market.example/ilan/x/1234567890/detay") == "1234567890"
        assert strategy._extract_id("https://example.com/short") is None


class TestJsonLdParsingStrategy:
    def test_parses_json_ld(self, sample_html_json_ld):
        strategy = JsonLdParsingStrategy()
        url = "https://www.market.example/ilan/x/1234567890/detay"
        result = strategy.parse(sample_html_json_ld, url)

        assert result is not None
        assert "Golf" in result.raw_title
        assert result.price_text == "850000"
        assert result.year_text == "2019"
        assert result.fuel_type == "Dizel"

    def test_returns_none_no_json_ld(self):
        strategy = JsonLdParsingStrategy()
        result = strategy.parse("<html><body>No JSON-LD</body></html>", "http://x/1234567890/d")
        assert result is None


class TestRegexFallbackStrategy:
    def test_parses_basic_html(self):
        strategy = RegexFallbackStrategy()
        html = """
        <html><body>
        <h1>Toyota Corolla 2020</h1>
        <span>750.000 TL</span>
        <span>Kilometre: 45.000</span>
        </body></html>
        """
        result = strategy.parse(html, "https://x.com/ilan/1234567890/detay")
        assert result is not None
        assert "Corolla" in result.raw_title


class TestListingParser:
    def test_css_strategy_first(self, sample_html_listing):
        parser = ListingParser()
        url = "https://www.market.example/ilan/x/1234567890/detay"
        result = parser.parse(sample_html_listing, url)
        assert result is not None
        assert result.external_id == "1234567890"

    def test_fallback_to_json_ld(self, sample_html_json_ld):
        parser = ListingParser()
        url = "https://www.market.example/ilan/x/1234567890/detay"
        result = parser.parse(sample_html_json_ld, url)
        assert result is not None

    def test_all_strategies_fail_raises(self):
        parser = ListingParser()
        with pytest.raises(ParsingError):
            parser.parse("<html><body>Nothing useful</body></html>", "https://x.com/no-id")
