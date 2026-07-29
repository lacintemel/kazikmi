"""Transparent valuation for manually entered comparable listings."""

from __future__ import annotations

from dataclasses import dataclass
from math import floor
from statistics import median
from typing import Literal

DAMAGE_PRICE_FACTORS = {
    0: 1.0,
    1: 0.98,
    2: 0.965,
    3: 0.94,
    4: 0.90,
}
SUSPICIOUS_LOW_PRICE_RATIO = 0.70

Verdict = Literal["suspicious_low", "underpriced", "fair", "overpriced"]
RiskLevel = Literal["normal", "caution", "high"]


@dataclass(frozen=True)
class ManualVehicle:
    """The numeric attributes needed for comparable quality checks."""

    price: int
    year: int
    km: int | None
    damage_level: int = 0


@dataclass(frozen=True)
class ManualValuation:
    """A robust market summary with an auditable confidence score."""

    predicted_price: int
    lower_bound: int
    upper_bound: int
    deviation_pct: float
    verdict: Verdict
    confidence: float
    undamaged_predicted_price: int
    damage_adjustment_pct: float
    suspicious_price_threshold: int
    risk_level: RiskLevel
    risk_flags: tuple[str, ...]
    adjusted_prices: tuple[int, ...]
    accepted_indexes: tuple[int, ...]
    rejected_indexes: tuple[int, ...]
    explanation_tr: tuple[str, ...]


def _percentile(values: list[int], fraction: float) -> float:
    """Return a linearly interpolated percentile for sorted integer prices."""
    if not values:
        raise ValueError("En az bir değer gereklidir")
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = floor(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def damage_price_factor(level: int) -> float:
    """Return the coarse local-market factor for the selected damage level."""
    return DAMAGE_PRICE_FACTORS.get(max(0, min(4, level)), DAMAGE_PRICE_FACTORS[4])


def _adjust_price_for_target_damage(price: int, source_level: int, target_level: int) -> int:
    undamaged_equivalent = price / damage_price_factor(source_level)
    adjusted = undamaged_equivalent * damage_price_factor(target_level)
    return max(1_000, int(round(adjusted / 1_000) * 1_000))


def valuate_manual_comparables(
    target: ManualVehicle,
    comparables: list[ManualVehicle],
) -> ManualValuation:
    """Value a target from user-entered peers without any external network access."""
    if len(comparables) < 3:
        raise ValueError("En az üç emsal gereklidir")

    all_prices = [
        _adjust_price_for_target_damage(item.price, item.damage_level, target.damage_level)
        for item in comparables
    ]
    accepted_indexes = list(range(len(comparables)))

    # Tukey fences remove only obvious price outliers. If filtering would leave
    # fewer than three observations, retain the full user-entered set.
    if len(comparables) >= 4:
        raw_q1 = _percentile(all_prices, 0.25)
        raw_q3 = _percentile(all_prices, 0.75)
        raw_iqr = raw_q3 - raw_q1
        if raw_iqr > 0:
            low_fence = raw_q1 - 1.5 * raw_iqr
            high_fence = raw_q3 + 1.5 * raw_iqr
            filtered = [
                index
                for index, item in enumerate(comparables)
                if low_fence <= all_prices[index] <= high_fence
            ]
            if len(filtered) >= 3:
                accepted_indexes = filtered

    accepted = [comparables[index] for index in accepted_indexes]
    rejected_indexes = tuple(
        index for index in range(len(comparables)) if index not in accepted_indexes
    )
    prices = [all_prices[index] for index in accepted_indexes]
    predicted_price = round(median(prices))
    undamaged_prices = [
        _adjust_price_for_target_damage(
            comparables[index].price,
            comparables[index].damage_level,
            0,
        )
        for index in accepted_indexes
    ]
    undamaged_predicted_price = round(median(undamaged_prices))
    q1 = round(_percentile(prices, 0.25))
    q3 = round(_percentile(prices, 0.75))

    # Identical or nearly identical peer prices still need a visible fair band.
    minimum_half_band = round(predicted_price * 0.05)
    lower_bound = min(q1, predicted_price - minimum_half_band)
    upper_bound = max(q3, predicted_price + minimum_half_band)

    deviation_pct = round(
        (target.price - predicted_price) / predicted_price * 100,
        1,
    )
    suspicious_price_threshold = round(predicted_price * SUSPICIOUS_LOW_PRICE_RATIO)
    verdict: Verdict
    if target.price < suspicious_price_threshold:
        verdict = "suspicious_low"
    elif target.price < lower_bound:
        verdict = "underpriced"
    elif target.price > upper_bound:
        verdict = "overpriced"
    else:
        verdict = "fair"

    quantity_score = min(1.0, max(0.0, (len(accepted) - 2) / 8))
    spread_ratio = (q3 - q1) / predicted_price if predicted_price else 1.0
    consistency_score = max(0.0, 1.0 - spread_ratio / 0.35)

    similarity_scores: list[float] = []
    for item in accepted:
        year_score = max(0.0, 1.0 - abs(item.year - target.year) / 5)
        if item.km is None or target.km is None:
            km_score = 0.5
        else:
            km_score = max(0.0, 1.0 - abs(item.km - target.km) / 150_000)
        damage_score = max(
            0.0,
            1.0 - abs(item.damage_level - target.damage_level) / 4,
        )
        similarity_scores.append((year_score + km_score + damage_score) / 3)
    similarity_score = sum(similarity_scores) / len(similarity_scores)

    confidence = round(
        min(
            0.95,
            0.20
            + 0.45 * quantity_score
            + 0.20 * consistency_score
            + 0.15 * similarity_score,
        ),
        2,
    )

    damage_adjustment_pct = round((damage_price_factor(target.damage_level) - 1) * 100, 1)
    explanation = [
        f"{len(accepted)} manuel emsalin medyanı kullanıldı",
        f"Emsal fiyat aralığı {lower_bound:,}–{upper_bound:,} TL",
        "Harici bir siteye otomatik ağ isteği yapılmadı",
    ]
    if target.damage_level > 0:
        explanation.append(
            "Hasar seviyesine göre yerel kontrollü emsallerden türetilen "
            f"yaklaşık %{abs(damage_adjustment_pct):.1f} değer düzeltmesi uygulandı"
        )
        explanation.append(
            "Parça, şasi ve onarım niteliği bilinmediği için hasar düzeltmesi yaklaşık değerdir"
        )
    if rejected_indexes:
        explanation.append(
            f"{len(rejected_indexes)} belirgin fiyat aykırısı hesaplamadan çıkarıldı"
        )
    if len(accepted) < 5:
        explanation.append("Daha güvenilir sonuç için en az 5 benzer emsal ekleyin")

    risk_flags: list[str] = []
    risk_level: RiskLevel = "normal"
    if verdict == "suspicious_low":
        risk_level = "high"
        difference_pct = abs(deviation_pct)
        risk_flags.extend(
            [
                f"İlan fiyatı hasara göre ayarlanmış adil değerin %{difference_pct:.1f} altında; bu fark normal pazarlık sınırını aşıyor.",
                "İlan açıklamasında ağır hasar, çekme/hurda kaydı, değişen parçalar ve fiyatın kapora/peşinat olup olmadığını ayrıntılı kontrol edin.",
                "Satıcı kimliği, ruhsat sahibi ve EİDS ilan yetkisini doğrulamadan işlem yapmayın.",
                "Aracı görmeden veya bağımsız ekspertiz yaptırmadan kapora ya da doğrudan IBAN ödemesi yapmayın.",
            ]
        )
    elif verdict == "underpriced":
        risk_level = "caution"
        risk_flags.append(
            "Fiyat adil aralığın altında; fırsat olabilir ancak ilan açıklaması, hasar kaydı ve satıcı yetkisi doğrulanmalıdır."
        )
    if target.damage_level >= 3 and risk_level == "normal":
        risk_level = "caution"
    if target.damage_level >= 3:
        risk_flags.append(
            "Orta/ağır hasarda şasi, kritik parçalar ve onarım kalitesi fiyatı bu yaklaşık düzeltmeden daha fazla etkileyebilir."
        )

    return ManualValuation(
        predicted_price=predicted_price,
        lower_bound=lower_bound,
        upper_bound=upper_bound,
        deviation_pct=deviation_pct,
        verdict=verdict,
        confidence=confidence,
        undamaged_predicted_price=undamaged_predicted_price,
        damage_adjustment_pct=damage_adjustment_pct,
        suspicious_price_threshold=suspicious_price_threshold,
        risk_level=risk_level,
        risk_flags=tuple(risk_flags),
        adjusted_prices=tuple(all_prices),
        accepted_indexes=tuple(accepted_indexes),
        rejected_indexes=rejected_indexes,
        explanation_tr=tuple(explanation),
    )
