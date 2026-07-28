"""
Tests for kazikmi.recommendation.scoring module.
"""

import pytest

from kazikmi.recommendation.scoring import ValueScorer, clamp


class TestClamp:
    def test_within_range(self):
        assert clamp(0.5) == 0.5

    def test_above_max(self):
        assert clamp(2.0) == 1.0

    def test_below_min(self):
        assert clamp(-2.0) == -1.0

    def test_at_boundary(self):
        assert clamp(1.0) == 1.0
        assert clamp(-1.0) == -1.0


class TestValueScorer:
    @pytest.fixture
    def scorer(self):
        return ValueScorer()

    def test_cheaper_candidate_positive_score(self, scorer, sample_listing_data, sample_listing_cheap):
        result = scorer.score(sample_listing_data, sample_listing_cheap)
        assert result.breakdown.price_advantage > 0
        # Note: total score may be negative because candidate has more km and is older

    def test_expensive_candidate_negative_price(self, scorer, sample_listing_data, sample_listing_expensive):
        result = scorer.score(sample_listing_data, sample_listing_expensive)
        assert result.breakdown.price_advantage < 0

    def test_lower_km_positive(self, scorer):
        ref = {"price": 1_000_000, "km": 100_000, "year": 2020, "damage_level": 0}
        cand = {"id": 1, "price": 1_000_000, "km": 50_000, "year": 2020, "damage_level": 0}
        result = scorer.score(ref, cand)
        assert result.breakdown.km_advantage > 0

    def test_newer_year_positive(self, scorer):
        ref = {"price": 1_000_000, "year": 2018, "damage_level": 0}
        cand = {"id": 1, "price": 1_000_000, "year": 2021, "damage_level": 0}
        result = scorer.score(ref, cand)
        assert result.breakdown.age_advantage > 0

    def test_less_damage_positive(self, scorer):
        ref = {"price": 1_000_000, "year": 2020, "damage_level": 3}
        cand = {"id": 1, "price": 1_000_000, "year": 2020, "damage_level": 0}
        result = scorer.score(ref, cand)
        assert result.breakdown.damage_advantage > 0

    def test_reason_includes_savings(self, scorer, sample_listing_data, sample_listing_cheap):
        result = scorer.score(sample_listing_data, sample_listing_cheap)
        assert "ucuz" in result.reason or "tasarruf" in result.reason

    def test_identical_listings(self, scorer):
        listing = {"id": 1, "price": 1_000_000, "km": 50_000, "year": 2020, "damage_level": 0}
        result = scorer.score(listing, listing)
        assert abs(result.breakdown.price_advantage) < 0.01
        assert abs(result.breakdown.km_advantage) < 0.01

    def test_custom_weights(self):
        weights = {"price": 1.0, "km": 0.0, "age": 0.0, "damage": 0.0, "freshness": 0.0}
        scorer = ValueScorer(weights=weights)
        ref = {"price": 1_000_000, "year": 2020, "damage_level": 0}
        cand = {"id": 1, "price": 500_000, "year": 2015, "damage_level": 4}
        result = scorer.score(ref, cand)
        # With only price weight, score should be purely price-based
        assert result.score > 0  # candidate is cheaper
