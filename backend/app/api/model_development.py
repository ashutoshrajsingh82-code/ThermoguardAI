"""Read-only inference/status routes for trained Phase 14 models."""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app.modules.model_development import pipeline
from app.modules.data_integration.service import DatasetIntegrityError, DatasetNotFoundError
from app.modules.forecasting import plant_demand
from app.modules.ml_architecture.registry import build_registry

router = APIRouter(prefix="/api/v1/models", tags=["phase-14-models"])


class LbnlAnomalyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    values: dict[str, float] = Field(min_length=6, max_length=6)


@router.get("/forecast/plant-thermal-demand/status", summary="Verified plant-demand mapping and multi-horizon evaluation status")
def plant_thermal_demand_status() -> dict[str, Any]:
    target, gate = plant_demand.registered_target()
    if target is None:
        return {"status": gate["status"], "data": gate,
                "provenance_label": None,
                "limitations": [gate.get("reason", "Plant thermal-demand target is not verified.")],
                "source_specific_models_are_separate": True}
    report_path = plant_demand.OUT / "evaluation.json"
    if not report_path.is_file():
        return {"status": "VERIFIED_TARGET_MODEL_NOT_TRAINED", "data": gate,
                "provenance_label": "REAL_MEASURED",
                "limitations": ["A target is registered, but no plant-specific evaluation artifact exists. Run the isolated plant-demand training pipeline before displaying metrics or predictions."],
                "source_specific_models_are_separate": True}
    try:
        evaluation = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=500, detail={"code": "plant_demand_report_invalid", "message": str(exc)}) from exc
    current_spec = gate.get("target", {})
    if (evaluation.get("dataset_id") != target["dataset_id"]
            or evaluation.get("target_field") != target["field"].get("canonical_field")
            or evaluation.get("source_sha256") != current_spec.get("source_sha256")
            or evaluation.get("target_unit") != current_spec.get("unit")
            or any(item.get("sampling_interval_seconds") != current_spec.get("cadence_seconds")
                   for item in evaluation.get("horizons", {}).values())):
        raise HTTPException(status_code=409, detail={"code": "plant_demand_report_mapping_mismatch", "message": "Stored plant-demand report does not match the current verified dataset, unit, cadence, or source checksum mapping."})
    return {"status": evaluation.get("status", "UNAVAILABLE"), "data": evaluation,
            "provenance_label": evaluation.get("provenance_label"),
            "limitations": ["Held-out chronological evaluations are reported by horizon; they are not live plant predictions."],
            "source_specific_models_are_separate": True}


@router.get("/status", summary="Readiness and evaluation status of Phase 14 models")
def model_status() -> dict[str, Any]:
    registry = build_registry()
    return {"status": registry["status"], "capability_matrix": {"version": registry["registry_version"],
            "models": registry["models"]}, "excluded_benchmark_model_ids": registry["excluded_benchmark_model_ids"],
            "experiments": {item["model_id"]: item for item in registry["models"] if item.get("status") == "TRAINED"},
            "policy": registry["policy"]}


@router.get("/registry", summary="Central model registry built from trained artifacts, evaluation reports and dependency readiness")
def model_registry() -> dict[str, Any]:
    return build_registry()


@router.get("/forecast/{model_id}/next", summary="One-step model inference on the latest stored source observations")
def forecast_next(model_id: str, horizon_minutes: int | None = Query(None, ge=1, le=1440)) -> dict[str, Any]:
    supported_horizons = {"openml_steam_output_flow_1step": 1,
                          "uci_electricity_usage_1step": 15}
    if model_id not in supported_horizons:
        raise HTTPException(status_code=404, detail={"code": "model_not_found", "message": f"Unknown model: {model_id}"})
    supported = supported_horizons[model_id]
    if horizon_minutes is not None and horizon_minutes != supported:
        raise HTTPException(status_code=422, detail={
            "code": "unsupported_horizon",
            "message": f"{model_id} supports exactly one sample ahead ({supported} minute(s)); requested horizon {horizon_minutes} minutes is unsupported.",
            "supported_horizon_minutes": supported,
        })
    try:
        return pipeline.predict_next(model_id)
    except DatasetNotFoundError as exc:
        raise HTTPException(status_code=503, detail={"code": "model_source_unavailable", "message": str(exc)}) from exc
    except DatasetIntegrityError as exc:
        raise HTTPException(status_code=409, detail={"code": "model_source_integrity_error", "message": str(exc)}) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail={"code": "model_not_found", "message": f"Unknown model: {model_id}"}) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail={"code": "model_unavailable", "message": str(exc)}) from exc
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=422, detail={"code": "inference_input_invalid", "message": str(exc)}) from exc


@router.get("/forecast/{model_id}/evaluation", summary="Historical test observations, predictions and model comparison")
def forecast_evaluation(model_id: str, limit: int = Query(96, ge=1, le=500)) -> dict[str, Any]:
    if model_id not in {"openml_steam_output_flow_1step", "uci_electricity_usage_1step"}:
        raise HTTPException(status_code=404, detail={"code": "model_not_found", "message": f"Unknown model: {model_id}"})
    report_path = pipeline.OUT / model_id / "evaluation.json"
    metadata_path = pipeline.OUT / model_id / "metadata.json"
    if not report_path.is_file() or not metadata_path.is_file():
        raise HTTPException(status_code=503, detail={"code": "model_unavailable", "message": f"Evaluation report unavailable: {model_id}"})
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        prediction_rows = report.get("test_predictions", [])[-limit:]
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=500, detail={"code": "evaluation_report_invalid", "message": str(exc)}) from exc
    return {"status": report.get("status"), "model_id": model_id,
            "model_version": metadata.get("model_version"), "model_type": metadata.get("model_type"),
            "dataset_id": metadata.get("dataset_id"),
            "target": metadata.get("target_meaning"), "target_field": metadata.get("target_field"),
            "unit": metadata.get("target_unit"), "sampling_interval_seconds": metadata.get("sampling_interval_seconds"),
            "provenance_label": metadata.get("provenance_label"),
            "evaluation_split": "chronological_test",
            "test_metrics": report.get("metrics_by_partition", {}).get("test", {}),
            "baseline_comparison": report.get("baseline_comparison", {}),
            "historical_test_predictions": prediction_rows,
            "limitations": report.get("limitations", [])}


@router.post("/anomaly/lbnl-boiler", summary="Score documented points against a simulated LBNL benchmark model")
def lbnl_anomaly(request: LbnlAnomalyRequest) -> dict[str, Any]:
    del request
    return {"status": "INSUFFICIENT_REAL_DATA", "provenance": "NONE", "data_available": False,
            "message": "The LBNL classifier was trained on simulated benchmark scenarios and is excluded from operational inference.",
            "missing_requirements": ["measured operational data with verified tag mappings and units",
                                     "real fault outcomes or approved diagnostic criteria"],
            "prediction": None}
