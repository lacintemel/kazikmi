"""
Tests for kazikmi.ml.features module.
"""

import pytest
import pandas as pd
import numpy as np
from kazikmi.ml.features import FeatureEngine, FeatureConfig, CURRENT_YEAR


@pytest.fixture
def engine():
    return FeatureEngine()


@pytest.fixture
def sample_df():
    return pd.DataFrame([
        {"price": 1_500_000, "year": 2021, "km": 45_000, "model_id": 1, "city": "İstanbul"},
        {"price": 1_200_000, "year": 2020, "km": 60_000, "model_id": 1, "city": "Ankara"},
        {"price": 800_000, "year": 2018, "km": 120_000, "model_id": 1, "city": "İstanbul"},
        {"price": 2_000_000, "year": 2022, "km": 10_000, "model_id": 2, "city": "İzmir"},
        {"price": 1_800_000, "year": 2021, "km": 30_000, "model_id": 2, "city": "İstanbul"},
    ])


class TestComputeVehicleAge:
    def test_current_year(self):
        age = FeatureEngine._compute_vehicle_age(CURRENT_YEAR)
        assert 0 < age < 1

    def test_older_vehicle(self):
        age = FeatureEngine._compute_vehicle_age(2015)
        assert age > 10

    def test_none_year(self):
        assert FeatureEngine._compute_vehicle_age(None) == 0.0


class TestComputeKmPerYear:
    def test_normal(self):
        result = FeatureEngine._compute_km_per_year(100_000, 5.0)
        assert result == 20_000

    def test_none_km(self):
        assert FeatureEngine._compute_km_per_year(None, 5.0) is None

    def test_very_new_car(self):
        result = FeatureEngine._compute_km_per_year(5_000, 0.1)
        # Should use floor of 0.5
        assert result == 5_000 / 0.5


class TestBatchFeatures:
    def test_adds_vehicle_age(self, engine, sample_df):
        result = engine.compute_batch(sample_df)
        assert "vehicle_age" in result.columns
        assert result["vehicle_age"].notna().all()

    def test_adds_km_per_year(self, engine, sample_df):
        result = engine.compute_batch(sample_df)
        assert "km_per_year" in result.columns

    def test_adds_price_zscore(self, engine, sample_df):
        result = engine.compute_batch(sample_df)
        assert "price_zscore" in result.columns

    def test_no_infinities(self, engine, sample_df):
        result = engine.compute_batch(sample_df)
        numeric = result.select_dtypes(include=[np.number])
        assert not np.isinf(numeric.values).any()

    def test_zscore_clipped(self, engine, sample_df):
        result = engine.compute_batch(sample_df)
        if "price_zscore" in result.columns:
            assert result["price_zscore"].max() <= 5
            assert result["price_zscore"].min() >= -5


class TestSingleFeatures:
    def test_compute_single(self, engine):
        listing = {
            "price": 1_500_000, "year": 2021, "km": 45_000,
            "fuel_type": "Benzin", "transmission": "Otomatik",
        }
        stats = {
            "price_mean": 1_300_000, "price_std": 200_000,
            "km_mean": 50_000, "km_std": 20_000,
            "peer_count": 15, "price_percentile": 70, "km_percentile": 40,
        }
        features = engine.compute_single(listing, stats)

        assert "vehicle_age" in features
        assert "km_per_year" in features
        # Asking price is the target; price-derived inputs would leak it.
        assert "price_zscore" not in features
        assert "price_percentile" not in features
        assert "city_price_ratio" not in features
        assert features["peer_count"] == 15
