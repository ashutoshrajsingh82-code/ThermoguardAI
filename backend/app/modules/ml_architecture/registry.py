"""Operational model inventory. Simulated benchmark artifacts are intentionally excluded."""
from __future__ import annotations

import json
import hashlib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
PHASE14 = ROOT / "data" / "processed" / "phase14"


def _read(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def _real_model(model_id: str, task: str, boundary: str) -> dict[str, Any]:
    directory = PHASE14 / model_id
    metadata = _read(directory / "metadata.json")
    evaluation = _read(directory / "evaluation.json")
    artifact = directory / "model.joblib"
    if not metadata or not evaluation or not artifact.is_file() or metadata.get("provenance_label") != "REAL_MEASURED":
        return {"model_id": model_id, "status": "ARTIFACTS_UNAVAILABLE", "readiness": "NOT_AVAILABLE",
                "provenance_label": "UNVERIFIED", "task": task, "boundary": boundary}
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    if metadata.get("model_artifact_sha256") != digest:
        return {"model_id": model_id, "status": "ARTIFACT_INTEGRITY_ERROR", "readiness": "NOT_AVAILABLE",
                "provenance_label": "UNVERIFIED", "task": task, "boundary": boundary}
    return {"model_id": model_id, "status": metadata.get("status", "TRAINED"),
            "readiness": metadata.get("status", "TRAINED"), "model_name": metadata.get("model_type"),
            "version": metadata.get("model_version"), "dataset_id": metadata.get("dataset_id"),
            "dataset_type": "MEASURED_PUBLIC_DATASET", "provenance_label": "REAL_MEASURED",
            "task": task, "target": metadata.get("target_field"), "target_meaning": metadata.get("target_meaning"),
            "unit": metadata.get("target_unit"), "unit_status": metadata.get("unit_status"),
            "features": metadata.get("features", []), "horizon_minutes": metadata.get("forecast_horizon_minutes"),
            "sampling_interval_seconds": metadata.get("sampling_interval_seconds"),
            "evaluation_split": "chronological_test", "metrics": evaluation.get("metrics_by_partition", {}).get("test", {}).get("random_forest", {}),
            "artifact_location": metadata.get("model_artifact"), "artifact_sha256": metadata.get("model_artifact_sha256"),
            "evaluation_report": f"data/processed/phase14/{model_id}/evaluation.json", "boundary": boundary}


def build_registry() -> dict[str, Any]:
    """Expose only source-specific measured models; never return benchmark metrics here."""
    models = [
        _real_model("openml_steam_output_flow_1step", "one-step source boiler steam-output flow regression",
                    "Historical source boiler output only; not plant thermal demand. Source ton basis remains unresolved."),
        _real_model("uci_electricity_usage_1step", "one-step source electricity consumption regression",
                    "Historical electricity consumption only; not steam or thermal demand."),
        {"model_id": "plant_thermal_demand", "status": "INSUFFICIENT_VERIFIED_TARGET",
         "readiness": "INSUFFICIENT_VERIFIED_TARGET", "provenance_label": "NONE",
         "task": "plant thermal-demand forecasting", "target": None, "metrics": {},
         "boundary": "No verified plant-demand target, unit and suitable timestamp contract is registered."},
    ]
    return {"status": "REAL_DATA_MODEL_REGISTRY", "registry_version": 2,
            "generated_from": ["data/processed/phase14/openml_steam_output_flow_1step/metadata.json",
                               "data/processed/phase14/uci_electricity_usage_1step/metadata.json",
                               "datasets/mappings/canonical_real_fields.json"],
            "models": models,
            "excluded_benchmark_model_ids": ["lbnl_simulated_fault_detection", "lbnl_simulated_fault_classifier",
                                              "lbnl_xgboost_fault_classifier"],
            "policy": "Only source-specific models trained on measured public datasets are returned. Simulated benchmark models and metrics are excluded from the operational registry."}
