"""Tests for the real comparable-market valuation fallback."""

from types import SimpleNamespace

from kazikmi.ml.market import MarketSnapshot
from kazikmi.ml.valuation import ValuationService


def _peer(price, km=50_000):
    return SimpleNamespace(price=price, km=km)


def test_market_snapshot_uses_robust_quartiles():
    snapshot = MarketSnapshot.from_peers(
        [_peer(900_000), _peer(1_000_000), _peer(1_100_000), _peer(5_000_000)],
        scope="model_name",
    )
    assert snapshot.peer_count == 4
    assert snapshot.median_price == 1_050_000
    assert snapshot.q1_price < snapshot.q3_price


def test_market_valuation_does_not_echo_asking_price():
    snapshot = MarketSnapshot.from_peers(
        [_peer(900_000), _peer(950_000), _peer(1_000_000), _peer(1_050_000), _peer(1_100_000)],
        scope="model_name",
    )
    listing = {"price": 1_500_000, "quality_score": 0.9}

    result = ValuationService()._from_market(listing, snapshot)

    assert result.predicted_price == 1_000_000
    assert result.actual_price == 1_500_000
    assert result.verdict == "overpriced"
    assert result.method == "market_median"


def test_market_valuation_is_honest_when_no_peers_exist():
    result = ValuationService()._from_market(
        {"price": 1_500_000}, MarketSnapshot()
    )
    assert result.confidence == 0.0
    assert result.method == "insufficient_data"
