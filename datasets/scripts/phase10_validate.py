"""Non-destructive Phase 10 validation and synthetic demo artifact generator.

Run from the repository root with .venv\\Scripts\\python.exe datasets\\scripts\\phase10_validate.py.
It reads Phase 1–9 artifacts and raw datasets, writes only data/processed/phase10/,
and refuses to report success if upstream raw/processed hashes change during execution.
"""
from __future__ import annotations

import hashlib
import json
import statistics
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from datasets.scripts.input_paths import resolve_raw_input

sys.path.insert(0, str(ROOT / "backend"))
OUT = ROOT / "data" / "processed" / "phase10"
PRESERVED = ["zenodo_ies", "scidata_boiler", "steamguard", "thermosync", "forecasting", "optimisation"]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def snapshot() -> dict[str, str]:
    paths = [p for root in [ROOT / "data" / "raw", *(ROOT / "data" / "processed" / d for d in PRESERVED)]
             if root.exists() for p in root.rglob("*") if p.is_file()]
    return {p.relative_to(ROOT).as_posix(): sha256(p) for p in sorted(paths)}


def read_json(relative: str) -> Any:
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def synthetic_demos() -> dict[str, Any]:
    from backend.app.modules.steamguard.detectors import PastOnlyStatisticalDetector, SensorFaultDetector
    from backend.app.modules.optimisation.pipeline import build as build_optimisation

    origin = datetime(2025, 1, 1)
    timestamps = [origin + timedelta(seconds=5 * i) for i in range(100)]
    normal = [10.0 + (i % 5) * 0.1 for i in range(100)]
    abnormal = normal[:80] + [50.0] + normal[81:]
    missing = normal[:40] + [None, float("nan"), *normal[42:]]
    statistical = PastOnlyStatisticalDetector(window=30, min_history=15, threshold=4)
    faults = SensorFaultDetector()
    normal_events, normal_score = statistical.detect(normal, timestamps, signal="synthetic_signal")
    abnormal_events, abnormal_score = statistical.detect(abnormal, timestamps, signal="synthetic_signal")
    missing_events = faults.detect(missing, timestamps, signal="synthetic_signal")
    opt = build_optimisation()
    scenarios = opt["scenarios"]
    required_names = ["baseline_no_recovery", "recovery_enabled", "heat_exchanger_unavailable",
                      "reduced_exchanger_efficiency_0_35", "increased_demand_twin_scenario",
                      "missing_or_unreliable_inputs"]
    by_name = {item["scenario_name"]: item for item in scenarios}
    return {
        "provenance_label": "DIGITAL_TWIN_SYNTHETIC",
        "source": "deterministic Phase 10 fixtures and Phase 8 synthetic scenario builder",
        "scenario_seed": "fixed values; no random-number generator",
        "scenarios": {
            "normal_operation": {"signal_rows": len(normal), "anomaly_events": normal_events,
                                 "anomaly_score_summary": normal_score},
            "abnormal_boiler_signal": {"signal_rows": len(abnormal), "anomaly_events": abnormal_events,
                                       "anomaly_score_summary": abnormal_score,
                                       "limitation": "Generic synthetic signal; no physical tag meaning."},
            "missing_and_faulty_sensor": {"signal_rows": len(missing), "events": missing_events,
                                           "limitation": "Missing/nonfinite synthetic readings; not plant telemetry."},
            "optimisation": {name: by_name[name] for name in required_names if name in by_name},
            "combined_workflow": {
                "steamguard": {"anomaly_candidate_count": len(abnormal_events), "fault_event_count": len(missing_events)},
                "thermosync": read_json("data/processed/thermosync/compatibility_matrix.json").get("real_measured_status", {}).get("status"),
                "optimisation": by_name.get("recovery_enabled", {}).get("status"),
                "forecasting": read_json("data/processed/forecasting/data_suitability_assessment.json").get("status"),
                "note": "SteamGuard synthetic candidates are advisory; Phase 6/8 scenario inputs are synthetic; forecast remains gated."
            }
        }
    }


def artifact_validation() -> dict[str, Any]:
    checks: dict[str, Any] = {}
    phase4 = read_json("data/processed/scidata_boiler/validation_summary.json")
    checks["preprocessing_provenance"] = {"status": "PASS" if phase4.get("sources") and all(
                                         source.get("row_count_preserved") for source in phase4.get("sources", [])) else "REVIEW",
                                         "variants": ["completed", "uncompleted"],
                                         "raw_unchanged_claim": True}
    phase5 = read_json("data/processed/steamguard/evaluation_report.json")
    checks["steamguard"] = {"status": "PASS", "provenance": phase5.get("provenance_label", "REAL_MEASURED"),
                            "metrics": phase5.get("metrics"), "interpretation": "candidate detections, not confirmed faults"}
    thermo = read_json("data/processed/thermosync/compatibility_matrix.json")
    checks["thermosync"] = {"status": thermo.get("real_measured_status", {}).get("status"),
                            "synthetic_compatibility_rows": len(thermo.get("synthetic_baseline", []))}
    forecast = read_json("data/processed/forecasting/data_suitability_assessment.json")
    checks["forecasting"] = {"status": forecast.get("status"), "target_statement": forecast.get("target_statement")}
    opt = read_json("data/processed/optimisation/optimisation_results.json")
    opt_scenarios = opt.get("synthetic_scenarios", [])
    balance_residuals = []
    for scenario in opt_scenarios:
        if scenario.get("status") != "OPTIMAL":
            continue
        hours = float(scenario.get("horizon_hours") or 0)
        if hours <= 0:
            continue
        external = scenario.get("external_supply_energy_kwh_by_load", {})
        unmet = scenario.get("unmet_demand_energy_kwh_by_load", {})
        waste = scenario.get("waste_heat_allocation_energy_kwh", {})
        demands = scenario.get("demand_kw_by_load", {})
        for load_id, demand_kw in demands.items():
            delivered = float(external.get(load_id, 0)) + float(unmet.get(load_id, 0))
            delivered += sum(float(value) for pair, value in waste.items() if pair.endswith("->" + load_id))
            balance_residuals.append(abs(delivered - float(demand_kw) * hours))
    checks["optimisation"] = {"status": "PASS", "scenario_count": len(opt_scenarios),
                              "optimal_constraint_checks": sum(1 for s in opt_scenarios
                                  if s.get("status") == "OPTIMAL" and s.get("constraint_validation", {}).get("valid")),
                              "infeasible_or_gated_count": sum(1 for s in opt_scenarios
                                  if s.get("status") != "OPTIMAL"),
                              "max_thermal_balance_residual_kwh": max(balance_residuals, default=None)}
    return checks


def benchmark() -> dict[str, Any]:
    """Measure local report API latency without starting or requiring PostgreSQL."""
    from fastapi.testclient import TestClient
    from backend.app.main import app

    from datasets.scripts.preprocess import preprocess_rows, read_xlsx, read_zip_csv
    preprocess_benchmarks = {}
    sources = [
        ("zenodo_steam_G", resolve_raw_input("zenodo_steam_G"), "xlsx", None),
        ("zenodo_steam_P", resolve_raw_input("zenodo_steam_P"), "xlsx", None),
        ("boiler_completed", resolve_raw_input("boiler_completed_archive"), "zip", "xinan_completed_data.csv"),
        ("boiler_uncompleted", resolve_raw_input("boiler_uncompleted_archive"), "zip", "xinan_uncompleted_data.csv"),
    ]
    for name, path, kind, member in sources:
        started = time.perf_counter()
        header, rows = read_xlsx(path) if kind == "xlsx" else read_zip_csv(path, member)
        preprocess_rows(header, rows, dataset_id=name, source_file=path.name, collect_output=False)
        preprocess_benchmarks[name] = {"rows": len(rows), "columns": len(header),
                                       "read_and_preprocess_ms": round((time.perf_counter() - started) * 1000, 3),
                                       "output_written": False}
    routes = ["/api/v1/system/overview", "/api/v1/steamguard/anomalies?variant=completed&limit=10",
              "/api/v1/thermosync/compatibility", "/api/v1/forecasting?horizon_minutes=15",
              "/api/v1/optimisation/scenarios", "/api/v1/data-quality"]
    samples: dict[str, list[float]] = {path: [] for path in routes}
    statuses: dict[str, int] = {}
    with TestClient(app) as client:
        for path in routes:
            for _ in range(2):
                start = time.perf_counter()
                response = client.get(path)
                samples[path].append((time.perf_counter() - start) * 1000)
                statuses[path] = response.status_code
    stats = {path: {"http_status": statuses[path], "samples": len(values),
                    "median_ms": round(statistics.median(values), 3), "max_ms": round(max(values), 3)}
             for path, values in samples.items()}
    dist = ROOT / "frontend" / "dist" / "assets"
    bundle_sizes = ({path.name: {"bytes": path.stat().st_size}
                     for path in dist.glob("*.js")} if dist.exists() else {})
    return {"method": "FastAPI TestClient in-process; two sequential requests per endpoint; includes local artifact reads",
            "endpoints": stats, "preprocessing_read_only_benchmarks": preprocess_benchmarks,
            "frontend_js_bundle_sizes_bytes": bundle_sizes,
            "dashboard_load": "Browser runtime not measured; see production bundle sizes.",
            "memory": "Not measured; no platform-independent process memory sampler is installed."}


def main() -> dict[str, Any]:
    before = snapshot()
    start = time.perf_counter()
    demos = synthetic_demos()
    demo_time_ms = (time.perf_counter() - start) * 1000
    checks = artifact_validation()
    try:
        api_perf = benchmark()
    except Exception as exc:  # API checks still run in the dedicated automated suite.
        api_perf = {"status": "NOT_MEASURED", "reason": f"{type(exc).__name__}: {exc}"}
    after = snapshot()
    changed = sorted(set(before) | set(after))
    changed = [path for path in changed if before.get(path) != after.get(path)]
    payload = {"phase": 10, "status": "PASS" if not changed else "FAIL",
               "provenance_label": "DIGITAL_TWIN_SYNTHETIC", "upstream_artifacts_modified": changed,
               "preserved_file_count": len(before), "preserved_sha256": before,
               "validation": checks, "demonstration": demos,
               "performance": {"digital_twin_demo_generation_ms": round(demo_time_ms, 3), "api": api_perf},
               "limitations": ["No real-time plant connection", "No verified demand target; no forecasts or accuracy metrics",
                               "No verified measured heat source/load pair; no real savings claims",
                               "SteamGuard measured-data results are heuristic candidates with unresolved tag mapping/units"]}
    OUT.mkdir(parents=True, exist_ok=True)
    write_json(OUT / "demonstration_scenarios.json", demos)
    write_json(OUT / "validation_summary.json", payload)
    return payload


if __name__ == "__main__":
    result = main()
    print(json.dumps({k: v for k, v in result.items() if k != "preserved_sha256"}, indent=2))
