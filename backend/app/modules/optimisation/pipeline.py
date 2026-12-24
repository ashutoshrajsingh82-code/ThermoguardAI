"""Integrate Phase 5–7 evidence with ThermoSync/twin scenarios and write Phase 8 reports."""
from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

from .engine import HeatEdge, HeatLoad, HeatSource, LinearThermalOptimizer

ROOT = Path(__file__).resolve().parents[4]
OUT = ROOT / "data" / "processed" / "optimisation"
HORIZON_HOURS = 24.0


def _read(relative: str) -> Any:
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def _write(name: str, payload: Any) -> None:
    (OUT / name).write_text(json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def _value(quantity: dict) -> float:
    if quantity.get("value") is None:
        raise ValueError("ThermoSync synthetic scenario quantity unavailable")
    return float(quantity["value"])


def _steamguard_advisory() -> dict:
    summaries = {}
    for variant in ("completed", "uncompleted"):
        summary = _read(f"data/processed/steamguard/{variant}_detection_summary.json")
        summaries[variant] = {"provenance_label": summary.get("provenance_label"),
                              "anomaly_event_count": summary.get("anomaly_event_count"),
                              "sensor_fault_event_count": summary.get("sensor_fault_event_count"),
                              "sensor_fault_events_by_type": summary.get("sensor_fault_events_by_type", {})}
    return {"variants": summaries,
            "interpretation": "SteamGuard events are statistical anomaly/sensor-fault candidates. No verified tag-to-ThermoSync source mapping exists, so these advisory counts do not confirm failure and do not alter source capacity or availability.",
            "availability_derate_applied": False}


def build() -> dict:
    source_inventory = _read("data/processed/thermosync/heat_source_inventory.json")
    load_inventory = _read("data/processed/thermosync/heat_load_inventory.json")
    compatibility = _read("data/processed/thermosync/compatibility_matrix.json")
    recovery = _read("data/processed/thermosync/scenario_comparison.json")
    thermosync_assumptions = _read("data/processed/thermosync/assumptions_and_provenance.json")
    forecasting = _read("data/processed/forecasting/data_suitability_assessment.json")
    steamguard = _steamguard_advisory()
    twin_path = ROOT / "datasets" / "synthetic" / "digital_twin_scenarios.jsonl"
    twin_rows = [json.loads(line) for line in twin_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    twins = {row["scenario_label"]: row for row in twin_rows}
    base_twin = twins["baseline"]
    provenance = base_twin["provenance_label"]
    if provenance != "DIGITAL_TWIN_SYNTHETIC" or base_twin.get("synthetic") is not True:
        raise ValueError("Optimisation examples require explicitly labeled synthetic twin data")

    # Load ThermoSync quantities exactly as recorded; they are synthetic/assumed.
    source_record = source_inventory["synthetic_scenarios"][0]
    source_temp = _value(source_record["temperature_in"])
    total_capacity = next(row["total_recoverable_power_kw_peak"] for row in recovery["scenarios"]
                         if row["scenario_name"] == "combined_temperature_cascade")
    reduced_capacity = next(row["total_recoverable_power_kw_peak"] for row in recovery["scenarios"]
                            if row["scenario_name"] == "reduced_efficiency_0_35")
    loads = []
    for row in load_inventory["synthetic_scenarios"]:
        loads.append(HeatLoad(row["load_id"], _value(row["required_thermal_power"]),
                              _value(row["required_temperature"]), ((0.0, HORIZON_HOURS),)))
    loads.sort(key=lambda l: l.required_temperature_c, reverse=True)
    edges = [HeatEdge(row["source_id"], row["load_id"], float(row["standalone_recoverable_power_kw"]),
                      float(row["minimum_approach_k"]))
             for row in compatibility["synthetic_baseline"] if row["status"] == "COMPATIBLE"]
    edges.sort(key=lambda edge: next(l.required_temperature_c for l in loads if l.load_id == edge.load_id), reverse=True)
    base_source = HeatSource(source_record["source_id"], total_capacity, source_temp, ((0.0, HORIZON_HOURS),), True)
    external_capacity = float(base_twin["energy_balance"]["steam_delivered_kw"])
    objective_model = LinearThermalOptimizer()

    scenarios: list[dict] = []

    def run(name: str, source: HeatSource, scenario_loads: list[HeatLoad], *, recovery_enabled: bool = True,
            external_kw: float = external_capacity, allow_unmet: bool = False, note: str = "") -> dict:
        result = objective_model.optimize([source], scenario_loads, edges, horizon_hours=HORIZON_HOURS,
                                          external_supply_capacity_kw=external_kw, recovery_enabled=recovery_enabled,
                                          allow_unmet=allow_unmet, scenario_name=name, provenance_label=provenance)
        result["scenario_note"] = note
        result["scenario_status"] = "SYNTHETIC_DIGITAL_TWIN"
        result["demand_kw_by_load"] = {load.load_id: load.demand_kw for load in scenario_loads}
        scenarios.append(result)
        return result

    run("baseline_no_recovery", base_source, loads, recovery_enabled=False,
        note="Waste heat is intentionally disabled; all demand is met from synthetic external steam capacity.")
    run("recovery_enabled", base_source, loads,
        note="Uses Phase 6 compatibility and combined recoverable capacity, which are synthetic/assumed.")
    run("reduced_source_availability_50_percent", replace(base_source, available_power_kw=total_capacity * 0.5), loads,
        note="Explicit 50% source-capacity sensitivity scenario.")
    run("heat_exchanger_unavailable", replace(base_source, available=False), loads,
        note="Digital-twin furnace-off scenario has zero available recoverable source; modeled here as exchanger/source unavailable.")
    run("reduced_exchanger_efficiency_0_35", replace(base_source, available_power_kw=reduced_capacity), loads,
        note="Capacity taken from Phase 6 explicitly reduced-effectiveness scenario.")

    high = twins["changing_process_demand"]
    high_eq = {item["id"]: item for item in high["equipment"]}
    high_loads = [replace(load, demand_kw=float(high_eq[load.load_id]["heat_demand_kw"])) for load in loads]
    high_ext = float(high["energy_balance"]["steam_delivered_kw"])
    run("increased_demand_no_recovery_baseline", base_source, high_loads, recovery_enabled=False,
        external_kw=high_ext, note="No-recovery comparison baseline for the synthetic increased-demand twin scenario.")
    run("increased_demand_twin_scenario", base_source, high_loads, external_kw=high_ext,
        note="Uses the digital-twin changing_process_demand fixture; values are synthetic and not a forecast.")

    blocked = {"scenario_name": "missing_or_unreliable_inputs", "solver": "not invoked",
               "solver_status": "INSUFFICIENT_INPUTS", "status": "INSUFFICIENT_INPUTS",
               "provenance_label": provenance, "objective": None, "allocation_schedule": [],
               "infeasibility_explanations": ["A source/load quantity, unit, schedule, or verified demand mapping is missing or unreliable; the optimizer refuses to substitute a value."],
               "constraint_validation": {"valid": False, "violations": ["Required optimization inputs unavailable."],
                                         "checks": ["input completeness gate"]},
               "scenario_note": "Explicit input-quality gate; does not turn SteamGuard candidate flags into equipment failures.",
               "scenario_status": "SYNTHETIC_INPUT_QUALITY_TEST"}
    scenarios.append(blocked)

    baseline = scenarios[0]
    baseline_by_demand = {tuple(sorted(r.get("demand_kw_by_load", {}).items())): r
                          for r in scenarios if "no_recovery" in r["scenario_name"]}
    comparisons = []
    for result in scenarios:
        objective = result.get("objective")
        comparison_baseline = baseline_by_demand.get(tuple(sorted(result.get("demand_kw_by_load", {}).items())))
        comparisons.append({"scenario_name": result["scenario_name"], "status": result["solver_status"],
                            "provenance_label": result.get("provenance_label"),
                            "external_energy_kwh": (result.get("external_supply_energy_kwh_by_load") and sum(result["external_supply_energy_kwh_by_load"].values())) or 0.0,
                            "waste_heat_energy_kwh": sum(result.get("waste_heat_allocation_energy_kwh", {}).values()),
                            "unmet_demand_kwh": sum(result.get("unmet_demand_energy_kwh_by_load", {}).values()),
                            "objective_value_weighted_kwh_equivalent": objective.get("value_weighted_kwh_equivalent") if objective else None,
                            "comparison_baseline": comparison_baseline["scenario_name"] if comparison_baseline else None,
                            "objective_improvement_vs_no_recovery": (comparison_baseline["objective"]["value_weighted_kwh_equivalent"] - objective["value_weighted_kwh_equivalent"] if objective and comparison_baseline else None)})

    real_gate = {"status": "INSUFFICIENT_VERIFIED_INPUTS", "forecast_status": forecasting.get("status"),
                 "thermosync_real_data_status": compatibility["real_measured_status"]["status"],
                 "reason": "There are no verified measured thermal loads, source-to-load mappings, units, source capacities, and availability schedules. Phase 7 has no verified demand target. The pipeline therefore produces no real industrial optimization.",
                 "real_measured_solutions": []}
    assumptions = {
        "provenance_label": provenance, "synthetic_results_are_real_savings": False,
        "horizon_hours": HORIZON_HOURS, "horizon_status": "ASSUMED_SCENARIO",
        "objective": {"form": "min c_ext*E_external + c_unused*E_unused + c_unmet*E_unmet",
                      "units": "weighted kWh-equivalent (dimensionless coefficients times kWh)",
                      "coefficients": {"external_energy_per_kwh": objective_model.external_cost,
                                       "unused_heat_penalty_per_kwh": objective_model.unused_penalty,
                                       "unmet_demand_penalty_per_kwh": objective_model.unmet_penalty},
                      "unmet_slack_default": False, "unused_heat_note": "Penalty is zero because no tariff/economic value was provided; quantity remains reported."},
        "formulation": {"waste_heat_allocation": "x[source,load,interval] >= 0; only compatible edges are present",
                        "external_supply": "e[load,interval] >= 0, shared per-interval capacity bound",
                        "unused_recoverable_heat": "u[source,interval] = available recoverable capacity - sum allocations",
                        "load_balance": "sum_source x + external + unmet = demand in every active interval",
                        "source_capacity": "sum_load x <= recoverable source capacity in every interval",
                        "temperature": "source temperature >= load target + minimum approach; edge capacity already includes ThermoSync exchanger effectiveness and source depletion assessment",
                        "schedule": "Allocation variables only exist for intervals where source and load schedules overlap",
                        "provenance": "Only like-provenance source/load pairs can be optimized."},
        "synthetic_model_assumptions": ["Twin Process A/B demand and temperatures are scenario outputs, not measurements.",
            "Twin source mass flow, capacity and exchanger effectiveness inherit the explicitly assumed Phase 6 Cp, outlet floor, approach and 24-hour schedule.",
            "Twin delivered steam is used as external capacity in the illustrative scenario, not inferred as demand.",
            "SteamGuard candidate events are advisory and not mapped to the synthetic exhaust source; they do not confirm failures or derate capacity."],
        "phase_inputs": {"steamguard_advisory": steamguard, "thermosync": "data/processed/thermosync outputs (read-only)",
                         "forecasting": {"status": forecasting.get("status"), "forecasts_used": False,
                                         "reason": "No verified forecast is available."},
                         "digital_twin_fixture": "datasets/synthetic/digital_twin_scenarios.jsonl",
                         "digital_twin_sha256": hashlib.sha256(twin_path.read_bytes()).hexdigest()},
        "real_data_gate": real_gate,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    _write("optimisation_results.json", {"real_data": real_gate, "synthetic_scenarios": scenarios})
    _write("allocation_schedules.json", {"scenarios": [{"scenario_name": r["scenario_name"], "status": r["solver_status"],
             "provenance_label": r.get("provenance_label"), "allocation_schedule": r.get("allocation_schedule", [])} for r in scenarios]})
    _write("constraint_validation.json", {"scenarios": [{"scenario_name": r["scenario_name"],
             "status": r["solver_status"], "constraint_validation": r.get("constraint_validation")} for r in scenarios]})
    _write("objective_breakdown.json", {"scenarios": [{"scenario_name": r["scenario_name"], "status": r["solver_status"],
             "objective": r.get("objective"), "average_power_kw": r.get("average_power_kw")} for r in scenarios]})
    _write("scenario_comparisons.json", {"scenarios": comparisons})
    _write("baseline_comparison.json", {"baseline": baseline["scenario_name"], "comparison": comparisons,
             "warning": "All results in this comparison use the synthetic twin and are not actual savings."})
    _write("assumptions_and_provenance.json", assumptions)
    _write("solver_status.json", {"solver": "ThermoGuard deterministic successive-shortest-augmenting-path min-cost-flow LP",
             "external_solver_dependency": "none; standard library implementation", "scenario_statuses": {r["scenario_name"]: r["solver_status"] for r in scenarios},
             "infeasibility_explanations": {r["scenario_name"]: r.get("infeasibility_explanations", []) for r in scenarios},
             "real_industrial_status": real_gate["status"]})
    return {"real_status": real_gate["status"], "scenarios": scenarios, "comparisons": comparisons}


if __name__ == "__main__":
    result = build()
    print(json.dumps({"output_dir": str(OUT), "real_status": result["real_status"],
                      "scenario_statuses": {r["scenario_name"]: r["solver_status"] for r in result["scenarios"]}}, indent=2))
