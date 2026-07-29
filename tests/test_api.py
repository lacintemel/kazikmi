"""Contract tests for public API routes that do not require infrastructure."""

from fastapi.testclient import TestClient

from kazikmi.api.app import app
from kazikmi.db import get_session


def test_demo_returns_complete_analysis_contract():
    with TestClient(app) as client:
        response = client.get("/api/v1/demo")

    assert response.status_code == 200
    payload = response.json()
    assert payload["listing"]["external_id"] == "demo-1234567890"
    assert payload["valuation"]["predicted_price"] > 0
    assert payload["valuation"]["verdict"] in {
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


def test_manual_analysis_returns_comparable_median_without_external_access():
    class FakeSession:
        def add(self, event):
            event.id = 42

        async def flush(self):
            return None

    async def fake_session():
        yield FakeSession()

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
    finally:
        app.dependency_overrides.pop(get_session, None)

    assert response.status_code == 200
    payload = response.json()
    assert payload["analysis_id"] == 42
    assert payload["valuation"]["predicted_price"] == 1_600_000
    assert payload["valuation"]["method"] == "manual_comparable_median"
    assert payload["market_context"]["peer_count"] == 3
    assert payload["listing"]["url"].startswith("manual://")


def test_openapi_contains_product_and_admin_routes():
    paths = app.openapi()["paths"]
    assert "/api/v1/manual-analysis" in paths
    assert "/api/v1/reference-analysis" in paths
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
