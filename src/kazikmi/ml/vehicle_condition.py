"""Transparent body-condition adjustments for manually described vehicles."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from typing import Final, Literal

BodyPanelState = Literal["original", "local_painted", "painted", "replaced"]

BODY_PANEL_WEIGHTS: Final[dict[str, float]] = {
    "front_bumper": 0.50,
    "hood": 1.00,
    "roof": 1.40,
    "trunk": 0.80,
    "rear_bumper": 0.50,
    "left_front_fender": 0.75,
    "left_front_door": 0.65,
    "left_rear_door": 0.65,
    "left_rear_fender": 1.10,
    "right_front_fender": 0.75,
    "right_front_door": 0.65,
    "right_rear_door": 0.65,
    "right_rear_fender": 1.10,
}

BODY_PANEL_KEYS: Final[frozenset[str]] = frozenset(BODY_PANEL_WEIGHTS)
BODY_PANEL_STATES: Final[frozenset[str]] = frozenset(
    {"original", "local_painted", "painted", "replaced"}
)

# These are conservative, auditable MVP coefficients rather than an official
# appraisal tariff. Panel importance scales the base penalty; the complete
# structured-condition adjustment is capped to avoid unsupported extremes.
PANEL_STATE_PENALTIES: Final[dict[str, float]] = {
    "original": 0.0,
    "local_painted": 0.003,
    "painted": 0.007,
    "replaced": 0.018,
}
HEAVY_DAMAGE_PENALTY: Final[float] = 0.12
MAX_CONDITION_PENALTY: Final[float] = 0.25
UNKNOWN_TRAMER_PENALTY: Final[float] = 0.01
MAX_TRAMER_PENALTY: Final[float] = 0.05


def condition_penalty(
    heavy_damage: bool,
    body_condition: Mapping[str, str] | None,
) -> float:
    """Return the combined price penalty for structured condition input."""
    panels = body_condition or {}
    panel_penalty = sum(
        BODY_PANEL_WEIGHTS.get(panel, 0.0) * PANEL_STATE_PENALTIES.get(state, 0.0)
        for panel, state in panels.items()
    )
    total = panel_penalty + (HEAVY_DAMAGE_PENALTY if heavy_damage else 0.0)
    return round(min(MAX_CONDITION_PENALTY, max(0.0, total)), 6)


def condition_price_factor(
    heavy_damage: bool,
    body_condition: Mapping[str, str] | None,
) -> float:
    """Return the remaining value ratio after structured condition penalties."""
    return 1.0 - condition_penalty(heavy_damage, body_condition)


def tramer_price_penalty(
    tramer_record: bool,
    tramer_amount: int | None,
    reference_value: int,
    *,
    heavy_damage: bool = False,
    body_condition: Mapping[str, str] | None = None,
) -> float:
    """Return a conservative incremental penalty without double-counting damage.

    The recorded claim amount is repair/insurance history, not an official loss
    in resale value.  It is therefore compared with the peer-derived undamaged
    reference value and capped.  Heavy-damage status already carries the larger
    penalty; selected panel damage also receives an overlap credit.
    """
    if not tramer_record or heavy_damage:
        return 0.0
    if tramer_amount is None or reference_value <= 0:
        raw_penalty = UNKNOWN_TRAMER_PENALTY
    else:
        amount_ratio = max(0.0, tramer_amount / reference_value)
        raw_penalty = min(MAX_TRAMER_PENALTY, 0.005 + amount_ratio * 0.20)

    panel_penalty = condition_penalty(False, body_condition)
    overlap_credit = min(raw_penalty * 0.75, panel_penalty * 0.50)
    return round(max(0.0, raw_penalty - overlap_credit), 6)


def effective_damage_level(
    heavy_damage: bool,
    body_condition: Mapping[str, str] | None,
    *,
    legacy_level: int = 0,
) -> int:
    """Map structured condition data to the old 0–4 compatibility scale."""
    if not heavy_damage and not body_condition:
        return max(0, min(4, legacy_level))
    penalty = condition_penalty(heavy_damage, body_condition)
    if penalty == 0:
        return 0
    if penalty <= 0.015:
        return 1
    if penalty <= 0.045:
        return 2
    if penalty <= 0.09:
        return 3
    return 4


def body_condition_counts(body_condition: Mapping[str, str] | None) -> dict[str, int]:
    """Count selected panel states for user-facing explanations."""
    counts = Counter((body_condition or {}).values())
    return {state: counts.get(state, 0) for state in BODY_PANEL_STATES}
