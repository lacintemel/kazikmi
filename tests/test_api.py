"""Contract tests for public API routes that do not require infrastructure."""

from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from kazikmi.api.app import create_app
from kazikmi.config import get_settings
from kazikmi.db import get_session
from kazikmi.db.local_market import get_local_market_activity_store
from kazikmi.ml.market_watch import build_market_snapshot
from kazikmi.ml.reference_market import load_reference_market

app = create_app(coming_soon=False)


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
                    "body_type": "Sedan",
                    "damage_level": 0,
                    "previous_price": round((price + offset * 5_000) / 1.12),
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


def test_market_page_and_endpoints_use_offline_paired_prices(tmp_path: Path):
    catalog_path = tmp_path / "reference.csv.gz"
    _write_catalog(catalog_path)
    load_reference_market.cache_clear()
    build_market_snapshot.cache_clear()
    settings = get_settings().reference_data
    original_path = settings.path
    settings.path = catalog_path
    try:
        with TestClient(app) as client:
            page_response = client.get("/piyasa")
            overview_response = client.get("/api/v1/market/overview")
            search_response = client.get(
                "/api/v1/market/search", params={"q": "bmw 3"}
            )
    finally:
        settings.path = original_path
        load_reference_market.cache_clear()
        build_market_snapshot.cache_clear()

    assert page_response.status_code == 200
    assert "Araç Piyasası" in page_response.text
    assert overview_response.status_code == 200
    overview = overview_response.json()
    assert overview["reference_period"] == "2026-06"
    assert overview["baseline_period"] == "2025"
    assert overview["total_models"] == 4
    bmw_group = next(group for group in overview["top_brands"] if group["brand"]["brand"] == "BMW")
    assert bmw_group["brand"]["change_pct"] > 0
    assert search_response.status_code == 200
    assert search_response.json()["results"][0]["model"] == "3 Serisi"


def test_market_discovery_quotes_and_real_history_contracts(tmp_path: Path):
    catalog_path = tmp_path / "reference.csv.gz"
    history_path = tmp_path / "history.csv.gz"
    _write_catalog(catalog_path)
    load_reference_market.cache_clear()
    build_market_snapshot.cache_clear()
    settings = get_settings().reference_data
    original_path = settings.path
    original_history_path = settings.market_history_path
    settings.path = catalog_path
    settings.market_history_path = history_path
    try:
        with TestClient(app) as client:
            filter_response = client.get("/api/v1/market/filters")
            discovery_response = client.get(
                "/api/v1/market/discover",
                params={
                    "budget": 1_500_000,
                    "min_year": 2020,
                    "max_km": 100_000,
                    "fuel_type": "Benzin",
                },
            )
            quote_response = client.get(
                "/api/v1/market/quotes",
                params={"symbols": "BMW.3SERISI,BMW.3SERISI"},
            )
            history_response = client.get(
                "/api/v1/market/history",
                params={"brand": "BMW", "model": "3 Serisi"},
            )
    finally:
        settings.path = original_path
        settings.market_history_path = original_history_path
        load_reference_market.cache_clear()
        build_market_snapshot.cache_clear()

    assert filter_response.status_code == 200
    assert filter_response.json()["fuel_types"] == ["Benzin"]
    discovery = discovery_response.json()
    assert discovery_response.status_code == 200
    assert discovery["result_count"] >= 3
    assert discovery["best_fit"]
    assert discovery["best_fit"][0]["instrument"]["cohort_count"] == 3
    assert quote_response.status_code == 200
    assert len(quote_response.json()["results"]) == 1
    history = history_response.json()
    assert [point["period"] for point in history["points"]] == ["2025", "2026-06"]
    assert history["points"][1]["price"] > history["points"][0]["price"]


def test_market_popularity_uses_local_durable_fallback(tmp_path: Path):
    class UnavailableSession:
        def add(self, _event):
            return None

        async def flush(self):
            raise SQLAlchemyError("database unavailable")

        async def scalar(self, _statement):
            raise SQLAlchemyError("database unavailable")

        async def rollback(self):
            return None

    async def unavailable_database_session():
        yield UnavailableSession()

    catalog_path = tmp_path / "reference.csv.gz"
    activity_path = tmp_path / "market-activity.sqlite3"
    _write_catalog(catalog_path)
    load_reference_market.cache_clear()
    build_market_snapshot.cache_clear()
    get_local_market_activity_store.cache_clear()
    settings = get_settings().reference_data
    original_path = settings.path
    original_activity_path = settings.market_activity_path
    settings.path = catalog_path
    settings.market_activity_path = activity_path
    app.dependency_overrides[get_session] = unavailable_database_session
    events = [
        ("BMW", "3 Serisi"),
        ("BMW", "3 Serisi"),
        ("BMW", "5 Serisi"),
        ("BMW", "5 Serisi"),
        ("Mercedes - Benz", "C"),
        ("Mercedes - Benz", "C"),
        ("Mercedes - Benz", "C"),
        ("Audi", "A4"),
        ("Audi", "A4"),
        ("Audi", "A4"),
    ]
    try:
        with TestClient(app) as client:
            responses = [
                client.post(
                    "/api/v1/market/events",
                    json={"event_type": "view", "brand": brand, "model": model},
                )
                for brand, model in events
            ]
            popularity_response = client.get("/api/v1/market/popularity")
    finally:
        app.dependency_overrides.pop(get_session, None)
        settings.path = original_path
        settings.market_activity_path = original_activity_path
        load_reference_market.cache_clear()
        build_market_snapshot.cache_clear()
        get_local_market_activity_store.cache_clear()

    assert all(response.status_code == 200 for response in responses)
    assert all(response.json()["accepted"] is True for response in responses)
    popularity = popularity_response.json()
    assert popularity_response.status_code == 200
    assert popularity["mode"] == "observed"
    assert popularity["event_count"] == 10
    assert {group["brand"]["brand"] for group in popularity["top_brands"][:3]} == {
        "BMW",
        "Mercedes-Benz",
        "Audi",
    }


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
                        "tramer_record": True,
                        "tramer_amount": 150_000,
                    }
                },
            )
    finally:
        app.dependency_overrides.pop(get_session, None)
        settings.path = original_path

    assert response.status_code == 200
    assert response.json()["analysis_id"] is None
    assert response.json()["listing"]["tramer_amount"] == 150_000
    assert response.json()["valuation"]["tramer_adjustment_pct"] < 0
    assert any("Tramer" in item for item in response.json()["valuation"]["explanation_tr"])
    assert unavailable_session.rolled_back is True


def test_openapi_contains_product_and_admin_routes():
    paths = app.openapi()["paths"]
    assert "/api/v1/manual-analysis" in paths
    assert "/api/v1/reference-analysis" in paths
    assert "/api/v1/reference-options" in paths
    assert "/api/v1/market/overview" in paths
    assert "/api/v1/market/search" in paths
    assert "/api/v1/market/discover" in paths
    assert "/api/v1/market/history" in paths
    assert "/api/v1/market/events" in paths
    assert "/api/v1/market/popularity" in paths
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
    assert isinstance(payload["market_watch"], bool)
    assert payload["automated_marketplace_access"] is False
    assert payload["price_alerts"] is False
    assert create_alert.status_code == 503
