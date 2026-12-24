"""Reproducible, readiness-gated Phase 14 model experiments.

Real forecasting targets are kept source-specific: OpenML steam output flow and
UCI electrical energy consumption. Neither is reinterpreted as plant demand.
LBNL remains a separately reported simulated benchmark.
"""
from __future__ import annotations

import hashlib
import json
import math
import platform
from functools import lru_cache
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import IsolationForest, RandomForestClassifier, RandomForestRegressor
from sklearn.metrics import (
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
)
from sklearn.preprocessing import RobustScaler

try:
    from app.modules.data_integration.service import ROOT, read_canonical_series
except ModuleNotFoundError:
    from backend.app.modules.data_integration.service import ROOT, read_canonical_series

try:
    from xgboost import XGBClassifier
except ImportError:
    XGBClassifier = None

OUT = ROOT / "data" / "processed" / "phase14"
SEED = 14

FORECAST_FEATURES = (
    "lag_1", "lag_2", "lag_3", "lag_6", "lag_12",
    "mean_3", "mean_12", "std_12", "delta_1", "delta_3"
)

LBNL_FEATURES = (
    "BOI_SW_TEMP_1",
    "BOI_FLOW_1",
    "BOI_GAS_CSUM_1",
    "HWL_SW_TEMP",
    "HWL_DP",
    "SEC_POW",
)

LBNL_AUDIT = ROOT / "datasets" / "audits" / "lbnl_boiler.json"


class ReadinessError(ValueError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()

    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)

    return digest.hexdigest()


def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    path.write_text(
        json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _metrics(
    actual: Sequence[float],
    predicted: Sequence[float],
) -> dict[str, Any]:

    if not actual:
        return {
            "n": 0,
            "mae": None,
            "rmse": None,
            "r_squared": None,
        }

    return {
        "n": len(actual),
        "mae": float(mean_absolute_error(actual, predicted)),
        "rmse": float(math.sqrt(mean_squared_error(actual, predicted))),
        "r_squared": (
            float(r2_score(actual, predicted))
            if len(actual) > 1
            else None
        ),
    }


def validate_series_contract(
    result: dict[str, Any],
    *,
    minimum_rows: int = 1000,
) -> None:
    """Raise if provenance, target values, or temporal integrity is incomplete."""

    n = int(result.get("row_count", 0))

    if n < minimum_rows:
        raise ReadinessError(
            f"Only {n} rows; minimum {minimum_rows} required by this experiment policy."
        )

    cadence = result.get("sampling_interval_seconds")

    if (
        not cadence
        or result.get("missing_value_count")
        or result.get("duplicate_timestamp_count")
        or result.get("observed_intervals_seconds") != [float(cadence)]
    ):
        raise ReadinessError(
            "Target series has missing values, duplicate timestamps, "
            "or irregular cadence; no imputation is authorized."
        )

    if not result.get("source_sha256") or not result.get("provenance_label"):
        raise ReadinessError(
            "Source hash and provenance label are required."
        )

    if not result.get("source_unit"):
        raise ReadinessError(
            "Source target unit notation is absent."
        )


def _lag_features(
    values: Sequence[float],
    target_index: int,
) -> list[float]:
    """Features available before target_index; target itself is never read."""

    if target_index < 12:
        raise ValueError("Twelve prior observations are required")

    history = np.asarray(
        values[target_index - 12:target_index],
        dtype=float,
    )

    return [
        float(history[-1]),
        float(history[-2]),
        float(history[-3]),
        float(history[-6]),
        float(history[-12]),
        float(np.mean(history[-3:])),
        float(np.mean(history)),
        float(np.std(history, ddof=0)),
        float(history[-1] - history[-2]),
        float(history[-1] - history[-4]),
    ]


def _baseline(
    values: Sequence[float],
    target_index: int,
    kind: str,
) -> float:

    if kind == "persistence":
        return float(values[target_index - 1])

    if kind == "rolling_mean_12":
        return float(np.mean(values[target_index - 12:target_index]))

    raise ValueError(kind)
def _series_experiment(
    dataset_id: str,
    field: str,
    target_id: str,
    *,
    target_label: str,
) -> dict[str, Any]:

    result = read_canonical_series(
        dataset_id,
        field,
        offset=0,
        limit=1000,
    )

    validate_series_contract(result)

    # Fetch all remaining pages.
    records = list(result["records"])
    offset = len(records)

    while offset < result["row_count"]:
        page = read_canonical_series(
            dataset_id,
            field,
            offset=offset,
            limit=1000,
        )

        records.extend(page["records"])
        offset += len(page["records"])

    values = np.asarray(
        [row["value"] for row in records],
        dtype=float,
    )

    timestamps = [
        datetime.fromisoformat(row["timestamp"])
        for row in records
    ]

    n = len(values)
    cadence = result["sampling_interval_seconds"]

    if (
        result["missing_value_count"]
        or result["duplicate_timestamp_count"]
        or result["observed_intervals_seconds"] != [float(cadence)]
    ):
        raise ReadinessError(
            "Target series has missing values, duplicate timestamps, "
            "or irregular cadence; no imputation is authorized."
        )

    if not np.isfinite(values).all():
        raise ReadinessError(
            "Target has nonfinite readings; no replacement is authorized."
        )

    split = {
        "train_end_index": int(n * 0.70),
        "validation_end_index": int(n * 0.85),
        "test_end_index": n,
    }

    boundaries = {
        "train": [0, split["train_end_index"]],
        "validation": [
            split["train_end_index"],
            split["validation_end_index"],
        ],
        "test": [
            split["validation_end_index"],
            n,
        ],
    }

    target_indexes = {
        name: list(range(max(12, lo), hi))
        for name, (lo, hi) in boundaries.items()
    }

    train_indices = target_indexes["train"]

    if len(train_indices) < 500:
        raise ReadinessError(
            "Too few valid training rows after causal lag warmup."
        )

    x_train = np.asarray(
        [
            _lag_features(values, index)
            for index in train_indices
        ],
        dtype=np.float64,
    )

    y_train = values[train_indices]

    estimator = RandomForestRegressor(
        n_estimators=200,
        max_depth=14,
        min_samples_leaf=2,
        max_features=1.0,
        random_state=SEED,
        n_jobs=1,
    )

    estimator.fit(x_train, y_train)

    scores: dict[str, Any] = {}
    test_predictions = []

    for partition, indexes in target_indexes.items():

        x = np.asarray(
            [
                _lag_features(values, index)
                for index in indexes
            ],
            dtype=np.float64,
        )

        actual = values[indexes].tolist()

        rf_pred = (
            estimator.predict(x)
            .astype(float)
            .tolist()
        )

        persistence = [
            _baseline(values, index, "persistence")
            for index in indexes
        ]

        rolling = [
            _baseline(values, index, "rolling_mean_12")
            for index in indexes
        ]

        scores[partition] = {
            "random_forest": _metrics(actual, rf_pred),
            "persistence": _metrics(actual, persistence),
            "rolling_mean_12": _metrics(actual, rolling),

            "target_index_start": (
                indexes[0] if indexes else None
            ),

            "target_index_end_exclusive": (
                indexes[-1] + 1 if indexes else None
            ),

            "target_start_timestamp": (
                timestamps[indexes[0]].isoformat(sep=" ")
                if indexes else None
            ),

            "target_end_timestamp": (
                timestamps[indexes[-1]].isoformat(sep=" ")
                if indexes else None
            ),
        }

        if partition == "test":

            for index, actual_value, predicted_value in zip(
                indexes,
                actual,
                rf_pred,
            ):

                test_predictions.append({
                    "origin_timestamp": (
                        timestamps[index - 1].isoformat(sep=" ")
                    ),

                    "prediction_timestamp": (
                        timestamps[index].isoformat(sep=" ")
                    ),

                    "actual": actual_value,
                    "prediction": predicted_value,
                    "source_target_index": index,
                    "feature_max_target_index": index - 1,
                })

    model_dir = OUT / target_id
    model_dir.mkdir(parents=True, exist_ok=True)

    model_path = model_dir / "model.joblib"

    joblib.dump(
        {
            "estimator": estimator,
            "feature_names": FORECAST_FEATURES,
            "target_field": field,
            "dataset_id": dataset_id,
            "target_unit": result["source_unit"],
            "sampling_interval_seconds": cadence,
            "source_sha256": result["source_sha256"],
            "seed": SEED,
        },
        model_path,
        compress=3,
    )

    model_hash = _sha256(model_path)

    metadata = {
        "experiment_id": target_id,
        "status": "TRAINED",
        "model_type": "RandomForestRegressor",
        "model_version": model_hash[:16],

        "model_artifact": str(
            model_path.relative_to(ROOT)
        ).replace("\\", "/"),

        "model_artifact_sha256": model_hash,
        "dataset_id": dataset_id,
        "source_file": result["source_path"],
        "source_sha256": result["source_sha256"],
        "provenance_label": "REAL_MEASURED",
        "target_field": field,
        "target_meaning": target_label,
        "target_unit": result["source_unit"],
        "unit_status": result["unit_status"],
        "sampling_interval_seconds": cadence,
        "timezone": result["timezone"],
        "forecast_horizon_steps": 1,
        "forecast_horizon_minutes": cadence / 60.0,
        "features": list(FORECAST_FEATURES),

        "feature_policy": (
            "Target lags and statistics from strictly prior "
            "12 samples only; no calendar/exogenous feature."
        ),

        "rows": n,
        "missing_values": result["missing_value_count"],

        "split": {
            **boundaries,

            "timestamps": {
                name: [
                    timestamps[lo].isoformat(sep=" "),
                    timestamps[hi - 1].isoformat(sep=" "),
                ]
                for name, (lo, hi) in boundaries.items()
            },
        },

        "random_seed": SEED,

        "configuration": {
            "n_estimators": 200,
            "max_depth": 14,
            "min_samples_leaf": 2,
            "max_features": 1.0,
            "n_jobs": 1,
        },

        "dependencies": {
            "python": platform.python_version(),
            "scikit_learn": sklearn.__version__,
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "joblib": joblib.__version__,
        },

        "training_timestamp_utc": (
            datetime.now(timezone.utc).isoformat()
        ),

        "limitations": [
            "One-step historical source-series prediction only; "
            "not plant demand forecasting.",

            "No unit conversion; source unit notation is returned unchanged.",

            "Source time is naive; no timezone is assigned.",
        ],
    }

    report = {
        "experiment_id": target_id,
        "status": "TRAINED",
        "target": target_label,
        "target_field": field,
        "target_unit": result["source_unit"],
        "provenance_label": "REAL_MEASURED",
        "source_sha256": result["source_sha256"],
        "rows": n,
        "sampling_interval_seconds": cadence,
        "split": metadata["split"],
        "features": list(FORECAST_FEATURES),
        "metrics_by_partition": scores,
        "test_predictions": test_predictions,

        "baseline_comparison": {
            "test_random_forest_mae": (
                scores["test"]["random_forest"]["mae"]
            ),

            "test_persistence_mae": (
                scores["test"]["persistence"]["mae"]
            ),

            "test_rolling_mean_12_mae": (
                scores["test"]["rolling_mean_12"]["mae"]
            ),
        },

        "model": metadata,
        "limitations": metadata["limitations"],
    }

    _write(model_dir / "metadata.json", metadata)
    _write(model_dir / "evaluation.json", report)

    _write(
        model_dir / "test_predictions.json",
        {
            "status": "TRAINED",
            "predictions": test_predictions,
            "dataset_id": dataset_id,
            "field": field,
            "unit": result["source_unit"],
            "provenance_label": "REAL_MEASURED",
        },
    )

    return report
def _lbnl_files() -> list[tuple[str, Path, str]]:
    audit = _json(LBNL_AUDIT)
    rows = []

    for item in audit.get("files", []):
        relative = item.get("path", "")
        path = ROOT / relative

        if (
            path.suffix.lower() != ".csv"
            or not path.is_file()
            or "extracted/" not in relative.replace("\\", "/")
        ):
            continue

        if path.name == "DATASET_INFO.md":
            continue

        expected = item.get("sha256")

        if expected and _sha256(path) != expected:
            raise ReadinessError(
                f"LBNL source checksum mismatch: {relative}"
            )

        rows.append((
            path.name,
            path,
            expected or _sha256(path),
        ))

    return sorted(
        rows,
        key=lambda item: (
            item[0] != "BoilerPlant.csv",
            item[0],
        ),
    )


def _sample_lbnl(
    path: Path,
    *,
    stride: int = 60,
) -> tuple[list[str], np.ndarray]:

    points: list[list[float]] = []
    names: list[str] | None = None
    seen = 0

    for chunk in pd.read_csv(
        path,
        usecols=lambda name: (
            name == "Datetime" or name in LBNL_FEATURES
        ),
        chunksize=50_000,
    ):

        if names is None:
            names = [
                name
                for name in chunk.columns
                if name != "Datetime"
            ]

            if set(names) != set(LBNL_FEATURES):
                raise ReadinessError(
                    f"Required documented LBNL points are missing "
                    f"from {path.name}."
                )

            names = list(LBNL_FEATURES)

        positions = [
            i
            for i in range(len(chunk))
            if (seen + i) % stride == 0
        ]

        if positions:
            subset = (
                chunk.iloc[positions][names]
                .to_numpy(dtype=np.float64)
            )

            if not np.isfinite(subset).all():
                raise ReadinessError(
                    f"Nonfinite LBNL values found in {path.name}."
                )

            points.extend(subset.tolist())

        seen += len(chunk)

    if not points:
        raise ReadinessError(
            f"No sampled LBNL observations found in {path.name}."
        )

    return names or list(LBNL_FEATURES), np.asarray(
        points,
        dtype=np.float64,
    )


def _lbnl_benchmark() -> dict[str, Any]:
    paths = _lbnl_files()

    normal = next(
        (
            item
            for item in paths
            if item[0] == "BoilerPlant.csv"
        ),
        None,
    )

    faulted = [
        item
        for item in paths
        if item[0] != "BoilerPlant.csv"
    ]

    if normal is None or len(faulted) != 16:
        raise ReadinessError(
            f"Expected one normal and 16 documented simulated "
            f"scenarios; found {len(paths)} files."
        )

    feature_names, normal_values = _sample_lbnl(normal[1])
    n = len(normal_values)

    if n < 100:
        raise ReadinessError(
            "Insufficient normal LBNL observations."
        )

    train_end = int(n * 0.70)
    validation_end = int(n * 0.85)

    if train_end == 0 or validation_end <= train_end:
        raise ReadinessError(
            "Insufficient normal observations for splitting."
        )

    scaler = RobustScaler(
        quantile_range=(25.0, 75.0)
    )

    x_train = scaler.fit_transform(
        normal_values[:train_end]
    )

    model = IsolationForest(
        n_estimators=200,
        max_samples=min(512, train_end),
        contamination="auto",
        random_state=SEED,
        n_jobs=1,
    )

    model.fit(x_train)

    validation_scores = model.decision_function(
        scaler.transform(
            normal_values[train_end:validation_end]
        )
    )

    threshold = float(
        np.quantile(validation_scores, 0.01)
    )

    normal_test = normal_values[validation_end:]

    normal_scores = model.decision_function(
        scaler.transform(normal_test)
    )

    y_true = [0] * len(normal_scores)
    y_score = [
        -float(value)
        for value in normal_scores
    ]

    scenario_reports = []
    sampled_faults: dict[str, np.ndarray] = {}

    for name, path, digest in faulted:

        _, values = _sample_lbnl(path)
        sampled_faults[name] = values

        scores = model.decision_function(
            scaler.transform(values)
        )

        y_true.extend([1] * len(scores))
        y_score.extend([
            -float(value)
            for value in scores
        ])

        predicted_count = int(
            np.sum(scores < threshold)
        )

        scenario_reports.append({
            "source_file": name,
            "source_sha256": digest,
            "sampled_rows": len(values),
            "label": "SIMULATED_FAULT_SCENARIO",
            "detected_candidate_rows": predicted_count,
            "detection_fraction": (
                float(predicted_count / len(values))
                if len(values)
                else None
            ),
        })

    y_pred = [
        int(score > -threshold)
        for score in y_score
    ]

    metrics = {
        "n": len(y_true),

        "positive_scenario": (
            "source-documented simulated fault file"
        ),

        "negative_scenario": (
            "source-documented fault-free BoilerPlant.csv, "
            "held-out final 15%"
        ),

        "precision": float(
            precision_score(
                y_true,
                y_pred,
                zero_division=0,
            )
        ),

        "recall": float(
            recall_score(
                y_true,
                y_pred,
                zero_division=0,
            )
        ),

        "f1": float(
            f1_score(
                y_true,
                y_pred,
                zero_division=0,
            )
        ),

        "roc_auc": float(
            roc_auc_score(y_true, y_score)
        ),

        "confusion_matrix": {
            "true_negative": int(
                sum(
                    t == 0 and p == 0
                    for t, p in zip(y_true, y_pred)
                )
            ),

            "false_positive": int(
                sum(
                    t == 0 and p == 1
                    for t, p in zip(y_true, y_pred)
                )
            ),

            "false_negative": int(
                sum(
                    t == 1 and p == 0
                    for t, p in zip(y_true, y_pred)
                )
            ),

            "true_positive": int(
                sum(
                    t == 1 and p == 1
                    for t, p in zip(y_true, y_pred)
                )
            ),
        },
    }

    target = OUT / "lbnl_simulated_fault_detection"
    target.mkdir(parents=True, exist_ok=True)

    artifact = target / "model.joblib"

    joblib.dump(
        {
            "model": model,
            "scaler": scaler,
            "feature_names": feature_names,
            "score_threshold": threshold,
            "seed": SEED,
        },
        artifact,
        compress=3,
    )

    metadata = {
        "experiment_id": "lbnl_simulated_fault_detection",
        "status": "TRAINED_SIMULATED_BENCHMARK",
        "model_type": "RobustScaler+IsolationForest",

        "model_version": _sha256(artifact)[:16],

        "model_artifact": str(
            artifact.relative_to(ROOT)
        ).replace("\\", "/"),

        "model_artifact_sha256": _sha256(artifact),
        "dataset_id": "lbnl_boiler",
        "provenance_label": "SIMULATED_BENCHMARK",

        "source_files": [
            {
                "name": name,
                "sha256": digest,
            }
            for name, _, digest in paths
        ],

        "feature_names": feature_names,
        "sampling_stride_rows": 60,
        "normal_rows_sampled": n,

        "normal_split": {
            "train": [0, train_end],
            "validation": [train_end, validation_end],
            "test": [validation_end, n],
        },

        "threshold": threshold,

        "threshold_policy": (
            "1st percentile of held-out normal validation "
            "decision scores; no fault rows used for fitting "
            "or threshold selection."
        ),

        "random_seed": SEED,

        "training_timestamp_utc": (
            datetime.now(timezone.utc).isoformat()
        ),

        "dependencies": {
            "python": platform.python_version(),
            "scikit_learn": sklearn.__version__,
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "joblib": joblib.__version__,
        },

        "limitations": [
            "SIMULATED_BENCHMARK only; EnergyPlus–Modelica "
            "building hot-water plant, not industrial steam.",

            "Fault labels are scenario/file labels from the "
            "source inventory, not measured fault ground truth.",

            "Hourly subsampling evaluates scenario detection, "
            "not minute-level event timing or field performance.",
        ],
    }

    report = {
        "experiment_id": metadata["experiment_id"],
        "status": metadata["status"],
        "provenance_label": metadata["provenance_label"],
        "features": feature_names,
        "sampling_stride_rows": 60,
        "metrics": metrics,
        "scenario_detection": scenario_reports,
        "normal_test_sampled_rows": len(normal_scores),
        "threshold": threshold,
        "model": metadata,
        "limitations": metadata["limitations"],
    }

    _write(target / "metadata.json", metadata)
    _write(target / "evaluation.json", report)

    report["supervised_scenario_classifier"] = (
        _lbnl_supervised_classifier(
            normal_values,
            sampled_faults,
            paths,
            feature_names,
        )
    )

    report["xgboost_scenario_classifier"] = (
        _lbnl_xgboost_classifier(
            normal_values,
            sampled_faults,
            paths,
            feature_names,
        )
    )

    _write(target / "evaluation.json", report)

    return report
def _score_binary_partition(
    model: Any,
    normal: np.ndarray,
    fault_values: dict[str, np.ndarray],
    scenario_names: set[str],
) -> dict[str, Any]:

    parts = [normal]
    labels = [np.zeros(len(normal), dtype=np.int8)]

    for name in sorted(scenario_names):
        if name not in fault_values:
            raise ReadinessError(
                f"Missing required held-out scenario: {name}"
            )

        rows = fault_values[name]
        parts.append(rows)
        labels.append(np.ones(len(rows), dtype=np.int8))

    x = np.vstack(parts)
    y_true = np.concatenate(labels)

    predictions = model.predict(x)
    probabilities = model.predict_proba(x)[:, 1]

    return {
        "n": int(len(y_true)),
        "fault_scenario_files": sorted(scenario_names),

        "precision": float(
            precision_score(
                y_true, predictions, zero_division=0
            )
        ),

        "recall": float(
            recall_score(
                y_true, predictions, zero_division=0
            )
        ),

        "f1": float(
            f1_score(
                y_true, predictions, zero_division=0
            )
        ),

        "roc_auc": float(
            roc_auc_score(y_true, probabilities)
        ),

        "confusion_matrix": {
            "true_negative": int(
                np.sum((y_true == 0) & (predictions == 0))
            ),
            "false_positive": int(
                np.sum((y_true == 0) & (predictions == 1))
            ),
            "false_negative": int(
                np.sum((y_true == 1) & (predictions == 0))
            ),
            "true_positive": int(
                np.sum((y_true == 1) & (predictions == 1))
            ),
        },
    }


def _lbnl_training_partitions(
    normal_values: np.ndarray,
    fault_values: dict[str, np.ndarray],
) -> tuple[
    np.ndarray,
    np.ndarray,
    int,
    int,
    set[str],
    set[str],
]:

    validation_files = {
        "BoilerPlant_boiler_bias_4.csv",
        "BoilerPlant_hot_water_pressure_bias_20.csv",
        "BoilerPlant_hot_water_temp_bias_4.csv",
    }

    test_files = {
        "BoilerPlant_boiler_foul_095.csv",
        "BoilerPlant_boiler_PI.csv",
    }

    missing = (
        validation_files | test_files
    ) - set(fault_values)

    if missing:
        raise ReadinessError(
            f"Required held-out scenarios are missing: {sorted(missing)}"
        )

    normal_train_end = int(len(normal_values) * 0.70)
    normal_validation_end = int(len(normal_values) * 0.85)

    if normal_train_end == 0 or normal_validation_end <= normal_train_end:
        raise ReadinessError(
            "Insufficient normal observations for classifier splitting."
        )

    train_x = [normal_values[:normal_train_end]]
    train_y = [
        np.zeros(normal_train_end, dtype=np.int8)
    ]

    for name, values in fault_values.items():

        if name in validation_files or name in test_files:
            continue

        if len(values) == 0:
            continue

        # Limit each training scenario to at most 600 rows.
        keep = np.linspace(
            0,
            len(values) - 1,
            min(600, len(values)),
            dtype=int,
        )

        sample = values[keep]

        train_x.append(sample)
        train_y.append(
            np.ones(len(sample), dtype=np.int8)
        )

    x_train = np.vstack(train_x)
    y_train = np.concatenate(train_y)

    if len(np.unique(y_train)) != 2:
        raise ReadinessError(
            "Both normal and fault examples are required for training."
        )

    return (
        x_train,
        y_train,
        normal_train_end,
        normal_validation_end,
        validation_files,
        test_files,
    )


def _lbnl_supervised_classifier(
    normal_values: np.ndarray,
    fault_values: dict[str, np.ndarray],
    paths: list[tuple[str, Path, str]],
    feature_names: list[str],
) -> dict[str, Any]:

    (
        x_train,
        y_train,
        normal_train_end,
        normal_validation_end,
        validation_files,
        test_files,
    ) = _lbnl_training_partitions(
        normal_values,
        fault_values,
    )

    classifier = RandomForestClassifier(
        n_estimators=200,
        max_depth=12,
        min_samples_leaf=4,
        max_features=1.0,
        class_weight="balanced",
        random_state=SEED,
        n_jobs=1,
    )

    classifier.fit(x_train, y_train)

    validation = _score_binary_partition(
        classifier,
        normal_values[
            normal_train_end:normal_validation_end
        ],
        fault_values,
        validation_files,
    )

    test = _score_binary_partition(
        classifier,
        normal_values[normal_validation_end:],
        fault_values,
        test_files,
    )

    artifact_dir = OUT / "lbnl_simulated_fault_classifier"
    artifact_dir.mkdir(parents=True, exist_ok=True)

    artifact = artifact_dir / "model.joblib"

    joblib.dump(
        {
            "model": classifier,
            "feature_names": feature_names,
            "seed": SEED,
        },
        artifact,
        compress=3,
    )

    path_by_name = {
        name: digest
        for name, _, digest in paths
    }

    metadata = {
        "experiment_id": "lbnl_simulated_fault_classifier",
        "status": "TRAINED_SIMULATED_BENCHMARK",
        "model_type": "RandomForestClassifier",

        "model_artifact": str(
            artifact.relative_to(ROOT)
        ).replace("\\", "/"),

        "model_artifact_sha256": _sha256(artifact),
        "model_version": _sha256(artifact)[:16],

        "dataset_id": "lbnl_boiler",
        "provenance_label": "SIMULATED_BENCHMARK",
        "feature_names": feature_names,

        "label_definition": (
            "Fault-free BoilerPlant.csv=0; "
            "documented simulated fault scenario CSV=1."
        ),

        "group_split": {
            "train_fault_files": sorted(
                set(fault_values) - validation_files - test_files
            ),
            "validation_fault_files": sorted(validation_files),
            "test_fault_files": sorted(test_files),
            "normal_time_split": [
                "first 70% train",
                "next 15% validation",
                "last 15% test",
            ],
        },

        "source_sha256_by_fault_file": path_by_name,
        "sampling_stride_rows": 60,

        "configuration": {
            "n_estimators": 200,
            "max_depth": 12,
            "min_samples_leaf": 4,
            "class_weight": "balanced",
            "random_state": SEED,
            "n_jobs": 1,
        },

        "dependencies": {
            "python": platform.python_version(),
            "scikit_learn": sklearn.__version__,
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "joblib": joblib.__version__,
        },

        "training_timestamp_utc": (
            datetime.now(timezone.utc).isoformat()
        ),

        "limitations": [
            "SIMULATED_BENCHMARK only; EnergyPlus-Modelica "
            "hot-water plant, not industrial steam.",
            "File-level scenario labels are simulated labels, "
            "not real fault ground truth.",
            "Validation and test fault files are excluded "
            "as whole groups from fitting.",
            "Only two held-out test fault files; results do "
            "not establish generalisation to real plants.",
        ],
    }

    _write(artifact_dir / "metadata.json", metadata)

    report = {
        "experiment_id": "lbnl_simulated_fault_classifier",
        "status": "TRAINED_SIMULATED_BENCHMARK",
        "model": metadata,
        "metrics_by_partition": {
            "validation": validation,
            "test": test,
        },
    }

    _write(artifact_dir / "evaluation.json", report)

    return report


def _lbnl_xgboost_classifier(
    normal_values: np.ndarray,
    fault_values: dict[str, np.ndarray],
    paths: list[tuple[str, Path, str]],
    feature_names: list[str],
) -> dict[str, Any]:

    if XGBClassifier is None:
        return {
            "status": "BLOCKED_DEPENDENCY_MISSING",
            "model_type": "XGBClassifier",
            "reason": (
                "Install xgboost in the project virtual environment."
            ),
        }

    (
        x_train,
        y_train,
        normal_train_end,
        normal_validation_end,
        validation_files,
        test_files,
    ) = _lbnl_training_partitions(
        normal_values,
        fault_values,
    )

    model = XGBClassifier(
        n_estimators=300,
        max_depth=5,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        objective="binary:logistic",
        eval_metric="logloss",
        scale_pos_weight=(
            float(np.sum(y_train == 0))
            / max(1, int(np.sum(y_train == 1)))
        ),
        random_state=SEED,
        n_jobs=1,
        tree_method="hist",
    )

    model.fit(x_train, y_train)

    validation = _score_binary_partition(
        model,
        normal_values[
            normal_train_end:normal_validation_end
        ],
        fault_values,
        validation_files,
    )

    test = _score_binary_partition(
        model,
        normal_values[normal_validation_end:],
        fault_values,
        test_files,
    )

    artifact_dir = OUT / "lbnl_xgboost_fault_classifier"
    artifact_dir.mkdir(parents=True, exist_ok=True)

    artifact = artifact_dir / "model.joblib"

    joblib.dump(
        {
            "model": model,
            "feature_names": feature_names,
            "seed": SEED,
        },
        artifact,
        compress=3,
    )

    metadata = {
        "experiment_id": "lbnl_xgboost_fault_classifier",
        "status": "TRAINED_SIMULATED_BENCHMARK",
        "model_type": "XGBClassifier",

        "model_version": _sha256(artifact)[:16],

        "model_artifact": str(
            artifact.relative_to(ROOT)
        ).replace("\\", "/"),

        "model_artifact_sha256": _sha256(artifact),
        "dataset_id": "lbnl_boiler",
        "provenance_label": "SIMULATED_BENCHMARK",
        "feature_names": feature_names,

        "label_definition": (
            "Normal BoilerPlant.csv=0; "
            "documented simulated fault scenario CSV=1."
        ),

        "group_split": {
            "validation_fault_files": sorted(validation_files),
            "test_fault_files": sorted(test_files),
            "normal_time_split": (
                "First 70% train, next 15% validation, "
                "last 15% test."
            ),
        },

        "training_timestamp_utc": (
            datetime.now(timezone.utc).isoformat()
        ),

        "limitations": [
            "Simulated EnergyPlus-Modelica benchmark only.",
            "Not real industrial fault ground truth.",
            "Only documented held-out scenarios are evaluated.",
            "Does not establish real-plant generalisation.",
        ],
    }

    _write(artifact_dir / "metadata.json", metadata)

    report = {
        "experiment_id": "lbnl_xgboost_fault_classifier",
        "status": "TRAINED_SIMULATED_BENCHMARK",
        "model": metadata,
        "metrics_by_partition": {
            "validation": validation,
            "test": test,
        },
    }

    _write(artifact_dir / "evaluation.json", report)

    return report
def build() -> dict[str, Any]:
    """Run only experiments whose explicit source readiness gates pass."""
    OUT.mkdir(parents=True, exist_ok=True)
    experiments: dict[str, Any] = {}

    for dataset_id, field, experiment_id, meaning in (
        (
            "openml_41170",
            "steam_output_flow",
            "openml_steam_output_flow_1step",
            "OpenML source-described boiler steam-output flow; not plant demand",
        ),
        (
            "uci_steel",
            "electricity_energy_consumption",
            "uci_electricity_usage_1step",
            "UCI steel-facility electricity consumption; not thermal demand",
        ),
    ):
        try:
            experiments[experiment_id] = _series_experiment(
                dataset_id,
                field,
                experiment_id,
                target_label=meaning,
            )
        except (ReadinessError, OSError, ValueError) as exc:
            experiments[experiment_id] = {
                "experiment_id": experiment_id,
                "status": "INSUFFICIENT_DATA",
                "reason": str(exc),
            }

    # Scientific Data source headers are not yet authoritatively
    # aligned with the publication tag dictionary.
    experiments["scidata_multichannel_isolation_forest"] = {
        "experiment_id": "scidata_multichannel_isolation_forest",
        "status": "INSUFFICIENT_DATA",
        "provenance_label": "REAL_MEASURED",
        "trained": False,
        "reason": (
            "Exact source tag-to-CSV-header alignment remains unresolved. "
            "No Phase 14 ML model is trained on unidentified channels."
        ),
        "classification_metrics": None,
        "available_variants": ["completed", "uncompleted"],
        "variant_policy": (
            "Variants remain separate; no imputed/completed variant "
            "is used as ground truth for the uncompleted file."
        ),
    }

    try:
        experiments["lbnl_simulated_fault_detection"] = (
            _lbnl_benchmark()
        )
    except (ReadinessError, OSError, ValueError) as exc:
        experiments["lbnl_simulated_fault_detection"] = {
            "experiment_id": "lbnl_simulated_fault_detection",
            "status": "INSUFFICIENT_DATA",
            "reason": str(exc),
        }

    lbnl_result = experiments[
        "lbnl_simulated_fault_detection"
    ]

    classifier = lbnl_result.get(
        "supervised_scenario_classifier"
    )

    experiments["lbnl_simulated_fault_classifier"] = (
        classifier
        or {
            "experiment_id": "lbnl_simulated_fault_classifier",
            "status": "INSUFFICIENT_DATA",
            "reason": lbnl_result.get(
                "reason",
                "Documented scenario labels are unavailable.",
            ),
        }
    )

    xgboost_result = lbnl_result.get(
        "xgboost_scenario_classifier"
    )

    experiments["lbnl_xgboost_fault_classifier"] = (
        xgboost_result
        or {
            "experiment_id": "lbnl_xgboost_fault_classifier",
            "status": "INSUFFICIENT_DATA",
            "reason": lbnl_result.get(
                "reason",
                "LBNL benchmark data is unavailable.",
            ),
        }
    )

    experiments["steam_trap_fault_classification"] = {
        "experiment_id": "steam_trap_fault_classification",
        "status": "INSUFFICIENT_DATA",
        "trained": False,
        "reason": (
            "No locally available dataset has documented "
            "steam-trap measurements, trap identifiers and "
            "verified fault labels."
        ),
        "classification_metrics": None,
    }

    compact_experiments = {}

    for key, value in experiments.items():
        compact = dict(value)
        compact.pop("test_predictions", None)
        compact_experiments[key] = compact

    capability_matrix = {
        "version": 1,
        "models": [
            {
                "model_id": "openml_steam_output_flow_1step",
                "status": experiments.get(
                    "openml_steam_output_flow_1step", {}
                ).get("status", "INSUFFICIENT_DATA"),
                "target": "OpenML boiler steam-output flow",
                "provenance_label": "REAL_MEASURED",
                "inference_available": True,
                "boundary": (
                    "Source-specific boiler output; "
                    "not plant thermal demand."
                ),
            },
            {
                "model_id": "uci_electricity_usage_1step",
                "status": experiments.get(
                    "uci_electricity_usage_1step", {}
                ).get("status", "INSUFFICIENT_DATA"),
                "target": "UCI Usage_kWh electricity consumption",
                "provenance_label": "REAL_MEASURED",
                "inference_available": True,
                "boundary": (
                    "Electrical energy only; "
                    "not steam or thermal demand."
                ),
            },
            {
                "model_id": "scidata_multichannel_isolation_forest",
                "status": "INSUFFICIENT_DATA",
                "target": None,
                "provenance_label": "REAL_MEASURED",
                "inference_available": False,
                "boundary": (
                    "Exact source tag-to-header alignment "
                    "remains unresolved."
                ),
            },
            {
                "model_id": "lbnl_simulated_fault_detection",
                "status": lbnl_result.get(
                    "status", "INSUFFICIENT_DATA"
                ),
                "target": "IsolationForest scenario anomaly score",
                "provenance_label": "SIMULATED_BENCHMARK",
                "inference_available": False,
                "evaluation_status": (
                    "UNSUITABLE_ON_HELD_OUT_BENCHMARK"
                    if lbnl_result.get(
                        "metrics", {}
                    ).get("roc_auc", 0) < 0.5
                    else "EVALUATED"
                ),
                "boundary": (
                    "Simulated hot-water benchmark only; "
                    "not an operational candidate."
                ),
            },
            {
                "model_id": "lbnl_simulated_fault_classifier",
                "status": classifier.get(
                    "status", "INSUFFICIENT_DATA"
                ) if classifier else "INSUFFICIENT_DATA",
                "target": "Documented LBNL simulated fault scenario flag",
                "provenance_label": "SIMULATED_BENCHMARK",
                "inference_available": True,
                "boundary": (
                    "Only held-out LBNL simulated cases; "
                    "not real-plant validation."
                ),
            },
            {
                "model_id": "lbnl_xgboost_fault_classifier",
                "status": xgboost_result.get(
                    "status", "INSUFFICIENT_DATA"
                ) if xgboost_result else "INSUFFICIENT_DATA",
                "target": "Documented LBNL simulated fault scenario flag",
                "provenance_label": "SIMULATED_BENCHMARK",
                "inference_available": False,
                "boundary": (
                    "Experimental XGBoost benchmark only; "
                    "not connected to SteamGuard or validated on real plants."
                ),
            },
            {
                "model_id": "steam_trap_fault_classification",
                "status": "INSUFFICIENT_DATA",
                "target": None,
                "provenance_label": None,
                "inference_available": False,
                "boundary": (
                    "No documented trap measurements, "
                    "identifiers or verified fault labels."
                ),
            },
        ],
    }

    xgboost_version = (
        getattr(__import__("xgboost"), "__version__", None)
        if XGBClassifier is not None
        else None
    )

    summary = {
        "phase": 14,
        "generated_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "status": "COMPLETED_WITH_GATED_EXPERIMENTS",
        "experiments": compact_experiments,
        "capability_matrix": capability_matrix,
        "dependency_availability": {
            "scikit_learn": sklearn.__version__,
            "xgboost": xgboost_version,
        },
        "model_claim_policy": (
            "Real source-series forecasts are reported only for "
            "their named source targets. LBNL metrics are simulated "
            "benchmark results. No result is plant demand, steam-loss, "
            "or real industrial fault validation."
        ),
        "raw_datasets_modified": False,
        "phase4_to_phase13_outputs_modified": False,
    }

    _write(
        OUT / "model_readiness_and_results.json",
        summary,
    )

    _write(
        OUT / "model_capability_matrix.json",
        capability_matrix,
    )

    return summary


def predict_next(model_id: str) -> dict[str, Any]:
    allowed = {
        "openml_steam_output_flow_1step": (
            "openml_41170",
            "steam_output_flow",
        ),
        "uci_electricity_usage_1step": (
            "uci_steel",
            "electricity_energy_consumption",
        ),
    }

    if model_id not in allowed:
        raise KeyError(model_id)

    dataset_id, field = allowed[model_id]

    metadata_path = OUT / model_id / "metadata.json"
    artifact_path = OUT / model_id / "model.joblib"

    if not metadata_path.is_file() or not artifact_path.is_file():
        raise FileNotFoundError(
            f"Trained model is unavailable: {model_id}"
        )

    metadata = _json(metadata_path)
    expected_hash = metadata.get("model_artifact_sha256")

    artifact_stat = artifact_path.stat()
    row_count = int(metadata["rows"])

    result = read_canonical_series(
        dataset_id,
        field,
        offset=row_count - 12,
        limit=12,
    )

    tail = result["records"]

    if len(tail) != 12 or any(
        row["missing"] or row["value"] is None
        for row in tail
    ):
        raise ReadinessError(
            "Twelve finite source observations are required for inference."
        )

    interval = int(metadata["sampling_interval_seconds"])

    times = [
        datetime.fromisoformat(row["timestamp"])
        for row in tail
    ]

    if any(
        (times[i] - times[i - 1]).total_seconds() != interval
        for i in range(1, len(times))
    ):
        raise ReadinessError(
            "Latest source observations are not cadence-contiguous."
        )

    estimator_bundle = _load_verified_artifact(
        str(artifact_path),
        expected_hash or "",
        artifact_stat.st_size,
        artifact_stat.st_mtime_ns,
    )

    features = _lag_features(
        [row["value"] for row in tail],
        12,
    )

    prediction = float(
        estimator_bundle["estimator"].predict(
            np.asarray([features], dtype=np.float64)
        )[0]
    )

    return {
        "status": "MODEL_PREDICTION_AVAILABLE",
        "model_id": model_id,
        "model_version": metadata["model_version"],
        "prediction": prediction,
        "target_field": field,
        "target_meaning": metadata["target_meaning"],
        "unit": metadata["target_unit"],
        "provenance_label": "REAL_MEASURED",
        "input_source_sha256": result["source_sha256"],
        "origin_timestamp": times[-1].isoformat(sep=" "),
        "prediction_timestamp": (
            times[-1] + timedelta(seconds=interval)
        ).isoformat(sep=" "),
        "sampling_interval_seconds": interval,
        "limitations": [
            "One-step continuation from the last stored historical "
            "source record; not live monitoring.",
            "Source-specific prediction only; this does not estimate "
            "plant demand.",
            "Naive source time is preserved without timezone localization.",
        ],
    }


def score_lbnl(values: dict[str, float]) -> dict[str, Any]:
    model_id = "lbnl_simulated_fault_classifier"

    artifact = OUT / model_id / "model.joblib"
    metadata_path = OUT / model_id / "metadata.json"

    if not artifact.is_file() or not metadata_path.is_file():
        raise FileNotFoundError(
            "Trained LBNL simulated benchmark model is unavailable."
        )

    metadata = _json(metadata_path)

    if set(values) != set(metadata["feature_names"]):
        raise ValueError(
            "values must contain exactly these documented points: "
            f"{metadata['feature_names']}"
        )

    vector = np.asarray(
        [[float(values[name]) for name in metadata["feature_names"]]],
        dtype=np.float64,
    )

    if not np.isfinite(vector).all():
        raise ValueError(
            "All documented point values must be finite."
        )

    artifact_stat = artifact.stat()

    bundle = _load_verified_artifact(
        str(artifact),
        metadata.get("model_artifact_sha256", ""),
        artifact_stat.st_size,
        artifact_stat.st_mtime_ns,
    )

    probability = float(
        bundle["model"].predict_proba(vector)[0, 1]
    )

    return {
        "status": "SIMULATED_BENCHMARK_CANDIDATE",
        "fault_scenario_candidate": bool(probability >= 0.5),
        "fault_scenario_probability": probability,
        "decision_threshold": 0.5,
        "model_version": metadata["model_version"],
        "provenance_label": "SIMULATED_BENCHMARK",
        "feature_names": metadata["feature_names"],
        "limitations": metadata["limitations"],
    }


@lru_cache(maxsize=2)
def _load_verified_artifact(
    path_text: str,
    expected_hash: str,
    size_bytes: int,
    modified_ns: int,
) -> dict[str, Any]:
    """Load an immutable model once per file fingerprint and expected version."""
    del size_bytes, modified_ns

    path = Path(path_text)

    if _sha256(path) != expected_hash:
        raise ReadinessError(
            "Model artifact checksum does not match its metadata."
        )

    return joblib.load(path)