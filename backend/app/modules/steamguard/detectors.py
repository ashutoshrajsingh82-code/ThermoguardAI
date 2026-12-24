"""Explainable, past-only detectors for generic industrial sensor channels.

The detector does not assign physical meanings or units to source tags. Statistical
thresholds are heuristic screening rules, not validated operating limits.
"""
from __future__ import annotations

import math
import statistics
from collections import deque
from datetime import datetime
from typing import Any, Sequence


def _as_time(value: str | datetime | None) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _finite(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _mad_scale(values: Sequence[float]) -> tuple[float, float, float]:
    median = statistics.median(values)
    mad = statistics.median(abs(value - median) for value in values)
    return median, mad, 1.4826 * mad


def _record(
    *, detection_type: str, category: str, severity: str, signal: str,
    timestamp: datetime | None, evidence: dict[str, Any], method: str,
    limitations: str, score: float | None = None, confidence: float | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        **(metadata or {}),
        "detection_type": detection_type,
        "category": category,
        "severity": severity,
        "affected_signal": signal,
        "original_tag": (metadata or {}).get("original_tag", signal if signal != "timestamp_parsed" else None),
        "verified_meaning": (metadata or {}).get("verified_meaning"),
        "meaning_status": (metadata or {}).get("meaning_status", "UNVERIFIED"),
        "unit_status": (metadata or {}).get("unit_status", "UNVERIFIED" if signal != "timestamp_parsed" else "NOT_APPLICABLE"),
        "observed_evidence": evidence,
        "detection_timestamp": timestamp.isoformat(sep=" ") if timestamp else None,
        "source_timestamp": timestamp.isoformat(sep=" ") if timestamp else None,
        "anomaly_score": score,
        "confidence": confidence,
        "confidence_note": "Heuristic only; not calibrated against labeled faults." if confidence is not None else None,
        "method": method,
        "data_limitations": limitations,
    }


class PastOnlyStatisticalDetector:
    """Rolling mean/standard-deviation detector; each score uses prior samples only."""

    def __init__(self, window: int = 60, min_history: int = 30, threshold: float = 6.0):
        if window < min_history or min_history < 3 or threshold <= 0:
            raise ValueError("Require window >= min_history >= 3 and a positive threshold")
        self.window, self.min_history, self.threshold = window, min_history, threshold

    def detect(self, values: Sequence[Any], timestamps: Sequence[str | datetime | None], *,
               signal: str, metadata: dict[str, Any] | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        if len(values) != len(timestamps):
            raise ValueError("values and timestamps must have equal lengths")
        numeric = [_finite(value) for value in values]
        times = [_as_time(value) for value in timestamps]
        events: list[dict[str, Any]] = []
        scores: list[float] = []
        zero_scale_deviations = 0
        anomaly_latched = False
        recent: deque[float | None] = deque()
        total = total_sq = 0.0
        finite_count = 0
        origin = next((value for value in numeric if value is not None), 0.0)
        for i, current in enumerate(numeric):
            if finite_count >= self.min_history and current is not None:
                centered_mean = total / finite_count
                center = origin + centered_mean
                variance = max(0.0, total_sq / finite_count - centered_mean * centered_mean)
                scale = math.sqrt(variance)
                if scale <= max(1e-12, abs(center) * 1e-12):
                    scale = 0.0
                deviation = abs(current - center)
                score = deviation / scale if scale > 0 else None
                if score is not None:
                    scores.append(score)
                    anomalous = score >= self.threshold
                else:
                    anomalous = deviation > 0
                    zero_scale_deviations += int(anomalous)
            else:
                center, scale, score, anomalous = 0.0, 0.0, None, False
            if anomalous and not anomaly_latched:
                events.append(_record(
                    detection_type="past_only_statistical_deviation",
                    category="process_anomaly_candidate",
                    severity="high" if score is not None and score >= self.threshold * 2 else "medium",
                    signal=signal, timestamp=times[i], score=score, confidence=None,
                    evidence={"observed_value": current, "prior_mean": center,
                              "prior_standard_deviation": scale,
                              "standardized_deviation_score": score, "threshold": self.threshold,
                              "zero_baseline_scale": scale == 0},
                    method=f"Current sample compared with mean/standard deviation of up to {self.window} strictly prior samples; requires {self.min_history} history samples.",
                    limitations="Statistical deviation only; not a confirmed process fault or leak. Units and tag meaning are unresolved.",
                    metadata={**(metadata or {}), "source_row_number": i + 2},
                ))
                anomaly_latched = True
            elif not anomalous:
                anomaly_latched = False
            recent.append(current)
            if current is not None:
                centered = current - origin
                total += centered
                total_sq += centered * centered
                finite_count += 1
            if len(recent) > self.window:
                old = recent.popleft()
                if old is not None:
                    centered_old = old - origin
                    total -= centered_old
                    total_sq -= centered_old * centered_old
                    finite_count -= 1
        score_summary = {
            "scored_observations": len(scores), "threshold": self.threshold,
            "scores_at_or_above_threshold": sum(score >= self.threshold for score in scores),
            "max_standardized_deviation": max(scores) if scores else None,
            "zero_scale_deviations": zero_scale_deviations,
            "window_samples": self.window, "minimum_history": self.min_history,
            "lookahead_samples": 0,
        }
        return events, score_summary


class SensorFaultDetector:
    """Quality and fault-candidate checks; no physical range thresholds are assumed."""

    def __init__(self, stuck_window: int = 12, spike_window: int = 60,
                 drift_window: int = 12, change_threshold: float = 6.0):
        self.stuck_window = stuck_window
        self.spike_window = spike_window
        self.drift_window = drift_window
        self.change_threshold = change_threshold

    def detect(self, values: Sequence[Any], timestamps: Sequence[str | datetime | None], *,
               signal: str, metadata: dict[str, Any] | None = None,
               nonfinite_flags: Sequence[bool] | None = None) -> list[dict[str, Any]]:
        if len(values) != len(timestamps):
            raise ValueError("values and timestamps must have equal lengths")
        if nonfinite_flags is not None and len(nonfinite_flags) != len(values):
            raise ValueError("nonfinite_flags must match values length")
        numeric = [_finite(value) for value in values]
        times = [_as_time(value) for value in timestamps]
        events: list[dict[str, Any]] = []
        for i, (original, value) in enumerate(zip(values, numeric)):
            if original is None or original == "":
                events.append(_record(
                    detection_type="missing_reading", category="sensor_data_quality",
                    severity="low", signal=signal, timestamp=times[i],
                    evidence={"value": None, "source_row_number": i + 2},
                    method="Source value is empty; no imputation is applied.",
                    limitations="A missing reading indicates data unavailability, not a process anomaly.",
                    metadata={**(metadata or {}), "source_row_number": i + 2}))
            elif ((nonfinite_flags and nonfinite_flags[i])
                  or (original is not None and original != "" and value is None)):
                events.append(_record(
                    detection_type="nonfinite_reading", category="sensor_data_quality",
                    severity="medium", signal=signal, timestamp=times[i],
                    evidence={"source_value": str(original), "source_row_number": i + 2},
                    method="Input value is NaN or positive/negative infinity.",
                    limitations="Invalid numeric sentinel is not interpreted as a physical measurement.",
                    metadata={**(metadata or {}), "source_row_number": i + 2}))

        stuck_latched = False
        last_stuck_index = -self.stuck_window * 5
        for i in range(self.stuck_window + self.stuck_window - 1, len(numeric)):
            current_window = numeric[i-self.stuck_window+1:i+1]
            prior_window = numeric[i-2*self.stuck_window+1:i-self.stuck_window+1]
            constant = all(v is not None for v in current_window) and len(set(current_window)) == 1
            prior_varied = len({v for v in prior_window if v is not None}) > 1
            if constant and prior_varied and not stuck_latched and i - last_stuck_index >= self.stuck_window * 5:
                stuck_latched = True
                last_stuck_index = i
                events.append(_record(
                    detection_type="stuck_sensor_candidate", category="sensor_fault_candidate",
                    severity="medium", signal=signal, timestamp=times[i],
                    evidence={"constant_value": current_window[-1], "constant_samples": self.stuck_window,
                              "prior_window_distinct_values": len(set(v for v in prior_window if v is not None))},
                    method=f"Exactly constant for {self.stuck_window} samples after a preceding window showed variation.",
                    limitations="A physically steady process can also produce constant readings; candidate requires operator or redundant-sensor confirmation.",
                    metadata={**(metadata or {}), "source_row_number": i + 2}))
            elif not constant:
                stuck_latched = False

        # Large one-step changes are candidates only; physical plausibility bounds
        # cannot be checked until a verified tag mapping and unit are available.
        spike_latched = False
        last_spike_index = -self.spike_window
        delta_window: deque[float | None] = deque()
        delta_total = delta_total_sq = 0.0
        delta_count = 0
        for i in range(1, len(numeric)):
            if numeric[i] is None or numeric[i-1] is None:
                spike_latched = False
            else:
                jump = abs(numeric[i] - numeric[i-1])
                if delta_count >= 12:
                    center = delta_total / delta_count
                    scale = math.sqrt(max(0.0, delta_total_sq / delta_count - center * center))
                    if scale <= max(1e-12, abs(center) * 1e-12):
                        scale = 0.0
                    score = (jump - center) / scale if scale > 0 else None
                    # A zero-variance history supplies no defensible step threshold.
                    flagged = score is not None and score >= self.change_threshold
                    if flagged and not spike_latched and i - last_spike_index >= self.spike_window:
                        events.append(_record(
                            detection_type="sudden_change_candidate", category="sensor_fault_candidate",
                            severity="medium", signal=signal, timestamp=times[i], score=score,
                            evidence={"observed_value": numeric[i], "previous_value": numeric[i-1],
                                      "absolute_change": jump, "prior_change_mean": center,
                                      "prior_change_standard_deviation": scale,
                                      "threshold_standard_deviations": self.change_threshold},
                            method=f"Current step change compared with up to {self.spike_window} prior step changes.",
                            limitations="Abrupt process transitions can look like sensor spikes; this is a candidate only and uses no engineering range limits.",
                            metadata={**(metadata or {}), "source_row_number": i + 2}))
                        spike_latched = True
                        last_spike_index = i
                    elif not flagged:
                        spike_latched = False
                delta_window.append(jump)
                delta_total += jump
                delta_total_sq += jump * jump
                delta_count += 1
            if len(delta_window) >= self.spike_window:
                old_delta = delta_window.popleft()
                if old_delta is not None:
                    delta_total -= old_delta
                    delta_total_sq -= old_delta * old_delta
                    delta_count -= 1

        # Detect persistent monotonic movement against the previous window. This is
        # a unitless trend candidate; no physical drift limit is asserted.
        drift_latched = False
        last_drift_index = -self.drift_window * 5
        w = self.drift_window
        for i in range(2*w - 1, len(numeric)):
            baseline = numeric[i-2*w+1:i-w+1]
            recent = numeric[i-w+1:i+1]
            if any(v is None for v in baseline) or any(v is None for v in recent):
                drift_latched = False
                continue
            base = [v for v in baseline if v is not None]
            latest = [v for v in recent if v is not None]
            diffs = [latest[j] - latest[j-1] for j in range(1, len(latest))]
            direction = 1 if statistics.median(diffs) >= 0 else -1
            monotonic = sum(direction * delta > 0 for delta in diffs) >= math.ceil(0.8 * len(diffs))
            base_median, _, base_scale = _mad_scale(base)
            shift = statistics.median(latest) - base_median
            large_shift = abs(shift) > (3 * base_scale if base_scale > 0 else 0)
            candidate = monotonic and large_shift
            if candidate and not drift_latched and i - last_drift_index >= self.drift_window * 5:
                drift_latched = True
                last_drift_index = i
                events.append(_record(
                    detection_type="gradual_drift_candidate", category="sensor_fault_candidate",
                    severity="low", signal=signal, timestamp=times[i],
                    evidence={"baseline_median": base_median, "recent_median": statistics.median(latest),
                              "median_shift": shift, "baseline_mad": statistics.median(abs(v-base_median) for v in base),
                              "recent_samples": w, "monotonic_fraction": sum(direction * d > 0 for d in diffs) / len(diffs)},
                    method=f"Past-only comparison of a {w}-sample monotonic window to the immediately preceding {w}-sample baseline.",
                    limitations="A real operating ramp can resemble sensor drift. No unit-aware drift limit is supported by the available metadata.",
                    metadata={**(metadata or {}), "source_row_number": i + 2}))
            elif not candidate:
                drift_latched = False
        return events


def detect_timestamp_irregularities(timestamps: Sequence[str | datetime | None], *,
                                    expected_interval_seconds: float,
                                    metadata: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    times = [_as_time(value) for value in timestamps]
    events = []
    for i, current in enumerate(times):
        if current is None:
            events.append(_record(
                detection_type="missing_timestamp", category="sensor_data_quality", severity="high",
                signal="timestamp_parsed", timestamp=None, evidence={"source_row_number": i+2},
                method="Timestamp is missing or unparsable.", limitations="Affected row cannot be reliably placed in sequence.",
                metadata={**(metadata or {}), "source_row_number": i+2}))
        elif i and times[i-1] is not None:
            observed = (current-times[i-1]).total_seconds()
            if observed != expected_interval_seconds:
                events.append(_record(
                    detection_type="timestamp_interval_irregularity", category="sensor_data_quality",
                    severity="medium", signal="timestamp_parsed", timestamp=current,
                    evidence={"expected_interval_seconds": expected_interval_seconds,
                              "observed_interval_seconds": observed,
                              "previous_timestamp": times[i-1].isoformat(sep=" ")},
                    method="Adjacent source timestamps compared with the dataset-audited 5-second cadence.",
                    limitations="Timezone is unknown; interval differences are source-local elapsed time. Irregular sampling is not itself a process fault.",
                    metadata={**(metadata or {}), "source_row_number": i+2}))
    return events


def optional_isolation_forest(values_by_signal: dict[str, list[float | None]], split_index: int,
                              *, random_state: int = 17) -> dict[str, Any]:
    """Fit on the chronological training segment and score finite test rows if available."""
    try:
        import numpy as np  # type: ignore
        from sklearn.ensemble import IsolationForest  # type: ignore
    except ImportError as exc:
        return {"status": "skipped_dependency_unavailable", "reason": str(exc),
                "required_packages": ["numpy", "scikit-learn"], "labels_used": False}
    names = list(values_by_signal)
    if not names:
        return {"status": "skipped_no_signals", "labels_used": False}
    row_count = len(next(iter(values_by_signal.values())))
    train, test, test_indices = [], [], []
    for i in range(row_count):
        vector = [values_by_signal[name][i] for name in names]
        if any(value is None or not math.isfinite(float(value)) for value in vector):
            continue
        if i < split_index:
            train.append(vector)
        else:
            test.append(vector)
            test_indices.append(i)
    if len(train) < 100 or len(test) < 1:
        return {"status": "skipped_insufficient_complete_rows", "train_rows": len(train),
                "test_rows": len(test), "labels_used": False}
    model = IsolationForest(n_estimators=100, contamination="auto", random_state=random_state, n_jobs=1)
    model.fit(np.asarray(train, dtype=float))
    scores = -model.score_samples(np.asarray(test, dtype=float))
    predictions = model.predict(np.asarray(test, dtype=float))
    return {"status": "evaluated_unsupervised", "algorithm": "sklearn.ensemble.IsolationForest",
            "random_state": random_state, "n_estimators": 100, "contamination": "auto",
            "training_rows": len(train), "test_rows_scored": len(test),
            "test_outlier_count": int(np.sum(predictions == -1)),
            "test_outlier_rate": float(np.mean(predictions == -1)),
            "mean_anomaly_score": float(np.mean(scores)), "max_anomaly_score": float(np.max(scores)),
            "score_definition": "negative sklearn score_samples; larger is more anomalous",
            "labels_used": False, "feature_columns": names, "lookahead_samples": 0}
