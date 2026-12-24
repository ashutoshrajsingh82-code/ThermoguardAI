"""Deterministic preprocessing for audited source datasets (no model training).

Run with .venv\\Scripts\\python.exe datasets\\scripts\\preprocess.py --dataset all
Raw files are read only. Processed CSV.GZ files and JSON reports are written below
data/processed/<dataset-id>/.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import statistics
import sys
import zipfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from datasets.scripts.input_paths import resolve_raw_input

PROCESSED = ROOT / "data" / "processed"
FEATURE_WINDOW = 12
TRAIN_FRACTION = 0.8
BOILER_FILES = {
    "completed": ("xinan_completed_data.csv.zip", "xinan_completed_data.csv"),
    "uncompleted": ("xinan_uncompleted_data.csv.zip", "xinan_uncompleted_data.csv"),
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _value_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    return str(value)


def read_xlsx(path: Path) -> tuple[list[str], list[list[str]]]:
    import openpyxl

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        if len(wb.worksheets) != 1:
            raise ValueError(f"Expected exactly one worksheet in {path.name}")
        rows = wb.worksheets[0].iter_rows(values_only=True)
        raw_header = next(rows)
        header = [str(v) if v is not None else f"unnamed_{i+1}" for i, v in enumerate(raw_header)]
        return header, [[_value_text(v) for v in row] for row in rows]
    finally:
        wb.close()


def read_zip_csv(path: Path, member: str) -> tuple[list[str], list[list[str]]]:
    with zipfile.ZipFile(path) as archive:
        matches = [n for n in archive.namelist() if Path(n).name == member]
        if len(matches) != 1:
            raise ValueError(f"Expected exactly one {member} in {path.name}; found {len(matches)}")
        with archive.open(matches[0]) as raw:
            text = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
            reader = csv.reader(text)
            header = next(reader)
            rows = [row for row in reader]
    width = len(header)
    for i, row in enumerate(rows):
        if len(row) != width:
            raise ValueError(f"CSV row {i+2} has {len(row)} fields; expected {width}")
    return header, rows


def _number(value: str) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _nonfinite_sentinel(value: str) -> bool:
    return bool(value) and value.strip().lower() in {"nan", "+nan", "-nan", "inf", "+inf", "-inf", "infinity", "+infinity", "-infinity"}


def _quantile(sorted_values: list[float], fraction: float) -> float:
    if len(sorted_values) == 1:
        return sorted_values[0]
    pos = (len(sorted_values) - 1) * fraction
    lo = math.floor(pos)
    hi = math.ceil(pos)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


def _parse_timestamps(header: list[str], rows: list[list[str]], timestamp_column: str | None):
    if timestamp_column is None:
        return None, "not_applicable_no_verified_timestamp"
    if timestamp_column not in header:
        raise ValueError(f"Missing timestamp column: {timestamp_column}")
    idx = header.index(timestamp_column)
    parsed = []
    for rowno, row in enumerate(rows, start=2):
        try:
            parsed.append(datetime.fromisoformat(row[idx].strip().replace("Z", "+00:00")))
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Unparseable timestamp at source row {rowno}: {row[idx]!r}") from exc
    if any(parsed[i] < parsed[i - 1] for i in range(1, len(parsed))):
        raise ValueError("Timestamps are not monotonically increasing; refusing causal feature generation")
    aware = parsed[0].utcoffset() is not None if parsed else False
    if any((value.utcoffset() is not None) != aware for value in parsed):
        raise ValueError("Mixed timezone-aware and timezone-naive timestamps")
    return parsed, (str(parsed[0].tzinfo) if aware and parsed else "naive_source_timezone_unknown")


def preprocess_rows(
    header: list[str], rows: list[list[str]], *, dataset_id: str, source_file: str,
    timestamp_column: str | None = None, sampling_seconds: float | None = None,
    causal_features: bool = False, train_fraction: float = TRAIN_FRACTION,
    collect_output: bool = True,
    row_sink: Callable[[list[str], list[str]], None] | None = None,
) -> tuple[list[str], list[list[str]], dict[str, Any], list[dict[str, Any]]]:
    """Pure row-preserving transformation. Input rows are not mutated."""
    if not 0 < train_fraction < 1:
        raise ValueError("train_fraction must be between zero and one")
    rows = [list(row) for row in rows]
    n, width = len(rows), len(header)
    if any(len(row) != width for row in rows):
        raise ValueError("Input rows do not match header width")
    original_header = list(header)
    timestamp_values, timezone_status = _parse_timestamps(header, rows, timestamp_column)

    numeric_columns = []
    numeric_values: dict[str, list[float | None]] = {}
    missing_before: dict[str, int] = {}
    invalid_counts: dict[str, int] = {}
    outlier_counts: dict[str, int] = {}
    for col_index, column in enumerate(header):
        values = [row[col_index] for row in rows]
        missing_before[column] = sum(value == "" for value in values)
        parsed = [_number(value) for value in values]
        # A source column is treated as numeric only if every non-empty value parses
        # as a finite number. It is never assigned a physical meaning or unit here.
        nonempty = [value for value in values if value != ""]
        if column != timestamp_column and nonempty and all(
            value == "" or parsed[i] is not None or _nonfinite_sentinel(value)
            for i, value in enumerate(values)
        ):
            numeric_columns.append(column)
            nonfinite = sum(_nonfinite_sentinel(value) for value in values)
            invalid_counts[column] = nonfinite
            numeric_values[column] = parsed
            finite = sorted(v for v in parsed if v is not None)
            if finite:
                q1, q3 = _quantile(finite, .25), _quantile(finite, .75)
                iqr = q3 - q1
                outlier_counts[column] = sum(v < q1 - 1.5 * iqr or v > q3 + 1.5 * iqr for v in finite)
            else:
                outlier_counts[column] = 0
        else:
            invalid_counts[column] = 0
            outlier_counts[column] = 0

    exact_seen: set[tuple[str, ...]] = set()
    duplicate_flags = []
    for row in rows:
        key = tuple(row)
        duplicate_flags.append(key in exact_seen)
        exact_seen.add(key)

    split_index = max(1, min(n - 1, int(math.floor(n * train_fraction)))) if timestamp_values and n > 1 else n
    out_header = ["source_dataset", "source_file", "source_row_number", *header,
                  "duplicate_exact_row", "invalid_nonfinite_numeric_count"]
    if timestamp_values is not None:
        out_header.append("timestamp_parsed")
        out_header.append("time_split")

    definitions: list[dict[str, Any]] = []
    if causal_features:
        if timestamp_values is None or sampling_seconds is None:
            raise ValueError("Causal features require a source timestamp and verified sample interval")
        for i in range(1, n):
            delta = (timestamp_values[i] - timestamp_values[i - 1]).total_seconds()
            if delta != sampling_seconds:
                raise ValueError(f"Unexpected sampling interval at row {i+2}: {delta} seconds")
        for col in numeric_columns:
            for suffix, operation, lookback in [
                ("lag_1", "value one sample before current row", 1),
                ("lag_12", "value 12 samples before current row", 12),
                ("past_12_mean", "mean of previous 12 samples; current row excluded", 12),
                ("past_12_std", "sample standard deviation of previous 12 samples; current row excluded", 12),
                ("rate_per_second", "difference between previous two samples divided by their elapsed seconds", 2),
            ]:
                name = f"{col}__{suffix}"
                out_header.append(name)
                definitions.append({"feature": name, "source_variable": col, "operation": operation,
                                    "lookback_samples": lookback,
                                    "units": "source units per second (unknown)" if suffix == "rate_per_second" else "same as source value (unknown)",
                                    "semantic_status": "sensor tag meaning and physical units pending; generic signal feature only"})

    output_rows = []
    for i, row in enumerate(rows):
        invalid_row = 0
        clean_row = list(row)
        for col in numeric_columns:
            value = row[header.index(col)]
            if _nonfinite_sentinel(value):
                clean_row[header.index(col)] = ""
                invalid_row += 1
        output = [dataset_id, source_file, str(i + 2), *clean_row,
                  str(duplicate_flags[i]).lower(), str(invalid_row)]
        if timestamp_values is not None:
            output.extend([timestamp_values[i].isoformat(sep=" "), "train" if i < split_index else "test"])
        if causal_features:
            for col in numeric_columns:
                series = numeric_values[col]
                for suffix in ("lag_1", "lag_12", "past_12_mean", "past_12_std", "rate_per_second"):
                    values: list[float | None]
                    if suffix == "lag_1":
                        values = [series[i-1] if i >= 1 else None]
                    elif suffix == "lag_12":
                        values = [series[i-12] if i >= 12 else None]
                    elif suffix.startswith("past_12"):
                        window = series[max(0, i-12):i]
                        if len(window) < 12 or any(v is None for v in window):
                            values = [None]
                        else:
                            numbers = [v for v in window if v is not None]
                            values = [statistics.fmean(numbers) if suffix.endswith("mean") else statistics.stdev(numbers)]
                    else:
                        if i < 2 or series[i-1] is None or series[i-2] is None:
                            values = [None]
                        else:
                            elapsed = (timestamp_values[i-1] - timestamp_values[i-2]).total_seconds()
                            values = [(series[i-1] - series[i-2]) / elapsed]
                    value = values[0]
                    output.append("" if value is None else format(value, ".15g"))
        if collect_output:
            output_rows.append(output)
        if row_sink is not None:
            row_sink(out_header, output)

    missing_after = {
        column: sum(
            row[j] == "" or (_nonfinite_sentinel(row[j]) and column in numeric_columns)
            for row in rows
        )
        for j, column in enumerate(original_header)
    }
    report = {
        "dataset_id": dataset_id, "source_file": source_file, "rows_in": n,
        "rows_out": len(output_rows) if collect_output else n,
        "columns_in": width, "columns_out": len(out_header), "source_columns": original_header,
        "numeric_source_columns": numeric_columns, "missing_values_before": missing_before,
        "missing_values_after": missing_after, "invalid_nonfinite_values_by_column": invalid_counts,
        "exact_duplicate_rows_flagged": sum(duplicate_flags), "outlier_iqr_counts_by_column": outlier_counts,
        "timezone_handling": timezone_status, "sampling_seconds": sampling_seconds,
        "time_split": ({"method": "chronological, no shuffle", "train_rows": split_index,
                        "test_rows": n - split_index, "train_fraction": train_fraction,
                        "train_last_timestamp": timestamp_values[split_index-1].isoformat(sep=" ") if split_index else None,
                        "test_first_timestamp": timestamp_values[split_index].isoformat(sep=" ") if split_index < n else None,
                        "note": "Evaluation partition only; no model or fitted transform."}
                       if timestamp_values is not None else {"status": "not_created_no_verified_timestamp"}),
        "policies": {
            "missing": "Preserve missing values; no imputation.",
            "duplicates": "Retain all rows and flag exact duplicate source rows.",
            "invalid": "Nonfinite numeric sentinels (NaN/Inf) become empty cells and are counted; no range-based rejection.",
            "outliers": "Report Tukey 1.5-IQR count only; never clip or remove.",
            "timestamp": "Keep original source timestamp string and add parsed representation. Attach/convert no timezone unless the source declares one.",
            "features": "Causal features use values strictly before the row; feature warm-up/missing history stays blank.",
        },
    }
    return out_header, output_rows, report, definitions


def _write_one(dataset_id: str, source_path: Path, header: list[str], rows: list[list[str]], source_file: str,
               timestamp_column: str | None = None, sampling_seconds: float | None = None,
               causal_features: bool = False, archive_member: str | None = None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    directory = PROCESSED / dataset_id
    directory.mkdir(parents=True, exist_ok=True)
    base = source_file.removesuffix(".csv").removesuffix(".xlsx") + "_preprocessed.csv.gz"
    output_path = directory / base
    holder: dict[str, Any] = {"writer": None, "text": None}
    def sink(out_header: list[str], row: list[str]) -> None:
        if holder["writer"] is None:
            # Open output lazily after the final output schema is known.
            holder["raw"] = output_path.open("wb")
            holder["gzip"] = gzip.GzipFile(filename="", mode="wb", fileobj=holder["raw"], mtime=0)
            holder["text"] = io.TextIOWrapper(holder["gzip"], encoding="utf-8", newline="")
            holder["writer"] = csv.writer(holder["text"], lineterminator="\n")
            holder["writer"].writerow(out_header)
        holder["writer"].writerow(row)
    out_header, _, report, features = preprocess_rows(
        header, rows, dataset_id=dataset_id, source_file=source_file,
        timestamp_column=timestamp_column, sampling_seconds=sampling_seconds,
        causal_features=causal_features, collect_output=False, row_sink=sink)
    if holder["text"] is not None:
        holder["text"].close()
        holder["raw"].close()
    else:
        # Empty input still receives a deterministic header-only artifact.
        with output_path.open("wb") as raw:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
                with io.TextIOWrapper(gz, encoding="utf-8", newline="") as text:
                    csv.writer(text, lineterminator="\n").writerow(out_header)
    report["source_sha256"] = sha256_file(source_path)
    report["archive_member"] = archive_member
    report["raw_modified"] = False
    report["models_trained"] = False
    report["output_file"] = str(output_path.relative_to(ROOT)).replace("\\", "/")
    report["output_sha256"] = sha256_file(output_path)
    (directory / (base.removesuffix(".csv.gz") + ".report.json")).write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report, features


def run_zenodo() -> list[dict[str, Any]]:
    outputs = []
    for filename in ("steam_G.xlsx", "steam_P.xlsx"):
        path = resolve_raw_input("zenodo_steam_G" if filename == "steam_G.xlsx" else "zenodo_steam_P")
        header, rows = read_xlsx(path)
        report, _ = _write_one("zenodo_ies", path, header, rows, filename)
        outputs.append(report)
    directory = PROCESSED / "zenodo_ies"
    dictionary = {"dataset_id": "zenodo_ies", "engineered_features": [], "pending": [
        {"candidate": "lag/rolling/rate features", "reason": "No row-level timestamp; numbered columns have no verified variable mapping."},
        {"candidate": "semantic aggregates or unit conversions", "reason": "Zenodo describes flow and pressure at dataset level but provides no column mapping or units."}]}
    _write_json(directory / "feature_dictionary.json", dictionary)
    _write_validation(directory, outputs)
    return outputs


def run_boiler() -> list[dict[str, Any]]:
    outputs, all_features = [], {}
    for variant, (archive_name, member) in BOILER_FILES.items():
        path = resolve_raw_input(f"boiler_{variant}_archive")
        header, rows = read_zip_csv(path, member)
        report, features = _write_one("scidata_boiler", path, header, rows, member,
                                      timestamp_column="date", sampling_seconds=5.0,
                                      causal_features=True, archive_member=member)
        outputs.append(report)
        all_features[member] = features
    directory = PROCESSED / "scidata_boiler"
    dictionary = {
        "dataset_id": "scidata_boiler", "source": "https://doi.org/10.1038/s41597-025-05096-4",
        "completed_and_uncompleted_are_separate": True,
        "feature_definitions": {
            "lag_1": "one 5-second sample before current row", "lag_12": "12 samples (60 seconds) before current row",
            "past_12_mean": "mean of 12 preceding samples, excluding current row",
            "past_12_std": "sample standard deviation of 12 preceding samples, excluding current row",
            "rate_per_second": "difference between previous two source readings / elapsed seconds"},
        "feature_status": "Generic signal features across recorded sensor tags. Tag semantics and units remain pending authoritative mapping; rate unit is unknown source units per second.",
        "features_by_source_variant": all_features,
    }
    _write_json(directory / "feature_dictionary.json", dictionary)
    _write_validation(directory, outputs)
    return outputs


def _write_json(path: Path, obj: dict[str, Any]) -> None:
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _write_validation(directory: Path, reports: list[dict[str, Any]]) -> None:
    _write_json(directory / "validation_summary.json", {
        "dataset_id": reports[0]["dataset_id"], "sources": [
            {"source_file": r["source_file"], "source_sha256": r["source_sha256"],
             "output_file": r["output_file"], "output_sha256": r["output_sha256"],
             "rows_in": r["rows_in"], "rows_out": r["rows_out"],
             "row_count_preserved": r["rows_in"] == r["rows_out"],
             "missing_values_after": r["missing_values_after"],
             "exact_duplicate_rows_flagged": r["exact_duplicate_rows_flagged"],
             "time_split": r["time_split"]} for r in reports],
        "raw_modified": False, "merged_datasets": False, "models_trained": False})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", choices=("all", "zenodo_ies", "scidata_boiler"), default="all")
    args = parser.parse_args()
    if args.dataset in ("all", "zenodo_ies"):
        for report in run_zenodo():
            print(report["output_file"])
    if args.dataset in ("all", "scidata_boiler"):
        for report in run_boiler():
            print(report["output_file"])


if __name__ == "__main__":
    main()
