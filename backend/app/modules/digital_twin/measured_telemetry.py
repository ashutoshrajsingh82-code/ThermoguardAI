"""Read-only measured historical telemetry view backed by an explicit tag registry."""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from app.modules.data_integration.service import read_canonical_series

ROOT = Path(__file__).resolve().parents[4]
REGISTRY_PATH = ROOT / "datasets" / "registry" / "equipment_tag_registry.v1.json"


def measured_telemetry_state() -> dict[str, Any]:
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    equipment = {row["equipment_id"]: {**row, "measurements": []} for row in registry["equipment"]}
    telemetry: list[dict[str, Any]] = []
    missing_sensors: list[dict[str, Any]] = []
    today = datetime.now(timezone.utc).date()
    for mapping in registry["tags"]:
        flags: list[str] = []
        record = None
        try:
            series = read_canonical_series(registry["dataset_id"], mapping["field"], offset=None, limit=1)
            if series.get("source_column") != mapping["tag"]:
                raise ValueError(f"Registry tag does not match audited source column for {mapping['field']}.")
            record = series["records"][-1] if series.get("records") else None
        except (FileNotFoundError, KeyError, ValueError) as exc:
            flags.append("SOURCE_OR_MAPPING_UNAVAILABLE")
            reason = str(exc)
            series = {}
        else:
            reason = None

        timestamp = record.get("timestamp") if record else None
        age_days = None
        freshness = "UNAVAILABLE"
        if timestamp:
            try:
                source_date = datetime.fromisoformat(timestamp).date()
                age_days = max(0, (today - source_date).days)
                freshness = "CURRENT_SOURCE_RECORD" if age_days <= 1 else "STALE_HISTORICAL_DATA"
            except ValueError:
                freshness = "INVALID_SOURCE_TIMESTAMP"
        else:
            flags.append("TIMESTAMP_UNAVAILABLE")

        value = record.get("value") if record else None
        if value is None:
            flags.append("MISSING_READING")
            missing_sensors.append({"equipment_id": mapping["equipment_id"], "tag": mapping["tag"],
                                    "field": mapping["field"], "reason": reason or "Latest source record has no finite value."})
        else:
            flags.append("VALUE_PRESENT")
        if mapping["unit_status"] not in {"verified", "source_documented"}:
            flags.append("UNIT_BASIS_UNRESOLVED")
        if registry["timestamp"].get("timezone") is None:
            flags.append("SOURCE_TIMEZONE_UNSPECIFIED")
        if series.get("data_quality_status", "").endswith("IRREGULAR_CADENCE"):
            flags.append("IRREGULAR_SOURCE_CADENCE")

        item = {
            "equipment_id": mapping["equipment_id"], "tag": mapping["tag"], "canonical_field": mapping["field"],
            "meaning": mapping["meaning"], "value": value, "unit": mapping["unit"], "unit_status": mapping["unit_status"],
            "timestamp": timestamp, "timestamp_timezone": registry["timestamp"].get("timezone"),
            "freshness_status": freshness, "age_days_estimate": age_days, "quality_flags": flags,
            "source_dataset": registry["dataset_id"], "source_row_number": record.get("source_row_number") if record else None,
            "source_sha256": series.get("source_sha256"), "provenance_label": registry["provenance_label"],
            "sampling_interval_seconds": series.get("sampling_interval_seconds", registry["timestamp"].get("sampling_interval_seconds")),
        }
        telemetry.append(item)
        if mapping["equipment_id"] in equipment:
            equipment[mapping["equipment_id"]]["measurements"].append(item)

    return {
        "mode": "MEASURED_HISTORICAL", "available": bool(telemetry), "real_time_monitoring": False,
        "source_scope": "HISTORICAL_PUBLIC_DATASET_ROLES_NOT_CUSTOMER_PLANT_ASSETS",
        "plant_telemetry": False,
        "provenance_label": registry["provenance_label"], "registry_id": registry["registry_id"],
        "registry_version": registry["version"], "registry_status": registry["status"],
        "source_dataset": registry["dataset_id"], "equipment": list(equipment.values()),
        "telemetry": telemetry, "missing_sensors": missing_sensors,
        "freshness_summary": {"status": "HISTORICAL_STATIC_SOURCE_NOT_LIVE",
                              "newest_timestamp": max((x["timestamp"] for x in telemetry if x["timestamp"]), default=None),
                              "freshness_basis": "Age is an approximate calendar-day comparison; source timezone is unspecified."},
        "limitations": registry["limitations"],
    }
