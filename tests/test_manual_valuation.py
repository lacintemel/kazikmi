"""Tests for network-free manual comparable valuation."""

from kazikmi.ml.manual_valuation import ManualVehicle, valuate_manual_comparables


def _vehicle(
    price: int,
    *,
    year: int = 2021,
    km: int = 50_000,
    damage_level: int = 0,
) -> ManualVehicle:
    return ManualVehicle(price=price, year=year, km=km, damage_level=damage_level)


def test_manual_valuation_uses_peer_median_and_not_target_price():
    result = valuate_manual_comparables(
        _vehicle(2_000_000),
        [_vehicle(1_400_000), _vehicle(1_500_000), _vehicle(1_600_000)],
    )

    assert result.predicted_price == 1_500_000
    assert result.verdict == "overpriced"
    assert result.deviation_pct == 33.3
    assert result.accepted_indexes == (0, 1, 2)


def test_manual_valuation_filters_an_obvious_price_outlier():
    result = valuate_manual_comparables(
        _vehicle(1_050_000),
        [
            _vehicle(950_000),
            _vehicle(1_000_000),
            _vehicle(1_050_000),
            _vehicle(1_100_000),
            _vehicle(5_000_000),
        ],
    )

    assert result.predicted_price == 1_025_000
    assert result.rejected_indexes == (4,)
    assert "1 belirgin fiyat aykırısı" in " ".join(result.explanation_tr)


def test_manual_valuation_expands_a_zero_width_market_band():
    result = valuate_manual_comparables(
        _vehicle(1_000_000),
        [_vehicle(1_000_000), _vehicle(1_000_000), _vehicle(1_000_000)],
    )

    assert result.lower_bound == 950_000
    assert result.upper_bound == 1_050_000
    assert result.verdict == "fair"


def test_manual_valuation_requires_at_least_three_peers():
    try:
        valuate_manual_comparables(
            _vehicle(1_000_000),
            [_vehicle(950_000), _vehicle(1_050_000)],
        )
    except ValueError as exc:
        assert "En az üç" in str(exc)
    else:
        raise AssertionError("Üçten az emsal reddedilmeliydi")


def test_extremely_low_price_is_suspicious_instead_of_a_good_deal():
    result = valuate_manual_comparables(
        _vehicle(600_000),
        [_vehicle(1_400_000), _vehicle(1_500_000), _vehicle(1_600_000)],
    )

    assert result.predicted_price == 1_500_000
    assert result.suspicious_price_threshold == 1_050_000
    assert result.verdict == "suspicious_low"
    assert result.risk_level == "high"
    assert any("kapora" in warning for warning in result.risk_flags)
    assert any("EİDS" in warning for warning in result.risk_flags)


def test_damage_level_reduces_fair_value_and_changes_the_verdict():
    comparables = [_vehicle(1_400_000), _vehicle(1_500_000), _vehicle(1_600_000)]
    undamaged = valuate_manual_comparables(_vehicle(1_400_000), comparables)
    heavily_damaged = valuate_manual_comparables(
        _vehicle(1_400_000, damage_level=4),
        comparables,
    )

    assert undamaged.predicted_price == 1_500_000
    assert undamaged.verdict == "underpriced"
    assert heavily_damaged.undamaged_predicted_price == 1_500_000
    assert heavily_damaged.predicted_price == 1_350_000
    assert heavily_damaged.damage_adjustment_pct == -10.0
    assert heavily_damaged.verdict == "fair"
