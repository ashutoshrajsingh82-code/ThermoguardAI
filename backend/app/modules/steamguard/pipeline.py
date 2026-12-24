"""Run SteamGuard reports on the Phase 4 boiler files, keeping variants separate.

Run from the repository root with:
    .venv\\Scripts\\python.exe -m backend.app.modules.steamguard.pipeline
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import math
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from .classification import FaultClassifier
from .detectors import (PastOnlyStatisticalDetector, SensorFaultDetector,
                        detect_timestamp_irregularities, optional_isolation_forest)
from .mass_balance import dataset_mass_balance_status

ROOT = Path(__file__).resolve().parents[4]
DATASET_ID = "scidata_boiler"
PROCESSED_DIR = ROOT / "data" / "processed" / DATASET_ID
OUTPUT_DIR = ROOT / "data" / "processed" / "steamguard"
VARIANTS = {
    "completed": "xinan_completed_data_preprocessed.csv.gz",
    "uncompleted": "xinan_uncompleted_data_preprocessed.csv.gz",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")


def _read_variant(variant: str, filename: str) -> tuple[list[str], dict[str, list[Any]], dict[str, Any]]:
    path = PROCESSED_DIR / filename
    report_path = PROCESSED_DIR / (filename.removesuffix(".csv.gz") + ".report.json")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    expected_hash = report["output_sha256"]
    actual_hash = sha256_file(path)
    if actual_hash != expected_hash:
        raise ValueError(f"Phase 4 processed file checksum mismatch: {path}")
    signals = report["numeric_source_columns"]
    values_by_signal = {name: [] for name in signals}
    timestamps: list[str | None] = []
    splits: list[str] = []
    source_rows: list[str] = []
    row_nonfinite_counts: list[int] = []
    source_records: list[str] = []
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        for row in reader:
            if row.get("source_dataset") != DATASET_ID:
                raise ValueError("Processed row has unexpected source_dataset provenance")
            if row.get("source_file") != report["source_file"]:
                raise ValueError("Processed row source_file provenance mismatch")
            for signal in signals:
                raw = row.get(signal, "")
                try:
                    number = float(raw) if raw != "" else None
                except ValueError:
                    number = None
                values_by_signal[signal].append(number if number is None or math.isfinite(number) else float(raw))
            timestamps.append(row.get("timestamp_parsed") or None)
            splits.append(row.get("time_split", ""))
            source_rows.append(row.get("source_row_number", ""))
            try:
                row_nonfinite_counts.append(int(row.get("invalid_nonfinite_numeric_count", 0) or 0))
            except ValueError:
                row_nonfinite_counts.append(0)
            source_records.append(row.get("source_file", ""))
    n = len(timestamps)
    if n != report["rows_out"]:
        raise ValueError(f"Processed row count mismatch for {variant}: expected {report['rows_out']}, got {n}")
    return signals, values_by_signal, {
        "timestamps": timestamps, "splits": splits, "source_rows": source_rows,
        "row_nonfinite_counts": row_nonfinite_counts, "source_records": source_records,
        "report": report, "path": path, "row_count": n,
    }


def analyze_variant(variant: str, filename: str) -> dict[str, Any]:
    signals, values_by_signal, context = _read_variant(variant, filename)
    metadata = {"source_dataset": DATASET_ID, "source_file": context["report"]["source_file"],
                "source_sha256": context["report"].get("source_sha256"),
                "variant": variant, "provenance_label": "REAL_MEASURED",
                "verified_meaning": None, "meaning_status": "UNVERIFIED",
                "unit_status": "UNVERIFIED"}
    anomaly_path = OUTPUT_DIR / f"{variant}_anomalies.jsonl"
    fault_path = OUTPUT_DIR / f"{variant}_sensor_faults.jsonl"
    all_anomalies: list[dict[str, Any]] = []
    all_faults: list[dict[str, Any]] = []
    score_summaries: dict[str, Any] = {}
    baseline = PastOnlyStatisticalDetector(window=60, min_history=30, threshold=6.0)
    sensor_detector = SensorFaultDetector(stuck_window=12, spike_window=60,
                                          drift_window=12, change_threshold=6.0)
    timestamps = context["timestamps"]
    split_index = int(context["report"]["time_split"]["train_rows"])
    split_counts = Counter(context["splits"])

    for signal in signals:
        values = values_by_signal[signal]
        anomaly_events, score_summary = baseline.detect(values, timestamps, signal=signal, metadata=metadata)
        fault_events = sensor_detector.detect(values, timestamps, signal=signal, metadata=metadata)
        for event in anomaly_events:
            event["original_tag"] = event.get("affected_signal")
            event["time_split"] = "test" if int(event.get("source_row_number", 0)) - 2 >= split_index else "train"
        for event in fault_events:
            event["original_tag"] = event.get("affected_signal")
            event["time_split"] = "test" if int(event.get("source_row_number", 0)) - 2 >= split_index else "train"
        all_anomalies.extend(anomaly_events)
        all_faults.extend(fault_events)
        score_summaries[signal] = score_summary

    timestamp_events = detect_timestamp_irregularities(timestamps, expected_interval_seconds=5.0,
                                                       metadata=metadata)
    for event in timestamp_events:
        rownum = int(event.get("source_row_number", 0))
        event["time_split"] = "test" if rownum - 2 >= split_index else "train"
    all_faults.extend(timestamp_events)

    # Phase 4 has already converted nonfinite numeric sentinels to blanks. Its row-level
    # count is retained, but no per-column flag exists, so never invent the affected tag.
    for i, count in enumerate(context["row_nonfinite_counts"]):
        if count:
            all_faults.append({**metadata, "detection_type": "nonfinite_reading_unattributed",
                "category": "sensor_data_quality", "severity": "medium", "affected_signal": "unknown_signal",
                "original_tag": None, "verified_meaning": None, "meaning_status": "UNATTRIBUTED",
                "unit_status": "UNVERIFIED",
                "observed_evidence": {"nonfinite_numeric_cell_count": count,
                                       "source_row_number": i + 2},
                "detection_timestamp": timestamps[i], "source_timestamp": timestamps[i], "anomaly_score": None, "confidence": None,
                "method": "Phase 4 row-level invalid-value marker; source column attribution was not retained.",
                "data_limitations": "The affected sensor is unknown; do not attribute this event to any tag.",
                "source_row_number": i + 2,
                "time_split": "test" if i >= split_index else "train"})

    _write_jsonl(anomaly_path, all_anomalies)
    _write_jsonl(fault_path, all_faults)
    anomaly_by_split = Counter(event["time_split"] for event in all_anomalies)
    fault_by_type = Counter(event["detection_type"] for event in all_faults)
    fault_by_split = Counter(event["time_split"] for event in all_faults)
    timestamp_by_split = Counter(event["time_split"] for event in timestamp_events)

    # Metrics without labels are coverage/event-rate diagnostics, not accuracy claims.
    test_scores = [summary for summary in score_summaries.values()]
    iforest = optional_isolation_forest(values_by_signal, split_index)
    detection_summary = {
        **metadata,
        "rows": context["row_count"], "numeric_signals": len(signals),
        "timestamp_range_source_local": [timestamps[0], timestamps[-1]] if timestamps else None,
        "source_timezone": "unknown; source timestamp remains naive",
        "timestamp_interval_irregularities": len(timestamp_events),
        "timestamp_irregularities_by_split": dict(timestamp_by_split),
        "missing_readings": sum(1 for event in all_faults if event["detection_type"] == "missing_reading"),
        "nonfinite_readings_attributed": sum(1 for event in all_faults if event["detection_type"] == "nonfinite_reading"),
        "nonfinite_readings_unattributed": sum(1 for event in all_faults if event["detection_type"] == "nonfinite_reading_unattributed"),
        "anomaly_event_count": len(all_anomalies), "anomaly_events_by_split": dict(anomaly_by_split),
        "sensor_fault_event_count": len(all_faults), "sensor_fault_events_by_type": dict(fault_by_type),
        "sensor_fault_events_by_split": dict(fault_by_split),
        "time_split_rows": dict(split_counts), "score_summaries_by_signal": score_summaries,
        "outputs": {"anomalies": anomaly_path.name, "sensor_faults": fault_path.name},
        "limitations": [
            "Statistical anomalies are candidates, not confirmed process faults.",
            "Missing/stuck/spike/drift flags are sensor-quality/fault candidates and are kept separate from process anomaly candidates.",
            "No verified engineering range thresholds, individual tag meanings, or source units are available.",
            "Steam leaks and steam-trap failures are not labeled or asserted.",
        ],
    }
    _write_json(OUTPUT_DIR / f"{variant}_detection_summary.json", detection_summary)
    return {"variant": variant, "summary": detection_summary, "anomaly_events": all_anomalies,
            "sensor_faults": all_faults, "iforest": iforest, "score_summaries": test_scores,
            "context": context, "signals": signals, "values": values_by_signal}


def run() -> dict[str, Any]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    results = [analyze_variant(variant, filename) for variant, filename in VARIANTS.items()]
    model_meta = {
        "baseline_detector": {"name": "past-only rolling standardized deviation", "window_samples": 60,
            "minimum_history": 30, "threshold_standard_deviations": 6.0,
            "scale": "rolling mean and population standard deviation of prior values", "training": "none; rolling historical reference only",
            "uses_future_samples": False},
        "sensor_fault_rules": {"missing": "empty source cell", "nonfinite": "NaN/Inf if present in detector input",
            "stuck_candidate": "12 identical values after a prior 12-sample varying window",
            "sudden_change_candidate": "step change vs up to 60 prior changes, 6 standard deviations; event cooldown limits repeated alerts",
            "gradual_drift_candidate": "12-sample monotonic window shifted >=3 prior-window robust scales, compared with previous 12 samples",
            "timestamp_irregularity": "not equal to source-audited 5-second cadence",
            "physical_thresholds": "none; unavailable pending verified units and process limits"},
        "isolation_forest": {r["variant"]: r["iforest"] for r in results},
        "fault_classifier": {"status": "not_trained", "reason": "No documented fault labels are available for the local measured dataset."},
        "provenance": "REAL_MEASURED; completed and uncompleted source files are analyzed independently.",
    }
    _write_json(OUTPUT_DIR / "feature_model_metadata.json", model_meta)
    mass_balance = {r["variant"]: dataset_mass_balance_status(DATASET_ID) for r in results}
    _write_json(OUTPUT_DIR / "mass_balance_assessment.json", mass_balance)
    classifier = FaultClassifier()
    class_status = {r["variant"]: classifier.classify({}, provenance_label="REAL_MEASURED",
                                                     labels_documented=False) for r in results}
    _write_json(OUTPUT_DIR / "fault_classification_report.json", class_status)

    evaluation = {
        "evaluation_scope": "Per-variant chronological 20% holdout; no variants or datasets are combined.",
        "ground_truth_labels_available": False,
        "labeled_metrics": {"precision": None, "recall": None, "f1": None, "roc_auc": None,
                            "reason": "The measured source provides no verified fault-event labels for this evaluation."},
        "variants": {},
        "warning": "Event counts, coverage, and score summaries are descriptive only; they are not accuracy metrics.",
    }
    for result in results:
        summary = result["summary"]
        evaluation["variants"][result["variant"]] = {
            "train_rows": summary["time_split_rows"].get("train", 0),
            "test_rows": summary["time_split_rows"].get("test", 0),
            "test_anomaly_events": summary["anomaly_events_by_split"].get("test", 0),
            "test_sensor_fault_events": summary["sensor_fault_events_by_split"].get("test", 0),
            "test_timestamp_irregularities": summary["timestamp_irregularities_by_split"].get("test", 0),
            "test_standardized_score_count": sum(
                max(0, result["context"]["row_count"] - max(summary["time_split_rows"].get("train", 0), 30))
                for _signal in result["signals"]),
            "isolation_forest": result["iforest"],
        }
    _write_json(OUTPUT_DIR / "evaluation_report.json", evaluation)

    provenance = {r["variant"]: {
        "source_dataset": DATASET_ID, "provenance_label": "REAL_MEASURED",
        "source_file": r["context"]["report"]["source_file"],
        "source_sha256": r["context"]["report"]["source_sha256"],
        "phase4_processed_file": r["context"]["path"].relative_to(ROOT).as_posix(),
        "phase4_processed_sha256": r["context"]["report"]["output_sha256"],
        "phase4_audit_report": str((PROCESSED_DIR / (r["context"]["path"].name.removesuffix(".csv.gz") + ".report.json")).relative_to(ROOT)).replace("\\", "/"),
        "processed_rows": r["context"]["row_count"],
        "phase4_split": r["context"]["report"]["time_split"],
        "units_and_tag_meanings": "unverified; no physical conversions or tag names inferred",
        "timezone": "unknown; timestamps preserved as naive source values",
        "raw_modified": False,
        "steamguard_outputs": {
            "anomalies": {"path": f"data/processed/steamguard/{r['variant']}_anomalies.jsonl",
                          "sha256": sha256_file(OUTPUT_DIR / f"{r['variant']}_anomalies.jsonl")},
            "sensor_faults": {"path": f"data/processed/steamguard/{r['variant']}_sensor_faults.jsonl",
                               "sha256": sha256_file(OUTPUT_DIR / f"{r['variant']}_sensor_faults.jsonl")},
            "summary": {"path": f"data/processed/steamguard/{r['variant']}_detection_summary.json",
                        "sha256": sha256_file(OUTPUT_DIR / f"{r['variant']}_detection_summary.json")},
        },
    } for r in results}
    provenance["datasets_merged"] = False
    provenance["zenodo_used"] = False
    provenance["reason_zenodo_excluded"] = "No row timestamps and no verified numbered-column mappings; not eligible for time-series detectors or physical mass balance."
    _write_json(OUTPUT_DIR / "provenance.json", provenance)
    print(f"SteamGuard reports written to {OUTPUT_DIR.relative_to(ROOT)}")
    return {"results": results, "evaluation": evaluation, "model_metadata": model_meta}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", choices=("all", "completed", "uncompleted"), default="all")
    args = parser.parse_args()
    if args.variant != "all":
        global VARIANTS
        VARIANTS = {args.variant: VARIANTS[args.variant]}
    run()


if __name__ == "__main__":
    main()
