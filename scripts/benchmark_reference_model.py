#!/usr/bin/env python3
"""Benchmark a leakage-safe price model against a hierarchical median baseline.

The reference data has only one time period, so temporal validation would be
misleading.  We instead hold out complete brand/series/package/year groups,
which prevents almost-identical vehicle groups from appearing on both sides.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from catboost import CatBoostRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupShuffleSplit

CATEGORICAL_FEATURES = [
    "brand",
    "series",
    "package",
    "transmission",
    "fuel_type",
    "damage_level",
]
NUMERIC_FEATURES = ["year", "km"]
FEATURES = CATEGORICAL_FEATURES + NUMERIC_FEATURES
BASELINE_LEVELS = [
    ["brand", "series", "package"],
    ["brand", "series", "year"],
    ["brand", "series"],
    ["brand", "year"],
    ["brand"],
]


def _prepare(data: pd.DataFrame) -> pd.DataFrame:
    frame = data.copy()
    for column in CATEGORICAL_FEATURES:
        frame[column] = frame[column].astype("string").fillna("Bilinmiyor").astype(str)
    for column in NUMERIC_FEATURES + ["price"]:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    return frame.dropna(subset=["brand", "series", "year", "km", "price"])


def _hierarchical_median(train: pd.DataFrame, validation: pd.DataFrame) -> np.ndarray:
    predictions = pd.Series(np.nan, index=validation.index, dtype="float64")
    for columns in BASELINE_LEVELS:
        medians = train.groupby(columns, dropna=False)["price"].median().rename("prediction")
        unresolved = predictions.isna()
        if not unresolved.any():
            break
        keys = validation.loc[unresolved, columns]
        if len(columns) == 1:
            mapped = keys[columns[0]].map(medians)
        else:
            mapped = pd.MultiIndex.from_frame(keys).map(medians)
            mapped = pd.Series(mapped, index=keys.index, dtype="float64")
        predictions.loc[unresolved] = mapped
    return predictions.fillna(float(train["price"].median())).to_numpy()


def _metrics(actual: np.ndarray, predicted: np.ndarray) -> dict[str, float]:
    errors = np.abs(actual - predicted)
    ape = errors / np.maximum(actual, 1)
    return {
        "mae_tl": round(float(mean_absolute_error(actual, predicted)), 2),
        "rmse_tl": round(float(mean_squared_error(actual, predicted) ** 0.5), 2),
        "mape_pct": round(float(np.mean(ape) * 100), 3),
        "median_ape_pct": round(float(np.median(ape) * 100), 3),
        "within_10_pct": round(float(np.mean(ape <= 0.10)), 4),
        "within_20_pct": round(float(np.mean(ape <= 0.20)), 4),
        "r2": round(float(r2_score(actual, predicted)), 4),
    }


def benchmark(source: Path, report_path: Path, iterations: int) -> dict[str, object]:
    data = _prepare(pd.read_csv(source, compression="infer", low_memory=False))
    groups = (
        data[["brand", "series", "package", "year"]]
        .astype("string")
        .fillna("Bilinmiyor")
        .agg("|".join, axis=1)
    )
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=42)
    train_index, validation_index = next(splitter.split(data, groups=groups))
    train = data.iloc[train_index].copy()
    validation = data.iloc[validation_index].copy()

    actual = validation["price"].to_numpy(dtype=float)
    baseline_prediction = _hierarchical_median(train, validation)

    model = CatBoostRegressor(
        iterations=iterations,
        depth=8,
        learning_rate=0.06,
        loss_function="RMSE",
        eval_metric="MAE",
        random_seed=42,
        l2_leaf_reg=5,
        random_strength=0.5,
        verbose=False,
        allow_writing_files=False,
    )
    model.fit(
        train[FEATURES],
        np.log1p(train["price"]),
        cat_features=CATEGORICAL_FEATURES,
        eval_set=(validation[FEATURES], np.log1p(validation["price"])),
        early_stopping_rounds=80,
        verbose=False,
    )
    model_prediction = np.maximum(1, np.expm1(model.predict(validation[FEATURES])))

    baseline_metrics = _metrics(actual, baseline_prediction)
    model_metrics = _metrics(actual, model_prediction)
    improvement = (
        (baseline_metrics["mape_pct"] - model_metrics["mape_pct"])
        / baseline_metrics["mape_pct"]
        * 100
    )
    winner = "catboost" if model_metrics["mape_pct"] < baseline_metrics["mape_pct"] else "median"
    report: dict[str, object] = {
        "generated_at": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "source": str(source.resolve()),
        "validation_strategy": "group_holdout_brand_series_package_year",
        "validation_warning": (
            "Zamansal doğrulama yapılamadı; veri yalnızca 2026-06 referans dönemini içeriyor."
        ),
        "random_seed": 42,
        "rows": {"total": len(data), "train": len(train), "validation": len(validation)},
        "groups": {
            "total": int(groups.nunique()),
            "train": int(groups.iloc[train_index].nunique()),
            "validation": int(groups.iloc[validation_index].nunique()),
            "overlap": len(
                set(groups.iloc[train_index].unique())
                & set(groups.iloc[validation_index].unique())
            ),
        },
        "features": FEATURES,
        "target_derived_features_used": [],
        "baseline": baseline_metrics,
        "catboost": {
            **model_metrics,
            "requested_iterations": iterations,
            "best_iteration": int(model.get_best_iteration()),
        },
        "winner_by_mape": winner,
        "mape_relative_improvement_pct": round(float(improvement), 3),
        "decision": (
            "Model yalnızca deneysel çapraz kontrol için uygundur; yerel MVP'de açıklanabilir "
            "çevrimdışı emsal medyanı birincil yöntem olarak kalır."
        ),
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source",
        type=Path,
        nargs="?",
        default=Path("data/reference_market.csv.gz"),
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("data/reference_model_benchmark.json"),
    )
    parser.add_argument("--iterations", type=int, default=800)
    args = parser.parse_args()
    print(
        json.dumps(
            benchmark(args.source, args.report, args.iterations),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
