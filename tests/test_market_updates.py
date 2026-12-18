from datetime import datetime
from pathlib import Path

import pandas as pd
from pydantic import SecretStr
from sqlalchemy.engine import make_url

from kazikmi.config import Settings
from kazikmi.ml.market_watch import (
    build_market_snapshot,
    discover_market_options,
    market_insights,
    search_market_snapshot,
)
from kazikmi.processing.reference_sync import external_pipeline_rows_to_reference


def test_neon_database_options():
    settings = Settings(
        neon_database_url=SecretStr(
            "postgresql://example:p%40ss@ep-example.neon.tech/app?channel_binding=require&sslmode=disable"
        )
    )
    resolved = make_url(settings.application_database_url)
    assert resolved.drivername == "postgresql+psycopg"
    assert resolved.password == "p@ss"
    assert resolved.query["sslmode"] == "require"
    assert resolved.query["channel_binding"] == "require"
    assert "p%40ss" not in repr(settings)


def _rows():
    return [
        dict(
            id=i,
            brand="FIAT",
            series="EGEA",
            model=None if i == 0 else "1.4 FIRE",
            year=2024,
            km=45000,
            price=1_000_000,
            previous_price=800000,
            seen_at=datetime(2026, 11, 1 + i // 3),
            city="Ankara" if i < 3 else "İzmir",
            body_type="Sedan",
            has_series=True,
        )
        for i in range(6)
    ]


def test_unpaired_listings_in_search_radar_and_city_medians(tmp_path: Path):
    path = str(tmp_path / "reference.csv")
    rows = _rows()
    rows.append(dict(rows[1], id=7, series=None))
    frame = external_pipeline_rows_to_reference(rows)
    assert frame.iloc[0].series == "EGEA"
    assert frame.iloc[1].variant == "1.4 FIRE"
    frame.to_csv(path, index=False)
    snapshot = build_market_snapshot(path)
    assert snapshot.listing_records == snapshot.total_records == 7
    assert snapshot.total_models == 1
    assert snapshot.last_observed == "2026-11-02"
    (item,) = search_market_snapshot(snapshot, "egea")
    assert item.listing_count == item.cohort_count == 6
    assert item.previous_price is item.change_pct is None
    assert item.direction == "unknown"
    assert (
        discover_market_options(path, budget=1_000_000, profile="family")[0].instrument
        == item
    )
    assert not discover_market_options(path, budget=1_000_000, profile="sport")
    detail = market_insights(path, item)
    assert [p["count"] for p in detail["cities"]] == [3, 3]
    assert len(detail["days"]) == 2


def test_paired_changes_exclude_unrelated_listings(tmp_path: Path):
    path = str(tmp_path / "reference.csv")
    frame = external_pipeline_rows_to_reference(_rows())
    paired = frame.iloc[:3].copy()
    paired["brand"] = "Fiat"
    paired["series"] = "Egea"
    paired["data_origin"] = "imported_reference"
    paired["reference_period"] = "2026-06"
    paired["price"] = 880000
    paired["reference_id"] = [1, 2, 3]
    pd.concat([paired, frame]).to_csv(path, index=False)
    (item,) = search_market_snapshot(build_market_snapshot(path), "Fiat Egea")
    assert item.change_pct == 10 and item.paired_count == 3
    assert item.current_price == 1_000_000
    assert item.comparison_price == 880000


def test_neon_snapshot_ignores_old_catalog_history_and_sidecar(tmp_path):
    from kazikmi.config import NEON_MARKET_FILE
    from kazikmi.ml.market_watch import market_instrument_history
    from kazikmi.ml.reference_market import load_reference_market
    from kazikmi.processing.reference_sync import publish_reference_origin

    path = tmp_path / NEON_MARKET_FILE
    legacy = external_pipeline_rows_to_reference(_rows())
    legacy["brand"] = "Old"
    legacy["price"] = 99999999
    legacy["reference_id"] = range(1, 7)
    for name in ["reference_market.csv.gz", "pipeline_reference.csv.gz"]:
        legacy.to_csv(tmp_path / name, index=False)
    history = tmp_path / "market_history.csv.gz"
    pd.DataFrame(
        [
            dict(
                brand="Fiat",
                model="Egea",
                period="2025",
                price=99999999,
                change_pct=90,
                source="legacy",
            )
        ]
    ).to_csv(history, index=False)
    rows = _rows()
    for row in rows[3:]:
        row.update(seen_at=datetime(2026, 12, 1), price=1_100_000)
    frame = external_pipeline_rows_to_reference(rows)
    frame["data_origin"] = "neon"
    publish_reference_origin(frame, path, origin="neon")
    snapshot = build_market_snapshot(str(path))
    assert snapshot.neon and snapshot.total_records == snapshot.listing_records == 6
    assert set(load_reference_market(str(path)).brand) == {"Fiat"}
    assert not search_market_snapshot(snapshot, "Old")
    item, points = market_instrument_history(
        snapshot,
        brand="Fiat",
        model="Egea",
        history_path_text=str(history),
        reference_path=str(path),
    )
    assert [p.period for p in points] == ["2026-11", "2026-12"]
    from dataclasses import asdict
    from kazikmi.api.schemas import MarketHistoryResponse

    history_response = MarketHistoryResponse.model_validate(
        {"instrument": asdict(item), "points": [asdict(p) for p in points]}
    )
    assert all(p.source == "neon" for p in history_response.points)
    assert item.previous_count == item.comparison_count == 3
    assert item.change_pct == 10 and item.paired_count == 0
    publish_reference_origin(frame.iloc[:3], path, origin="neon")
    refreshed = build_market_snapshot(str(path))
    assert refreshed.total_records == 3
    assert refreshed.brands[0].brand.change_pct is None


def test_neon_does_not_fall_back_to_legacy_rows(tmp_path):
    import pytest
    from kazikmi.config import NEON_MARKET_FILE
    from kazikmi.ml.reference_market import (
        ReferenceMarketUnavailableError,
        load_reference_market,
    )
    from kazikmi.processing.reference_sync import publish_reference_origin

    path = tmp_path / NEON_MARKET_FILE
    legacy = external_pipeline_rows_to_reference(_rows())
    legacy.to_csv(tmp_path / "reference_market.csv.gz", index=False)
    with pytest.raises(ReferenceMarketUnavailableError):
        load_reference_market(str(path))
    with pytest.raises(ValueError):
        publish_reference_origin(legacy, path, origin="data_pipeline")
    legacy.to_csv(path, index=False)
    with pytest.raises(ReferenceMarketUnavailableError):
        load_reference_market(str(path))


def test_structured_neon_catalog_keeps_source_fields_and_valid_combinations(tmp_path):
    from kazikmi.config import NEON_MARKET_FILE
    from kazikmi.ml.reference_market import (
        ReferenceVehicle,
        ReferenceVehicleNotFoundError,
        get_reference_options,
        validate_reference_vehicle,
    )
    from kazikmi.ml.vehicle_catalog import UNSPECIFIED_VARIANT
    from kazikmi.processing.reference_sync import publish_reference_origin
    import pytest

    path = tmp_path / NEON_MARKET_FILE
    rows = _rows()
    rows[0].update(trim="GHIA")
    rows[1].update(brand="BMW", series="I5", model="EDRIVE 40", trim="M SPORT")
    rows[2].update(brand="BMW", series="I4", model="EDRIVE 40", trim=None)
    rows[3].update(year=2022, fuel="Dizel", transmission="Manuel")
    rows[4].update(year=2024, fuel="Benzin", transmission="Otomatik")
    rows[5].update(year=2024, fuel="Dizel", transmission="Manuel")
    frame = external_pipeline_rows_to_reference(rows, structured=True)
    frame["data_origin"] = "neon"
    publish_reference_origin(frame, path, origin="neon")
    assert get_reference_options(path, brand="BMW").series == ("I4", "I5")
    assert get_reference_options(
        path, brand="Fiat", series="Egea", variant=UNSPECIFIED_VARIANT
    ).packages == ("GHIA",)
    params = dict(brand="Fiat", series="Egea", variant="1.4 FIRE")
    assert get_reference_options(path, **params, year=2022).fuel_types == ("Dizel",)
    assert get_reference_options(
        path, **params, year=2024, fuel_type="Benzin"
    ).transmissions == ("Otomatik",)
    with pytest.raises(ReferenceVehicleNotFoundError, match="vites"):
        validate_reference_vehicle(
            path,
            ReferenceVehicle(
                **params,
                package=None,
                year=2024,
                km=50000,
                fuel_type="Benzin",
                transmission="Manuel",
            ),
        )
    snap = build_market_snapshot(str(path))
    assert (snap.total_brands, snap.total_models, snap.total_variants) == (2, 3, 3)
    (item,) = search_market_snapshot(snap, "i5")
    assert (
        market_insights(str(path), item)["configurations"][0]["variant"] == "EDRIVE 40"
    )
