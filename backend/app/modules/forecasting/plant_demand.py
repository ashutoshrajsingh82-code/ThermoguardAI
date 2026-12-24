"""Mapping-gated multi-horizon plant thermal-demand forecasting.

Only an explicitly verified `plant_thermal_demand` field in the canonical
mapping can reach the trainer. OpenML and UCI source-specific models are not
eligible by virtue of their field names or dataset provenance.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from .engine import HORIZON_MINUTES, chronological_split, horizon_steps, regression_metrics

ROOT = Path(__file__).resolve().parents[4]
MAPPING = ROOT / "datasets" / "mappings" / "canonical_real_fields.json"
OUT = ROOT / "data" / "processed" / "forecasting" / "plant_thermal_demand"
FEATURE_NAMES = ("lag_0", "lag_1", "lag_2", "lag_3", "lag_6", "lag_12",
                 "mean_3", "mean_12", "std_12", "rate_1", "rate_3")
MIN_TRAIN_ROWS = 100


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def registered_target(mapping_path: Path = MAPPING) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """Return the single explicitly approved plant-demand field or a safe gate report."""
    mapping = _json(mapping_path)
    candidates = []
    for dataset_id, dataset in mapping.get("datasets", {}).items():
        for field in dataset.get("fields", []):
            registration = field.get("forecast_target")
            if isinstance(registration, dict) and registration.get("role") == "plant_thermal_demand":
                candidates.append((dataset_id, dataset, field, registration))
    if not candidates:
        return None, {"status": "INSUFFICIENT_VERIFIED_TARGET", "target": None,
                      "reason": "No canonical field is explicitly registered as a verified plant_thermal_demand target.",
                      "mapping_path": str(mapping_path), "registered_candidates": 0,
                      "missing_requirements": ["explicit forecast_target.role=plant_thermal_demand", "mapping owner verification and approval reference", "documented thermal/steam demand meaning and unit", "verified timestamp column, format and sampling interval", "source provenance and integrity hash", "complete, regular, duplicate-free target observations"]}
    if len(candidates) != 1:
        return None, {"status": "REJECTED_AMBIGUOUS_TARGET_MAPPING", "target": None,
                      "reason": f"Expected one verified plant demand mapping, found {len(candidates)}.", "registered_candidates": len(candidates)}
    dataset_id, dataset, field, registration = candidates[0]
    problems = []
    if registration.get("verified") is not True or not registration.get("approval_reference"):
        problems.append("forecast target requires verified=true and an approval_reference")
    if dataset.get("provenance_label") != "REAL_MEASURED":
        problems.append("target dataset provenance must be REAL_MEASURED")
    if not field.get("canonical_field") or not field.get("source_column"):
        problems.append("canonical_field and source_column are required")
    if not field.get("meaning") or not any(word in field.get("meaning", "").lower() for word in ("thermal demand", "steam demand", "heat demand")):
        problems.append("field meaning must explicitly identify thermal, steam, or heat demand")
    if not field.get("source_unit") or field.get("unit_status") not in {"verified", "source_documented"}:
        problems.append("target unit must be documented and unit_status verified or source_documented")
    timestamp = dataset.get("timestamp", {})
    if not timestamp.get("source_column") or not timestamp.get("format") or not isinstance(timestamp.get("sampling_interval_seconds"), int) or timestamp["sampling_interval_seconds"] <= 0:
        problems.append("timestamp column, exact format, and positive integer sampling interval are required")
    if not dataset.get("source_file") or not dataset.get("source_sha256"):
        problems.append("source_file and audited source_sha256 are required")
    result = {"dataset_id": dataset_id, "field": field, "dataset": dataset, "registration": registration}
    report = {"status": "REGISTERED_VERIFIED_TARGET" if not problems else "REJECTED_TARGET_MAPPING",
              "target": {"dataset_id": dataset_id, "canonical_field": field.get("canonical_field"),
                         "meaning": field.get("meaning"), "unit": field.get("source_unit"),
                         "unit_status": field.get("unit_status"), "cadence_seconds": timestamp.get("sampling_interval_seconds"),
                         "source_sha256": dataset.get("source_sha256")},
              "missing_requirements": problems, "approval_reference": registration.get("approval_reference")}
    return (result if not problems else None), report


def feature_row(values: Sequence[float], origin: int) -> list[float]:
    """Features read values no later than origin; no target/future value is read."""
    if origin < 11 or origin >= len(values):
        raise ValueError("At least 12 observations through the prediction origin are required")
    history = [float(value) for value in values[origin - 11:origin + 1]]
    recent3 = history[-3:]
    mean12 = sum(history) / 12
    variance = sum((value - mean12) ** 2 for value in history) / 12
    return [history[-1], history[-2], history[-3], history[-4], history[-7], history[0],
            sum(recent3) / 3, mean12, math.sqrt(variance), history[-1] - history[-2], history[-1] - history[-4]]


def horizon_labels(values: Sequence[float | None], cadence_seconds: int) -> dict[int, list[tuple[int, int, float]]]:
    """Build (origin, target index, label) rows at actual cadence for 15/30/60m."""
    offsets = {minutes: horizon_steps(minutes, cadence_seconds) for minutes in HORIZON_MINUTES}
    rows: dict[int, list[tuple[int, int, float]]] = {}
    for minutes, steps in offsets.items():
        horizon_rows = []
        for origin in range(11, len(values) - steps):
            target_index = origin + steps
            target = values[target_index]
            if target is not None and math.isfinite(float(target)):
                horizon_rows.append((origin, target_index, float(target)))
        rows[minutes] = horizon_rows
    return rows


def _predict_baseline(values: Sequence[float], origin: int, steps: int, kind: str,
                      seasonal_period: int | None) -> float | None:
    if kind == "persistence":
        return float(values[origin])
    if kind == "rolling_mean_12":
        return sum(float(x) for x in values[origin - 11:origin + 1]) / 12
    if kind == "seasonal_naive" and seasonal_period is not None and seasonal_period >= steps:
        index = origin + steps - seasonal_period
        return float(values[index]) if 0 <= index <= origin else None
    return None


def _metrics_allow_missing_predictions(actual: Sequence[float], predicted: Sequence[float | None]) -> dict[str, Any]:
    pairs = [(float(a), float(p)) for a, p in zip(actual, predicted) if p is not None]
    return regression_metrics([a for a, _ in pairs], [p for _, p in pairs])


def train_arrays(values: Sequence[float | None], timestamps: Sequence[str], *, cadence_seconds: int,
                 unit: str, dataset_id: str, canonical_field: str, source_sha256: str,
                 seasonal_period_samples: int | None = None, seed: int = 41) -> dict[str, Any]:
    """Fit one Random Forest per horizon with label-index chronological splits."""
    if len(values) != len(timestamps) or len(values) < 12:
        raise ValueError("Target values and timestamps must have equal length and at least 12 rows")
    if not unit.strip() or not source_sha256:
        raise ValueError("Verified target unit and source checksum are required")
    if any(value is None or not math.isfinite(float(value)) for value in values):
        raise ValueError("Target contains missing or nonfinite observations; no imputation is authorized")
    if any(timestamps[i] >= timestamps[i + 1] for i in range(len(timestamps) - 1)):
        raise ValueError("Target timestamps must be strictly increasing and duplicate-free")
    offsets = {minutes: horizon_steps(minutes, cadence_seconds) for minutes in HORIZON_MINUTES}
    n = len(values)
    split = chronological_split(n)
    y_values = [float(value) for value in values]
    try:
        from sklearn.ensemble import RandomForestRegressor
    except ImportError as exc:
        return {"status": "MODEL_DEPENDENCY_UNAVAILABLE", "reason": f"scikit-learn is required after target verification: {exc}"}

    reports: dict[str, Any] = {}
    for minutes, steps in offsets.items():
        eligible = [(origin, target, actual) for origin, target, actual in horizon_labels(y_values, cadence_seconds)[minutes]]
        partitions = {name: [(origin, target, actual) for origin, target, actual in eligible if lo <= target < hi]
                      for name, (lo, hi) in split.items()}
        train = partitions["train"]
        if len(train) < MIN_TRAIN_ROWS:
            raise ValueError(f"Only {len(train)} valid training labels at {minutes} minutes; policy minimum is {MIN_TRAIN_ROWS}.")
        x_train = [feature_row(y_values, origin) for origin, _, _ in train]
        y_train = [actual for _, _, actual in train]
        estimator = RandomForestRegressor(n_estimators=200, max_depth=14, min_samples_leaf=2,
                                          random_state=seed, n_jobs=1)
        estimator.fit(x_train, y_train)
        step_predictions: dict[str, Any] = {}
        for partition_name, rows in partitions.items():
            actual = [value for _, _, value in rows]
            ml = estimator.predict([feature_row(y_values, origin) for origin, _, _ in rows]).tolist() if rows else []
            models: dict[str, list[float]] = {"random_forest": [float(x) for x in ml]}
            for kind in ("persistence", "rolling_mean_12"):
                models[kind] = [_predict_baseline(y_values, origin, steps, kind, seasonal_period_samples) for origin, _, _ in rows]
            if seasonal_period_samples is not None and seasonal_period_samples >= steps:
                models["seasonal_naive"] = [_predict_baseline(y_values, origin, steps, "seasonal_naive", seasonal_period_samples) for origin, _, _ in rows]
            step_predictions[partition_name] = {kind: _metrics_allow_missing_predictions(actual, pred) for kind, pred in models.items()}
            if partition_name == "test":
                step_predictions[partition_name]["test_predictions"] = [
                    {"origin_timestamp": timestamps[origin], "target_timestamp": timestamps[target],
                     "origin_index": origin, "target_index": target, "actual": value,
                     "predictions": {kind: pred[i] for kind, pred in models.items()},
                     "feature_max_index": origin}
                    for i, (origin, target, value) in enumerate(rows)
                ]
        reports[str(minutes)] = {"status": "TRAINED", "horizon_minutes": minutes,
                                 "horizon_steps": steps, "sampling_interval_seconds": cadence_seconds,
                                 "dataset_id": dataset_id, "target_field": canonical_field, "unit": unit,
                                 "provenance_label": "REAL_MEASURED", "split": split,
                                 "split_target_counts": {name: len(rows) for name, rows in partitions.items()},
                                 "features": list(FEATURE_NAMES), "feature_max_index_rule": "features at origin i use target observations only through i; label index is i+h",
                                 "metrics_by_partition": step_predictions,
                                 "baseline_models": ["persistence", "rolling_mean_12"] + (["seasonal_naive"] if "seasonal_naive" in step_predictions.get("test", {}) else []),
                                 "estimator": estimator}
    return {"status": "TRAINED", "dataset_id": dataset_id, "target_field": canonical_field,
            "target_unit": unit, "provenance_label": "REAL_MEASURED", "source_sha256": source_sha256,
            "chronological_split_fractions": {"train": 0.70, "validation": 0.15, "test": 0.15},
            "missing_data_policy": "Reject target series containing missing/nonfinite observations; never impute.",
            "leakage_policy": "Horizon labels use origin+h; features use only observations through origin. Split membership is determined by label timestamp.",
            "horizons": reports}


def load_registered_series(target: dict[str, Any]) -> dict[str, Any]:
    from app.modules.data_integration.service import read_canonical_series
    dataset_id = target["dataset_id"]
    field = target["field"]["canonical_field"]
    first = read_canonical_series(dataset_id, field, offset=0, limit=1000)
    rows = list(first["records"])
    for offset in range(len(rows), first["row_count"], 1000):
        rows.extend(read_canonical_series(dataset_id, field, offset=offset, limit=1000)["records"])
    if first["missing_value_count"] or first["duplicate_timestamp_count"]:
        raise ValueError("Registered target has missing values or duplicate timestamps; training rejected without imputation.")
    cadence = first.get("sampling_interval_seconds")
    if not cadence or first.get("observed_intervals_seconds") != [float(cadence)]:
        raise ValueError("Registered target cadence is absent or irregular.")
    return {"values": [row["value"] for row in rows], "timestamps": [row["timestamp"] for row in rows],
            "cadence_seconds": cadence, "unit": first["source_unit"], "dataset_id": dataset_id,
            "canonical_field": field, "source_sha256": first["source_sha256"],
            "seasonal_period_samples": target["registration"].get("seasonal_period_samples")}


def build(output_dir: Path = OUT, mapping_path: Path = MAPPING) -> dict[str, Any]:
    target, gate = registered_target(mapping_path)
    if target is None:
        return gate
    series = load_registered_series(target)
    result = train_arrays(**series)
    if result.get("status") != "TRAINED":
        return result
    import joblib
    output_dir.mkdir(parents=True, exist_ok=True)
    horizon_summaries = {}
    for minutes, report in result["horizons"].items():
        model_dir = output_dir / f"horizon_{minutes}m"
        model_dir.mkdir(parents=True, exist_ok=True)
        estimator = report.pop("estimator")
        artifact = model_dir / "model.joblib"
        joblib.dump({"estimator": estimator, "feature_names": FEATURE_NAMES,
                     "dataset_id": result["dataset_id"], "target_field": result["target_field"],
                     "target_unit": result["target_unit"], "horizon_minutes": int(minutes),
                     "horizon_steps": report["horizon_steps"], "sampling_interval_seconds": report["sampling_interval_seconds"],
                     "source_sha256": result["source_sha256"]}, artifact, compress=3)
        report["model_artifact"] = str(artifact.relative_to(ROOT)).replace("\\", "/") if artifact.is_relative_to(ROOT) else str(artifact)
        report["model_artifact_sha256"] = _sha256(artifact)
        horizon_summaries[minutes] = report
    result["horizons"] = horizon_summaries
    result["generated_at_utc"] = datetime.now(timezone.utc).isoformat()
    (output_dir / "model_metadata.json").write_text(json.dumps({k: v for k, v in result.items() if k != "horizons"} | {"horizons": {k: {kk: vv for kk, vv in v.items() if kk != "metrics_by_partition"} for k, v in horizon_summaries.items()}}, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (output_dir / "evaluation.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(build(), indent=2, allow_nan=False))
