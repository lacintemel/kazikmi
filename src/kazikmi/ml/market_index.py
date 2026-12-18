"""Conservative monthly projections. No estimated price is an observation."""

import csv
import hashlib
import json
import re
from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pandas as pd

Vehicle = tuple[str, str, int]
SegmentMap = dict[tuple[str, str], str]


@dataclass(frozen=True)
class Rate:
    segment: str
    period: date
    monthly_pct: Decimal
    source_url: str
    published_on: date


@dataclass(frozen=True)
class Observation:
    period: date
    price: int
    count: int


def next_month(month: date) -> date:
    return date(month.year + (month.month == 12), month.month % 12 + 1, 1)


def _read(path: Path, fields: str) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != fields.split(","):
            raise ValueError(f"Beklenen CSV başlığı: {fields}")
        rows = list(reader)
    if not rows:
        raise ValueError("Boş CSV")
    for line, row in enumerate(rows, 2):
        if None in row or not all(v and v.strip() == v for v in row.values()):
            raise ValueError(f"{line}. satır eksik veya hatalı")
        if row["segment"] not in {"B", "C", "D", "E"}:
            raise ValueError(f"{line}. satırda geçersiz segment")
    return rows


def read_segments(path: Path) -> SegmentMap:
    result: SegmentMap = {}
    for row in _read(path, "brand,series,segment"):
        key = row["brand"], row["series"]
        if key in result:
            raise ValueError(f"Tekrarlanan seri: {key}")
        result[key] = row["segment"]
    return result


def read_rates(path: Path, today: date) -> list[Rate]:
    result: dict[tuple[str, date], Rate] = {}
    for row in _read(path, "segment,period,monthly_pct,source_url,published_on"):
        month = date.fromisoformat(row["period"] + "-01")
        published = date.fromisoformat(row["published_on"])
        if not next_month(month) <= published <= today:
            raise ValueError("Rapor tarihi gözlem ayından sonra ve en geç bugün olmalı")
        url = urlsplit(row["source_url"])
        if (
            url.scheme != "https"
            or url.username is not None
            or url.hostname != "betam.bahcesehir.edu.tr"
            or url.path in ("", "/")
        ):
            raise ValueError("BETAM raporunun kaynak bağlantısı gerekli")
        if not re.fullmatch(r"-?\d{1,3}(?:\.\d{1,6})?", row["monthly_pct"]):
            raise ValueError("Aylık nominal değişimi yüzde olarak girin")
        pct = Decimal(row["monthly_pct"])
        key = row["segment"], month
        if pct <= -100 or key in result:
            raise ValueError(f"Geçersiz oran veya tekrarlanan dönem: {key}")
        result[key] = Rate(*key, pct, row["source_url"], published)
    return list(result.values())


def observations(frame: pd.DataFrame) -> dict[Vehicle, list[Observation]]:
    if frame.empty or not frame.data_origin.eq("neon").all():
        raise ValueError("Yalnızca Neon gözlemleri kabul edilir")
    dated = frame.dropna(subset=["series", "observed_at"])
    groups = dated.groupby(
        ["brand", "series", "year", dated.observed_at.str[:7]], sort=True
    )
    result: dict[Vehicle, list[Observation]] = {}
    for (brand, series, year, month), row in groups.price.agg(
        ["median", "size"]
    ).iterrows():
        result.setdefault((brand, series, int(year)), []).append(
            Observation(
                date.fromisoformat(month + "-01"),
                int(round(row["median"])),
                int(row["size"]),
            )
        )
    return result


def project(
    vehicle: Vehicle,
    segment: str,
    base: Observation,
    target: date,
    rates: dict[tuple[str, date], Rate],
) -> dict[str, Any] | None:
    if base.count < 3 or base.period >= target:
        return None
    price = Decimal(base.price)
    month = next_month(base.period)
    steps = []
    while month <= target:
        rate = rates.get((segment, month))
        if not rate:
            return None
        price *= 1 + rate.monthly_pct / 100
        steps.append(
            {
                **{k: str(v) for k, v in asdict(rate).items()},
                "monthly_pct": format(rate.monthly_pct, ".6f"),
            }
        )
        month = next_month(month)
    adjusted = int(price.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if not 0 < adjusted <= 100_000_000:
        return None
    row = dict(
        brand=vehicle[0],
        series=vehicle[1],
        year=vehicle[2],
        segment=segment,
        base_period=base.period,
        base_price=base.price,
        sample_count=base.count,
        target_period=target,
        estimated_price=adjusted,
        steps=steps,
    )
    digest = hashlib.sha256(
        json.dumps(row, sort_keys=True, default=str).encode()
    ).hexdigest()
    return dict(row, digest=digest)


def calculate(
    groups: dict[Vehicle, list[Observation]], mapping: SegmentMap, entries: list[Rate]
):
    """Check past month pairs separately from forecasts for the most recent index."""
    rates = {(rate.segment, rate.period): rate for rate in entries}
    target = max((rate.period for rate in entries), default=None)
    forecasts = []
    comparisons = []
    for vehicle, history in groups.items():
        segment = mapping.get((vehicle[0], vehicle[1]))
        if not segment or not target:
            continue
        # A newer thin month also invalidates old projections.
        forecast = project(vehicle, segment, history[-1], target, rates)
        if forecast:
            forecasts.append(forecast)
        for before, after in zip(history, history[1:]):
            if after.count < 3:
                continue
            estimate = project(vehicle, segment, before, after.period, rates)
            if estimate:
                comparisons.append(
                    (
                        abs(before.price - after.price) / after.price,
                        abs(estimate["estimated_price"] - after.price) / after.price,
                    )
                )
    return forecasts, {
        "pairs": len(comparisons),
        "unchanged_mape_pct": _mape([v[0] for v in comparisons]),
        "indexed_mape_pct": _mape([v[1] for v in comparisons]),
    }


def _mape(values: list[float]) -> float | None:
    return round(sum(values) * 100 / len(values), 3) if values else None
