"""Strict adapter for measured ThermoSync pairs.

Every input quantity carries its own provenance object. The adapter rejects a
pair before calculation unless source and load evidence is complete, aligned,
REAL_MEASURED, and expressed in engine-supported units.
"""
from __future__ import annotations

from typing import Any

from .engine import HeatAssessmentEngine, HeatLoad, HeatSource, OperatingSchedule, Quantity


def measured_inventory_report() -> dict[str, Any]:
    """Audited local evidence inventory. No dataset meets the measured pair contract."""
    rejected = [
        {
            "pair_id": "openml_41170:WaterInput-to-SteamOutput",
            "source_candidate": {"dataset_id": "openml_41170", "source_field": "wtempreture..C. + wf.rate.ton.h.", "provenance_label": "REAL_MEASURED", "measurement_role": "boiler feedwater input; not verified waste heat"},
            "load_candidate": {"dataset_id": "openml_41170", "source_field": "stempreture..C. + sf.rate.ton.h.", "provenance_label": "REAL_MEASURED", "measurement_role": "boiler steam output; not verified plant thermal demand"},
            "status": "REJECTED_PAIR_SEMANTICS_AND_BOUNDARY",
            "missing_measurements": ["verified waste-heat source boundary and equipment_id", "verified thermal load boundary and equipment_id", "aligned source/load system identity", "source-side measured outlet temperature or validated minimum outlet temperature", "mass-flow unit basis (source 'ton' basis unresolved) and documented specific heat capacity, or independently measured available thermal power in kW", "load required thermal power in kW (steam output is not established as plant demand)", "measured exchanger effectiveness", "verified minimum approach temperature with engineering provenance", "aligned source/load operating schedules, timestamp timezone semantics and verified clock alignment", "measurement quality for each required quantity"],
            "calculation_performed": False,
        },
        {
            "pair_id": "uci_steel:Usage_kWh-to-openml_41170:WaterInput",
            "source_candidate": {"dataset_id": "openml_41170", "source_field": "wtempreture..C. + wf.rate.ton.h.", "provenance_label": "REAL_MEASURED", "measurement_role": "boiler feedwater input; not verified waste heat"},
            "load_candidate": {"dataset_id": "uci_steel", "source_field": "Usage_kWh", "provenance_label": "REAL_MEASURED", "measurement_role": "industrial electrical energy, not thermal load"},
            "status": "REJECTED_INCOMPATIBLE_DOMAIN_AND_IDENTITY",
            "missing_measurements": ["verified waste-heat source boundary and source equipment_id", "verified thermal load boundary and load equipment_id", "common plant/system identity linking datasets", "thermal load power in kW and required/minimum supply temperatures", "documented conversion from electrical kWh to thermal demand (none is available; no conversion applied)", "source flow in a supported mass unit with specific heat capacity or measured thermal power in kW", "source outlet temperature, exchanger effectiveness and minimum approach temperature", "aligned operating schedules, timestamp timezone semantics, verified clock alignment and overlap", "measurement quality for all required fields"],
            "calculation_performed": False,
        },
        {
            "pair_id": "zenodo_ies:numbered-columns:any-pair",
            "source_candidate": {"dataset_id": "zenodo_ies", "source_field": "columns 1–24", "provenance_label": "REAL_MEASURED", "measurement_role": "unmapped"},
            "load_candidate": {"dataset_id": "zenodo_ies", "source_field": "columns 1–24", "provenance_label": "REAL_MEASURED", "measurement_role": "unmapped"},
            "status": "REJECTED_UNMAPPED",
            "missing_measurements": ["authoritative source/load tag meanings", "validated units for every field", "source and load equipment/boundary identities", "timestamp and timezone semantics plus verified clock alignment", "source inlet/outlet temperatures", "flow and specific heat capacity or measured source power", "load power and required/minimum supply temperatures", "exchanger effectiveness and minimum approach temperature", "aligned schedules and measurement quality"],
            "calculation_performed": False,
        },
        {
            "pair_id": "boiler_2025:tag-columns:any-pair",
            "source_candidate": {"dataset_id": "boiler_2025", "source_field": "tag columns", "provenance_label": "REAL_MEASURED", "measurement_role": "boiler sensor series; ThermoSync mapping unresolved"},
            "load_candidate": {"dataset_id": "boiler_2025", "source_field": "tag columns", "provenance_label": "REAL_MEASURED", "measurement_role": "boiler sensor series; ThermoSync mapping unresolved"},
            "status": "REJECTED_UNMAPPED",
            "missing_measurements": ["authoritative tag-to-meaning mappings", "validated units per candidate field", "source/load equipment and boundary identities", "source inlet/outlet temperature pair", "flow plus specific heat capacity or measured source thermal power", "load thermal power and supply-temperature requirements", "exchanger effectiveness and minimum approach temperature", "schedule intervals with timestamp timezone semantics and verified clock alignment", "measurement quality for each field"],
            "calculation_performed": False,
        },
    ]
    return {
        "status": "INSUFFICIENT_VERIFIED_DATA",
        "provenance_label": "REAL_MEASURED",
        "source_inventory": [],
        "load_inventory": [],
        "measured_records_reviewed": ["openml_41170", "uci_steel", "zenodo_ies", "boiler_2025"],
        "rejected_pairs": rejected,
        "plant_recovery_potential": {"status": "INSUFFICIENT_VERIFIED_DATA", "power_kw": None, "energy_kwh": None, "calculation_performed": False},
        "quantity_contract": {"each_quantity_requires": ["value", "validated unit", "MEASURED or justified CALCULATED status", "independent provenance label", "source file", "source column", "source SHA-256", "source row or timestamp"], "required_measured_provenance": "REAL_MEASURED"},
        "constraints_required_before_calculation": ["equipment and boundary identity", "temperature compatibility including minimum approach", "aligned timestamps and operating overlap", "validated mass flow and specific heat capacity or measured thermal power", "heat exchanger effectiveness", "source outlet-temperature/depletion limit", "independent provenance and quality for every quantity"],
        "limitations": ["No audited local dataset contains a complete verified measured source/load pair.", "No plant recovery calculation is performed from digital-twin, benchmark, or synthetic values."],
    }


SOURCE_QUANTITIES = {
    "temperature_in": {"degC", "C", "K"},
    "temperature_out_min": {"degC", "C", "K"},
    "mass_flow": {"kg/s"},
    "specific_heat_capacity": {"J/(kg*K)"},
    "available_thermal_power": {"kW"},
    "effectiveness": {"fraction"},
}
LOAD_QUANTITIES = {
    "required_temperature": {"degC", "C", "K"},
    "minimum_supply_temperature": {"degC", "C", "K"},
    "required_thermal_power": {"kW"},
}


def _missing_pair_evidence(source: dict[str, Any], load: dict[str, Any], approach: dict[str, Any]) -> list[str]:
    missing: list[str] = []
    for record, name, identity in ((source, "source", "source_boundary_id"), (load, "load", "load_boundary_id")):
        id_field = "source_id" if name == "source" else "load_id"
        for field in (id_field, "equipment_id", "system_id", identity, "timestamp", "timestamp_timezone_status", "clock_alignment_status", "quality_status", "schedule"):
            if record.get(field) in (None, "", "UNKNOWN"):
                missing.append(f"{name}.{field}")
        if record.get("provenance_label") != "REAL_MEASURED":
            missing.append(f"{name}.provenance_label must be REAL_MEASURED")
        schedule = record.get("schedule")
        if isinstance(schedule, dict):
            if schedule.get("intervals") is None or schedule.get("timestamp_basis") in (None, "UNKNOWN"):
                missing.append(f"{name}.schedule.intervals/timestamp_basis")
            if schedule.get("provenance_label") != "REAL_MEASURED" or not schedule.get("source_file"):
                missing.append(f"{name}.schedule.provenance")
        if record.get("clock_alignment_status") != "VERIFIED":
            missing.append(f"{name}.clock_alignment_status must be VERIFIED")
    for record, name, fields in ((source, "source", SOURCE_QUANTITIES), (load, "load", LOAD_QUANTITIES)):
        for field, units in fields.items():
            q = record.get(field)
            flow = record.get("mass_flow") or {}
            cp = record.get("specific_heat_capacity") or {}
            power = record.get("available_thermal_power") or {}
            if not isinstance(q, dict) or q.get("value") is None:
                if name == "source" and field == "temperature_out_min" and power.get("value") is not None:
                    continue
                # Source thermal power is an alternative to flow and Cp.
                if name == "source" and field == "available_thermal_power" and flow.get("value") is not None and cp.get("value") is not None:
                    continue
                if name == "source" and field in ("mass_flow", "specific_heat_capacity") and power.get("value") is not None:
                    continue
                missing.append(f"{name}.{field}")
                continue
            if q.get("unit") not in units:
                missing.append(f"{name}.{field}.unit must be one of {sorted(units)} (received {q.get('unit')!r})")
            provenance = q.get("provenance")
            if not isinstance(provenance, dict) or provenance.get("label") != "REAL_MEASURED" or not provenance.get("source_file") or not provenance.get("source_column") or not provenance.get("source_sha256"):
                missing.append(f"{name}.{field}.provenance requires REAL_MEASURED label, source_file, source_column and source_sha256")
            if q.get("status") != "MEASURED":
                missing.append(f"{name}.{field}.status must be MEASURED")
    aq = approach.get("quantity")
    if not isinstance(aq, dict):
        missing.append("minimum_approach.quantity")
        aq = {}
    for field in ("value", "unit", "provenance"):
        if aq.get(field) is None:
            missing.append(f"minimum_approach.{field}")
    if aq.get("unit") not in {"K", "delta_K", "degC", "delta_degC"}:
        missing.append("minimum_approach.unit must be a validated temperature-difference unit")
    ap = aq.get("provenance")
    if not isinstance(ap, dict) or ap.get("label") not in {"REAL_MEASURED", "ENGINEERING_VERIFIED"} or not ap.get("source_file"):
        missing.append("minimum_approach.provenance requires verified source documentation")
    if aq.get("status") not in {"MEASURED", "CALCULATED"}:
        missing.append("minimum_approach.status must be MEASURED or CALCULATED")
    if source.get("timestamp") != load.get("timestamp") or source.get("timestamp_timezone_status") != load.get("timestamp_timezone_status"):
        missing.append("source/load timestamps must align on the same explicitly documented time basis")
    source_schedule = source.get("schedule") if isinstance(source.get("schedule"), dict) else {}
    load_schedule = load.get("schedule") if isinstance(load.get("schedule"), dict) else {}
    if source_schedule.get("timestamp_basis") != load_schedule.get("timestamp_basis"):
        missing.append("source/load schedule timestamp_basis must match")
    if source.get("system_id") != load.get("system_id"):
        missing.append("source/load system_id must identify the same verified plant system")
    return missing


def assess_measured_pair(source: dict[str, Any], load: dict[str, Any], minimum_approach: dict[str, Any], *, horizon_hours: float = 1.0) -> dict[str, Any]:
    """Validate evidence and, only when complete, delegate heat limits and depletion to the engine."""
    missing = _missing_pair_evidence(source, load, minimum_approach)
    if missing:
        return {"status": "REJECTED_INCOMPLETE_OR_UNVERIFIED", "source_id": source.get("source_id"), "load_id": load.get("load_id"), "missing_measurements": missing, "calculation_performed": False, "recoverable_power_kw": None, "recovered_energy_kwh": None}

    def q(record: dict[str, Any], field: str) -> Quantity:
        item = record[field]
        return Quantity(float(item["value"]), item["unit"], item["status"], item["provenance"]["label"])

    def schedule(record: dict[str, Any]) -> OperatingSchedule:
        item = record["schedule"]
        return OperatingSchedule(tuple(tuple(x) for x in item["intervals"]), float(item.get("period_hours", 24)), "MEASURED", "Measured schedule; source time basis retained.")

    mass_flow = source.get("mass_flow") or {}
    cp = source.get("specific_heat_capacity") or {}
    thermal_power = source.get("available_thermal_power") or {}
    min_outlet = source.get("temperature_out_min") or {}
    flow_path = mass_flow.get("value") is not None and cp.get("value") is not None and min_outlet.get("value") is not None
    source_model = HeatSource(source["source_id"], source.get("category", "measured waste heat"), q(source, "temperature_in"), schedule(source), "REAL_MEASURED", source["quality_status"], q(source, "mass_flow") if flow_path else None, q(source, "specific_heat_capacity") if flow_path else None, q(source, "temperature_out_min") if min_outlet.get("value") is not None else None, q(source, "available_thermal_power") if thermal_power.get("value") is not None else None, q(source, "effectiveness"), source.get("available", True))
    load_model = HeatLoad(load["load_id"], q(load, "required_temperature"), q(load, "required_thermal_power"), q(load, "minimum_supply_temperature"), schedule(load), "REAL_MEASURED", load["quality_status"])
    engine = HeatAssessmentEngine(q({"quantity": minimum_approach["quantity"]}, "quantity"))
    result = engine.match([source_model], [load_model], horizon_hours=horizon_hours, scenario_name="measured_pair")
    compatibility = engine.compatibility(source_model, load_model)
    return {"status": "ASSESSED", "source_id": source["source_id"], "load_id": load["load_id"], "missing_measurements": [], "calculation_performed": True, "temperature_compatible": compatibility["temperature_compatible"], "compatibility": compatibility, "recoverable_power_kw": result["total_recoverable_power_kw_peak"], "recovered_energy_kwh": result["total_recovered_energy_kwh"], "provenance_label": "REAL_MEASURED", "allocation": result}
