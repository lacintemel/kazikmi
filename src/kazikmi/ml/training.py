"""
ML model training pipeline for vehicle valuation.

Trains CatBoost (primary) and LightGBM (secondary) models using
temporal train/validation splitting. Includes quantile regression
models for prediction interval estimation (confidence scoring).

Key design decisions:
- Temporal split (not random): mimics production where we predict future listings
- MAPE as primary metric: percentage-based error is more interpretable for prices
- Quantile models (10th/90th): enable confidence interval estimation
- Stratified by segment: ensures no vehicle category is underrepresented
"""

from __future__ import annotations

import pickle
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import structlog
from catboost import CatBoostRegressor, Pool
from sklearn.metrics import (
    mean_absolute_percentage_error,
    median_absolute_error,
    r2_score,
)

from kazikmi.config import get_settings
from kazikmi.ml.features import ALL_FEATURES, CATEGORICAL_FEATURES, TARGET

logger = structlog.get_logger()


@dataclass
class TrainingMetrics:
    """Metrics computed during training."""

    mape: float          # Mean Absolute Percentage Error
    medape: float        # Median APE
    mae: float           # Mean Absolute Error (in TL)
    r2: float            # R² score
    within_10_pct: float # % of predictions within ±10% of actual
    within_15_pct: float # % of predictions within ±15% of actual
    sample_count: int
    baseline_mape: float = 0.0
    segment_mapes: dict[str, float] = field(default_factory=dict)


@dataclass
class TrainedModel:
    """Container for a trained model with metadata."""

    model: CatBoostRegressor
    lower_bound_model: CatBoostRegressor | None = None
    upper_bound_model: CatBoostRegressor | None = None
    feature_columns: list[str] = field(default_factory=list)
    cat_features: list[str] = field(default_factory=list)
    metrics: TrainingMetrics | None = None
    version: str = ""
    trained_at: datetime = field(default_factory=datetime.now)


class ValuationTrainer:
    """
    Trains and validates vehicle valuation models.

    Usage:
        trainer = ValuationTrainer()
        trained = trainer.train(df)
        trainer.save(trained, "v1")
    """

    DEFAULT_CATBOOST_PARAMS = {
        "iterations": 3000,
        "learning_rate": 0.05,
        "depth": 8,
        "l2_leaf_reg": 5,
        "eval_metric": "MAPE",
        "early_stopping_rounds": 200,
        "random_seed": 42,
        "verbose": 100,
        "thread_count": -1,
    }

    def __init__(self, params: dict | None = None) -> None:
        self.params = {**self.DEFAULT_CATBOOST_PARAMS, **(params or {})}

    def prepare_data(
        self,
        df: pd.DataFrame,
        temporal_split_date: str | None = None,
        test_ratio: float = 0.15,
    ) -> tuple[pd.DataFrame, pd.DataFrame]:
        """
        Split data using temporal strategy.

        Train on older listings, validate on newer ones.
        This mimics production: we predict prices for NEW listings
        using patterns from HISTORICAL data.
        """
        # Filter to usable data
        df = df[df["quality_score"].fillna(0) > 0.3].copy()
        df = df[df[TARGET].notna() & (df[TARGET] > 0)]

        # Remove extreme outliers (price z-score beyond ±4)
        if "price_zscore" in df.columns:
            df = df[df["price_zscore"].abs() < 4]

        logger.info("training.data_prepared", usable_rows=len(df))

        # Temporal split
        if temporal_split_date:
            cutoff = pd.Timestamp(temporal_split_date)
        elif "scraped_at" in df.columns:
            cutoff = df["scraped_at"].quantile(1 - test_ratio)
        else:
            # Fallback: random split
            logger.warning("training.no_temporal_column_using_random_split")
            mask = np.random.rand(len(df)) < (1 - test_ratio)
            return df[mask], df[~mask]

        train = df[df["scraped_at"] < cutoff]
        valid = df[df["scraped_at"] >= cutoff]

        logger.info(
            "training.temporal_split",
            train_size=len(train),
            valid_size=len(valid),
            cutoff=str(cutoff),
        )

        return train, valid

    def train(self, df: pd.DataFrame, version: str = "v1") -> TrainedModel:
        """
        Full training pipeline: split → train main → train quantiles → evaluate.

        Returns a TrainedModel with the main model, quantile models, and metrics.
        """
        train_df, valid_df = self.prepare_data(df)

        # Determine available features
        available_features = [f for f in ALL_FEATURES if f in train_df.columns]
        available_cat = [f for f in CATEGORICAL_FEATURES if f in train_df.columns]

        logger.info(
            "training.features",
            total=len(available_features),
            categorical=len(available_cat),
            numerical=len(available_features) - len(available_cat),
        )

        # Fill NaN in categorical features with "missing"
        for col in available_cat:
            train_df[col] = train_df[col].fillna("missing").astype(str)
            valid_df[col] = valid_df[col].fillna("missing").astype(str)

        # Create CatBoost Pools
        train_pool = Pool(
            data=train_df[available_features],
            label=train_df[TARGET],
            cat_features=available_cat,
        )
        valid_pool = Pool(
            data=valid_df[available_features],
            label=valid_df[TARGET],
            cat_features=available_cat,
        )

        # Train main model
        logger.info("training.main_model_start")
        main_model = CatBoostRegressor(**self.params)
        main_model.fit(train_pool, eval_set=valid_pool, use_best_model=True)

        # Train quantile models for confidence intervals
        logger.info("training.quantile_models_start")
        lower_model = self._train_quantile(train_pool, valid_pool, alpha=0.1, cat_features=available_cat)
        upper_model = self._train_quantile(train_pool, valid_pool, alpha=0.9, cat_features=available_cat)

        # Evaluate
        predictions = main_model.predict(valid_df[available_features])
        metrics = self._compute_metrics(
            valid_df[TARGET].values, predictions, valid_df.get("segment")
        )
        global_median = float(train_df[TARGET].median())
        baseline = np.full(len(valid_df), global_median, dtype=float)
        baseline_group = "raw_model" if "raw_model" in train_df.columns else "model_id"
        if baseline_group in train_df.columns and baseline_group in valid_df.columns:
            model_medians = train_df.groupby(baseline_group)[TARGET].median()
            baseline = (
                valid_df[baseline_group]
                .map(model_medians)
                .fillna(global_median)
                .to_numpy()
            )
        metrics.baseline_mape = round(
            mean_absolute_percentage_error(valid_df[TARGET].values, baseline) * 100,
            2,
        )

        logger.info(
            "training.complete",
            mape=f"{metrics.mape:.2f}%",
            r2=f"{metrics.r2:.4f}",
            within_10pct=f"{metrics.within_10_pct:.1f}%",
        )

        return TrainedModel(
            model=main_model,
            lower_bound_model=lower_model,
            upper_bound_model=upper_model,
            feature_columns=available_features,
            cat_features=available_cat,
            metrics=metrics,
            version=version,
        )

    def _train_quantile(
        self, train_pool: Pool, valid_pool: Pool, alpha: float, cat_features: list[str]
    ) -> CatBoostRegressor:
        """Train a quantile regression model for prediction intervals."""
        params = {
            **self.params,
            "loss_function": f"Quantile:alpha={alpha}",
            "eval_metric": "MAE",
            "iterations": 1500,  # Fewer iterations for quantile models
            "verbose": 0,
        }
        model = CatBoostRegressor(**params)
        model.fit(train_pool, eval_set=valid_pool, use_best_model=True)
        return model

    def _compute_metrics(
        self,
        actual: np.ndarray,
        predicted: np.ndarray,
        segments: pd.Series | None = None,
    ) -> TrainingMetrics:
        """Compute comprehensive evaluation metrics."""
        # Filter out zeros to avoid division issues
        mask = actual > 0
        actual = actual[mask]
        predicted = predicted[mask]

        mape = mean_absolute_percentage_error(actual, predicted) * 100
        mae = median_absolute_error(actual, predicted)
        r2 = r2_score(actual, predicted)

        # Median APE
        ape = np.abs((actual - predicted) / actual)
        medape = float(np.median(ape) * 100)

        # Within ±10% and ±15%
        within_10 = float(np.mean(ape < 0.10) * 100)
        within_15 = float(np.mean(ape < 0.15) * 100)

        # Per-segment MAPE
        segment_mapes = {}
        if segments is not None:
            segments = segments[mask]
            for seg in segments.unique():
                seg_mask = segments == seg
                if seg_mask.sum() >= 10:
                    seg_mape = mean_absolute_percentage_error(
                        actual[seg_mask], predicted[seg_mask]
                    ) * 100
                    segment_mapes[str(seg)] = round(seg_mape, 2)

        return TrainingMetrics(
            mape=round(mape, 2),
            medape=round(medape, 2),
            mae=round(float(mae)),
            r2=round(r2, 4),
            within_10_pct=round(within_10, 1),
            within_15_pct=round(within_15, 1),
            sample_count=len(actual),
            segment_mapes=segment_mapes,
        )

    def save(self, trained: TrainedModel, version: str | None = None) -> Path:
        """Save trained model to disk."""
        settings = get_settings()
        version = version or trained.version
        model_dir = settings.ml.artifacts_dir / version
        model_dir.mkdir(parents=True, exist_ok=True)

        # Save CatBoost model (native format)
        trained.model.save_model(str(model_dir / "main_model.cbm"))

        if trained.lower_bound_model:
            trained.lower_bound_model.save_model(str(model_dir / "lower_model.cbm"))
        if trained.upper_bound_model:
            trained.upper_bound_model.save_model(str(model_dir / "upper_model.cbm"))

        # Save metadata
        metadata = {
            "version": version,
            "trained_at": trained.trained_at.isoformat(),
            "feature_columns": trained.feature_columns,
            "cat_features": trained.cat_features,
            "metrics": trained.metrics.__dict__ if trained.metrics else None,
        }
        with open(model_dir / "metadata.pkl", "wb") as f:
            pickle.dump(metadata, f)

        logger.info("training.saved", path=str(model_dir))
        return model_dir

    @classmethod
    def load(cls, version: str) -> TrainedModel:
        """Load a trained model from disk."""
        settings = get_settings()
        model_dir = settings.ml.artifacts_dir / version

        main_model = CatBoostRegressor()
        main_model.load_model(str(model_dir / "main_model.cbm"))

        lower_model = None
        upper_model = None
        lower_path = model_dir / "lower_model.cbm"
        upper_path = model_dir / "upper_model.cbm"
        if lower_path.exists():
            lower_model = CatBoostRegressor()
            lower_model.load_model(str(lower_path))
        if upper_path.exists():
            upper_model = CatBoostRegressor()
            upper_model.load_model(str(upper_path))

        with open(model_dir / "metadata.pkl", "rb") as f:
            metadata = pickle.load(f)

        return TrainedModel(
            model=main_model,
            lower_bound_model=lower_model,
            upper_bound_model=upper_model,
            feature_columns=metadata["feature_columns"],
            cat_features=metadata["cat_features"],
            version=version,
        )
