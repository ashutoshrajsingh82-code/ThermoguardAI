"""Build reproducible ThermoSync inventories and explicitly synthetic scenarios."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from .engine import HeatAssessmentEngine, HeatLoad, HeatSource, OperatingSchedule, Quantity, model_dict

ROOT = Path(__file__).resolve().parents[4]
INPUT = ROOT / "datasets" / "synthetic" / "digital_twin_scenarios.jsonl"
OUTPUT = ROOT / "data" / "processed" / "thermosync"
APPROACH = 15.0
HORIZON_HOURS = 24.0


def _q(value: float | None, unit: str, status: str, provenance: str, note: str | None = None) -> Quantity:
    return Quantity(value, unit, status, provenance, note=note)


def _write(name: str, value: Any) -> None:
    (OUTPUT / name).write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def build() -> dict[str, Any]:
    rows = [json.loads(line) for line in INPUT.read_text(encoding="utf-8").splitlines() if line.strip()]
    baseline = next(row for row in rows if row.get("scenario_label") == "baseline")
    provenance = baseline.get("provenance_label")
    if provenance != "DIGITAL_TWIN_SYNTHETIC" or baseline.get("synthetic") is not True:
        raise ValueError("ThermoSync requires the labeled digital-twin synthetic baseline")
    equipment = {item["id"]: item for item in baseline["equipment"]}
    conditions = baseline["conditions"]
    schedule = OperatingSchedule(((0.0, HORIZON_HOURS),), HORIZON_HOURS, "ASSUMED",
                                 "Continuous availability is an explicit illustrative scenario assumption.")
    source = HeatSource(
        "furnace_exhaust", "synthetic modeled exhaust", _q(equipment["furnace_exhaust"]["temperature_c"], "degC", "CALCULATED", provenance, "Twin output; not a plant measurement."),
        schedule, provenance, "synthetic deterministic twin; no measurement quality claim",
        mass_flow=_q(equipment["furnace_exhaust"]["mass_flow_kg_s"], "kg/s", "CALCULATED", provenance),
        specific_heat_capacity=_q(4180.0, "J/(kg*K)", "ASSUMED", provenance, "Declared digital-twin water-like heat-capacity proxy, not verified exhaust-gas Cp."),
        minimum_outlet_temperature=_q(180.0, "degC", "ASSUMED", provenance, "Twin recovery model outlet assumption."),
        effectiveness=_q(conditions["heat_exchanger_efficiency"], "fraction", "ASSUMED", provenance, "Digital-twin scenario setting."),
    )
    loads = []
    for key in ("process_a", "process_b"):
        item = equipment[key]
        temp = item["temperature_c"]
        loads.append(HeatLoad(
            key, _q(temp, "degC", "ASSUMED", provenance, "Twin equipment temperature used only as a proxy target; actual required supply temperature is unavailable."),
            _q(item["heat_demand_kw"], "kW", "CALCULATED", provenance, "Twin demand; not a plant measurement."),
            _q(temp, "degC", "ASSUMED", provenance, "Illustrative minimum supply equals proxy target."),
            schedule, provenance, "synthetic deterministic twin; no measurement quality claim",
        ))
    engine = HeatAssessmentEngine(_q(APPROACH, "K", "ASSUMED", provenance, "Illustrative minimum approach; must be engineered for real equipment."))

    # The current twin reports heat already allocated to its existing process; this
    # independent potential assessment means theoretical displacement capability.
    def scenario(name: str, active_loads: list[HeatLoad], *, available: bool = True, eff: float | None = None) -> dict[str, Any]:
        current = source
        if not available or eff is not None:
            current = replace(source, available=available,
                              effectiveness=_q(eff if eff is not None else conditions["heat_exchanger_efficiency"], "fraction", "ASSUMED", provenance, "Scenario override."))
        result = engine.match([current], active_loads, horizon_hours=HORIZON_HOURS, scenario_name=name)
        result["status"] = "ILLUSTRATIVE_SYNTHETIC_SCENARIO"
        result["units"] = {"power": "kW", "energy": "kWh", "temperature": "degC", "horizon": "h"}
        result["provenance_label"] = provenance
        return result

    scenarios = [
        scenario("baseline_no_recovery", []),
        scenario("individual_process_a", [loads[0]]),
        scenario("individual_process_b", [loads[1]]),
        scenario("combined_temperature_cascade", loads),
        scenario("source_unavailable", loads, available=False),
        scenario("reduced_efficiency_0_35", loads, eff=0.35),
    ]
    # Comparison schedule scenario makes simultaneity explicit.
    nonoverlap_source = replace(source, schedule=OperatingSchedule(((0.0, 12.0),), 24.0, "ASSUMED", "Illustrative source window."))
    nonoverlap_load = replace(loads[1], schedule=OperatingSchedule(((12.0, 24.0),), 24.0, "ASSUMED", "Illustrative non-overlapping load window."))
    no_overlap = engine.match([nonoverlap_source], [nonoverlap_load], horizon_hours=HORIZON_HOURS, scenario_name="nonoverlapping_availability")
    no_overlap.update(status="ILLUSTRATIVE_SYNTHETIC_SCENARIO", provenance_label=provenance, units={"power": "kW", "energy": "kWh"})
    scenarios.append(no_overlap)

    real_data_status = {
        "status": "INSUFFICIENT_VERIFIED_MEASUREMENTS",
        "datasets_reviewed": ["Zenodo Industrial Park", "2025 Industrial Boiler"],
        "source_load_records_created": 0,
        "reason": "No verified mapping and units for a waste-heat source boundary, flow, heat capacity, source temperature, thermal load target/power, schedule, exchanger performance, or source/load pairing.",
        "required_measurements": [
            {"item": "source identity and boundary", "unit": None}, {"item": "source inlet and outlet temperatures", "unit": "degC or K, documented"},
            {"item": "source mass flow", "unit": "kg/s, documented"}, {"item": "source specific heat capacity", "unit": "J/(kg*K), documented or justified composition model"},
            {"item": "load required supply temperature and thermal power", "unit": "degC and kW, documented"},
            {"item": "source/load aligned operating schedules", "unit": "timestamp/timezone metadata required"},
            {"item": "heat exchanger effectiveness and minimum approach", "unit": "dimensionless and K, documented or engineered"},
        ],
        "excluded_from_calculations": True,
    }

    OUTPUT.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(INPUT.read_bytes()).hexdigest()
    _write("heat_source_inventory.json", {"real_measured": [], "synthetic_scenarios": [model_dict(source)], "note": "Real inventories are empty until verified source measurements exist."})
    _write("heat_load_inventory.json", {"real_measured": [], "synthetic_scenarios": [model_dict(load) for load in loads], "note": "Twin temperatures are scenario proxies, not verified load supply requirements."})
    _write("compatibility_matrix.json", {"real_measured_status": real_data_status, "synthetic_baseline": scenarios[3]["compatibility_matrix"]})
    _write("recovery_potential_report.json", {"real_measured": real_data_status, "synthetic_scenarios": scenarios[1:], "interpretation": "Calculated scenario potential is not observed plant recovery or a validated project estimate."})
    _write("scenario_comparison.json", {"horizon_hours": HORIZON_HOURS, "horizon_status": "ASSUMED", "scenarios": [{k: s[k] for k in ("scenario_name", "status", "total_recoverable_power_kw_peak", "total_recovered_energy_kwh", "source_load_matches", "provenance_label")} for s in scenarios]})
    _write("assumptions_and_provenance.json", {
        "source_file": str(INPUT.relative_to(ROOT)).replace("\\", "/"), "source_sha256": digest,
        "provenance_label": provenance, "synthetic_input_rows": len(rows), "real_data": real_data_status,
        "assumptions": [
            {"name": "specific heat capacity", "value": 4180, "unit": "J/(kg*K)", "status": "ASSUMED", "basis": "Twin declared water-like proxy; not justified for actual exhaust gas."},
            {"name": "minimum outlet temperature", "value": 180, "unit": "degC", "status": "ASSUMED", "basis": "Digital-twin recovery model."},
            {"name": "minimum approach", "value": APPROACH, "unit": "K", "status": "ASSUMED", "basis": "Illustrative only."},
            {"name": "operating schedule and horizon", "value": HORIZON_HOURS, "unit": "h", "status": "ASSUMED", "basis": "24h continuous scenario; not measured schedule."},
            {"name": "load temperatures", "status": "ASSUMED", "basis": "Twin equipment temperatures used only as proxy target temperatures."},
            {"name": "effectiveness", "status": "ASSUMED", "basis": "Twin configured scenario parameter."},
        ],
        "synthetic_values_are_measured": False,
        "method": "Q = mdot * Cp * deltaT; exchanger effectiveness is applied to recoverable source duty. Flow/Cp sources are depleted as heat is allocated and load temperatures are served highest first.",
    })
    return {"input_sha256": digest, "scenarios": scenarios}


if __name__ == "__main__":
    results = build()
    print(json.dumps({"output_dir": str(OUTPUT), "scenarios": len(results["scenarios"]), "input_sha256": results["input_sha256"]}, indent=2))
