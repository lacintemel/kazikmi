"""Tests for local reference-data matching and its API route."""

from pathlib import Path
from statistics import median

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from kazikmi.api.app import create_app
from kazikmi.config import get_settings
from kazikmi.db import get_session
from kazikmi.ml.reference_market import (
    ReferenceVehicle,
    ReferenceVehicleNotFoundError,
    find_reference_peers,
    get_reference_options,
    load_reference_market,
)

app = create_app(coming_soon=False)


def _write_reference_data(path: Path) -> None:
    rows = []
    for index, (year, km, price, package) in enumerate(
        [
            (2020, 60_000, 1_300_000, "320i Sport Line"),
            (2021, 45_000, 1_420_000, "320i Sport Line"),
            (2022, 35_000, 1_500_000, "320i Sport Line"),
            (2021, 80_000, 1_350_000, "320i Luxury Line"),
            (2019, 100_000, 1_150_000, "320i Prestige"),
        ],
        start=1,
    ):
        rows.append(
            {
                "reference_id": index,
                "brand": "BMW",
                "series": "3 Serisi",
                "package": package,
                "year": year,
                "km": km,
                "transmission": "Otomatik",
                "fuel_type": "Benzin",
                "damage_level": 0,
                "price": price,
                "source_confidence": "Yüksek",
                "reference_period": "2026-06",
            }
        )
    pd.DataFrame(rows).to_csv(path, index=False, compression="gzip")


def _write_km_sensitive_data(path: Path) -> None:
    rows = []
    for index in range(45):
        year = 2020 + index % 3
        km = 20_000 + index * 5_000
        year_factor = 1.06 ** (year - 2021)
        km_factor = 0.985 ** ((km - 20_000) / 10_000)
        rows.append(
            {
                "reference_id": index + 1,
                "brand": "Örnek",
                "series": "Test Serisi",
                "package": "Standart",
                "year": year,
                "km": km,
                "transmission": "Otomatik",
                "fuel_type": "Benzin",
                "damage_level": 0,
                "price": round(2_000_000 * year_factor * km_factor),
                "source_confidence": "Yüksek",
                "reference_period": "2026-06",
            }
        )
    pd.DataFrame(rows).to_csv(path, index=False, compression="gzip")


def test_find_reference_peers_matches_turkish_names_and_narrows_package(tmp_path: Path):
    path = tmp_path / "reference.csv.gz"
    _write_reference_data(path)
    load_reference_market.cache_clear()

    match = find_reference_peers(
        path,
        ReferenceVehicle(
            brand="bmw",
            series="3 serisi",
            package="320i sport line",
            year=2021,
            km=50_000,
            fuel_type="Benzin",
            transmission="Otomatik",
        ),
        min_peers=3,
        max_peers=3,
    )

    assert match.matched_brand == "BMW"
    assert match.matched_series == "3 Serisi"
    assert match.matched_variant == "320i"
    assert match.matched_package == "Sport Line"
    assert len(match.peers) == 3
    assert match.peers[0].price == 1_420_000
    assert match.reference_period == "2026-06"


def test_reference_options_are_dependent_and_typos_are_not_accepted(tmp_path: Path):
    path = tmp_path / "reference.csv.gz"
    _write_reference_data(path)
    load_reference_market.cache_clear()

    root = get_reference_options(path)
    scoped = get_reference_options(
        path,
        brand="bmw",
        series="3 serisi",
        package="320i sport line",
    )
    hierarchical = get_reference_options(
        path,
        brand="bmw",
        series="3 serisi",
        variant="320i",
        package="sport line",
    )

    assert root.brands == ("BMW",)
    assert scoped.selected_brand == "BMW"
    assert scoped.selected_series == "3 Serisi"
    assert scoped.selected_package == "320i Sport Line"
    assert scoped.years == (2022, 2021, 2020)
    assert scoped.fuel_types == ("Benzin",)
    assert scoped.transmissions == ("Otomatik",)
    assert hierarchical.variants == ("320i",)
    assert hierarchical.packages == ("Sport Line",)
    assert hierarchical.selected_variant == "320i"
    assert hierarchical.selected_package == "Sport Line"

    with pytest.raises(ReferenceVehicleNotFoundError, match="Yakın seçenekler: BMW"):
        get_reference_options(path, brand="BWM")

    with pytest.raises(ReferenceVehicleNotFoundError, match="320i Sport Line"):
        find_reference_peers(
            path,
            ReferenceVehicle(
                brand="BMW",
                series="3 Serisi",
                package="320i sportline",
                year=2021,
                km=50_000,
            ),
        )


def test_fair_value_moves_down_as_target_mileage_increases(tmp_path: Path):
    path = tmp_path / "km-sensitive.csv.gz"
    _write_km_sensitive_data(path)
    load_reference_market.cache_clear()

    def find_for(km: int):
        return find_reference_peers(
            path,
            ReferenceVehicle(
                brand="Örnek",
                series="Test Serisi",
                package="Standart",
                year=2021,
                km=km,
                fuel_type="Benzin",
                transmission="Otomatik",
            ),
            max_peers=15,
        )

    low_km = find_for(40_000)
    high_km = find_for(160_000)
    low_median = median(peer.km_adjusted_price for peer in low_km.peers)
    high_median = median(peer.km_adjusted_price for peer in high_km.peers)

    assert low_km.km_adjustment_pct_per_10k < 0
    assert high_km.km_adjustment_pct_per_10k == low_km.km_adjustment_pct_per_10k
    assert high_median < low_median * 0.90


def test_reference_analysis_uses_only_local_imported_data(tmp_path: Path):
    path = tmp_path / "reference.csv.gz"
    _write_reference_data(path)
    load_reference_market.cache_clear()

    class FakeSession:
        def add(self, event):
            event.id = 77

        async def flush(self):
            return None

    async def fake_session():
        yield FakeSession()

    settings = get_settings().reference_data
    original_path = settings.path
    original_min = settings.min_peers
    original_max = settings.max_peers
    settings.path = path
    settings.min_peers = 3
    settings.max_peers = 3
    app.dependency_overrides[get_session] = fake_session
    try:
        with TestClient(app) as client:
            options_response = client.get(
                "/api/v1/reference-options",
                params={
                    "brand": "bmw",
                    "series": "3 serisi",
                    "variant": "320i",
                    "package": "sport line",
                },
            )
            response = client.post(
                "/api/v1/reference-analysis",
                headers={"X-Visitor-ID": "visitor_12345678"},
                json={
                    "target": {
                        "brand": "BMW",
                        "model": "3 Serisi",
                        "variant": "320i",
                        "package": "Sport Line",
                        "year": 2021,
                        "km": 50_000,
                        "price": 1_400_000,
                        "fuel_type": "Benzin",
                        "transmission": "Otomatik",
                    }
                },
            )
            typo_response = client.post(
                "/api/v1/reference-analysis",
                json={
                    "target": {
                        "brand": "BWM",
                        "model": "3 Serisi",
                        "year": 2021,
                        "km": 50_000,
                        "price": 1_400_000,
                    }
                },
            )
    finally:
        app.dependency_overrides.pop(get_session, None)
        settings.path = original_path
        settings.min_peers = original_min
        settings.max_peers = original_max

    assert response.status_code == 200
    assert options_response.status_code == 200
    assert options_response.json()["variants"] == ["320i"]
    assert options_response.json()["selected_variant"] == "320i"
    assert options_response.json()["selected_package"] == "Sport Line"
    assert options_response.json()["years"] == [2022, 2021, 2020]
    assert typo_response.status_code == 404
    assert "Yakın seçenekler: BMW" in typo_response.json()["detail"]
    payload = response.json()
    assert payload["analysis_id"] == 77
    assert payload["valuation"]["method"] == "offline_reference_median"
    assert payload["valuation"]["confidence"] <= 0.82
    assert payload["market_context"]["peer_count"] == 3
    assert payload["listing"]["variant"] == "320i"
    assert payload["listing"]["package"] == "Sport Line"
    assert payload["listing"]["seller_type"] == "Çevrimdışı referans veri"
    assert "2026-06" in " ".join(payload["valuation"]["explanation_tr"])
