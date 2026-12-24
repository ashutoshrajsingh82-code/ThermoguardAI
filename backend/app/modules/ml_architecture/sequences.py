"""Leakage-safe sequence construction and chronological split metadata."""
from __future__ import annotations

from datetime import datetime
from typing import Sequence

import numpy as np


class SequenceReadinessError(ValueError):
    pass


def horizon_offsets(cadence_seconds: int, horizons_minutes: Sequence[int]) -> dict[int, int]:
    if cadence_seconds <= 0:
        raise SequenceReadinessError("A positive verified cadence is required.")
    offsets: dict[int, int] = {}
    for horizon in horizons_minutes:
        if horizon <= 0:
            raise SequenceReadinessError("Forecast horizons must be positive.")
        samples = horizon * 60 / cadence_seconds
        if not samples.is_integer():
            raise SequenceReadinessError(f"{horizon}-minute horizon is not an integer sample offset at {cadence_seconds}s cadence.")
        offsets[int(horizon)] = int(samples)
    return offsets


def build_sequences(values: Sequence[float], timestamps: Sequence[str | datetime], *, cadence_seconds: int,
                    window_samples: int, horizons_minutes: Sequence[int]) -> tuple[np.ndarray, np.ndarray, list[datetime], dict[int, int]]:
    """Return past-only windows and future targets; timestamps must be exact cadence."""
    if window_samples < 1:
        raise SequenceReadinessError("window_samples must be positive.")
    array = np.asarray(values, dtype=float)
    parsed = [datetime.fromisoformat(value) if isinstance(value, str) else value for value in timestamps]
    if len(array) != len(parsed):
        raise SequenceReadinessError("Timestamp and target lengths differ.")
    if len(array) == 0 or not np.isfinite(array).all():
        raise SequenceReadinessError("A nonempty finite target sequence is required; imputation is not performed.")
    offsets = horizon_offsets(cadence_seconds, horizons_minutes)
    if len(parsed) < 2 or any((parsed[index] - parsed[index - 1]).total_seconds() != cadence_seconds for index in range(1, len(parsed))):
        raise SequenceReadinessError("Timestamps must be strictly ordered and match the verified cadence exactly.")
    max_offset = max(offsets.values())
    last_origin = len(array) - max_offset
    if last_origin < window_samples:
        raise SequenceReadinessError("Insufficient sequence length for the requested history window and forecast horizons.")
    x, y, origins = [], [], []
    ordered_horizons = sorted(offsets)
    for origin in range(window_samples - 1, last_origin):
        x.append(array[origin - window_samples + 1:origin + 1])
        y.append([array[origin + offsets[horizon]] for horizon in ordered_horizons])
        origins.append(parsed[origin])
    return np.asarray(x, dtype=np.float32), np.asarray(y, dtype=np.float32), origins, offsets


def chronological_split(count: int, *, train_fraction: float = 0.70, validation_fraction: float = 0.15) -> dict[str, tuple[int, int]]:
    if count < 3 or train_fraction <= 0 or validation_fraction <= 0 or train_fraction + validation_fraction >= 1:
        raise SequenceReadinessError("Invalid sample count or chronological split fractions.")
    train_end = int(count * train_fraction)
    validation_end = train_end + int(count * validation_fraction)
    if train_end < 1 or validation_end <= train_end or validation_end >= count:
        raise SequenceReadinessError("Chronological split leaves an empty partition.")
    return {"train": (0, train_end), "validation": (train_end, validation_end), "test": (validation_end, count)}


def scale_from_training(train_values: np.ndarray, other_values: np.ndarray) -> tuple[np.ndarray, np.ndarray, dict[str, float]]:
    """Standardize using train-only moments, then apply unchanged to other rows."""
    train = np.asarray(train_values, dtype=float)
    other = np.asarray(other_values, dtype=float)
    if train.size == 0 or not np.isfinite(train).all() or not np.isfinite(other).all():
        raise SequenceReadinessError("Finite nonempty training values and finite application values are required.")
    mean, std = float(train.mean()), float(train.std())
    if std == 0:
        std = 1.0
    return (train - mean) / std, (other - mean) / std, {"mean": mean, "scale": std, "fit_partition": "train"}
