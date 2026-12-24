"""Create evidence-based demand forecast status and evaluation artifacts."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OUT = ROOT / "data" / "processed" / "forecasting"


def _write(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def build() -> dict:
    inventory = json.loads((ROOT / "datasets" / "audits" / "dataset_inventory.json").read_text(encoding="utf-8"))
    matrix = json.loads((ROOT / "datasets" / "audits" / "compatibility_matrix.json").read_text(encoding="utf-8"))
    mapping_report = json.loads((ROOT / "datasets" / "mappings" / "mapping_report.json").read_text(encoding="utf-8"))
    by_id = {d.get("id", d.get("dataset_id")): d for d in inventory.get("datasets", [])}
    compat = {d.get("id"): d for d in matrix.get("datasets", [])}
    verified = {entry.get("dataset_id"): entry.get("verified_mappings", []) for entry in mapping_report.get("datasets", [])}

    candidate_evidence = [
        {"dataset_id": "scidata_boiler", "origin": "REAL_MEASURED", "local_status": "audited",
         "time_column": "date", "sampling_interval_seconds": 5, "sampling_basis": "source audit/publication",
         "candidate_targets": [], "verified_targets": [], "status": "NO_VERIFIED_DEMAND_TARGET",
         "reason": "Thirty boiler tags are present, but the local mapping registry has no verified tag semantics or units. Boiler operating signals cannot be treated as plant thermal demand."},
        {"dataset_id": "zenodo_ies", "origin": "REAL_MEASURED", "local_status": "audited",
         "time_column": None, "sampling_interval_seconds": None, "candidate_targets": [], "verified_targets": [],
         "status": "UNSUITABLE_FOR_TIME_SERIES_FORECAST", "reason": "Columns are numbered 1–24, their mappings/units are unverified, and audited workbooks contain no row-level timestamps."},
        {"dataset_id": "openml_41170", "origin": "REAL_MEASURED", "local_status": "pending_no_local_files",
         "candidate_targets": ["SteamOutput (registry description only)"], "verified_targets": [],
         "status": "UNAVAILABLE_NOT_AUDITED", "reason": "Candidate semantics are only mirror metadata; source data and units are not locally available/audited."},
        {"dataset_id": "digital_twin_scenarios", "origin": "DIGITAL_TWIN_SYNTHETIC", "local_status": "available",
         "time_column": "timestamp", "sampling_interval_seconds": None,
         "candidate_targets": ["process_a_demand_kw", "process_b_demand_kw"], "verified_targets": [],
         "status": "NOT_A_FORECASTABLE_TIME_SERIES", "reason": "Scenarios are snapshots, not a verified regularly sampled demand history; timestamps do not establish a sampling cadence."},
    ]
    # Link local registry evidence without promoting a mapping.
    for item in candidate_evidence:
        item["verified_mapping_registry_entries"] = verified.get(item["dataset_id"], [])
        if item["dataset_id"] in compat:
            item["compatibility_matrix_claim"] = compat[item["dataset_id"]].get("support", {}).get("steam_demand_forecasting")

    status = "INSUFFICIENT_VERIFIED_TARGET"
    target_statement = "No locally available variable has verified thermal/steam demand semantics, units, and a suitable sampling timeline. Boiler output/operating variables are not substituted for plant demand."
    horizon_reports = {str(m): {"status": status, "horizon_minutes": m, "sampling_interval_seconds": None,
                                "horizon_sample_offset": None, "metrics": None,
                                "reason": target_statement} for m in (15, 30, 60)}
    variants = ["xinan_completed_data", "xinan_uncompleted_data"]
    predictions = {"status": status, "variants": {name: {"origin": "REAL_MEASURED", "predictions": []} for name in variants},
                   "synthetic_variants": {}, "reason": target_statement}
    estimator_deps = {name: importlib.util.find_spec(name) is not None for name in ("sklearn", "xgboost")}
    metadata = {
        "status": status,
        "target": None,
        "target_requirements": ["verified thermal or steam demand meaning", "documented unit", "verified sampling interval/timebase", "source provenance"],
        "baselines": {name: {"implementation": "available", "evaluated": False, "reason": target_statement}
                      for name in ("persistence", "rolling_mean", "seasonal_naive")},
        "seasonal_naive": {"implementation": "available only when a documented seasonal period exists", "evaluated": False,
                           "reason": "No eligible target series or supported seasonal period."},
        "machine_learning": {"candidate_estimators": ["RandomForestRegressor", "XGBoost"], "dependencies_available": estimator_deps,
                             "evaluated": False, "reason": "Training/evaluation blocked because there is no verified target."},
        "feature_policy": "If a target is registered, use only target history through prediction origin: lag values, past-only rolling summaries and rates. Calendar fields require a verified timestamp interpretation. No target registered, therefore no features generated.",
    }
    suitability = {"status": status, "target_statement": target_statement,
                   "datasets": candidate_evidence,
                   "completed_and_uncompleted_policy": "Remain separate; no imputed/completed variant is used as a proxy target or combined with its incomplete counterpart.",
                   "model_training": "not performed", "forecasting_claim": "No successful demand forecast produced."}
    provenance = {"phase": 7, "pipeline": "backend.app.modules.forecasting.pipeline", "input_audit_files": [
        "datasets/audits/dataset_inventory.json", "datasets/audits/compatibility_matrix.json",
        "datasets/mappings/mapping_report.json", "datasets/mappings/scidata_boiler.json",
        "datasets/mappings/zenodo_ies.json"],
        "input_data_consumed_for_training_or_forecasts": [],
        "variants_kept_separate": variants,
        "phase4_phase5_phase6_outputs_modified": False,
        "raw_datasets_modified": False,
        "note": "Pipeline is gated on an authoritative demand target. JSON reports describe evidence and blockers; forecast arrays are empty."}
    OUT.mkdir(parents=True, exist_ok=True)
    _write(OUT / "forecast_predictions.json", predictions)
    _write(OUT / "model_metadata.json", metadata)
    _write(OUT / "evaluation_report.json", {"status": status, "horizons": horizon_reports,
        "chronological_partitions": None, "metrics": ["MAE", "RMSE", "MAPE when nonzero targets make it meaningful", "R-squared"],
        "reason": target_statement})
    _write(OUT / "baseline_comparisons.json", {"status": status, "horizons": horizon_reports,
        "models": ["persistence", "rolling_mean", "seasonal_naive_when_period_is_supported"],
        "reason": "No verified target; baselines are not evaluated."})
    _write(OUT / "feature_importance.json", {"status": "NOT_APPLICABLE", "features": [], "reason": "No model was fitted; target is insufficiently verified."})
    _write(OUT / "data_suitability_assessment.json", suitability)
    _write(OUT / "provenance.json", provenance)
    return {"status": status, "horizons": horizon_reports, "dependency_availability": estimator_deps}


if __name__ == "__main__":
    print(json.dumps({"output_dir": str(OUT), **build()}, indent=2))
