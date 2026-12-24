"""Read-only optimization service for numerical copilot what-if requests."""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from .engine import HeatEdge, HeatLoad, HeatSource, LinearThermalOptimizer

ROOT = Path(__file__).resolve().parents[4]


def run_synthetic_what_if(*, source_availability_fraction: float = 1.0,
                          exchanger_efficiency_fraction: float = 0.72,
                          demand_multiplier: float = 1.0,
                          recovery_enabled: bool = True) -> dict:
    """Re-solve a labeled synthetic twin problem without writing output files."""
    if not 0 <= source_availability_fraction <= 1 or not 0 <= exchanger_efficiency_fraction <= 1:
        raise ValueError("Availability and effectiveness fractions must be in [0, 1].")
    if not 0 < demand_multiplier <= 3:
        raise ValueError("Demand multiplier must be greater than 0 and at most 3.")

    def read(path: str) -> dict:
        return json.loads((ROOT / path).read_text(encoding="utf-8"))

    sources = read("data/processed/thermosync/heat_source_inventory.json")["synthetic_scenarios"]
    loads_data = read("data/processed/thermosync/heat_load_inventory.json")["synthetic_scenarios"]
    compat = read("data/processed/thermosync/compatibility_matrix.json")["synthetic_baseline"]
    scenarios = read("data/processed/thermosync/scenario_comparison.json")["scenarios"]
    provenance = sources[0]["provenance_label"]
    if provenance != "DIGITAL_TWIN_SYNTHETIC":
        raise ValueError("What-if analysis requires explicitly labeled synthetic source inputs.")
    source_total = next(x["total_recoverable_power_kw_peak"] for x in scenarios if x["scenario_name"] == "combined_temperature_cascade")
    initial_effectiveness = float(sources[0]["effectiveness"]["value"])
    capacity = source_total * source_availability_fraction * (exchanger_efficiency_fraction / initial_effectiveness if initial_effectiveness else 0)
    source = HeatSource(sources[0]["source_id"], capacity,
                        float(sources[0]["temperature_in"]["value"]), ((0.0, 24.0),), source_availability_fraction > 0)
    loads = [HeatLoad(item["load_id"], float(item["required_thermal_power"]["value"]) * demand_multiplier,
                      float(item["required_temperature"]["value"]), ((0.0, 24.0),)) for item in loads_data]
    loads.sort(key=lambda x: x.required_temperature_c, reverse=True)
    edges = [HeatEdge(row["source_id"], row["load_id"],
                      float(row["standalone_recoverable_power_kw"]) * demand_multiplier * (exchanger_efficiency_fraction / initial_effectiveness if initial_effectiveness else 0),
                      float(row["minimum_approach_k"]))
             for row in compat if row["status"] == "COMPATIBLE"]
    edges.sort(key=lambda edge: next(load.required_temperature_c for load in loads if load.load_id == edge.load_id), reverse=True)
    twin_file = ROOT / "datasets/synthetic/digital_twin_scenarios.jsonl"
    twin_rows = (json.loads(line) for line in twin_file.read_text(encoding="utf-8").splitlines() if line.strip())
    twin = next(row for row in twin_rows if row.get("scenario_label") == "baseline")
    external_capacity = float(twin["energy_balance"]["steam_delivered_kw"])
    result = LinearThermalOptimizer().optimize(
        [source], loads, edges, horizon_hours=24, external_supply_capacity_kw=external_capacity,
        recovery_enabled=recovery_enabled, scenario_name="copilot_synthetic_what_if",
        provenance_label="DIGITAL_TWIN_SYNTHETIC")
    result["input_parameters"] = {"source_availability_fraction": source_availability_fraction,
                                  "exchanger_efficiency_fraction": exchanger_efficiency_fraction,
                                  "demand_multiplier": demand_multiplier,
                                  "recovery_enabled": recovery_enabled}
    result["interpretation"] = "Calculated from synthetic twin and Phase 6 assumed capacities; not measured industrial performance or savings."
    return result
