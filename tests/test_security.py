"""Tests for server-side marketplace URL validation."""

import pytest

from kazikmi.config import Settings
from kazikmi.security import UnsafeUrlError, validate_marketplace_url


@pytest.fixture
def listing_host(monkeypatch):
    monkeypatch.setenv("SCRAPE_ALLOWED_HOSTS", "market.example")
    settings = Settings(_env_file=None)
    monkeypatch.setattr("kazikmi.security.get_settings", lambda: settings)


def test_rejects_external_links_by_default(monkeypatch):
    monkeypatch.delenv("SCRAPE_ALLOWED_HOSTS", raising=False)
    settings = Settings(_env_file=None)
    monkeypatch.setattr("kazikmi.security.get_settings", lambda: settings)
    with pytest.raises(UnsafeUrlError):
        validate_marketplace_url("https://market.example/ilan/demo", require_listing=True)


def test_accepts_configured_listing_url(listing_host):
    result = validate_marketplace_url(
        "https://www.market.example/ilan/vasita/demo/1234567890#details",
        require_listing=True,
    )
    assert result == "https://www.market.example/ilan/vasita/demo/1234567890"


@pytest.mark.parametrize(
    "url",
    [
        "http://www.market.example/ilan/demo",
        "https://market.example.evil.example/ilan/demo",
        "https://127.0.0.1/ilan/demo",
        "https://user:pass@market.example/ilan/demo",
        "https://market.example:8443/ilan/demo",
    ],
)
def test_rejects_unsafe_urls(url, listing_host):
    with pytest.raises(UnsafeUrlError):
        validate_marketplace_url(url, require_listing=True)


def test_requires_listing_path_for_live_analysis(listing_host):
    with pytest.raises(UnsafeUrlError):
        validate_marketplace_url("https://market.example/vasita-otomobil", require_listing=True)


def test_feedback_hosts_respect_existing_configuration(monkeypatch):
    monkeypatch.setenv("SCRAPE_ALLOWED_HOSTS", "market.example")
    settings = Settings(_env_file=None)
    monkeypatch.setattr("kazikmi.security.get_settings", lambda: settings)
    url = "https://market.example/ilan/123"
    assert validate_marketplace_url(url, require_listing=True) == url
    with pytest.raises(UnsafeUrlError):
        validate_marketplace_url("https://unrelated.example/ilan/123", require_listing=True)
