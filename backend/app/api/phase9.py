"""Read-only Phase 9 integration API over audited artifacts and the digital twin."""
from __future__ import annotations

import json
import csv
import gzip
import hashlib
from pathlib import Path
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app.modules.copilot.service import answer as copilot_answer
from app.modules.digital_twin.measured_telemetry import measured_telemetry_state
from app.modules.optimisation.pipeline import ROOT as PROJECT_ROOT
from app.modules.data_integration.service import DatasetIntegrityError, build_capabilities, build_catalog, read_canonical_series
from app.modules.thermosync.measured import measured_inventory_report
from app.modules.optimisation.measured import optimize_measured, readiness as load_measured_optimisation_readiness

router = APIRouter(prefix="/api/v1", tags=["phase-9-integration"])


class ReportEnvelope(BaseModel):
    status: str
    source_file: str | None = None
    provenance_label: str | None = None
    provenance: str | None = None
    data_available: bool | None = None
    message: str | None = None
    missing_requirements: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    data: Any


class SystemOverview(BaseModel):
    status: str
    provenance: str
    data_available: bool
    message: str
    missing_requirements: list[str]
    plant_operating_status: str
    external_thermal_supply_kw: float | None
    recoverable_waste_heat_kw: float | None
    thermal_demand_kw: float | None
    scenario_external_energy_reduction_kwh: float | None
    data_quality_status: str
    forecast_status: str
    real_time_monitoring: bool
    provenance_label: str
    limitations: list[str]
    verified_source_observations: list[dict[str, Any]]


class CopilotResponse(BaseModel):
    answer: str
    sources: list[str]
    provenance_label: str | None = None
    limitations: list[str]
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    ingestion_action: str | None = None
    mode: str = "AUDIT_RETRIEVAL"
    numerical_analysis: dict[str, Any] | None = None


class WhatIfInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_availability_fraction: float = Field(1.0, ge=0, le=1)
    exchanger_efficiency_fraction: float = Field(0.72, ge=0, le=1)
    demand_multiplier: float = Field(1.0, gt=0, le=3)
    recovery_enabled: bool = True


class MeasuredOptimisationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_ids: list[str] = Field(min_length=1, max_length=100)
    load_ids: list[str] = Field(min_length=1, max_length=100)


class CopilotRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=1200)
    what_if: WhatIfInput | None = None


def _load(relative: str) -> Any:
    path = (PROJECT_ROOT / relative).resolve()
    if PROJECT_ROOT.resolve() not in path.parents:
        raise HTTPException(status_code=400, detail={"code": "invalid_report_path", "message": "Invalid report path."})
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail={"code": "report_unavailable", "message": f"Required report is unavailable: {relative}"})
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=500, detail={"code": "report_invalid", "message": f"Could not read report: {relative}", "reason": str(exc)})


def _jsonl_tail(relative: str, limit: int) -> tuple[int, list[dict]]:
    path = PROJECT_ROOT / relative
    try:
        rows = []
        with path.open(encoding="utf-8") as stream:
            count = 0
            for line in stream:
                if line.strip():
                    count += 1
                    rows.append(json.loads(line))
                    if len(rows) > limit:
                        rows.pop(0)
        return count, rows
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail={"code": "report_unavailable", "message": f"Required report is unavailable: {relative}"})
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=500, detail={"code": "report_invalid", "message": f"Could not read report: {relative}", "reason": str(exc)})


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _insufficient(message: str, missing: list[str], *, data: Any = None) -> dict[str, Any]:
    return {"status": "INSUFFICIENT_REAL_DATA", "provenance": "NONE", "data_available": False,
            "message": message, "missing_requirements": missing, "data": data}


def _steamguard_event_identity(events: list[dict], variant: str) -> list[dict]:
    provenance = _load("data/processed/steamguard/provenance.json").get(variant, {})
    output = []
    for event in events:
        signal = event.get("affected_signal")
        item = {**event,
                "source_dataset": event.get("source_dataset", provenance.get("source_dataset", "scidata_boiler")),
                "source_file": event.get("source_file", provenance.get("source_file")),
                "source_sha256": event.get("source_sha256", provenance.get("source_sha256")),
                "original_tag": event.get("original_tag", signal if signal not in (None, "unknown_signal", "timestamp_parsed") else None),
                "verified_meaning": event.get("verified_meaning"),
                "meaning_status": event.get("meaning_status", "UNVERIFIED"),
                "unit_status": event.get("unit_status", "UNVERIFIED" if signal != "timestamp_parsed" else "NOT_APPLICABLE"),
                "source_timestamp": event.get("source_timestamp", event.get("detection_timestamp")),
                "provenance_label": event.get("provenance_label", "REAL_MEASURED"),
                "confidence": None,
                "confidence_note": "Not reported as a probability; heuristic flags are not calibrated against real fault labels."}
        output.append(item)
    return output


@router.get("/system/overview", response_model=SystemOverview, summary="Current artifact-backed system overview")
def system_overview() -> dict:
    forecast = _load("data/processed/forecasting/data_suitability_assessment.json")
    quality = measured_inventory_report()
    source_observations = []
    series_requests = (("openml_41170", "steam_output_flow"),
                       ("openml_41170", "steam_output_temperature"),
                       ("uci_steel", "electricity_energy_consumption"))
    for dataset_id, field_name in series_requests:
        try:
            series = read_canonical_series(dataset_id, field_name, offset=None, limit=1)
            record = (series.get("records") or [None])[0]
            source_observations.append({"dataset_id": dataset_id, "field": field_name,
                "meaning": series.get("meaning"), "value": record.get("value") if record else None,
                "unit": series.get("source_unit"), "timestamp": record.get("timestamp") if record else None,
                "timezone": series.get("timezone"), "sampling_interval_seconds": series.get("sampling_interval_seconds"),
                "provenance_label": series.get("provenance_label"), "source_file": series.get("source_path"),
                "source_sha256": series.get("source_sha256"), "quality_status": series.get("data_quality_status"),
                "freshness_status": "HISTORICAL_STATIC_SOURCE_NOT_LIVE"})
        except (KeyError, ValueError, OSError) as exc:
            source_observations.append({"dataset_id": dataset_id, "field": field_name, "value": None,
                "unit": None, "timestamp": None, "provenance_label": None,
                "quality_status": "SOURCE_UNAVAILABLE", "freshness_status": "UNAVAILABLE",
                "reason": f"{type(exc).__name__}: {exc}"})
    return {"status": "INSUFFICIENT_REAL_DATA", "provenance": "NONE", "data_available": False,
            "message": "Verified plant operational measurements are unavailable.",
            "missing_requirements": ["verified site thermal supply and demand", "identified source/load measurements", "live historian connection for current operating state"],
            "plant_operating_status": "INSUFFICIENT_REAL_DATA",
            "external_thermal_supply_kw": None, "recoverable_waste_heat_kw": None,
            "thermal_demand_kw": None, "scenario_external_energy_reduction_kwh": None,
            "data_quality_status": quality["status"], "forecast_status": forecast["status"],
            "real_time_monitoring": False, "provenance_label": "REAL_MEASURED_SOURCE_SERIES_ONLY",
            "verified_source_observations": source_observations,
            "limitations": ["No verified plant thermal supply, recoverable heat, demand or operating status is available.",
                            "Historical source observations are static public dataset records and are not this plant's live telemetry.",
                            *quality.get("limitations", [])]}


@router.get("/digital-twin/state", response_model=ReportEnvelope, summary="Measured digital-twin readiness; no synthetic state is returned")
def digital_twin_state() -> dict:
    return _insufficient("No verified live historian connection or measured equipment state is available.",
                         ["authenticated read-only historian connection", "versioned equipment/tag mapping", "timestamped measured values and quality flags"])


@router.get("/digital-twin/measured-state", response_model=ReportEnvelope,
            summary="Measured telemetry readiness; returns no synthetic fallback")
def measured_digital_twin_state() -> dict:
    try:
        data = measured_telemetry_state()
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=503, detail={"code": "measured_telemetry_registry_unavailable",
                                                    "message": "The versioned measured telemetry registry or required audit data is unavailable."}) from exc
    except DatasetIntegrityError as exc:
        raise HTTPException(status_code=409, detail={"code": "measured_telemetry_integrity_error",
                                                    "message": "Measured source integrity validation failed; telemetry was not returned."}) from exc
    return {"status": "MEASURED_HISTORICAL_SOURCE_RECORDS" if data["available"] else "INSUFFICIENT_VERIFIED_DATA",
            "source_file": "datasets/registry/equipment_tag_registry.v1.json; datasets/mappings/canonical_real_fields.json",
            "provenance_label": data["provenance_label"] if data["available"] else None,
            "data_available": data["available"],
            "message": "Historical public dataset source records only; these records are not telemetry from a connected customer plant.",
            "limitations": data["limitations"], "data": data}


@router.get("/steamguard/anomalies", response_model=ReportEnvelope, summary="SteamGuard anomaly candidates")
def steamguard_anomalies(variant: Literal["completed", "uncompleted"] = "completed",
                         limit: int = Query(100, ge=1, le=1000)) -> dict:
    path = f"data/processed/steamguard/{variant}_anomalies.jsonl"
    count, events = _jsonl_tail(path, limit)
    events = _steamguard_event_identity(events, variant)
    summary = _load(f"data/processed/steamguard/{variant}_detection_summary.json")
    return {"status": "CANDIDATES_ONLY", "source_file": path, "provenance_label": "REAL_MEASURED",
            "limitations": ["Statistical anomaly candidates are not confirmed equipment failures.",
                            "Signal meanings and units remain unresolved."],
            "data": {"variant": variant, "total_count": count, "returned_count": len(events),
                     "summary": {"range": summary.get("timestamp_range_source_local"),
                                 "anomaly_event_count": summary.get("anomaly_event_count")}, "events": events}}


@router.get("/steamguard/sensor-faults", response_model=ReportEnvelope, summary="SteamGuard sensor-fault candidates")
def steamguard_sensor_faults(variant: Literal["completed", "uncompleted"] = "completed",
                             limit: int = Query(100, ge=1, le=1000)) -> dict:
    path = f"data/processed/steamguard/{variant}_sensor_faults.jsonl"
    count, events = _jsonl_tail(path, limit)
    events = _steamguard_event_identity(events, variant)
    summary = _load(f"data/processed/steamguard/{variant}_detection_summary.json")
    return {"status": "CANDIDATES_ONLY", "source_file": path, "provenance_label": "REAL_MEASURED",
            "limitations": ["Heuristic fault flags are candidates; a real process transition can trigger them.",
                            "Sensor tag meanings and units are unverified."],
            "data": {"variant": variant, "total_count": count, "returned_count": len(events),
                     "events_by_type": summary.get("sensor_fault_events_by_type", {}), "events": events}}


@router.get("/steamguard/series/{signal}", response_model=ReportEnvelope,
            summary="Chronological signal series matching the selected SteamGuard dataset variant and original tag")
def steamguard_series(signal: str, variant: Literal["completed", "uncompleted"] = "completed",
                      limit: int = Query(1000, ge=1, le=5000),
                      from_date: str | None = None, to_date: str | None = None) -> dict:
    filename = f"xinan_{variant}_data_preprocessed.csv.gz"
    report_name = f"xinan_{variant}_data_preprocessed.report.json"
    report = _load(f"data/processed/scidata_boiler/{report_name}")
    if signal not in report.get("numeric_source_columns", []):
        raise HTTPException(status_code=404, detail={"code": "steamguard_signal_not_found",
            "message": f"Signal is not an audited numeric tag in the {variant} variant."})
    try:
        if from_date: datetime.strptime(from_date, "%Y-%m-%d")
        if to_date: datetime.strptime(to_date, "%Y-%m-%d")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"code": "invalid_date_filter", "message": "Date filters must use YYYY-MM-DD."}) from exc
    if from_date and to_date and from_date > to_date:
        raise HTTPException(status_code=422, detail={"code": "invalid_date_filter", "message": "from_date must not be later than to_date."})
    relative = f"data/processed/scidata_boiler/{filename}"
    path = PROJECT_ROOT / relative
    try:
        if _file_sha256(path) != report.get("output_sha256"):
            raise HTTPException(status_code=409, detail={"code": "steamguard_series_integrity_error", "message": "Phase 4 source checksum mismatch."})
        rows = []
        with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            for row in reader:
                raw = row.get(signal, "")
                try: value = float(raw) if raw not in (None, "") else None
                except (TypeError, ValueError): value = None
                timestamp = row.get("timestamp_parsed") or None
                if from_date and (not timestamp or timestamp[:10] < from_date): continue
                if to_date and (not timestamp or timestamp[:10] > to_date): continue
                rows.append({"timestamp": timestamp,
                             "source_row_number": int(row["source_row_number"]),
                             "value": value if value is None or __import__("math").isfinite(value) else None})
        tail = rows[-limit:]
    except HTTPException:
        raise
    except (OSError, KeyError, ValueError) as exc:
        raise HTTPException(status_code=503, detail={"code": "steamguard_series_unavailable", "message": str(exc)}) from exc
    return {"status": "REAL_MEASURED_SOURCE_SERIES", "source_file": report.get("source_file"),
            "provenance_label": "REAL_MEASURED",
            "limitations": ["Original tag meaning and engineering unit are unresolved.", "Source timestamps are naive; timezone is not assigned.",
                            "Values are from the selected Phase 4 variant; completed source values include source imputation." if variant == "completed" else "Uncompleted source preserves its source missing readings."],
            "data": {"dataset_id": "scidata_boiler", "variant": variant, "signal": signal,
                     "provenance_label": "REAL_MEASURED",
                     "original_tag": signal, "verified_meaning": None, "meaning_status": "UNVERIFIED",
                     "unit": None, "unit_status": "UNVERIFIED", "timestamp_field": "timestamp_parsed",
                     "timezone": None, "sampling_interval_seconds": 5, "source_sha256": report.get("source_sha256"),
                     "processed_file": relative, "processed_sha256": report.get("output_sha256"),
                     "source_rows_total": report.get("rows_out"), "filtered_rows": len(rows),
                     "returned_rows": len(tail), "from_date": from_date, "to_date": to_date, "records": tail}}


@router.get("/steamguard/benchmark/lbnl", response_model=ReportEnvelope,
            summary="Separate labelled simulated-benchmark evaluation; never operational events")
def steamguard_lbnl_benchmark() -> dict:
    return _insufficient("Simulated LBNL benchmark metrics are not part of the operational SteamGuard API.",
                         ["measured operational data with verified tag mappings and units", "real fault outcomes or approved diagnostic criteria"],
                         data={"benchmark_results": [], "operational_events_included": False})


@router.get("/thermosync/heat-sources", response_model=ReportEnvelope)
def thermosync_sources() -> dict:
    return _insufficient("No verified measured heat-source inventory is available.",
                         ["identified source equipment and boundary", "verified temperature and flow or thermal-power measurements", "units, timestamps, quality and availability schedule"],
                         data={"real_measured": []})


@router.get("/thermosync/heat-loads", response_model=ReportEnvelope)
def thermosync_loads() -> dict:
    return _insufficient("No verified measured thermal-load inventory is available.",
                         ["identified load equipment and boundary", "verified thermal demand and required supply temperature", "units, timestamps, quality and operating schedule"],
                         data={"real_measured": []})


@router.get("/thermosync/compatibility", response_model=ReportEnvelope)
def thermosync_compatibility() -> dict:
    report = measured_inventory_report()
    return _insufficient("Measured compatibility cannot be calculated until complete verified source/load records are available.",
                         report.get("constraints_required_before_calculation", []), data={"compatibility": []})


@router.get("/thermosync/recovery-potential", response_model=ReportEnvelope)
def thermosync_recovery() -> dict:
    report = measured_inventory_report()
    return _insufficient("Measured recovery potential is unavailable; no calculation was performed.",
                         report.get("constraints_required_before_calculation", []),
                         data={"recoverable_power_kw": None, "recovered_energy_kwh": None, "calculation_performed": False})


@router.get("/thermosync/measured-readiness", response_model=ReportEnvelope,
            summary="Measured source/load matching readiness without synthetic substitution")
def thermosync_measured_readiness() -> dict:
    report = measured_inventory_report()
    return {"status": "INSUFFICIENT_REAL_DATA", "source_file": "datasets/mappings/canonical_real_fields.json; datasets/docs/THERMOSYNC_FIELD_MAPPING_REPORT.md",
            "provenance_label": "NONE", "provenance": "NONE", "data_available": False,
            "message": "No complete verified measured source/load pair is available.",
            "missing_requirements": report["constraints_required_before_calculation"],
            "limitations": report["limitations"], "data": {**report, "available": False, "source_inventory": [], "load_inventory": []}}


@router.get("/forecasting", response_model=ReportEnvelope, summary="Forecast status and available predictions")
def forecasting(horizon_minutes: int | None = Query(None, ge=15, le=60)) -> dict:
    if horizon_minutes is not None and horizon_minutes not in (15, 30, 60):
        raise HTTPException(status_code=422, detail={"code": "unsupported_horizon", "message": "Supported horizons are 15, 30, and 60 minutes."})
    suitability = _load("data/processed/forecasting/data_suitability_assessment.json")
    predictions = _load("data/processed/forecasting/forecast_predictions.json")
    return {"status": suitability["status"], "source_file": "data/processed/forecasting/forecast_predictions.json",
            "provenance_label": None, "limitations": [suitability["target_statement"]],
            "data": {"horizon_minutes": horizon_minutes, "status": suitability["status"],
                     "predictions": predictions, "suitability": suitability}}


@router.get("/optimisation/scenarios", response_model=ReportEnvelope)
def optimisation_scenarios() -> dict:
    return _insufficient("No verified measured inputs are available for operational optimisation.",
                         ["verified source capacities and availability", "verified load demand", "engineering constraints", "aligned timestamps and source/load identity"],
                         data={"scenarios": [], "allocations": []})


@router.get("/optimisation/measured-readiness", response_model=ReportEnvelope,
            summary="Measured optimisation readiness; does not run synthetic inputs")
def measured_optimisation_readiness() -> dict:
    report = load_measured_optimisation_readiness()
    available = bool(report.get("available"))
    return {"status": "READY" if available else "INSUFFICIENT_REAL_DATA",
            "source_file": "datasets/mappings/canonical_real_fields.json",
            "provenance_label": "REAL_MEASURED" if available else "NONE",
            "limitations": ["Measured optimisation is blocked unless validated ThermoSync records and verified engineering constraints are present."],
            "data_available": available, "message": report.get("interpretation", "Measured inputs are unavailable."),
            "missing_requirements": report.get("missing_requirements", report.get("required_inputs", [])), "data": report}


@router.post("/optimisation/measured", response_model=ReportEnvelope,
             summary="Solve only from validated ThermoSync measured records and verified constraints")
def measured_optimisation(request: MeasuredOptimisationInput) -> ReportEnvelope:
    try:
        result = optimize_measured(request.source_ids, request.load_ids)
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=422, detail={"code": "measured_optimisation_input_invalid", "message": str(exc)}) from exc
    status = result.get("status", result.get("solver_status", "UNAVAILABLE"))
    if status in {"INSUFFICIENT_INPUTS", "INSUFFICIENT_VERIFIED_INPUTS", "UNAVAILABLE"}:
        status = "INSUFFICIENT_REAL_DATA"
        result["status"] = status
    return ReportEnvelope(status=status, source_file="data/processed/thermosync/measured_inventory.json",
                          provenance_label=result.get("provenance_label"),
                          provenance=result.get("provenance_label") or "NONE", data_available=status != "INSUFFICIENT_REAL_DATA",
                          message=result.get("interpretation", "Measured optimisation result."),
                          missing_requirements=result.get("missing_requirements", []),
                          limitations=[result.get("interpretation", "Measured solve blocked; no synthetic fallback is used.")],
                          data=result)


@router.get("/optimisation/allocations/{scenario_name}", response_model=ReportEnvelope)
def optimisation_allocations(scenario_name: str) -> dict:
    return _insufficient("No measured allocation is available; scenario allocations are not exposed by the operational API.",
                         ["verified measured source/load records", "verified engineering constraints"],
                         data={"scenario_name": scenario_name, "allocation_schedule": []})


@router.get("/data-quality", response_model=ReportEnvelope, summary="Dataset quality, provenance, and freshness")
def data_quality() -> dict:
    mappings = _load("datasets/mappings/mapping_report.json")
    scidata = _load("data/processed/scidata_boiler/validation_summary.json")
    zenodo = _load("data/processed/zenodo_ies/validation_summary.json")
    forecasting_report = _load("data/processed/forecasting/data_suitability_assessment.json")
    catalog = build_catalog()
    capability_matrix = build_capabilities()
    freshness = {
        "scidata_boiler": "Historical source timestamps end 2022-04-01; source timezone unknown.",
        "openml_41170": "Historical boiler dataset, 2013-01-08 through 2013-02-08; source timezone unknown.",
        "zenodo_ies": "No row timestamps found; static workbooks.",
        "uci_steel": "Historical electrical dataset from 2018; source timezone unknown.",
        "hotmaps": "Annual/benchmark/modelled context; not telemetry.",
        "lbnl_boiler": "Simulated 2018 hot-water benchmark; not live plant telemetry.",
        "slide": "Repository examples only; actual benchmark data unavailable.",
    }
    datasets = []
    for entry in catalog.get("datasets", []):
        missing = {}
        for table in entry.get("tables", []):
            counts = table.get("missing_values") or {}
            total = table.get("missing_total")
            if total is None:
                total = sum(int(value) for value in counts.values() if isinstance(value, (int, float)))
            missing[str(table.get("source_file", "table"))] = int(total)
        if not missing and entry["dataset_id"] == "scidata_boiler":
            missing = {source["source_file"]: sum(source["missing_values_after"].values()) for source in scidata["sources"]}
        elif not missing and entry["dataset_id"] == "zenodo_ies":
            missing = {source["source_file"]: sum(source["missing_values_after"].values()) for source in zenodo["sources"]}
        files = entry.get("files", [])
        datasets.append({
            "dataset_id": entry["dataset_id"], "origin": entry["origin"],
            "local_status": entry["availability_status"],
            "source_files": [{"name": item["name"], "sha256": item.get("sha256"), "size_bytes": item.get("bytes"),
                              "path": item["path"], "integrity_status": item.get("integrity_status")}
                             for item in files[:6]],
            "source_file_count": len(files), "missing_cells_by_file": missing,
            "mappings": entry.get("canonical_mapping_status", "unknown"),
            "verified_fields": entry.get("verified_fields", []),
            "freshness": freshness.get(entry["dataset_id"], "Static local audit; no live data freshness service."),
            "real_time": False,
        })
    return {"status": "STATIC_AUDIT_ARTIFACTS", "source_file": "datasets/audits/dataset_inventory.json",
            "provenance_label": "MIXED_SOURCE_PROVENANCE", "limitations": ["No live industrial data connection.", forecasting_report["target_statement"]],
            "data": {"datasets": datasets, "verified_mappings": mappings.get("datasets", []),
                     "capabilities": capability_matrix.get("features", []),
                     "dataset_catalog_status": catalog.get("status"),
                     "phase6_real_data_status": _load("data/processed/thermosync/compatibility_matrix.json")["real_measured_status"]["status"],
                     "phase7_forecasting_status": forecasting_report["status"],
                     "source_classes": ["REAL_MEASURED", "SIMULATED_BENCHMARK", "DIGITAL_TWIN_SYNTHETIC"]}}


@router.post("/copilot/ask", response_model=CopilotResponse, summary="Report-grounded real-data Copilot; synthetic scenarios are unavailable")
def copilot(request: CopilotRequest) -> dict:
    try:
        return copilot_answer(request.question, request.what_if.model_dump() if request.what_if else None)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail={"code": "copilot_source_unavailable", "message": str(exc)})
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=422, detail={"code": "what_if_invalid", "message": str(exc)})


@router.post("/optimisation/what-if", response_model=ReportEnvelope,
             summary="Operational what-if; blocked until verified real inputs are available")
def optimisation_what_if(request: WhatIfInput) -> ReportEnvelope:
    del request
    return ReportEnvelope(status="INSUFFICIENT_REAL_DATA", source_file="datasets/mappings/canonical_real_fields.json",
                          provenance_label="NONE", provenance="NONE", data_available=False,
                          message="Verified real source/load inputs are unavailable.",
                          missing_requirements=["verified measured source and load records", "verified engineering constraints"],
                          limitations=["Synthetic what-if calculations are disabled on the operational API."],
                          data={"calculation_performed": False,
                                "missing_requirements": ["verified measured source and load records", "verified engineering constraints"]})
