"""Dependency-free causal forecasting baselines and evaluation helpers.

Index i is the prediction origin; all predictors read observations at indices <= i.
The target is evaluated at i + horizon_steps.
"""
from __future__ import annotations

import math
from typing import Iterable, Sequence

HORIZON_MINUTES = (15, 30, 60)


def horizon_steps(minutes: int, sampling_interval_seconds: int) -> int:
    if minutes not in HORIZON_MINUTES:
        raise ValueError(f"Supported horizons are {HORIZON_MINUTES} minutes")
    if sampling_interval_seconds <= 0:
        raise ValueError("sampling_interval_seconds must be positive")
    seconds = minutes * 60
    if seconds % sampling_interval_seconds:
        raise ValueError("Forecast horizon is not an integer number of samples at this cadence")
    return seconds // sampling_interval_seconds


def chronological_split(n: int, train_fraction: float = 0.70, validation_fraction: float = 0.15) -> dict[str, tuple[int, int]]:
    if n < 0 or not 0 < train_fraction < 1 or not 0 < validation_fraction < 1 or train_fraction + validation_fraction >= 1:
        raise ValueError("Invalid row count or chronological split fractions")
    train_end = int(n * train_fraction)
    validation_end = train_end + int(n * validation_fraction)
    return {"train": (0, train_end), "validation": (train_end, validation_end), "test": (validation_end, n)}


def _finite(value: float | int | None) -> float | None:
    if value is None:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def lag_features(values: Sequence[float | None], origin: int, *, lags: Iterable[int] = (1, 2, 3, 12), rolling_window: int = 12) -> dict[str, float | None]:
    """Return strictly causal lag/rolling/rate features at origin (inclusive)."""
    if origin < 0 or origin >= len(values) or rolling_window < 1:
        raise ValueError("origin must index values and rolling_window must be positive")
    out: dict[str, float | None] = {}
    for lag in lags:
        if lag < 0:
            raise ValueError("lags cannot be negative")
        index = origin - lag
        out[f"lag_{lag}"] = _finite(values[index]) if index >= 0 else None
    history = [v for raw in values[max(0, origin - rolling_window + 1):origin + 1] if (v := _finite(raw)) is not None]
    mean = sum(history) / len(history) if history else None
    out[f"rolling_mean_{rolling_window}"] = mean
    out[f"rolling_std_{rolling_window}"] = (math.sqrt(sum((v - mean) ** 2 for v in history) / len(history)) if len(history) > 1 and mean is not None else None)
    prev, current = (_finite(values[origin - 1]), _finite(values[origin])) if origin >= 1 else (None, None)
    out["rate_of_change_per_sample"] = current - prev if current is not None and prev is not None else None
    return out


def _baseline(values: Sequence[float | None], origin: int, kind: str, *, rolling_window: int,
              seasonal_period: int | None, horizon_steps_ahead: int) -> float | None:
    if kind == "persistence":
        return _finite(values[origin])
    if kind == "rolling_mean":
        history = [_finite(v) for v in values[max(0, origin - rolling_window + 1):origin + 1]]
        valid = [v for v in history if v is not None]
        return sum(valid) / len(valid) if valid else None
    if kind == "seasonal_naive":
        if seasonal_period is None or seasonal_period < 1:
            return None
        seasonal_index = origin + horizon_steps_ahead - seasonal_period
        return _finite(values[seasonal_index]) if 0 <= seasonal_index <= origin else None
    raise ValueError(f"Unknown baseline: {kind}")


def regression_metrics(actual: Sequence[float], predicted: Sequence[float]) -> dict[str, float | int | None]:
    if len(actual) != len(predicted):
        raise ValueError("actual and predicted lengths differ")
    pairs = [(float(a), float(p)) for a, p in zip(actual, predicted) if math.isfinite(float(a)) and math.isfinite(float(p))]
    n = len(pairs)
    if not n:
        return {"n": 0, "mae": None, "rmse": None, "mape_pct": None, "r_squared": None}
    errors = [p - a for a, p in pairs]
    mae = sum(abs(e) for e in errors) / n
    rmse = math.sqrt(sum(e * e for e in errors) / n)
    nonzero = [(a, p) for a, p in pairs if a != 0]
    mape = sum(abs(p - a) / abs(a) for a, p in nonzero) / len(nonzero) * 100 if nonzero else None
    mean = sum(a for a, _ in pairs) / n
    total = sum((a - mean) ** 2 for a, _ in pairs)
    residual = sum((a - p) ** 2 for a, p in pairs)
    r2 = 1.0 - residual / total if total > 0 else None
    return {"n": n, "mae": mae, "rmse": rmse, "mape_pct": mape, "mape_n_nonzero": len(nonzero), "r_squared": r2}


def evaluate_baselines(values: Sequence[float | None], *, sampling_interval_seconds: int,
                       split: dict[str, tuple[int, int]] | None = None,
                       rolling_window: int = 12, seasonal_period: int | None = None) -> dict:
    """Evaluate held-out future targets; each prediction only uses its origin/past."""
    split = split or chronological_split(len(values))
    test_start, test_end = split["test"]
    predictions = []
    comparisons: dict[str, dict[str, dict]] = {}
    for minutes in HORIZON_MINUTES:
        steps = horizon_steps(minutes, sampling_interval_seconds)
        by_model = {"persistence": [], "rolling_mean": []}
        if seasonal_period is not None:
            by_model["seasonal_naive"] = []
        for target_index in range(test_start, test_end):
            origin = target_index - steps
            if origin < 0:
                continue
            actual = _finite(values[target_index])
            if actual is None:
                continue
            for model in by_model:
                pred = _baseline(values, origin, model, rolling_window=rolling_window,
                                 seasonal_period=seasonal_period, horizon_steps_ahead=steps)
                if pred is None:
                    continue
                record = {"horizon_minutes": minutes, "horizon_steps": steps, "origin_index": origin,
                          "target_index": target_index, "actual": actual, "prediction": pred,
                          "model": model, "feature_max_index": origin}
                by_model[model].append((actual, pred))
                predictions.append(record)
        comparisons[str(minutes)] = {model: regression_metrics([p[0] for p in pairs], [p[1] for p in pairs])
                                     for model, pairs in by_model.items()}
    return {"predictions": predictions, "baseline_comparisons": comparisons, "split": split,
            "seasonal_naive_included": seasonal_period is not None,
            "leakage_policy": "At origin i every feature/forecast uses values with index <= i; target is i+h; test scores include only targets in the chronological test partition."}
