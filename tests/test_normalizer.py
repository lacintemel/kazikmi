"""
Tests for kazikmi.processing.normalizer module.
"""

import pytest
from kazikmi.processing.normalizer import (
    VehicleNormalizer,
    BrandEntry,
    ModelEntry,
    NormalizedVehicle,
)


@pytest.fixture
def normalizer():
    brands = [
        BrandEntry(id=1, name="BMW", aliases=["bmw"]),
        BrandEntry(id=2, name="Mercedes-Benz", aliases=["Mercedes", "Merc"]),
        BrandEntry(id=3, name="Volkswagen", aliases=["VW"]),
        BrandEntry(id=4, name="Land Rover", aliases=[]),
        BrandEntry(id=5, name="Audi", aliases=[]),
    ]
    models = [
        ModelEntry(id=1, brand_id=1, name="3 Serisi", segment="sedan_mid"),
        ModelEntry(id=2, brand_id=1, name="5 Serisi", segment="sedan_exec"),
        ModelEntry(id=3, brand_id=1, name="X5", segment="suv_luxury"),
        ModelEntry(id=4, brand_id=2, name="C Serisi", segment="sedan_mid"),
        ModelEntry(id=5, brand_id=3, name="Golf", segment="hatchback_mid"),
        ModelEntry(id=6, brand_id=4, name="Discovery", segment="suv_luxury"),
        ModelEntry(id=7, brand_id=5, name="A3", segment="hatchback_mid"),
    ]
    return VehicleNormalizer(brands=brands, models=models)


class TestBrandMatching:
    def test_exact_brand(self, normalizer):
        result = normalizer.normalize("BMW 3 Serisi 320i")
        assert result.brand_name == "BMW"
        assert result.brand_id == 1

    def test_multi_word_brand(self, normalizer):
        result = normalizer.normalize("Land Rover Discovery")
        assert result.brand_name == "Land Rover"
        assert result.brand_id == 4

    def test_brand_alias(self, normalizer):
        result = normalizer.normalize("VW Golf 1.6 TDI")
        assert result.brand_name == "Volkswagen"

    def test_mercedes_alias(self, normalizer):
        result = normalizer.normalize("Mercedes C Serisi")
        assert result.brand_name == "Mercedes-Benz"

    def test_unknown_brand(self, normalizer):
        result = normalizer.normalize("XyzMotor Phantom")
        assert result.method == "unresolved"


class TestModelMatching:
    def test_exact_model(self, normalizer):
        result = normalizer.normalize("BMW 3 Serisi 320i Sport Line")
        assert result.model_name == "3 Serisi"
        assert result.model_id == 1

    def test_model_with_package(self, normalizer):
        result = normalizer.normalize("BMW 3 Serisi 320i Sport Line 2021")
        assert result.model_name == "3 Serisi"
        assert result.package_name is not None

    def test_no_model_match(self, normalizer):
        result = normalizer.normalize("BMW Z4 Roadster")
        assert result.brand_name == "BMW"
        assert result.model_name is None or result.method in ("fuzzy", "brand_only")

    def test_confidence_levels(self, normalizer):
        exact = normalizer.normalize("BMW 3 Serisi 320i")
        assert exact.confidence >= 0.8

        unresolved = normalizer.normalize("XyzMotor Phantom")
        assert unresolved.confidence == 0.0
