#!/usr/bin/env python3
"""Create the leakage-safe offline reference market used by the local MVP.

The supplied 2026 dataset contains both vehicle attributes and columns used to
construct its estimated target price.  This importer deliberately keeps only
attributes that would be known for a vehicle at inference time plus the final
reference price.  Rows assigned synthetic heavy-damage status are excluded.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from kazikmi.ml.market_watch import build_market_snapshot

REQUIRED_COLUMNS = {
    "id",
    "marka",
    "seri",
    "model",
    "yil",
    "kilometre",
    "vites_tipi",
    "yakit_tipi",
    "kasa_tipi",
    "renk",
    "motor_hacmi",
    "motor_gucu",
    "degisen_sayisi",
    "boyali_sayisi",
    "kimden",
    "agir_hasar_kaydi_tahmini",
    "fiyat_2025_orijinal",
    "fiyat",
    "fiyat_eslesme_seviyesi",
    "fiyat_guven",
    "referans_donem",
    "guncelleme_tarihi",
}

OUTPUT_COLUMNS = [
    "reference_id",
    "brand",
    "series",
    "package",
    "year",
    "km",
    "transmission",
    "fuel_type",
    "body_type",
    "color",
    "engine_cc",
    "engine_hp",
    "painted_count",
    "changed_count",
    "damage_level",
    "damage_known",
    "seller_type",
    "previous_price",
    "price",
    "source_confidence",
    "match_level",
    "reference_period",
]

LEAKAGE_COLUMNS_EXCLUDED = [
    "fiyat_2025_ham",
    "fiyat_2026_agir_hasarsiz_tahmin",
    "fiyat_2026_alt_tahmin",
    "fiyat_2026_ust_tahmin",
    "agir_hasar_emsal_orani",
    "agir_hasar_kaydi_tahmini",
    "agir_hasar_veri_turu",
    "emsal_sayisi",
    "veri_temizleme_durumu",
    "veri_temizleme_notu",
    "hasar_durumu_ozet",
    "kaynak_orijinal_veri",
    "kaynak_2026_emsal",
    "kaynak_2026_endeks",
]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _clean_text(series: pd.Series) -> pd.Series:
    cleaned = series.astype("string").str.strip()
    return cleaned.mask(cleaned.eq(""), pd.NA)


def _integer(series: pd.Series, *, nullable: bool = False) -> pd.Series:
    numeric = pd.to_numeric(series, errors="coerce").round()
    return numeric.astype("Int64" if nullable else "int64")


def _damage_level(painted: pd.Series, changed: pd.Series) -> tuple[pd.Series, pd.Series]:
    known = painted.notna() | changed.notna()
    total = painted.fillna(0).clip(lower=0) + changed.fillna(0).clip(lower=0)
    level = np.select(
        [total.eq(0), total.eq(1), total.le(3), total.le(6)],
        [0, 1, 2, 3],
        default=4,
    )
    return pd.Series(level, index=painted.index, dtype="int64"), known.astype(bool)


def _append_market_history(reference_path: Path, history_path: Path) -> int:
    """Append genuine aggregate periods while retaining earlier imports."""
    build_market_snapshot.cache_clear()
    snapshot = build_market_snapshot(str(reference_path.resolve()))
    rows: list[dict[str, object]] = []
    for item in snapshot.searchable:
        common = {
            "kind": item.kind,
            "symbol": item.symbol,
            "brand": item.brand,
            "model": item.model,
            "reference_year": item.reference_year,
            "reference_km": item.reference_km,
            "sample_count": item.sample_count,
        }
        rows.extend(
            [
                {
                    **common,
                    "period": snapshot.baseline_period,
                    "price": item.previous_price,
                    "change_pct": np.nan,
                    "source": "paired_reference",
                },
                {
                    **common,
                    "period": item.reference_period,
                    "price": item.current_price,
                    "change_pct": item.change_pct,
                    "source": "snapshot",
                },
            ]
        )
    history = pd.DataFrame(rows)
    if history_path.is_file():
        existing = pd.read_csv(history_path)
        history = pd.concat([existing, history], ignore_index=True)
    history = history.drop_duplicates(
        subset=["kind", "brand", "model", "period"],
        keep="last",
    ).sort_values(["brand", "model", "period"], na_position="first")
    history_path.parent.mkdir(parents=True, exist_ok=True)
    history.to_csv(
        history_path,
        index=False,
        compression={"method": "gzip", "compresslevel": 9, "mtime": 0},
    )
    return len(history)


def import_dataset(
    source: Path,
    output: Path,
    report_path: Path,
    history_path: Path | None = None,
) -> dict[str, object]:
    source = source.resolve()
    if not source.is_file():
        raise FileNotFoundError(f"Kaynak CSV bulunamadı: {source}")

    raw = pd.read_csv(source, low_memory=False)
    missing = sorted(REQUIRED_COLUMNS - set(raw.columns))
    if missing:
        raise ValueError(f"Zorunlu sütunlar eksik: {', '.join(missing)}")

    input_rows = len(raw)
    duplicate_ids = int(raw["id"].duplicated().sum())
    synthetic_heavy = raw["agir_hasar_kaydi_tahmini"].astype("string").str.strip().eq("Var")

    safe = raw.loc[~synthetic_heavy].copy()
    required_valid = (
        _clean_text(safe["marka"]).notna()
        & _clean_text(safe["seri"]).notna()
        & pd.to_numeric(safe["yil"], errors="coerce").between(1950, 2100)
        & pd.to_numeric(safe["kilometre"], errors="coerce").between(0, 2_000_000)
        & pd.to_numeric(safe["fiyat_2025_orijinal"], errors="coerce").between(
            1, 100_000_000
        )
        & pd.to_numeric(safe["fiyat"], errors="coerce").between(1, 100_000_000)
    )
    invalid_required = int((~required_valid).sum())
    safe = safe.loc[required_valid].copy()
    safe = safe.drop_duplicates(subset=["id"], keep="first")

    painted = pd.to_numeric(safe["boyali_sayisi"], errors="coerce")
    changed = pd.to_numeric(safe["degisen_sayisi"], errors="coerce")
    damage_level, damage_known = _damage_level(painted, changed)

    output_frame = pd.DataFrame(
        {
            "reference_id": _integer(safe["id"]),
            "brand": _clean_text(safe["marka"]),
            "series": _clean_text(safe["seri"]),
            "package": _clean_text(safe["model"]),
            "year": _integer(safe["yil"]),
            "km": _integer(safe["kilometre"]),
            "transmission": _clean_text(safe["vites_tipi"]),
            "fuel_type": _clean_text(safe["yakit_tipi"]),
            "body_type": _clean_text(safe["kasa_tipi"]),
            "color": _clean_text(safe["renk"]),
            "engine_cc": _integer(safe["motor_hacmi"], nullable=True),
            "engine_hp": _integer(safe["motor_gucu"], nullable=True),
            "painted_count": _integer(painted, nullable=True),
            "changed_count": _integer(changed, nullable=True),
            "damage_level": damage_level,
            "damage_known": damage_known,
            "seller_type": _clean_text(safe["kimden"]),
            "previous_price": _integer(safe["fiyat_2025_orijinal"]),
            "price": _integer(safe["fiyat"]),
            "source_confidence": _clean_text(safe["fiyat_guven"]),
            "match_level": _clean_text(safe["fiyat_eslesme_seviyesi"]),
            "reference_period": _clean_text(safe["referans_donem"]),
        },
        columns=OUTPUT_COLUMNS,
    ).sort_values("reference_id")

    output.parent.mkdir(parents=True, exist_ok=True)
    output_frame.to_csv(
        output,
        index=False,
        compression={"method": "gzip", "compresslevel": 9, "mtime": 0},
    )
    history_rows = (
        _append_market_history(output, history_path) if history_path is not None else 0
    )

    generated_at = datetime.now(UTC).replace(microsecond=0).isoformat()
    report: dict[str, object] = {
        "generated_at": generated_at,
        "source_path": str(source),
        "source_sha256": _sha256(source),
        "output_path": str(output.resolve()),
        "output_sha256": _sha256(output),
        "input_rows": input_rows,
        "output_rows": len(output_frame),
        "market_history_rows": history_rows,
        "excluded_rows": {
            "synthetic_heavy_damage": int(synthetic_heavy.sum()),
            "invalid_required_fields": invalid_required,
            "duplicate_ids": duplicate_ids,
        },
        "missing_values": {
            column: int(output_frame[column].isna().sum()) for column in OUTPUT_COLUMNS
        },
        "price_summary_tl": {
            key: int(value)
            for key, value in output_frame["price"]
            .quantile([0, 0.25, 0.5, 0.75, 1])
            .rename(index={0.0: "min", 0.25: "q1", 0.5: "median", 0.75: "q3", 1.0: "max"})
            .items()
        },
        "reference_periods": sorted(output_frame["reference_period"].dropna().unique().tolist()),
        "source_confidence_counts": {
            str(key): int(value)
            for key, value in output_frame["source_confidence"].value_counts().items()
        },
        "unique_counts": {
            "brands": int(output_frame["brand"].nunique()),
            "series": int(output_frame["series"].nunique()),
            "packages": int(output_frame["package"].nunique()),
        },
        "excluded_leakage_columns": LEAKAGE_COLUMNS_EXCLUDED,
        "display_only_columns": {
            "previous_price": (
                "Yalnızca piyasa ekranındaki 2025→2026 değişimini göstermek için "
                "saklanır; değerleme modeli ve emsal seçiminde kullanılmaz."
            )
        },
        "limitations": [
            "Fiyatlar doğrudan gözlenmiş 2026 satışları değil, sağlanan çalışmanın tahminleridir.",
            "Tüm kayıtlar aynı referans döneminde olduğundan zamansal doğrulama yapılamaz.",
            "Ağır hasar durumu kaynakta sentetik üretildiği için bu satırlar çıkarılmıştır.",
            "Bu veri canlı piyasa veya gerçekleşmiş satış fiyatı olarak sunulmamalıdır.",
        ],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Sağlanan 2026 CSV dosyası")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/reference_market.csv.gz"),
        help="Uygulama için sıkıştırılmış güvenli veri çıktısı",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("data/reference_market_audit.json"),
        help="İçe aktarma ve veri kalitesi raporu",
    )
    parser.add_argument(
        "--market-history",
        type=Path,
        default=Path("data/market_history.csv.gz"),
        help="Daha önceki dönemleri koruyan model/marka fiyat geçmişi",
    )
    args = parser.parse_args()
    report = import_dataset(args.source, args.output, args.report, args.market_history)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
