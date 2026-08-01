"""Tests for network-free manual comparable valuation."""

from kazikmi.ml.manual_valuation import ManualVehicle, valuate_manual_comparables


def _vehicle(
    price: int,
    *,
    year: int = 2021,
    km: int = 50_000,
    damage_level: int = 0,
    heavy_damage: bool = False,
    body_condition: dict[str, str] | None = None,
    tramer_record: bool = False,
    tramer_amount: int | None = None,
) -> ManualVehicle:
    return ManualVehicle(
        price=price,
        year=year,
        km=km,
        damage_level=damage_level,
        heavy_damage=heavy_damage,
        body_condition=body_condition,
        tramer_record=tramer_record,
        tramer_amount=tramer_amount,
    )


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


def test_manual_comparable_prices_are_normalized_to_target_mileage():
    comparables = [
        _vehicle(1_000_000, km=100_000),
        _vehicle(1_000_000, km=100_000),
        _vehicle(1_000_000, km=100_000),
    ]

    low_km = valuate_manual_comparables(_vehicle(1_000_000, km=40_000), comparables)
    high_km = valuate_manual_comparables(_vehicle(1_000_000, km=160_000), comparables)

    assert low_km.predicted_price > 1_000_000
    assert high_km.predicted_price < 1_000_000
    assert high_km.predicted_price < low_km.predicted_price * 0.93
    assert high_km.km_adjustment_pct_per_10k == -0.75


def test_structured_body_condition_changes_fair_value():
    comparables = [_vehicle(1_500_000), _vehicle(1_500_000), _vehicle(1_500_000)]
    original = valuate_manual_comparables(
        _vehicle(1_400_000, body_condition={"hood": "original"}),
        comparables,
    )
    changed = valuate_manual_comparables(
        _vehicle(
            1_400_000,
            body_condition={"hood": "replaced", "roof": "painted"},
        ),
        comparables,
    )

    assert changed.predicted_price < original.predicted_price
    assert changed.damage_adjustment_pct < 0
    assert "değişen" in " ".join(changed.explanation_tr)


def test_heavy_damage_record_is_a_binary_condition_penalty():
    comparables = [_vehicle(1_500_000), _vehicle(1_500_000), _vehicle(1_500_000)]
    result = valuate_manual_comparables(
        _vehicle(1_300_000, heavy_damage=True),
        comparables,
    )

    assert result.predicted_price == 1_320_000
    assert result.damage_adjustment_pct == -12.0
    assert any("ağır hasar kaydı" in item.lower() for item in result.explanation_tr)


def test_tramer_amount_adds_a_capped_peer_relative_penalty():
    comparables = [_vehicle(1_500_000), _vehicle(1_500_000), _vehicle(1_500_000)]
    result = valuate_manual_comparables(
        _vehicle(
            1_400_000,
            tramer_record=True,
            tramer_amount=150_000,
        ),
        comparables,
    )

    assert result.undamaged_predicted_price == 1_500_000
    assert result.predicted_price == 1_462_000
    assert result.tramer_adjustment_pct == -2.5
    assert result.tramer_amount_ratio_pct == 10.0
    assert result.risk_level == "caution"
    assert any("tek başına" in warning for warning in result.risk_flags)


def test_unknown_tramer_amount_reduces_confidence_and_value_conservatively():
    comparables = [_vehicle(1_500_000), _vehicle(1_500_000), _vehicle(1_500_000)]
    clean = valuate_manual_comparables(_vehicle(1_400_000), comparables)
    unknown = valuate_manual_comparables(
        _vehicle(1_400_000, tramer_record=True),
        comparables,
    )

    assert unknown.predicted_price == 1_485_000
    assert unknown.tramer_adjustment_pct == -1.0
    assert unknown.confidence < clean.confidence
    assert any("tutarı bilinmiyor" in warning for warning in unknown.risk_flags)


def test_tramer_is_not_charged_again_when_heavy_damage_is_selected():
    comparables = [_vehicle(1_500_000), _vehicle(1_500_000), _vehicle(1_500_000)]
    result = valuate_manual_comparables(
        _vehicle(
            1_300_000,
            heavy_damage=True,
            tramer_record=True,
            tramer_amount=500_000,
        ),
        comparables,
    )

    assert result.predicted_price == 1_320_000
    assert result.damage_adjustment_pct == -12.0
    assert result.tramer_adjustment_pct == 0.0
    assert any("ikinci kez" in item for item in result.explanation_tr)
