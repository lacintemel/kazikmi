"""Transparent valuation for manually entered comparable listings."""

from __future__ import annotations

from dataclasses import dataclass
from math import floor
from statistics import median
from typing import Literal

from kazikmi.ml.vehicle_condition import (
    body_condition_counts,
    condition_price_factor,
    effective_damage_level,
    tramer_price_penalty,
)

DAMAGE_PRICE_FACTORS = {
    0: 1.0,
    1: 0.98,
    2: 0.965,
    3: 0.94,
    4: 0.90,
}
SUSPICIOUS_LOW_PRICE_RATIO = 0.70
MANUAL_KM_PRICE_FACTOR_PER_10K = 0.9925

Verdict = Literal["suspicious_low", "underpriced", "fair", "overpriced"]
RiskLevel = Literal["normal", "caution", "high"]


@dataclass(frozen=True)
class ManualVehicle:
    """The numeric attributes needed for comparable quality checks."""

    price: int
    year: int
    km: int
    damage_level: int = 0
    heavy_damage: bool = False
    body_condition: dict[str, str] | None = None
    tramer_record: bool = False
    tramer_amount: int | None = None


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
    tramer_adjustment_pct: float
    tramer_amount_ratio_pct: float | None
    km_adjustment_pct_per_10k: float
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


def _vehicle_condition_factor(vehicle: ManualVehicle) -> float:
    if vehicle.heavy_damage or vehicle.body_condition:
        return condition_price_factor(vehicle.heavy_damage, vehicle.body_condition)
    return damage_price_factor(vehicle.damage_level)


def _adjust_price_for_target_condition(
    price: int,
    source_factor: float,
    target_factor: float,
) -> int:
    undamaged_equivalent = price / source_factor
    adjusted = undamaged_equivalent * target_factor
    return max(1_000, int(round(adjusted / 1_000) * 1_000))


def _adjust_price_for_target_km(
    price: int,
    source_km: int,
    target_km: int,
    factor_per_10k: float,
) -> int:
    delta_10k = (target_km - source_km) / 10_000
    factor = max(0.70, min(1.30, factor_per_10k**delta_10k))
    return max(1_000, int(round(price * factor / 1_000) * 1_000))


def valuate_manual_comparables(
    target: ManualVehicle,
    comparables: list[ManualVehicle],
    *,
    normalize_km: bool = True,
    km_price_factor_per_10k: float = MANUAL_KM_PRICE_FACTOR_PER_10K,
) -> ManualValuation:
    """Value a target from user-entered peers without any external network access."""
    if len(comparables) < 3:
        raise ValueError("En az üç emsal gereklidir")

    base_target_condition_factor = _vehicle_condition_factor(target)
    km_normalized_prices = [
        _adjust_price_for_target_km(
            item.price,
            item.km,
            target.km,
            km_price_factor_per_10k,
        )
        if normalize_km
        else item.price
        for item in comparables
    ]
    preliminary_undamaged_prices = [
        _adjust_price_for_target_condition(
            km_normalized_prices[index],
            _vehicle_condition_factor(item),
            1.0,
        )
        for index, item in enumerate(comparables)
    ]
    preliminary_reference_value = round(median(preliminary_undamaged_prices))
    tramer_penalty = tramer_price_penalty(
        target.tramer_record,
        target.tramer_amount,
        preliminary_reference_value,
        heavy_damage=target.heavy_damage,
        body_condition=target.body_condition,
    )
    target_condition_factor = max(
        0.70,
        base_target_condition_factor - tramer_penalty,
    )
    all_prices = [
        _adjust_price_for_target_condition(
            km_normalized_prices[index],
            _vehicle_condition_factor(item),
            target_condition_factor,
        )
        for index, item in enumerate(comparables)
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
        _adjust_price_for_target_condition(
            km_normalized_prices[index],
            _vehicle_condition_factor(comparables[index]),
            1.0,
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
        km_score = max(0.0, 1.0 - abs(item.km - target.km) / 150_000)
        condition_score = max(
            0.0,
            1.0 - abs(_vehicle_condition_factor(item) - target_condition_factor) / 0.25,
        )
        similarity_scores.append((year_score + km_score + condition_score) / 3)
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
    if target.tramer_record:
        confidence = round(
            max(0.0, confidence - (0.05 if target.tramer_amount is None else 0.02)),
            2,
        )

    damage_adjustment_pct = round((target_condition_factor - 1) * 100, 1)
    tramer_adjustment_pct = round(-tramer_penalty * 100, 1)
    tramer_amount_ratio_pct = (
        round(target.tramer_amount / preliminary_reference_value * 100, 1)
        if target.tramer_amount is not None and preliminary_reference_value > 0
        else None
    )
    km_adjustment_pct_per_10k = (
        round((km_price_factor_per_10k - 1) * 100, 2) if normalize_km else 0.0
    )
    explanation = [
        f"{len(accepted)} manuel emsalin medyanı kullanıldı",
        f"Emsal fiyat aralığı {lower_bound:,}–{upper_bound:,} TL",
        "Harici bir siteye otomatik ağ isteği yapılmadı",
    ]
    if normalize_km:
        explanation.append(
            "Emsal kilometreleri hedef araca göre her 10.000 km için "
            f"%{abs(km_adjustment_pct_per_10k):.2f} fiyat etkisiyle normalize edildi"
        )
    if damage_adjustment_pct < 0:
        explanation.append(
            "Ağır hasar, Tramer kaydı ve seçilen kaporta parçalarına göre "
            f"yaklaşık %{abs(damage_adjustment_pct):.1f} kondisyon düzeltmesi uygulandı"
        )
        explanation.append(
            "Onarım kalitesi, şasi durumu ve ekspertiz verisi bilinmediği için bu düzeltme yaklaşık değerdir"
        )
    if target.body_condition:
        counts = body_condition_counts(target.body_condition)
        selected = [
            f"{counts['local_painted']} lokal boyalı" if counts["local_painted"] else "",
            f"{counts['painted']} boyalı" if counts["painted"] else "",
            f"{counts['replaced']} değişen" if counts["replaced"] else "",
        ]
        selected_text = ", ".join(value for value in selected if value)
        if selected_text:
            explanation.append(f"Kaporta seçimi: {selected_text} parça")
    if target.heavy_damage:
        explanation.append("Araçta ağır hasar kaydı olduğu beyan edildi")
    if target.tramer_record:
        if target.tramer_amount is None:
            explanation.append(
                "Tramer/hasar kaydı var; tutar bilinmediği için sınırlı belirsizlik düzeltmesi uygulandı"
            )
        elif tramer_adjustment_pct < 0:
            explanation.append(
                f"{target.tramer_amount:,} TL Tramer tutarı emsal değerinin yaklaşık "
                f"%{tramer_amount_ratio_pct:.1f}'i; çakışan kaporta etkileri düşüldükten sonra "
                f"ek %{abs(tramer_adjustment_pct):.1f} düzeltme uygulandı"
            )
        elif target.heavy_damage:
            explanation.append(
                "Tramer tutarı ikinci kez ayrıca düşülmedi; ağır hasar etkisinin içinde değerlendirildi"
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
    target_damage_level = effective_damage_level(
        target.heavy_damage,
        target.body_condition,
        legacy_level=target.damage_level,
    )
    if target_damage_level >= 3 and risk_level == "normal":
        risk_level = "caution"
    if target_damage_level >= 3:
        risk_flags.append(
            "Ağır hasar kaydı veya kritik değişen parçalar bulunuyor; şasi ve onarım kalitesi fiyatı bu yaklaşık düzeltmeden daha fazla etkileyebilir."
        )
    if target.tramer_record:
        if risk_level == "normal":
            risk_level = "caution"
        if target.tramer_amount is None:
            risk_flags.append(
                "Tramer kaydı beyan edildi ancak tutarı bilinmiyor; SBM kaydı ve varsa eksper raporuyla doğrulayın."
            )
        else:
            risk_flags.append(
                "Tramer tutarı tek başına hasarın kapsamını veya güncel değer kaybını göstermez; kaza tarihi, parça listesi ve onarım kalitesini doğrulayın."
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
        tramer_adjustment_pct=tramer_adjustment_pct,
        tramer_amount_ratio_pct=tramer_amount_ratio_pct,
        km_adjustment_pct_per_10k=km_adjustment_pct_per_10k,
        suspicious_price_threshold=suspicious_price_threshold,
        risk_level=risk_level,
        risk_flags=tuple(risk_flags),
        adjusted_prices=tuple(all_prices),
        accepted_indexes=tuple(accepted_indexes),
        rejected_indexes=rejected_indexes,
        explanation_tr=tuple(explanation),
    )
