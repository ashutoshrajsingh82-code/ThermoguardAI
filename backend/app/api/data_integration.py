"""Read-only endpoints for audited datasets, capability gates and real series."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.modules.data_integration.service import (DatasetIntegrityError,
                                                  DatasetNotFoundError,
                                                  UnsupportedSeriesError,
                                                  build_capabilities,
                                                  build_catalog,
                                                  read_canonical_series)

router = APIRouter(prefix="/api/v1/data-integration", tags=["data-integration"])


class IntegrationEnvelope(BaseModel):
    status: str
    source_file: str | None = None
    provenance_label: str | None = None
    limitations: list[str] = Field(default_factory=list)
    data: Any


@router.get("/datasets", response_model=IntegrationEnvelope,
            summary="Available local datasets, audit hashes and verified source fields")
def datasets() -> dict[str, Any]:
    return {"status": "AUDITED_LOCAL_DATASETS", "source_file": "datasets/audits/dataset_inventory.json",
            "provenance_label": "MIXED_SOURCE_PROVENANCE", "limitations": [], "data": build_catalog()}


@router.get("/capabilities", response_model=IntegrationEnvelope,
            summary="Evidence-bounded capability matrix for dashboard features")
def capabilities() -> dict[str, Any]:
    data = build_capabilities()
    return {"status": data["status"],
            "source_file": "datasets/audits/feature_capability_matrix.json; datasets/audits/dataset_inventory.json; datasets/mappings/canonical_real_fields.json",
            "provenance_label": "MIXED_SOURCE_PROVENANCE",
            "limitations": ["REAL_DATA_READY requires explicit verified semantic/unit mapping evidence and feature-specific requirements."],
            "data": data}


@router.get("/datasets/{dataset_id}/series/{field_name}", response_model=IntegrationEnvelope,
            summary="Chronological page of a source-verified real-data field")
def series(dataset_id: str, field_name: str, offset: int = Query(0, ge=0),
           limit: int = Query(500, ge=1, le=1000)) -> dict[str, Any]:
    try:
        data = read_canonical_series(dataset_id, field_name, offset=offset, limit=limit)
    except DatasetNotFoundError as exc:
        raise HTTPException(status_code=404, detail={"code": "dataset_not_found", "message": str(exc)}) from exc
    except UnsupportedSeriesError as exc:
        raise HTTPException(status_code=409, detail={"code": "verified_series_unavailable", "message": str(exc)}) from exc
    except DatasetIntegrityError as exc:
        raise HTTPException(status_code=409, detail={"code": "dataset_integrity_or_schema_error", "message": str(exc)}) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"code": "invalid_series_request", "message": str(exc)}) from exc
    return {"status": "REAL_DATA_READY", "source_file": data["source_path"],
            "provenance_label": data["provenance_label"], "limitations": data["limitations"], "data": data}


@router.get("/datasets/{dataset_id}/series/{field_name}/tail", response_model=IntegrationEnvelope,
            summary="Tail of an audited source series for charts and recent-observation views")
def series_tail(dataset_id: str, field_name: str, limit: int = Query(120, ge=1, le=1000)) -> dict[str, Any]:
    try:
        data = read_canonical_series(dataset_id, field_name, offset=None, limit=limit)
    except DatasetNotFoundError as exc:
        raise HTTPException(status_code=404, detail={"code": "dataset_not_found", "message": str(exc)}) from exc
    except UnsupportedSeriesError as exc:
        raise HTTPException(status_code=409, detail={"code": "verified_series_unavailable", "message": str(exc)}) from exc
    except DatasetIntegrityError as exc:
        raise HTTPException(status_code=409, detail={"code": "dataset_integrity_or_schema_error", "message": str(exc)}) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"code": "invalid_series_request", "message": str(exc)}) from exc
    return {"status": "REAL_DATA_READY", "source_file": data["source_path"],
            "provenance_label": data["provenance_label"], "limitations": data["limitations"], "data": data}
