"""Tests for staging preparation before trusted insertion."""

from kazikmi.processing.pipeline import _json_safe, prepare_for_cleaning


def test_prepare_for_cleaning_resolves_model_and_nlp():
    result = prepare_for_cleaning(
        {
            "external_id": "1234567890",
            "url": "https://www.market.example/ilan/demo/1234567890/detay",
            "raw_title": "BMW 3 Serisi 320i Sport Line 2021",
            "price_text": "1.500.000 TL",
            "year_text": "2021",
            "km_text": "45.000 km",
            "fuel_type": "Benzin",
            "transmission": "Otomatik",
            "city": "İstanbul",
            "description": "Kazasız, bakımlı ve tramersiz araç.",
        }
    )

    assert result is not None
    assert result["raw_brand"] == "BMW"
    assert result["raw_model"] == "3 Serisi"
    assert result["price"] == 1_500_000
    assert result["nlp_signals"]["kazasız"] is True
    # Local JSON IDs are not persisted as foreign keys.
    assert result["brand_id"] is None
    assert result["model_id"] is None


def test_json_safe_converts_nan_and_numpy_scalars():
    import numpy as np

    assert _json_safe({"missing": np.nan, "count": np.int64(3)}) == {
        "missing": None,
        "count": 3,
    }
