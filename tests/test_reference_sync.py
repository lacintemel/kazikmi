from datetime import datetime

import pandas as pd

from kazikmi.ml.reference_market import get_reference_options, load_reference_market
from kazikmi.processing.reference_sync import (
    external_pipeline_rows_to_reference,
    pipeline_rows_to_reference,
)


def _pipeline_row(**overrides):
    row = {
        "id": 42,
        "raw_brand": "BMW",
        "raw_model": "3 Serisi",
        "raw_package": "320i Sport Line",
        "year": 2021,
        "km": 45_000,
        "transmission": "Otomatik",
        "fuel_type": "Benzin",
        "body_type": "Sedan",
        "color": "Siyah",
        "engine_cc": 1598,
        "engine_hp": 170,
        "damage_level": 0,
        "seller_type": "Bireysel",
        "price": 2_900_000,
        "quality_score": 0.9,
        "last_seen_at": datetime(2026, 10, 16, 12, 0),
    }
    row.update(overrides)
    return row


def test_pipeline_rows_use_stable_private_reference_contract():
    frame = pipeline_rows_to_reference([_pipeline_row()])

    assert frame.loc[0, "reference_id"] == -42
    assert frame.loc[0, "source_confidence"] == "Yüksek"
    assert frame.loc[0, "reference_period"] == "2026-10"
    assert pd.isna(frame.loc[0, "previous_price"])
    assert "url" not in frame.columns


def test_external_pipeline_contract_maps_damage_and_real_price_history():
    frame = external_pipeline_rows_to_reference(
        [
            {
                "id": 7,
                "brand": "Renault",
                "model": "Clio",
                "trim": "Icon",
                "year": 2022,
                "km": 32_000,
                "fuel": "Benzin",
                "transmission": "Otomatik",
                "body_type": "Hatchback",
                "heavy_damage": False,
                "painted_parts": 2,
                "changed_parts": 1,
                "price": 1_200_000,
                "previous_price": 1_250_000,
                "seen_at": datetime(2026, 10, 16),
            }
        ]
    )

    assert frame.loc[0, "reference_id"] == -1_000_000_000_007
    assert frame.loc[0, "damage_level"] == 2
    assert frame.loc[0, "previous_price"] == 1_250_000
    assert frame.loc[0, "data_origin"] == "data_pipeline"


def test_reference_loader_merges_and_refreshes_pipeline_sidecar(tmp_path):
    primary = tmp_path / "reference_market.csv.gz"
    sidecar = tmp_path / "pipeline_reference.csv.gz"
    required = {
        "reference_id": [1, 2, 3],
        "brand": ["BMW"] * 3,
        "series": ["3 Serisi"] * 3,
        "package": ["320i"] * 3,
        "year": [2021] * 3,
        "km": [40_000, 50_000, 60_000],
        "transmission": ["Otomatik"] * 3,
        "fuel_type": ["Benzin"] * 3,
        "damage_level": [0] * 3,
        "price": [2_800_000, 2_900_000, 3_000_000],
        "source_confidence": ["Yüksek"] * 3,
        "reference_period": ["2026-06"] * 3,
    }
    pd.DataFrame(required).to_csv(primary, index=False, compression="gzip")
    pipeline_rows_to_reference([_pipeline_row(raw_brand="bmw")]).to_csv(
        sidecar, index=False, compression="gzip"
    )

    load_reference_market.cache_clear()
    first = load_reference_market(str(primary))
    assert set(first["reference_id"].astype(int)) == {1, 2, 3, -42}
    assert get_reference_options(primary).brands == ("BMW",)

    pipeline_rows_to_reference([_pipeline_row(id=43)]).to_csv(
        sidecar, index=False, compression="gzip"
    )
    refreshed = load_reference_market(str(primary))
    assert set(refreshed["reference_id"].astype(int)) == {1, 2, 3, -43}
