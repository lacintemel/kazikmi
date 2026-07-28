"""Contract tests for public API routes that do not require infrastructure."""

from fastapi.testclient import TestClient

from kazikmi.api.app import app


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


def test_live_analysis_rejects_non_marketplace_url_before_fetching():
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/analyze",
            json={"url": "https://example.com/ilan/not-allowed"},
        )

    assert response.status_code == 422
    assert "desteklenmiyor" in response.json()["detail"]


def test_openapi_contains_product_and_admin_routes():
    paths = app.openapi()["paths"]
    assert "/api/v1/alerts" in paths
    assert "/api/v1/feedback" in paths
    assert "/api/v1/admin/overview" in paths
