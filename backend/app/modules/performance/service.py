"""Separate fixed Phase 16 benchmark results from live per-process cache state."""
from __future__ import annotations

from datetime import datetime, timezone
import os
import platform
from typing import Any

from app.modules.data_integration.service import _parse_series_rows_cached
from app.modules.model_development.pipeline import _load_verified_artifact


def build_benchmarks() -> dict[str, Any]:
    return {
        "status": "HISTORICAL_BENCHMARK",
        "provenance_label": "HISTORICAL_PHASE16_BENCHMARK",
        "captured_at": "2026-12-20",
        "environment": {
            "backend": "Project .venv, local FastAPI TestClient/ASGI",
            "browser": "Google Chrome 158.0.8127.108, headless, Vite development server",
            "desktop_viewport_css_px": {"width": 1440, "height": 1000},
            "method": "Four sequential API samples per route (median); browser load-to-networkidle and request count.",
            "sample_count": {"api_latency_and_model_inference": 4, "direct_series_adapter": 3,
                             "dashboard_runs": None, "dashboard_sample_count_status": "NOT_RECORDED"},
        },
        "api_latency": [
            {"id": "uci_series_tail_api", "label": "UCI series-tail API (120 rows)",
             "unit": "ms", "before": 318.40, "after": 7.28, "measurement": "warm median", "sample_count": 4},
            {"id": "uci_series_tail_adapter", "label": "Direct UCI series adapter", "unit": "ms",
             "before": 254.33, "after": 2.75, "measurement": "warm median", "sample_count": 3},
        ],
        "model_inference": [
            {"id": "openml_steam_output_flow_1step", "label": "OpenML steam-output source model",
             "unit": "ms", "before": 780.45, "after": 26.34, "measurement": "warm API median", "sample_count": 4},
            {"id": "uci_electricity_usage_1step", "label": "UCI electricity source model",
             "unit": "ms", "before": 953.90, "after": 25.49, "measurement": "warm API median", "sample_count": 4},
        ],
        "cold_inference": {
            "status": "HISTORICAL_MEASUREMENT_NO_COMPARABLE_BASELINE",
            "range_seconds": {"minimum": 0.9, "maximum": 1.2},
            "note": "Observed cold loads; no comparable cold-only Phase 16 baseline was established.",
            "sample_count": None,
            "sample_count_status": "NOT_RECORDED_IN_PHASE16_REPORT",
        },
        "dashboard_loading": {
            "environment": "Local Vite development setup; not production load testing.",
            "initial_api_requests": {"before": 24, "after": 8},
            "load_to_networkidle_seconds": {"before": 5.301, "after": 2.3728},
            "sample_count": None,
            "sample_count_status": "NOT_RECORDED_IN_PHASE16_REPORT",
        },
        "memory_and_cache": {
            "model_cache_capacity": 2,
            "additional_worker_working_set_mb_after_two_models_and_series_caches": 133.9,
            "source": "One local Windows API-worker observation; process working set rose from 197.4 MB to 331.3 MB.",
            "captured_at": "2026-12-20",
            "environment": "Local Windows API worker",
            "sample_count": 1,
        },
        "unchanged_assets": {
            "production_css_asset": "index-B35O7Pxr.css",
            "production_css_kb": 23.56,
            "production_css_gzip_kb": 6.13,
            "lazy_chart_chunk_kb": 473.33,
            "lazy_chart_chunk_gzip_kb": 134.66,
        },
        "limitations": [
            "These are fixed historical local benchmark values, not live telemetry.",
            "No controlled production throughput test or statistically meaningful P95 was run.",
            "Warm and cold inference are distinct measurements; the cold result has no comparable baseline.",
        ],
        "source_reports": [
            "datasets/docs/PHASE16_PERFORMANCE_BASELINE_REPORT.md",
            "datasets/docs/PHASE16_PERFORMANCE_OPTIMISATION_REPORT.md",
        ],
    }


def build_runtime() -> dict[str, Any]:
    """Return cheap process-local LRU counters without loading models or files."""
    model_cache = _load_verified_artifact.cache_info()
    series_cache = _parse_series_rows_cached.cache_info()
    collected_at = datetime.now(timezone.utc).isoformat()
    return {
        "status": "LIVE_RUNTIME_PARTIAL",
        "provenance_label": "LIVE_RUNTIME",
        "collected_at_utc": collected_at,
        "environment": {"label": os.getenv("THERMOGUARD_ENVIRONMENT", "UNSPECIFIED"),
                        "python_version": platform.python_version(), "scope": "single API worker process"},
        "scope": "Current API worker process only; counters reset when that worker restarts.",
        "model_cache": {
            "status": "AVAILABLE",
            "cached_model_bundle_count": model_cache.currsize,
            "capacity": model_cache.maxsize,
            "hits": model_cache.hits,
            "misses": model_cache.misses,
            "sample_count": 1,
            "counter_event_count": model_cache.hits + model_cache.misses,
        },
        "series_parse_cache": {
            "status": "AVAILABLE",
            "cached_series_count": series_cache.currsize,
            "capacity": series_cache.maxsize,
            "hits": series_cache.hits,
            "misses": series_cache.misses,
            "sample_count": 1,
            "counter_event_count": series_cache.hits + series_cache.misses,
        },
        "api_latency": {"status": "UNAVAILABLE", "value": None, "unit": "ms", "sample_count": 0,
                        "reason": "The API does not currently retain request-duration metrics."},
        "process_memory": {"status": "UNAVAILABLE", "value": None, "unit": "MB", "sample_count": 0,
                           "reason": "No process-memory collector is configured in this runtime."},
        "limitations": [
            "Cache occupancy is not a model identity, prediction, or model-health check.",
            "Counters are process-local and are not aggregated across workers.",
            "No model was loaded or inference triggered to answer this endpoint.",
        ],
    }
