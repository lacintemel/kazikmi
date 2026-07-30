from kazikmi.ml.vehicle_condition import (
    body_condition_counts,
    condition_penalty,
    condition_price_factor,
    effective_damage_level,
)


def test_original_panels_do_not_reduce_value():
    panels = {"front_bumper": "original", "hood": "original"}

    assert condition_penalty(False, panels) == 0
    assert condition_price_factor(False, panels) == 1
    assert effective_damage_level(False, panels) == 0


def test_replaced_panel_has_more_effect_than_paint():
    local = condition_penalty(False, {"hood": "local_painted"})
    painted = condition_penalty(False, {"hood": "painted"})
    replaced = condition_penalty(False, {"hood": "replaced"})

    assert 0 < local < painted < replaced


def test_heavy_damage_record_and_panels_are_combined_and_capped():
    panels = {
        "roof": "replaced",
        "left_rear_fender": "replaced",
        "right_rear_fender": "replaced",
    }

    assert condition_penalty(True, panels) > 0.12
    assert condition_penalty(True, {key: "replaced" for key in [
        "front_bumper", "hood", "roof", "trunk", "rear_bumper",
        "left_front_fender", "left_front_door", "left_rear_door",
        "left_rear_fender", "right_front_fender", "right_front_door",
        "right_rear_door", "right_rear_fender",
    ]}) == 0.25
    assert effective_damage_level(True, panels) == 4


def test_condition_counts_are_stable_for_missing_states():
    counts = body_condition_counts({"hood": "painted", "roof": "painted"})

    assert counts == {
        "original": 0,
        "local_painted": 0,
        "painted": 2,
        "replaced": 0,
    }
