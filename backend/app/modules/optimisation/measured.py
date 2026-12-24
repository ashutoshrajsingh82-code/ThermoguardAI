"""Validated measured-input optimization adapter.

The API never accepts source/load values from a client. It resolves IDs from a
ThermoSync measured inventory artifact, validates its quantity provenance and
engineering constraints, then invokes the existing allocation solver.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from app.modules.optimisation.engine import HeatEdge, HeatLoad, HeatSource, LinearThermalOptimizer
from app.modules.thermosync.measured import assess_measured_pair

ROOT = Path(__file__).resolve().parents[4]
MEASURED_INVENTORY = ROOT / "data" / "processed" / "thermosync" / "measured_inventory.json"


def _q(value: dict[str, Any], *, units: set[str], labels: set[str] = {"REAL_MEASURED", "ENGINEERING_VERIFIED"}, name: str) -> float:
    if not isinstance(value, dict) or value.get("value") is None:
        raise ValueError(f"{name}: value is missing")
    try:
        number = float(value["value"])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name}: value must be numeric") from exc
    if not math.isfinite(number) or value.get("unit") not in units:
        raise ValueError(f"{name}: finite value and validated unit {sorted(units)} are required")
    provenance = value.get("provenance")
    if (not isinstance(provenance, dict) or provenance.get("label") not in labels
            or not provenance.get("source_file") or not provenance.get("source_column")
            or not provenance.get("source_sha256")):
        raise ValueError(f"{name}: independent verified provenance (label, file, column, SHA-256) is required")
    if value.get("status") not in {"MEASURED", "CALCULATED"}:
        raise ValueError(f"{name}: status must be MEASURED or CALCULATED")
    if number < 0:
        raise ValueError(f"{name}: value cannot be negative")
    return number


def _temperature_c(quantity: dict[str, Any], name: str) -> float:
    value = _q(quantity, units={"degC", "C", "K"}, name=name)
    return value - 273.15 if quantity["unit"] == "K" else value


def _source_capacity_kw(source: dict[str, Any], effectiveness: float) -> float:
    flow = source.get("mass_flow")
    cp = source.get("specific_heat_capacity")
    power = source.get("available_thermal_power")
    capacities = []
    flow_capacity = None
    if (flow and flow.get("value") is not None and cp and cp.get("value") is not None
            and source.get("temperature_out_min") and source["temperature_out_min"].get("value") is not None):
        mass_flow = _q(flow, units={"kg/s"}, name=f"{source['source_id']}.mass_flow")
        heat_capacity = _q(cp, units={"J/(kg*K)"}, name=f"{source['source_id']}.specific_heat_capacity")
        tin = _temperature_c(source["temperature_in"], f"{source['source_id']}.temperature_in")
        tout = _temperature_c(source["temperature_out_min"], f"{source['source_id']}.temperature_out_min")
        if tin < tout:
            raise ValueError(f"{source['source_id']}: source outlet floor exceeds inlet temperature")
        flow_capacity = mass_flow * heat_capacity * (tin - tout) / 1000.0
        capacities.append(flow_capacity)
    if power and power.get("value") is not None:
        measured_power = _q(power, units={"kW"}, name=f"{source['source_id']}.available_thermal_power")
        if flow_capacity is not None and measured_power > flow_capacity + max(1e-6, flow_capacity * 0.01):
            raise ValueError(f"{source['source_id']}: measured available thermal power exceeds the flow·Cp·ΔT source energy balance")
        capacities.append(measured_power)
    if not capacities:
        raise ValueError(f"{source['source_id']}: flow+Cp or measured available thermal power is required")
    return min(capacities) * effectiveness


def readiness(inventory_path: Path = MEASURED_INVENTORY) -> dict[str, Any]:
    if not inventory_path.is_file():
        return {"status": "INSUFFICIENT_VERIFIED_INPUTS", "available": False,
                "source_inventory": [], "load_inventory": [],
                "missing_requirements": ["ThermoSync measured_inventory.json created by the verified measured adapter", "at least one validated source and load record", "independently provenance-backed availability, source capacity, temperature and schedule fields", "verified minimum approach and external supply capacity constraints", "common timestamp/timezone and clock-alignment evidence"],
                "solver_invoked": False, "synthetic_inputs_used": False}
    try:
        payload = json.loads(inventory_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"status": "INVALID_MEASURED_INVENTORY", "available": False,
                "missing_requirements": [f"Measured inventory could not be read: {exc}"],
                "solver_invoked": False, "synthetic_inputs_used": False}
    sources, loads = payload.get("sources", []), payload.get("loads", [])
    constraints = payload.get("engineering_constraints")
    missing = []
    if payload.get("provenance_label") != "REAL_MEASURED":
        missing.append("inventory provenance_label must be REAL_MEASURED")
    if not sources:
        missing.append("at least one validated measured heat source")
    if not loads:
        missing.append("at least one validated measured thermal load")
    if not isinstance(constraints, dict):
        missing.append("verified engineering_constraints")
    else:
        if not constraints.get("minimum_approach"):
            missing.append("verified minimum approach temperature")
        if not constraints.get("external_supply_capacity"):
            missing.append("verified external thermal supply capacity")
        if not constraints.get("horizon_hours"):
            missing.append("common optimization horizon")
        else:
            try:
                horizon = float(constraints["horizon_hours"])
                if not math.isfinite(horizon) or not 0 < horizon <= 24:
                    missing.append("optimization horizon must be finite and in (0, 24] hours")
            except (TypeError, ValueError):
                missing.append("optimization horizon must be numeric")
        try:
            if constraints.get("minimum_approach"):
                _q(constraints["minimum_approach"].get("quantity"), units={"K", "delta_K", "degC", "delta_degC"}, labels={"ENGINEERING_VERIFIED"}, name="minimum_approach")
        except (TypeError, ValueError) as exc:
            missing.append(str(exc))
        try:
            if constraints.get("external_supply_capacity"):
                _q(constraints["external_supply_capacity"], units={"kW"}, name="external_supply_capacity")
        except (TypeError, ValueError) as exc:
            missing.append(str(exc))
    if len({row.get("source_id") for row in sources}) != len(sources):
        missing.append("source IDs must be present and unique")
    if len({row.get("load_id") for row in loads}) != len(loads):
        missing.append("load IDs must be present and unique")
    if constraints and sources and loads and constraints.get("minimum_approach"):
        for source in sources:
            try:
                availability = _q(source.get("availability"), units={"fraction"}, labels={"REAL_MEASURED"}, name=f"{source.get('source_id')}.availability")
                if availability not in (0.0, 1.0):
                    raise ValueError(f"{source.get('source_id')}: availability must be a measured binary fraction")
                _q(source.get("effectiveness"), units={"fraction"}, labels={"REAL_MEASURED"}, name=f"{source.get('source_id')}.effectiveness")
                _source_capacity_kw(source, float(source["effectiveness"]["value"]))
            except (KeyError, TypeError, ValueError) as exc:
                missing.append(str(exc))
        for source in sources:
            for load in loads:
                try:
                    pair = assess_measured_pair(source, load, constraints["minimum_approach"], horizon_hours=float(constraints.get("horizon_hours", 24)))
                    missing.extend(f"{source.get('source_id')}->{load.get('load_id')}: {item}" for item in pair.get("missing_measurements", []))
                except (KeyError, TypeError, ValueError) as exc:
                    missing.append(f"{source.get('source_id')}->{load.get('load_id')}: {exc}")
    ready = not missing
    return {"status": "READY_FOR_VALIDATION" if ready else "INSUFFICIENT_VERIFIED_INPUTS",
            "available": ready, "source_inventory": sources if ready else [], "load_inventory": loads if ready else [],
            "engineering_constraints": constraints, "missing_requirements": missing,
            "solver_invoked": False, "synthetic_inputs_used": False}


def optimize_measured(source_ids: list[str], load_ids: list[str], *, inventory_path: Path = MEASURED_INVENTORY) -> dict[str, Any]:
    report = readiness(inventory_path)
    if not report["available"]:
        return {"status": "INSUFFICIENT_VERIFIED_INPUTS", "solver_status": "not invoked",
                "solver_invoked": False, "objective": None, "allocations": [],
                "missing_requirements": report["missing_requirements"],
                "result_classification": "CALCULATED_ESTIMATE_BASED_ON_MEASURED_INPUTS",
                "interpretation": "No solve occurred. Measured-input estimates are unavailable; this is not observed savings.",
                "provenance_label": None, "synthetic_inputs_used": False}
    sources_by_id = {row.get("source_id"): row for row in report["source_inventory"]}
    loads_by_id = {row.get("load_id"): row for row in report["load_inventory"]}
    if not source_ids or not load_ids:
        return {"status": "INSUFFICIENT_VERIFIED_INPUTS", "solver_status": "not invoked", "solver_invoked": False,
                "objective": None, "allocations": [], "missing_requirements": ["select at least one source and one load"],
                "result_classification": "CALCULATED_ESTIMATE_BASED_ON_MEASURED_INPUTS", "synthetic_inputs_used": False}
    if len(set(source_ids)) != len(source_ids) or len(set(load_ids)) != len(load_ids):
        raise ValueError("Source and load selections must be unique")
    unknown = [f"source_id:{sid}" for sid in source_ids if sid not in sources_by_id]
    unknown += [f"load_id:{lid}" for lid in load_ids if lid not in loads_by_id]
    if unknown:
        return {"status": "REJECTED_UNKNOWN_RECORD", "solver_status": "not invoked", "solver_invoked": False,
                "objective": None, "allocations": [], "missing_requirements": unknown,
                "result_classification": "CALCULATED_ESTIMATE_BASED_ON_MEASURED_INPUTS", "synthetic_inputs_used": False}
    sources = [sources_by_id[sid] for sid in source_ids]
    loads = [loads_by_id[lid] for lid in load_ids]
    constraints = report["engineering_constraints"]
    approach = constraints["minimum_approach"]
    approach_q = approach.get("quantity")
    approach_value = _q(approach_q, units={"K", "delta_K", "degC", "delta_degC"}, labels={"ENGINEERING_VERIFIED"}, name="minimum_approach")
    external_capacity = _q(constraints["external_supply_capacity"], units={"kW"}, name="external_supply_capacity")
    horizon = float(constraints["horizon_hours"])
    if not math.isfinite(horizon) or horizon <= 0 or horizon > 24:
        raise ValueError("horizon_hours must be finite and in (0, 24]")

    measured_sources = []
    for source in sources:
        available_fraction = _q(source.get("availability"), units={"fraction"}, labels={"REAL_MEASURED"}, name=f"{source.get('source_id')}.availability")
        if available_fraction not in (0.0, 1.0):
            raise ValueError(f"{source.get('source_id')}: measured availability must be binary fraction 0 or 1")
        effect = _q(source.get("effectiveness"), units={"fraction"}, labels={"REAL_MEASURED"}, name=f"{source.get('source_id')}.effectiveness")
        if effect > 1:
            raise ValueError(f"{source.get('source_id')}: effectiveness must be in [0, 1]")
        power = _source_capacity_kw(source, effect) * available_fraction
        measured_sources.append(HeatSource(source["source_id"], power,
                                           _temperature_c(source["temperature_in"], "temperature_in"),
                                           tuple(tuple(x) for x in source["schedule"]["intervals"]), bool(available_fraction)))

    measured_loads = []
    for load in loads:
        demand = _q(load.get("required_thermal_power"), units={"kW"}, labels={"REAL_MEASURED"}, name=f"{load.get('load_id')}.required_thermal_power")
        measured_loads.append(HeatLoad(load["load_id"], demand,
                                       _temperature_c(load["required_temperature"], "required_temperature"),
                                       tuple(tuple(x) for x in load["schedule"]["intervals"])))

    edges, pair_audit, pair_missing = [], [], []
    for source in sources:
        source = dict(source)
        source["available"] = bool(source["availability"]["value"])
        for load in loads:
            pair = assess_measured_pair(source, load, approach, horizon_hours=horizon)
            if pair.get("missing_measurements"):
                pair_missing.extend(f"{source['source_id']}->{load['load_id']}: {item}" for item in pair["missing_measurements"])
                continue
            allocation = pair.get("allocation", {})
            pair_check = pair.get("compatibility", {})
            compatible = pair_check.get("status") == "COMPATIBLE" and pair_check.get("temperature_compatible") is True
            pair_audit.append({"source_id": source["source_id"], "load_id": load["load_id"],
                               "status": "COMPATIBLE" if compatible else "REJECTED_OR_UNAVAILABLE",
                               "temperature_compatible": pair.get("temperature_compatible"),
                               "schedule_status": pair_check.get("schedule_status"),
                               "reason": pair_check.get("reasons", []),
                               "recoverable_power_kw": pair.get("recoverable_power_kw") if compatible else 0.0})
            if compatible and pair.get("recoverable_power_kw", 0) > 0:
                edges.append(HeatEdge(source["source_id"], load["load_id"], float(pair["recoverable_power_kw"]), approach_value))
    if pair_missing:
        return {"status": "INSUFFICIENT_VERIFIED_INPUTS", "solver_status": "not invoked", "solver_invoked": False,
                "objective": None, "allocations": [], "pair_audit": pair_audit,
                "missing_requirements": sorted(set(pair_missing)),
                "result_classification": "CALCULATED_ESTIMATE_BASED_ON_MEASURED_INPUTS", "synthetic_inputs_used": False}

    solver = LinearThermalOptimizer()
    result = solver.optimize(measured_sources, measured_loads, edges, horizon_hours=horizon,
                             external_supply_capacity_kw=external_capacity, recovery_enabled=True,
                             allow_unmet=False, scenario_name="measured_input_estimate",
                             provenance_label="REAL_MEASURED")
    result["pair_audit"] = pair_audit
    result["solver_invoked"] = True
    result["result_classification"] = "CALCULATED_ESTIMATE_BASED_ON_MEASURED_INPUTS"
    result["interpretation"] = "Calculated allocation estimate from validated measured inputs and verified engineering constraints; it is not observed recovery or savings."
    result["synthetic_inputs_used"] = False
    if result.get("solver_status") == "OPTIMAL":
        source_allocated = {source.source_id: 0.0 for source in measured_sources}
        for key, energy in result["waste_heat_allocation_energy_kwh"].items():
            sid = key.split("->", 1)[0]
            source_allocated[sid] += energy
        depletion_checks = {}
        for source in measured_sources:
            active_hours = sum(max(0.0, min(end, horizon) - max(start, 0.0))
                               for start, end in (source.schedule or ()) if start < horizon and end > 0)
            available_energy = source.available_power_kw * active_hours
            depletion_checks[source.source_id] = {"allocated_kwh": source_allocated[source.source_id],
                                                  "available_kwh": available_energy,
                                                  "valid": source_allocated[source.source_id] <= available_energy + 1e-6}
        load_balances = {}
        external_by_load = result["external_supply_energy_kwh_by_load"]
        for original in loads:
            demand = float(original["required_thermal_power"]["value"])
            active_hours = sum(max(0.0, min(end, horizon) - max(start, 0.0))
                               for start, end in original["schedule"]["intervals"] if start < horizon and end > 0)
            expected = demand * active_hours
            recovered = sum(energy for key, energy in result["waste_heat_allocation_energy_kwh"].items()
                            if key.endswith("->" + original["load_id"]))
            supplied = recovered + float(external_by_load.get(original["load_id"], 0.0))
            load_balances[original["load_id"]] = {"required_kwh": expected, "supplied_kwh": supplied,
                                                  "residual_kwh": supplied - expected,
                                                  "valid": abs(supplied - expected) <= 1e-5}
        energy_balance_valid = result["constraint_validation"].get("valid") is True
        result["measured_validation"] = {"energy_balance_valid": energy_balance_valid,
                                          "load_energy_balance": load_balances,
                                          "all_load_balances_valid": all(row["valid"] for row in load_balances.values()),
                                          "source_depletion": depletion_checks,
                                          "source_depletion_valid": all(row["valid"] for row in depletion_checks.values()),
                                          "valid": energy_balance_valid and all(row["valid"] for row in depletion_checks.values()) and all(row["valid"] for row in load_balances.values())}
        if not result["measured_validation"]["valid"]:
            result["status"] = result["solver_status"] = "VALIDATION_FAILED"
            result["interpretation"] = "The solver result failed post-solve energy-balance or source-depletion validation; do not use the allocation estimate."
    return result
