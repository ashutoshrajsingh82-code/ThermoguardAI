"""Read-only dataset catalogue and narrow canonical series adapters.

Only fields explicitly present in canonical_real_fields.json can be requested as
canonical series. Other source columns remain discoverable by their original name
in the catalogue but are not reinterpreted or assigned units.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
from functools import lru_cache
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
AUDITS = ROOT / "datasets" / "audits"
MAPPING_PATH = ROOT / "datasets" / "mappings" / "canonical_real_fields.json"
CAPABILITY_PATH = AUDITS / "feature_capability_matrix.json"
INVENTORY_PATH = AUDITS / "dataset_inventory.json"


class DatasetNotFoundError(KeyError):
    pass


class UnsupportedSeriesError(ValueError):
    pass


class DatasetIntegrityError(RuntimeError):
    pass


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _audit_by_id(dataset_id: str) -> dict[str, Any] | None:
    path = AUDITS / f"{dataset_id}.json"
    return _load_json(path) if path.is_file() else None


def build_catalog() -> dict[str, Any]:
    """Describe actual local dataset files and their audit evidence."""
    inventory = _load_json(INVENTORY_PATH)
    mappings = _load_json(MAPPING_PATH).get("datasets", {})
    rows = []
    for item in inventory.get("datasets", []):
        dataset_id = item.get("dataset_id", item.get("id"))
        if not dataset_id:
            continue
        audit = _audit_by_id(dataset_id) or {}
        audit_files = audit.get("files", [])
        available_files = []
        for file_item in audit_files:
            relative = file_item.get("path")
            if not relative:
                continue
            path = ROOT / relative
            if path.is_file() and path.suffix.lower() in {".csv", ".xlsx", ".pq", ".parquet", ".zip"}:
                available_files.append({
                    "name": file_item.get("name", path.name),
                    "path": relative.replace("\\", "/"),
                    "bytes": path.stat().st_size,
                    "sha256": file_item.get("sha256"),
                    "integrity_status": "MATCH_AT_LAST_AUDIT" if file_item.get("sha256") else "NO_RECORDED_HASH",
                })
        tables = []
        for table_name, table_group in audit.get("tables_by_file", {}).items():
            candidates = table_group if isinstance(table_group, list) else [table_group]
            for table in candidates:
                if not isinstance(table, dict):
                    continue
                columns = table.get("column_names", table.get("columns", []))
                if isinstance(columns, dict):
                    column_names = list(columns)
                elif isinstance(columns, list):
                    column_names = columns
                else:
                    column_names = []
                source_name = table.get("file", table_name)
                if table.get("sheet"):
                    source_name = f"{source_name}:{table['sheet']}"
                tables.append({"source_file": source_name,
                               "rows": table.get("rows"), "column_count": table.get("columns", len(column_names)),
                               "columns": column_names, "dtypes": table.get("dtypes", {}),
                               "missing_values": table.get("missing_values", {}),
                               "missing_total": table.get("missing_total"),
                               "duplicate_records": table.get("duplicate_records"),
                               "sampling_interval_seconds": table.get("sampling_interval_seconds")})
        mapping = mappings.get(dataset_id, {})
        audited_columns = {column for table in tables for column in table.get("columns", [])}
        documentation = mapping.get("source_documentation", [])
        mapped_fields = []
        for field in mapping.get("fields", []):
            source_present = field.get("source_column") in audited_columns
            semantic_documented = bool(field.get("meaning") and documentation and source_present)
            unit_documented = bool(field.get("source_unit") and field.get("unit_status") in {"verified", "source_documented"})
            verification_status = ("VERIFIED_SOURCE_DOCUMENTED" if semantic_documented and unit_documented
                                   else "SEMANTICALLY_MAPPED_UNIT_UNRESOLVED" if semantic_documented
                                   else "UNVERIFIED_MAPPING_EVIDENCE")
            mapped_fields.append({**field, "source_column_present_in_audited_schema": source_present,
                                  "semantic_status": "SOURCE_DOCUMENTED" if semantic_documented else "UNVERIFIED",
                                  "unit_verification_status": "DOCUMENTED" if unit_documented else "UNVERIFIED",
                                  "verification_status": verification_status,
                                  "verification_basis": "Explicit canonical mapping plus source documentation and audited header; numeric dtype/name alone is not evidence."})
        rows.append({
            "dataset_id": dataset_id,
            "name": item.get("name", dataset_id),
            "origin": item.get("origin", audit.get("origin", "UNKNOWN")),
            "availability_status": item.get("status", audit.get("status", "UNKNOWN")),
            "local_directory": item.get("raw_directory"),
            "present_file_count": len(available_files),
            "files": available_files,
            "tables": tables,
            "quality_summary": audit.get("quality_summary", {}),
            "canonical_mapping_status": mapping.get("status", "NO_CANONICAL_MAPPING"),
            "mapping_evidence_status": "SOURCE_DOCUMENTED_FIELDS_PRESENT" if any(x["semantic_status"] == "SOURCE_DOCUMENTED" for x in mapped_fields) else "UNVERIFIED_OR_UNAVAILABLE",
            "mapped_fields": mapped_fields,
            "verified_fields": [field for field in mapped_fields if field["verification_status"] == "VERIFIED_SOURCE_DOCUMENTED"],
            "limitations": audit.get("limitations", []),
            "audit_timestamp_utc": audit.get("audit_timestamp_utc"),
        })
    staging = []
    staging_dir = ROOT / "data" / "staging" / "audits"
    if staging_dir.is_dir():
        for path in sorted(staging_dir.glob("*_staging_audit.json")):
            try:
                report = _load_json(path)
                staging.append({"dataset_id": report.get("dataset_id"), "status": "STAGING_AUDIT_ONLY",
                                "origin": report.get("origin", "UNKNOWN_PENDING_REVIEW"),
                                "mapping_status": report.get("field_mappings", "UNVERIFIED"),
                                "source_count": len(report.get("files", [])),
                                "report_path": path.relative_to(ROOT).as_posix(),
                                "capability_eligible": False})
            except (OSError, json.JSONDecodeError):
                staging.append({"dataset_id": path.stem, "status": "INVALID_STAGING_AUDIT",
                                "capability_eligible": False})
    return {"status": "AUDITED_LOCAL_DATASETS", "datasets": rows, "staged_registrations": staging,
            "catalog_source": "datasets/audits/dataset_inventory.json",
            "mapping_source": "datasets/mappings/canonical_real_fields.json",
            "limitations": ["File presence and the last recorded audit checksum are reported. Canonical series reads recheck the selected raw file checksum.",
                            "Unavailable files and unsupported fields are not replaced with digital-twin or synthetic data."]}


def build_capabilities() -> dict[str, Any]:
    payload = _load_json(CAPABILITY_PATH)
    catalog = build_catalog()
    datasets = {row["dataset_id"]: row for row in catalog["datasets"]}
    derived = []
    for original in payload.get("features", []):
        feature = dict(original)
        support_text = " ".join(str(value).lower() for value in feature.get("available_dataset_support", []))
        related = []
        for dataset_id, dataset in datasets.items():
            aliases = (dataset_id.lower(), str(dataset.get("name", "")).lower())
            if any(alias and alias in support_text for alias in aliases) and dataset["present_file_count"]:
                related.append(dataset)
        documentation_evidence = []
        if "static project reports" in support_text or "documentation" in support_text:
            docs_dir = ROOT / "datasets" / "docs"
            if docs_dir.is_dir():
                documentation_evidence = [path.relative_to(ROOT).as_posix() for path in sorted(docs_dir.glob("*.md"))[:20]]
        required = feature.get("required_verified_fields", {})
        verified_evidence = []
        requirements_met = bool(required)
        for dataset_id, fields in required.items():
            dataset = datasets.get(dataset_id, {})
            actual_fields = {item.get("canonical_field") for item in dataset.get("verified_fields", [])}
            if all(field in actual_fields for field in fields):
                verified_evidence.extend(f"{dataset_id}/{field}" for field in fields)
            else:
                requirements_met = False
        declared = original.get("status", "INSUFFICIENT_DATA")
        has_audited_simulated_support = any(item.get("origin") in {"SIMULATED_BENCHMARK", "DIGITAL_TWIN_SYNTHETIC"} for item in related)
        twin_path = ROOT / "datasets" / "synthetic" / "digital_twin_scenarios.jsonl"
        if not has_audited_simulated_support and ("digital-twin" in support_text or "synthetic" in support_text) and twin_path.is_file():
            try:
                twin_lines = [json.loads(line) for line in twin_path.read_text(encoding="utf-8").splitlines() if line.strip()]
                has_audited_simulated_support = bool(twin_lines) and all(row.get("provenance_label") == "DIGITAL_TWIN_SYNTHETIC" for row in twin_lines)
            except (OSError, json.JSONDecodeError):
                has_audited_simulated_support = False
        if declared == "REAL_DATA_READY":
            state = "REAL_DATA_READY" if requirements_met else "PARTIALLY_SUPPORTED" if related else "INSUFFICIENT_DATA"
        elif declared == "PARTIALLY_SUPPORTED":
            state = "PARTIALLY_SUPPORTED" if related or documentation_evidence else "INSUFFICIENT_DATA"
        elif declared == "SIMULATED_DATA_ONLY":
            state = "SIMULATED_DATA_ONLY" if has_audited_simulated_support else "INSUFFICIENT_DATA"
        elif declared == "NOT_AVAILABLE":
            state = "INSUFFICIENT_DATA" if related else "NOT_AVAILABLE"
        else:
            state = declared
        feature["declared_status"] = declared
        feature["status"] = state
        feature["audit_evidence"] = [{"dataset_id": item["dataset_id"], "origin": item["origin"],
                                      "audit_timestamp_utc": item.get("audit_timestamp_utc"),
                                      "audit_status": item.get("availability_status"),
                                      "verified_fields": [field.get("canonical_field") for field in item.get("verified_fields", [])]}
                                     for item in related]
        feature["documentation_evidence"] = documentation_evidence
        feature["verified_field_evidence"] = verified_evidence
        feature["status_derivation"] = "Derived from current audited dataset availability, provenance, field mapping evidence, and explicit feature requirements. Documentation support is listed separately. Numeric columns and plausible names do not satisfy semantic requirements."
        if state == "REAL_DATA_READY" and not verified_evidence:
            feature["status"] = "INSUFFICIENT_DATA"
            feature["missing_requirements"] = list(feature.get("missing_requirements", [])) + ["No explicit verified field-level capability evidence"]
        derived.append(feature)
    return {"status": "AUDIT_DERIVED_CAPABILITY_MATRIX", "generated_from": ["datasets/audits/dataset_inventory.json", "datasets/audits/{dataset_id}.json", "datasets/mappings/canonical_real_fields.json"],
            "staged_registrations_are_excluded": True, **{**payload, "features": derived}}


def _dataset_spec(dataset_id: str) -> dict[str, Any]:
    datasets = _load_json(MAPPING_PATH).get("datasets", {})
    if dataset_id not in datasets and _audit_by_id(dataset_id) is None:
        raise DatasetNotFoundError(dataset_id)
    return datasets.get(dataset_id, {"fields": [], "provenance_label": None})


def _field_spec(dataset_id: str, field_name: str) -> tuple[dict[str, Any], dict[str, Any]]:
    spec = _dataset_spec(dataset_id)
    for field in spec.get("fields", []):
        if field.get("canonical_field") == field_name:
            return spec, field
    supported = [item.get("canonical_field") for item in spec.get("fields", [])]
    raise UnsupportedSeriesError(f"Field '{field_name}' is not verified for {dataset_id}. Supported fields: {supported or 'none'}.")


def _timestamp(text: str, format_string: str) -> datetime:
    value = text.strip()
    if format_string == "%d/%m/%Y %H:%M":
        value = value.strip("'")
    return datetime.strptime(value, format_string)


SERIES_PARSER_VERSION = 1


@lru_cache(maxsize=4)
def _parse_series_rows_cached(
    path_text: str, size_bytes: int, modified_ns: int, source_sha256: str,
    timestamp_column: str, value_column: str, timestamp_format: str,
    parser_version: int,
) -> tuple[tuple[tuple[datetime, int, str, float | None], ...], int, int, tuple[float, ...]]:
    """Cache bounded parsed rows by source fingerprint and parser/schema version."""
    del size_bytes, modified_ns, source_sha256, parser_version  # Cache-key inputs.
    path = Path(path_text)
    parsed_rows: list[tuple[datetime, int, str, float | None]] = []
    missing_count = 0
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        headers = reader.fieldnames or []
        required = {timestamp_column, value_column}
        absent = sorted(required.difference(headers))
        if absent:
            raise DatasetIntegrityError(f"Required source columns are absent from {path.name}: {absent}")
        for source_row, row in enumerate(reader, start=2):
            timestamp_original = row.get(timestamp_column, "") or ""
            try:
                timestamp = _timestamp(timestamp_original, timestamp_format)
            except ValueError as exc:
                raise DatasetIntegrityError(f"Invalid timestamp in {path.name} at source row {source_row}.") from exc
            raw_value = row.get(value_column, "")
            try:
                value = float(raw_value) if raw_value not in (None, "") else None
                if value is not None and not math.isfinite(value):
                    value = None
            except (TypeError, ValueError):
                value = None
            if value is None:
                missing_count += 1
            parsed_rows.append((timestamp, source_row, timestamp_original, value))
    parsed_rows.sort(key=lambda record: (record[0], record[1]))
    duplicate_count = len(parsed_rows) - len({row[0] for row in parsed_rows})
    observed = tuple(sorted({(parsed_rows[i][0] - parsed_rows[i - 1][0]).total_seconds()
                             for i in range(1, len(parsed_rows))}))
    return tuple(parsed_rows), missing_count, duplicate_count, observed


def read_canonical_series(dataset_id: str, field_name: str, *, offset: int | None = 0,
                          limit: int = 500) -> dict[str, Any]:
    """Return a stable chronological page, or a tail page when offset is None."""
    if (offset is not None and offset < 0) or not 1 <= limit <= 1000:
        raise ValueError("offset must be nonnegative or null and limit must be between 1 and 1000")
    spec, field = _field_spec(dataset_id, field_name)
    relative = spec["source_file"]
    path = ROOT / relative
    if not path.is_file():
        raise DatasetNotFoundError(f"Required source file is missing: {relative}")
    expected_hash = spec.get("source_sha256")
    actual_hash = _sha256(path)
    if expected_hash and actual_hash != expected_hash:
        raise DatasetIntegrityError(f"SHA-256 mismatch for {relative}; expected audited source checksum does not match.")

    timestamp_spec = spec["timestamp"]
    source_stat = path.stat()
    parsed_rows, missing_count, duplicate_count, observed = _parse_series_rows_cached(
        str(path), source_stat.st_size, source_stat.st_mtime_ns, actual_hash,
        timestamp_spec["source_column"], field["source_column"], timestamp_spec["format"],
        SERIES_PARSER_VERSION,
    )
    page = parsed_rows[-limit:] if offset is None else parsed_rows[offset:offset + limit]
    records = [{
        "source_dataset": dataset_id,
        "source_row_number": source_row,
        "timestamp": timestamp.isoformat(sep=" "),
        "timestamp_original": timestamp_original,
        "timestamp_timezone": timestamp_spec.get("timezone"),
        "sampling_interval_seconds": timestamp_spec["sampling_interval_seconds"],
        "original_column": field["source_column"],
        "canonical_field": field_name,
        "semantic_meaning": field["meaning"],
        "value": value,
        "unit": field["source_unit"],
        "missing": value is None,
        "provenance_label": spec["provenance_label"],
        "source_path": relative,
        "source_sha256": actual_hash,
        "transformation_history": spec["transformation_history"],
    } for timestamp, source_row, timestamp_original, value in page]
    interval_matches = all(value == timestamp_spec["sampling_interval_seconds"] for value in observed)
    return {
        "dataset_id": dataset_id,
        "canonical_field": field_name,
        "meaning": field["meaning"],
        "source_column": field["source_column"],
        "source_unit": field["source_unit"],
        "unit_status": field.get("unit_status"),
        "provenance_label": spec["provenance_label"],
        "source_path": relative,
        "source_sha256": actual_hash,
        "timezone": timestamp_spec.get("timezone"),
        "sampling_interval_seconds": timestamp_spec["sampling_interval_seconds"],
        "row_count": len(parsed_rows),
        "missing_value_count": missing_count,
        "duplicate_timestamp_count": duplicate_count,
        "observed_intervals_seconds": list(observed),
        "offset": offset,
        "limit": limit,
        "records": records,
        "transformations": spec["transformation_history"],
        "data_quality_status": "SOURCE_CHECKSUM_MATCH_SCHEMA_AND_CADENCE_VALIDATED" if interval_matches else "SOURCE_CHECKSUM_MATCH_WITH_IRREGULAR_CADENCE",
        "limitations": ["The output is a source series, not an inferred plant demand signal.",
                        "No timezone was added; source timestamp semantics are retained.",
                        "No numeric unit conversion or cross-dataset merge was performed."],
    }
