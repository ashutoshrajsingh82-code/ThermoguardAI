"""Create a non-destructive provenance/schema audit for newly acquired files.

The command reads sources only and writes JSON under a staging output directory.
It does not copy files into data/raw, modify mappings, or create processed data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from datasets.scripts.audit import inspect

ORIGINS = {"REAL_MEASURED", "PUBLIC_BENCHMARK", "SIMULATED_BENCHMARK", "AGGREGATED_BENCHMARK", "DIGITAL_TWIN_SYNTHETIC", "UNKNOWN_PENDING_REVIEW"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def audit_path(path: Path) -> dict:
    stat = path.stat()
    record = {"source_path": str(path), "source_name": path.name,
              "bytes": stat.st_size, "sha256": sha256(path),
              "extension": path.suffix.lower() or "unknown"}
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as archive:
            bad_member = archive.testzip()
            record["archive_integrity"] = "CRC_OK" if bad_member is None else "CRC_FAILED"
            record["first_bad_member"] = bad_member
            record["members"] = [{"name": info.filename, "bytes": info.file_size,
                                  "crc32": f"{info.CRC:08x}", "directory": info.is_dir()}
                                 for info in archive.infolist()]
        record["tables"] = inspect(path)
    elif path.suffix.lower() in {".csv", ".tsv", ".txt", ".xlsx", ".xls"}:
        record["tables"] = inspect(path)
    else:
        record["content_audit"] = "File hash and size recorded; tabular schema audit unsupported for this format."
    return record


def _tables(files: list[dict]) -> list[dict]:
    """Flatten direct and archive-member table descriptions without guessing fields."""
    found = []
    for file_record in files:
        for table in file_record.get("tables", []) or []:
            if isinstance(table, dict) and "column_names" in table:
                found.append({"file": file_record["source_name"], **table})
            elif isinstance(table, dict):
                for member in table.get("table", []) or []:
                    if isinstance(member, dict):
                        found.append({"file": file_record["source_name"], "archive_member": table.get("name"), **member})
    return found


def _mapping_report(mapping_path: Path | None, tables: list[dict]) -> dict:
    columns = {column for table in tables for column in table.get("column_names", [])}
    if mapping_path is None:
        mappings = []
    else:
        raw = json.loads(mapping_path.read_text(encoding="utf-8"))
        mappings = raw.get("fields", []) if isinstance(raw, dict) else []
    rows = []
    mapped_columns = set()
    for item in mappings:
        source_column = item.get("source_column")
        semantic = item.get("semantic_evidence") or {}
        unit = item.get("unit_evidence") or {}
        reviewed = bool(item.get("reviewed_by") and semantic.get("source") and semantic.get("locator")
                        and unit.get("source") and unit.get("locator") and item.get("meaning")
                        and item.get("meaning", "").lower() not in {"unknown", "unverified"}
                        and item.get("unit") and item.get("unit", "").lower() not in {"unknown", "unverified", "n/a"}
                        and item.get("unit_status") in {"verified", "source_documented"})
        present = source_column in columns
        status = "VERIFIED_DOCUMENTED" if reviewed and present else "REJECTED_SOURCE_COLUMN_ABSENT" if reviewed else "UNVERIFIED_PENDING_REVIEW"
        if status == "VERIFIED_DOCUMENTED":
            mapped_columns.add(source_column)
        rows.append({"source_column": source_column, "canonical_field": item.get("canonical_field"),
                     "meaning": item.get("meaning") if reviewed and present else None,
                     "unit": item.get("unit") if reviewed and present else None,
                     "unit_status": item.get("unit_status") if reviewed and present else "UNVERIFIED",
                     "status": status, "source_column_present_in_audited_schema": present,
                     "semantic_evidence": semantic if reviewed else None,
                     "unit_evidence": unit if reviewed else None,
                     "reviewed_by": item.get("reviewed_by") if reviewed else None,
                     "capability_ids": item.get("capability_ids", []) if reviewed and present else []})
    unmapped = sorted(columns - mapped_columns)
    return {"status": "MAPPINGS_REVIEWED" if rows and all(row["status"] == "VERIFIED_DOCUMENTED" for row in rows) else "UNVERIFIED_PENDING_DOCUMENTATION_REVIEW",
            "policy": "Numeric dtype, plausible column name, or nonempty values never verify meaning or units. Both semantic and unit evidence plus reviewer approval are required.",
            "fields": rows,
            "unmapped_or_unverified_source_columns": unmapped}


def _capability_report(tables: list[dict], mapping_report: dict) -> dict:
    verified = [row for row in mapping_report["fields"] if row["status"] == "VERIFIED_DOCUMENTED"]
    timestamped = any(table.get("timestamp_fields") for table in tables)
    numeric_columns = sorted({column for table in tables for column, dtype in table.get("dtypes", {}).items()
                              if any(token in str(dtype).lower() for token in ("int", "float", "number"))})
    definitions_path = ROOT / "datasets" / "audits" / "feature_capability_matrix.json"
    definitions = json.loads(definitions_path.read_text(encoding="utf-8")).get("features", []) if definitions_path.is_file() else []
    features = []
    for definition in definitions:
        feature_id = definition.get("feature_id")
        evidence = [row["canonical_field"] for row in verified if feature_id in row.get("capability_ids", [])]
        features.append({"feature_id": feature_id,
                         "status": "STAGING_EVIDENCE_ONLY" if evidence else "INSUFFICIENT_DATA",
                         "verified_fields": evidence, "promotion_required": True,
                         "missing_requirements": [] if evidence else list(definition.get("missing_requirements", []))})
    return {"status": "STAGING_AUDIT_ONLY", "real_data_ready_capabilities": [],
            "features": features,
            "observed_numeric_columns": numeric_columns,
            "timestamp_column_candidates": [field.get("column") for table in tables for field in table.get("timestamp_fields", [])],
            "cadence_verified": any(any(field.get("valid_count") == table.get("rows") and field.get("invalid_count") == 0
                                         and field.get("duplicate_timestamps") == 0 and len(field.get("sampling_interval_counts", {})) == 1
                                         for field in table.get("timestamp_fields", [])) for table in tables),
            "has_timestamp_candidate": timestamped,
            "limitations": ["Schema evidence alone does not establish semantic fields or capability readiness.",
                            "Staged datasets do not affect active application capabilities until mapping review and explicit promotion."]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", action="append", required=True, help="Source file; repeat for multiple files.")
    parser.add_argument("--dataset-id", required=True)
    parser.add_argument("--origin", choices=sorted(ORIGINS), default="UNKNOWN_PENDING_REVIEW")
    parser.add_argument("--source-uri", help="Authoritative dataset or download URI for provenance.")
    parser.add_argument("--license", dest="license_name", help="License identifier or source statement.")
    parser.add_argument("--provenance-evidence", help="Source document/record supporting the origin classification.")
    parser.add_argument("--reviewed-by", help="Reviewer approving provenance and mapping evidence.")
    parser.add_argument("--mapping", type=Path, help="Optional reviewed JSON mapping with per-field semantic_evidence and unit_evidence.")
    parser.add_argument("--output-dir", default="data/staging/audits")
    args = parser.parse_args(argv)
    if not args.dataset_id or not args.dataset_id[0].isalnum() or any(not (char.isalnum() or char in "._-") for char in args.dataset_id) or ".." in args.dataset_id:
        parser.error("dataset-id must be a simple alphanumeric identifier with optional dot, dash, or underscore")
    paths = [Path(item).expanduser().resolve() for item in args.source]
    missing = [str(path) for path in paths if not path.is_file()]
    if missing:
        parser.error("Source file(s) do not exist: " + ", ".join(missing))
    out_dir = (ROOT / args.output_dir).resolve() if not Path(args.output_dir).is_absolute() else Path(args.output_dir).resolve()
    if out_dir == ROOT / "data" / "raw" or (ROOT / "data" / "raw") in out_dir.parents or out_dir == ROOT / "data" / "processed" or (ROOT / "data" / "processed") in out_dir.parents:
        parser.error("Audit output must be separate from production raw and processed data directories.")
    out_dir.mkdir(parents=True, exist_ok=True)
    mapping_path = args.mapping.resolve() if args.mapping else None
    if mapping_path and not mapping_path.is_file():
        parser.error(f"Mapping file does not exist: {mapping_path}")
    file_rows = []
    for path in paths:
        record = audit_path(path)
        try:
            record["source_path"] = path.relative_to(ROOT).as_posix()
            record["source_location"] = "PROJECT_RELATIVE"
        except ValueError:
            record["source_path"] = path.name
            record["source_location"] = "EXTERNAL_LOCAL_PATH_REDACTED; use source_uri for durable provenance"
        file_rows.append(record)
    tables = _tables(file_rows)
    mapping_report = _mapping_report(mapping_path, tables)
    provenance_approved = bool(args.provenance_evidence and args.reviewed_by and args.origin != "UNKNOWN_PENDING_REVIEW")
    classified_origin = args.origin if provenance_approved else "UNKNOWN_PENDING_REVIEW"
    timestamp_rows = [{"file": table.get("file"), "archive_member": table.get("archive_member"), **item}
                      for table in tables for item in table.get("timestamp_fields", [])]
    missing_rows = [{"file": table.get("file"), "archive_member": table.get("archive_member"),
                     "rows": table.get("rows"), "missing_counts": table.get("missing_values", {}),
                     "missing_percent": table.get("missing_pct", {}), "duplicate_records": table.get("duplicate_records"),
                     "duplicate_timestamps": [field.get("duplicate_timestamps") for field in table.get("timestamp_fields", [])]}
                    for table in tables]
    reports = {
        "source_inventory": {"dataset_id": args.dataset_id, "source_uri": args.source_uri, "license": args.license_name,
                              "origin": classified_origin, "files": [{key: item.get(key) for key in ("source_name", "source_path", "source_location", "extension", "bytes", "sha256", "archive_integrity", "members")} for item in file_rows]},
        "checksum_report": {"dataset_id": args.dataset_id, "files": [{"source_path": item["source_path"], "bytes": item["bytes"], "sha256": item["sha256"], "archive_integrity": item.get("archive_integrity")} for item in file_rows]},
        "schema_report": {"dataset_id": args.dataset_id, "tables": tables},
        "timestamp_cadence_report": {"dataset_id": args.dataset_id, "fields": timestamp_rows,
                                     "timezone_policy": "No timezone is inferred or assigned; naive source values remain unspecified."},
        "missingness_report": {"dataset_id": args.dataset_id, "tables": missing_rows},
        "field_mapping_report": {"dataset_id": args.dataset_id, **mapping_report},
        "provenance_classification": {"dataset_id": args.dataset_id, "origin": classified_origin,
                                       "claimed_origin": args.origin, "status": "REVIEWED_WITH_EVIDENCE" if provenance_approved else "REVIEW_REQUIRED",
                                       "source_uri": args.source_uri, "license": args.license_name,
                                       "evidence_reference": args.provenance_evidence if provenance_approved else None,
                                       "reviewed_by": args.reviewed_by if provenance_approved else None},
        "capability_matrix": {"dataset_id": args.dataset_id, **_capability_report(tables, mapping_report)},
    }
    report = {"schema_version": 2, "created_at_utc": datetime.now(timezone.utc).isoformat(),
              "dataset_id": args.dataset_id, "origin": classified_origin,
              "status": "STAGING_AUDIT_ONLY", "field_mappings": mapping_report["status"],
              "files": file_rows, "reports": {key: f"{args.dataset_id}_{key}.json" for key in reports},
              "limitations": ["No semantic mapping or unit is inferred from numeric dtype, column name, or range.",
                              "A clean checksum/archive/schema audit does not establish dataset suitability.",
                              "Source timezone is reported only when encoded; naive timestamps remain unspecified.",
                              "Staged records do not update production registry, canonical mappings, or dashboard capabilities."]}
    outputs = {f"{args.dataset_id}_{key}.json": value for key, value in reports.items()}
    outputs[f"{args.dataset_id}_staging_audit.json"] = report
    collisions = [out_dir / name for name in outputs if (out_dir / name).exists()]
    if collisions:
        parser.error("Refusing to overwrite staging report(s): " + ", ".join(str(path) for path in collisions))
    for name, payload in outputs.items():
        (out_dir / name).write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    print(out_dir / f"{args.dataset_id}_staging_audit.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
