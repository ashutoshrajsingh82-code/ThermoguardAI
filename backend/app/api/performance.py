"""Read-only performance endpoints: static historical benchmarks and live cache state."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from app.modules.performance.service import build_benchmarks, build_runtime

router = APIRouter(prefix="/api/v1/performance", tags=["performance"])


class PerformanceEnvelope(BaseModel):
    status: str
    provenance_label: str
    data: dict[str, Any]


@router.get("/benchmarks", response_model=PerformanceEnvelope,
            summary="Fixed Phase 16 local benchmark measurements")
def benchmarks() -> dict[str, Any]:
    data = build_benchmarks()
    return {"status": data["status"], "provenance_label": data["provenance_label"], "data": data}


@router.get("/runtime", response_model=PerformanceEnvelope,
            summary="Cheap live process-local cache counters and explicitly unavailable metrics")
def runtime() -> dict[str, Any]:
    data = build_runtime()
    return {"status": data["status"], "provenance_label": data["provenance_label"], "data": data}
