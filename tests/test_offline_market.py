"""Tests for local segment and budget recommendations."""

from pathlib import Path

import pandas as pd

from kazikmi.ml.reference_market import load_reference_market
from kazikmi.recommendation.offline_market import (
    OfflineRecommendationTarget,
    find_offline_market_alternatives,
    load_segmented_reference_market,
)
from kazikmi.recommendation.segment_map import get_segment


def _write_segment_market(path: Path) -> None:
    vehicles = [
        ("BMW", "3 Serisi", "320i Sport Line", 2021, 45_000, 3_200_000),
        ("Mercedes - Benz", "C", "C 200 AMG", 2022, 25_000, 3_100_000),
        ("Audi", "A4", "A4 Sedan Dynamic", 2020, 50_000, 2_600_000),
        ("BMW", "5 Serisi", "520i Luxury Line", 2021, 30_000, 3_650_000),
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


def test_segment_lookup_handles_catalog_punctuation_and_short_series():
    assert get_segment("Mercedes - Benz", "C") == "sedan_c"
    assert get_segment("Mercedes-Benz", "C Serisi") == "sedan_c"
    assert get_segment("Citroen", "C3") == "hatchback_b"


def test_offline_market_returns_three_budget_recommendation_groups(tmp_path: Path):
    path = tmp_path / "segment-market.csv.gz"
    _write_segment_market(path)
    load_reference_market.cache_clear()
    load_segmented_reference_market.cache_clear()

    result = find_offline_market_alternatives(
        path,
        OfflineRecommendationTarget(
            brand="BMW",
            series="3 Serisi",
            year=2021,
            km=45_000,
            price=3_200_000,
        ),
    )

    by_type = {item.recommendation_type: item for item in result.alternatives}
    assert result.target_segment == "sedan_c"
    assert result.target_segment_label == "C Segment Sedan"
    assert result.segment_median_price is not None
    assert by_type["same_budget_better"].brand == "Mercedes-Benz"
    assert by_type["cheaper_same_segment"].brand == "Audi"
    assert by_type["upper_segment_upgrade"].series == "5 Serisi"
    assert by_type["upper_segment_upgrade"].price_delta > 0
    assert "ekspertiz" in by_type["same_budget_better"].reason
