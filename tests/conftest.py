"""
Shared pytest fixtures for KazikMi test suite.

Provides reusable test data, mock objects, and configuration
that span multiple test modules.
"""

import pytest
from pathlib import Path


# ── Sample Data Fixtures ─────────────────────────────────────

@pytest.fixture
def sample_listing_data() -> dict:
    """Typical listing data dict used across multiple tests."""
    return {
        "external_id": "1234567890",
        "url": "https://www.market.example/ilan/vasita-otomobil/1234567890/detay",
        "raw_title": "BMW 3 Serisi 320i Sport Line 2021",
        "price": 1_500_000,
        "year": 2021,
        "km": 45_000,
        "fuel_type": "Benzin",
        "transmission": "Otomatik",
        "traction": "Arkadan İtiş",
        "engine_cc": 1998,
        "engine_hp": 170,
        "body_type": "Sedan",
        "color": "Beyaz",
        "city": "İstanbul",
        "district": "Kadıköy",
        "seller_type": "Bireysel",
        "seller_id": "usr_123",
        "damage_level": 0,
        "description": "Boyasız, tramersiz, garaj arabası. Servis bakımlı, full paket.",
        "listing_date_text": "23 Mart 2026",
    }


@pytest.fixture
def sample_listing_cheap() -> dict:
    """A cheaper alternative listing for comparison tests."""
    return {
        "id": 42,
        "external_id": "9876543210",
        "url": "https://www.market.example/ilan/vasita-otomobil/9876543210/detay",
        "raw_title": "BMW 3 Serisi 320i 2020",
        "price": 1_200_000,
        "year": 2020,
        "km": 60_000,
        "fuel_type": "Benzin",
        "transmission": "Otomatik",
        "body_type": "Sedan",
        "city": "Ankara",
        "damage_level": 0,
    }


@pytest.fixture
def sample_listing_expensive() -> dict:
    """A more expensive / higher damage listing."""
    return {
        "id": 99,
        "external_id": "5555555555",
        "url": "https://www.market.example/ilan/vasita-otomobil/5555555555/detay",
        "raw_title": "BMW 3 Serisi 320i M Sport 2022",
        "price": 2_000_000,
        "year": 2022,
        "km": 20_000,
        "fuel_type": "Benzin",
        "transmission": "Otomatik",
        "body_type": "Sedan",
        "city": "İstanbul",
        "damage_level": 2,
    }


@pytest.fixture
def sample_html_listing() -> str:
    """Minimal HTML that mimics a market.example listing page."""
    return """
    <html>
    <head>
        <title>BMW 3 Serisi 320i Sport Line - Kazık mı?</title>
    </head>
    <body>
        <h1 class="classifiedDetailTitle">BMW 3 Serisi 320i Sport Line</h1>
        <div class="classifiedInfo">
            <h3>1.500.000 TL</h3>
        </div>
        <ul class="classifiedInfoList">
            <li><strong>Yıl</strong><span>2021</span></li>
            <li><strong>Kilometre</strong><span>45.000 km</span></li>
            <li><strong>Yakıt Tipi</strong><span>Benzin</span></li>
            <li><strong>Vites</strong><span>Otomatik</span></li>
            <li><strong>Çekiş</strong><span>Arkadan İtiş</span></li>
            <li><strong>Motor Hacmi</strong><span>1998 cc</span></li>
            <li><strong>Motor Gücü</strong><span>170 hp</span></li>
            <li><strong>Kasa Tipi</strong><span>Sedan</span></li>
            <li><strong>Renk</strong><span>Beyaz</span></li>
            <li><strong>İl / İlçe</strong><span>İstanbul / Kadıköy</span></li>
            <li><strong>Kimden</strong><span>Bireysel</span></li>
        </ul>
        <div id="classifiedDescription">
            Boyasız, tramersiz, garaj arabası. Servis bakımlı, full paket.
            Az kullanılmış, orijinal km.
        </div>
    </body>
    </html>
    """


@pytest.fixture
def sample_html_json_ld() -> str:
    """HTML with JSON-LD structured data."""
    return """
    <html>
    <head>
        <script type="application/ld+json">
        {
            "@context": "https://schema.org",
            "@type": "Car",
            "name": "Volkswagen Golf 1.6 TDI Comfortline 2019",
            "offers": {
                "@type": "Offer",
                "price": "850000",
                "priceCurrency": "TRY"
            },
            "mileageFromOdometer": {
                "@type": "QuantitativeValue",
                "value": "78000"
            },
            "vehicleModelDate": "2019",
            "fuelType": "Dizel",
            "vehicleTransmission": "Manuel",
            "description": "Temiz araç, bakımlı."
        }
        </script>
    </head>
    <body>
        <h1>Volkswagen Golf 1.6 TDI Comfortline</h1>
    </body>
    </html>
    """
