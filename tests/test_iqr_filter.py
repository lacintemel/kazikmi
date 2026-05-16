import pandas as pd
import pytest

from kazikmi.processing.iqr_filter import (
    IQRFilterConfig,
    clean_market_data,
    clean_market_data_with_iqr,
)


def test_clean_market_data_keeps_middle_50_percent_by_comparable_group():
    raw = pd.DataFrame(
        {
            "external_id": [str(i) for i in range(8)],
            "brand_id": [1] * 8,
            "model_id": [10] * 8,
            "year": [2021] * 8,
            "fuel_type": ["Benzin"] * 8,
            "transmission": ["Otomatik"] * 8,
            "price": [100, 200, 300, 400, 500, 600, 700, 800],
        }
    )

    result = clean_market_data(raw, IQRFilterConfig(minimum_group_size=4))

    assert result.cleaned["price"].tolist() == [300, 400, 500, 600]
    assert result.report.rows_in == 8
    assert result.report.rows_kept == 4
    assert result.report.rows_rejected_by_iqr == 4


def test_clean_market_data_filters_each_market_segment_independently():
    raw = pd.DataFrame(
        {
            "external_id": [f"a{i}" for i in range(8)] + [f"b{i}" for i in range(8)],
            "brand_id": [1] * 8 + [2] * 8,
            "model_id": [10] * 8 + [20] * 8,
            "year": [2021] * 16,
            "fuel_type": ["Benzin"] * 16,
            "transmission": ["Otomatik"] * 16,
            "price": [100, 200, 300, 400, 500, 600, 700, 800]
            + [10_000, 20_000, 30_000, 40_000, 50_000, 60_000, 70_000, 80_000],
        }
    )

    result = clean_market_data(raw, IQRFilterConfig(minimum_group_size=4))

    assert result.cleaned["price"].tolist() == [
        300,
        400,
        500,
        600,
        30_000,
        40_000,
        50_000,
        60_000,
    ]


def test_clean_market_data_falls_back_to_model_group_when_primary_group_is_too_small():
    raw = pd.DataFrame(
        {
            "external_id": [str(i) for i in range(8)],
            "brand_id": [1] * 8,
            "model_id": [10] * 8,
            "year": [2020] * 4 + [2021] * 4,
            "fuel_type": ["Benzin"] * 8,
            "transmission": ["Otomatik"] * 8,
            "price": [100, 200, 300, 400, 500, 600, 700, 800],
        }
    )

    result = clean_market_data(raw, IQRFilterConfig(minimum_group_size=8))

    assert result.cleaned["price"].tolist() == [300, 400, 500, 600]
    assert result.report.fallback_rows == 8


def test_clean_market_data_removes_duplicates_and_invalid_prices():
    raw = pd.DataFrame(
        {
            "external_id": ["1", "1", "2", "3", "4", "5"],
            "brand_id": [1] * 6,
            "model_id": [10] * 6,
            "price": [100, 200, None, -1, "Fiyat yok", 300],
        }
    )

    result = clean_market_data(
        raw,
        IQRFilterConfig(
            primary_group_columns=("brand_id", "model_id"),
            fallback_group_columns=("brand_id",),
            minimum_group_size=2,
        ),
    )

    assert result.report.duplicate_rows_removed == 1
    assert result.report.missing_price_rows_removed == 1
    assert result.report.invalid_price_rows_removed == 2
    assert result.cleaned["price"].tolist() == [200.0, 300.0]
    assert set(result.rejected["_removal_reason"]) == {
        "duplicate_external_id",
        "missing_price",
        "invalid_price",
    }


def test_clean_market_data_marks_low_and_high_outlier_reasons():
    raw = pd.DataFrame(
        {
            "url": [f"https://example.com/{i}" for i in range(8)],
            "brand_id": [1] * 8,
            "model_id": [10] * 8,
            "year": [2021] * 8,
            "price": [100, 200, 300, 400, 500, 600, 700, 800],
        }
    )

    result = clean_market_data(
        raw,
        IQRFilterConfig(
            primary_group_columns=("brand_id", "model_id", "year"),
            fallback_group_columns=("brand_id", "model_id"),
            minimum_group_size=4,
        ),
    )

    assert result.report.low_outlier_rows_removed == 2
    assert result.report.high_outlier_rows_removed == 2
    assert "_market_q1" in result.rejected.columns
    assert "_market_q3" in result.rejected.columns
    assert "_market_group_key" in result.rejected.columns
    assert set(result.rejected["_removal_reason"]) == {
        "low_outlier_below_q1",
        "high_outlier_above_q3",
    }


def test_clean_market_data_standardizes_columns_and_numeric_price_text():
    raw = pd.DataFrame(
        {
            "Listing URL": [f"https://example.com/{i}" for i in range(4)],
            "Brand ID": [1] * 4,
            "Model ID": [10] * 4,
            "Price TRY": ["100 TL", "200 TL", "300 TL", "1.500 TL"],
        }
    )

    result = clean_market_data(
        raw,
        IQRFilterConfig(
            primary_group_columns=("brand_id", "model_id"),
            fallback_group_columns=("brand_id",),
            minimum_group_size=4,
        ),
    )

    assert result.cleaned["price"].tolist() == [200, 300]


def test_clean_market_data_removes_duplicate_urls_and_near_duplicates():
    raw = pd.DataFrame(
        {
            "url": [
                "https://example.com/old",
                "https://example.com/old",
                "https://example.com/a",
                "https://example.com/b",
            ],
            "raw_title": ["BMW 320i", "BMW 320i", "BMW 320i", "BMW 320i"],
            "city": ["İstanbul"] * 4,
            "year": [2021] * 4,
            "km": [45_000] * 4,
            "brand_id": [1] * 4,
            "model_id": [10] * 4,
            "price": [100, 100, 200, 200],
        }
    )

    result = clean_market_data(
        raw,
        IQRFilterConfig(
            primary_group_columns=("brand_id", "model_id"),
            fallback_group_columns=("brand_id",),
            minimum_group_size=4,
        ),
    )

    assert result.report.duplicate_rows_removed == 1
    assert result.report.near_duplicate_rows_removed == 1
    assert set(result.rejected["_removal_reason"]) == {"duplicate_url", "near_duplicate"}


def test_clean_market_data_with_iqr_returns_tuple_contract():
    raw = pd.DataFrame(
        {
            "url": [f"https://example.com/{i}" for i in range(8)],
            "category": ["car"] * 8,
            "brand": ["BMW"] * 8,
            "model": ["320i"] * 8,
            "year_bucket": [2020] * 8,
            "price": [100, 200, 300, 400, 500, 600, 700, 800],
        }
    )

    cleaned, removed, report = clean_market_data_with_iqr(
        raw,
        group_cols=["category", "brand", "model", "year_bucket"],
        min_group_size=4,
    )

    assert cleaned["price"].tolist() == [300, 400, 500, 600]
    assert len(removed) == 4
    assert report["dropped_low_outliers"] == 2
    assert report["dropped_high_outliers"] == 2
    assert report["final_clean_rows"] == 4


def test_clean_market_data_requires_price_column():
    with pytest.raises(ValueError, match="Missing required column"):
        clean_market_data(pd.DataFrame({"external_id": ["1"]}))
