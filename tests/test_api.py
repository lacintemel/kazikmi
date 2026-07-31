"""Contract tests for public API routes that do not require infrastructure."""

from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from kazikmi.api.app import app
from kazikmi.config import get_settings
from kazikmi.db import get_session
from kazikmi.ml.reference_market import load_reference_market


def _write_catalog(path: Path) -> None:
    vehicles = [
        ("BMW", "3 Serisi", "320i Sport Line", 2021, 45_000, 1_550_000),
        ("Mercedes - Benz", "C", "C 200 AMG", 2022, 30_000, 1_480_000),
        ("Audi", "A4", "A4 Sedan Dynamic", 2020, 50_000, 1_250_000),
        ("BMW", "5 Serisi", "520i Luxury Line", 2021, 35_000, 1_750_000),
    ]
    rows = []
    reference_id = 1
    for brand, series, package, year, km, price in vehicles:
        for offset in range(3):
            rows.append(
                {
                    "reference_id": reference_id,
                    "brand": brand,
                    "series": series,
                    "package": package,
                    "year": year,
                    "km": km + offset * 1_000,
                    "transmission": "Otomatik",
                    "fuel_type": "Benzin",
                    "damage_level": 0,
                    "price": price + offset * 5_000,
                    "source_confidence": "Yüksek",
                    "reference_period": "2026-06",
                }
            )
            reference_id += 1
    pd.DataFrame(rows).to_csv(path, index=False, compression="gzip")


def test_demo_returns_complete_analysis_contract():
    with TestClient(app) as client:
        response = client.get("/api/v1/demo")

    assert response.status_code == 200
    payload = response.json()
    assert payload["listing"]["external_id"] == "demo-1234567890"
    assert payload["valuation"]["predicted_price"] > 0
    assert payload["valuation"]["verdict"] in {
        "suspicious_low",
        "underpriced",
        "fair",
        "overpriced",
    }
    assert payload["same_vehicle_alternatives"][0]["price"] > 0
    assert payload["market_context"]["peer_count"] > 0


def test_automatic_marketplace_analysis_is_disabled():
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/analyze",
            json={"url": "https://www.market.example/ilan/example"},
        )

    assert response.status_code == 410
    assert "Otomatik pazar yeri erişimi" in response.json()["detail"]


def test_manual_analysis_returns_comparable_median_without_external_access(tmp_path: Path):
    class FakeSession:
        def add(self, event):
            event.id = 42

        async def flush(self):
            return None

    async def fake_session():
        yield FakeSession()

    catalog_path = tmp_path / "reference.csv.gz"
    _write_catalog(catalog_path)
    load_reference_market.cache_clear()
    settings = get_settings().reference_data
    original_path = settings.path
    settings.path = catalog_path
    app.dependency_overrides[get_session] = fake_session
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/manual-analysis",
                headers={"X-Visitor-ID": "visitor_12345678"},
                json={
                    "target": {
                        "brand": "BMW",
                        "model": "3 Serisi",
                        "year": 2021,
                        "km": 45_000,
                        "price": 1_500_000,
                    },
                    "comparables": [
                        {"price": 1_550_000, "year": 2021, "km": 50_000},
                        {"price": 1_600_000, "year": 2022, "km": 40_000},
                        {"price": 1_650_000, "year": 2021, "km": 55_000},
                    ],
                },
            )
            typo_response = client.post(
                "/api/v1/manual-analysis",
                json={
                    "target": {
                        "brand": "BWM",
                        "model": "3 Serisi",
                        "year": 2021,
                        "km": 45_000,
                        "price": 1_500_000,
                    },
                    "comparables": [
                        {"price": 1_550_000, "year": 2021, "km": 50_000},
                        {"price": 1_600_000, "year": 2021, "km": 50_000},
                        {"price": 1_650_000, "year": 2021, "km": 50_000},
                    ],
                },
            )
            missing_km_response = client.post(
                "/api/v1/manual-analysis",
                json={
                    "target": {
                        "brand": "BMW",
                        "model": "3 Serisi",
                        "year": 2021,
                        "km": 45_000,
                        "price": 1_500_000,
                    },
                    "comparables": [
                        {"price": 1_550_000, "year": 2021},
                        {"price": 1_600_000, "year": 2021, "km": 50_000},
                        {"price": 1_650_000, "year": 2021, "km": 50_000},
                    ],
                },
            )
    finally:
        app.dependency_overrides.pop(get_session, None)
        settings.path = original_path

    assert response.status_code == 200
    payload = response.json()
    assert payload["analysis_id"] == 42
    assert 1_590_000 <= payload["valuation"]["predicted_price"] <= 1_600_000
    assert payload["valuation"]["km_adjustment_pct_per_10k"] == -0.75
    assert payload["valuation"]["method"] == "manual_comparable_median"
    assert payload["market_context"]["peer_count"] == 3
    assert payload["listing"]["url"].startswith("manual://")
    recommendation_types = {
        item["recommendation_type"] for item in payload["cross_vehicle_alternatives"]
    }
    assert recommendation_types == {
        "same_budget_better",
        "cheaper_same_segment",
        "upper_segment_upgrade",
    }
    assert typo_response.status_code == 404
    assert "Yakın seçenekler: BMW" in typo_response.json()["detail"]
    assert missing_km_response.status_code == 422


def test_reference_analysis_still_works_when_database_is_unavailable(tmp_path: Path):
    class UnavailableSession:
        rolled_back = False

        def add(self, _event):
            return None

        async def flush(self):
            raise SQLAlchemyError("database unavailable")

        async def rollback(self):
            self.rolled_back = True

    unavailable_session = UnavailableSession()

    async def unavailable_database_session():
        yield unavailable_session

    catalog_path = tmp_path / "reference.csv.gz"
    _write_catalog(catalog_path)
    load_reference_market.cache_clear()
    settings = get_settings().reference_data
    original_path = settings.path
    settings.path = catalog_path
    app.dependency_overrides[get_session] = unavailable_database_session
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/reference-analysis",
                json={
                    "target": {
                        "brand": "BMW",
                        "model": "3 Serisi",
                        "package": "320i Sport Line",
                        "year": 2021,
                        "km": 45_000,
                        "price": 3_200_000,
                        "fuel_type": "Benzin",
                        "transmission": "Otomatik",
                    }
                },
            )
    finally:
        app.dependency_overrides.pop(get_session, None)
        settings.path = original_path

    assert response.status_code == 200
    assert response.json()["analysis_id"] is None
    assert unavailable_session.rolled_back is True


def test_openapi_contains_product_and_admin_routes():
    paths = app.openapi()["paths"]
    assert "/api/v1/manual-analysis" in paths
    assert "/api/v1/reference-analysis" in paths
    assert "/api/v1/reference-options" in paths
    assert "/api/v1/capabilities" in paths
    assert "/api/v1/alerts" in paths
    assert "/api/v1/feedback" in paths
    assert "/api/v1/admin/overview" in paths


def test_price_alerts_are_disabled_without_smtp_configuration():
    with TestClient(app) as client:
        capabilities = client.get("/api/v1/capabilities")
        create_alert = client.post(
            "/api/v1/alerts",
            json={
                "visitor_id": "visitor_12345678",
                "listing_url": "https://www.market.example/ilan/vasita-otomobil/1234567890/detay",
                "email": "user@example.com",
                "target_price": 1_000_000,
            },
        )

    assert capabilities.status_code == 200
    payload = capabilities.json()
    assert payload["manual_analysis"] is True
    assert isinstance(payload["offline_reference_analysis"], bool)
    assert payload["automated_marketplace_access"] is False
    assert payload["price_alerts"] is False
    assert create_alert.status_code == 503
