"""Unit-checked heat-source/load matching with explicit provenance and assumptions."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Iterable

PROVENANCE_LABELS = {"REAL_MEASURED", "SIMULATED_BENCHMARK", "DIGITAL_TWIN_SYNTHETIC"}
QUANTITY_STATUSES = {"MEASURED", "CALCULATED", "ASSUMED", "UNAVAILABLE"}


@dataclass(frozen=True)
class Quantity:
    value: float | None
    unit: str
    status: str
    provenance: str
    confidence: float | None = None
    note: str | None = None

    def __post_init__(self) -> None:
        if self.status not in QUANTITY_STATUSES:
            raise ValueError(f"Unsupported quantity status: {self.status}")
        if self.confidence is not None and not 0 <= self.confidence <= 1:
            raise ValueError("confidence must be in [0, 1]")
        if self.value is None and self.status != "UNAVAILABLE":
            raise ValueError("A null quantity must have status UNAVAILABLE")
        if self.value is not None and not math.isfinite(float(self.value)):
            raise ValueError("Quantity values must be finite")
        if self.value is not None and self.status == "UNAVAILABLE":
            raise ValueError("An available quantity cannot have status UNAVAILABLE")


@dataclass(frozen=True)
class OperatingSchedule:
    """Daily intervals, expressed as hours from the start of a 24 h day.

    None means unknown schedule; an empty tuple means confirmed unavailable.
    No calendar or timezone semantics are inferred.
    """
    intervals: tuple[tuple[float, float], ...] | None
    period_hours: float = 24.0
    status: str = "ASSUMED"
    note: str | None = None

    def __post_init__(self) -> None:
        if not math.isfinite(self.period_hours) or self.period_hours <= 0:
            raise ValueError("period_hours must be positive and finite")
        if self.status not in QUANTITY_STATUSES:
            raise ValueError(f"Unsupported schedule status: {self.status}")
        if self.intervals is None:
            return
        previous_end = -1.0
        for start, end in self.intervals:
            if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end <= self.period_hours):
                raise ValueError("Schedule intervals must satisfy 0 <= start < end <= period")
            if start < previous_end:
                raise ValueError("Schedule intervals must be ordered and non-overlapping")
            previous_end = end


@dataclass(frozen=True)
class HeatSource:
    source_id: str
    category: str
    temperature_in: Quantity
    schedule: OperatingSchedule | None
    provenance_label: str
    measurement_quality: str
    mass_flow: Quantity | None = None
    specific_heat_capacity: Quantity | None = None
    minimum_outlet_temperature: Quantity | None = None
    available_thermal_power: Quantity | None = None
    effectiveness: Quantity | None = None
    available: bool = True

    def __post_init__(self) -> None:
        _validate_provenance(self.provenance_label)
        if not self.source_id.strip() or not self.category.strip():
            raise ValueError("source_id and category are required")


@dataclass(frozen=True)
class HeatLoad:
    load_id: str
    required_temperature: Quantity
    required_thermal_power: Quantity
    minimum_supply_temperature: Quantity
    schedule: OperatingSchedule | None
    provenance_label: str
    measurement_quality: str
    priority: int = 100

    def __post_init__(self) -> None:
        _validate_provenance(self.provenance_label)
        if not self.load_id.strip():
            raise ValueError("load_id is required")


def _validate_provenance(label: str) -> None:
    if label not in PROVENANCE_LABELS:
        raise ValueError(f"Unsupported provenance label: {label}")


def _required_value(quantity: Quantity | None, name: str) -> float:
    if quantity is None or quantity.value is None or quantity.status == "UNAVAILABLE":
        raise ValueError(f"INSUFFICIENT_DATA: {name} is unavailable")
    return float(quantity.value)


def _temperature_c(quantity: Quantity | None, name: str) -> float:
    value = _required_value(quantity, name)
    unit = quantity.unit.strip().lower().replace("°", "deg")
    if unit in {"c", "degc", "celsius"}:
        return value
    if unit in {"k", "kelvin"}:
        return value - 273.15
    raise ValueError(f"Unsupported temperature unit for {name}: {quantity.unit}")


def _check_unit(quantity: Quantity | None, name: str, allowed: set[str]) -> float:
    value = _required_value(quantity, name)
    if quantity.unit.strip().lower() not in allowed:
        raise ValueError(f"Unsupported unit for {name}: {quantity.unit}; expected one of {sorted(allowed)}")
    return value


def _effectiveness(source: HeatSource) -> float:
    value = _check_unit(source.effectiveness, "heat exchanger effectiveness", {"1", "dimensionless", "fraction"})
    if not 0 <= value <= 1:
        raise ValueError("heat exchanger effectiveness must be in [0, 1]")
    return value


def heat_balance_kw(mass_flow: Quantity, specific_heat: Quantity,
                    inlet_temperature: Quantity, outlet_temperature: Quantity) -> float:
    """Calculate m_dot*Cp*(Tin-Tout); temperature differences °C equal K increments."""
    mdot = _check_unit(mass_flow, "mass flow", {"kg/s"})
    cp = _check_unit(specific_heat, "specific heat capacity", {"j/(kg*k)", "j/kg/k", "j/(kg·k)"})
    if mdot < 0 or cp <= 0:
        raise ValueError("mass flow must be non-negative and specific heat must be positive")
    tin = _temperature_c(inlet_temperature, "inlet temperature")
    tout = _temperature_c(outlet_temperature, "outlet temperature")
    if tin < tout:
        raise ValueError("heat source inlet temperature must be >= outlet temperature")
    return mdot * cp * (tin - tout) / 1000.0


def _interval_overlap(a: tuple[float, float], b: tuple[float, float]) -> tuple[float, float] | None:
    start, end = max(a[0], b[0]), min(a[1], b[1])
    return (start, end) if start < end else None


def _overlap_segments(schedules: Iterable[OperatingSchedule | None]) -> tuple[list[tuple[float, float]], str]:
    values = list(schedules)
    if any(schedule is None or schedule.intervals is None for schedule in values):
        return [], "UNKNOWN"
    periods = {schedule.period_hours for schedule in values if schedule is not None}
    if len(periods) > 1:
        return [], "INCOMPATIBLE_PERIODS"
    intersections = [(0.0, next(iter(periods)) if periods else 24.0)]
    for schedule in values:
        assert schedule is not None
        updated = []
        for left in intersections:
            for right in schedule.intervals or ():
                match = _interval_overlap(left, right)
                if match:
                    updated.append(match)
        intersections = updated
    return intersections, "COMPATIBLE" if intersections else "NO_OVERLAP"


class HeatAssessmentEngine:
    """Create a compatibility matrix and allocate each source only once per interval."""

    def __init__(self, minimum_approach: Quantity):
        approach = _check_unit(minimum_approach, "minimum approach temperature", {"k", "delta_k", "degc", "delta_degc"})
        if approach < 0:
            raise ValueError("minimum approach temperature cannot be negative")
        self.minimum_approach_k = approach

    def _capacity_rate(self, source: HeatSource) -> tuple[float, float | None]:
        if source.mass_flow is not None and source.mass_flow.value is not None:
            mdot = _check_unit(source.mass_flow, "mass flow", {"kg/s"})
            cp = _check_unit(source.specific_heat_capacity, "specific heat capacity", {"j/(kg*k)", "j/kg/k", "j/(kg·k)"})
            if mdot < 0 or cp <= 0:
                raise ValueError("mass flow must be non-negative and specific heat must be positive")
            cap = None
            if source.available_thermal_power is not None and source.available_thermal_power.value is not None:
                cap = _check_unit(source.available_thermal_power, "available thermal power", {"kw"})
                if cap < 0:
                    raise ValueError("available thermal power cannot be negative")
            return mdot * cp / 1000.0, cap
        power = _check_unit(source.available_thermal_power, "available thermal power", {"kw"})
        if power < 0:
            raise ValueError("available thermal power cannot be negative")
        return 0.0, power

    def compatibility(self, source: HeatSource, load: HeatLoad) -> dict[str, Any]:
        tin = _temperature_c(source.temperature_in, "source inlet temperature")
        target = _temperature_c(load.required_temperature, "load required temperature")
        minimum = _temperature_c(load.minimum_supply_temperature, "load minimum supply temperature")
        if minimum > target:
            raise ValueError("minimum acceptable supply temperature cannot exceed required temperature")
        required_hot_temperature = target + self.minimum_approach_k
        temperature_ok = tin >= required_hot_temperature
        overlap, schedule_status = _overlap_segments((source.schedule, load.schedule))
        reasons = []
        if not temperature_ok:
            reasons.append("Source temperature cannot meet required load temperature plus minimum approach.")
        if not source.available:
            reasons.append("Source is unavailable in this scenario.")
        if schedule_status == "UNKNOWN":
            reasons.append("Source or load operating schedule is unknown.")
        elif schedule_status != "COMPATIBLE":
            reasons.append("Source and load schedules do not overlap.")
        if source.provenance_label != load.provenance_label:
            reasons.append("Source and load provenance classes differ; cross-class pairing is disallowed.")
        standalone = None
        if temperature_ok:
            rate, direct_cap = self._capacity_rate(source)
            load_power = _check_unit(load.required_thermal_power, "required thermal power", {"kw"})
            if load_power < 0:
                raise ValueError("required thermal power cannot be negative")
            if rate > 0:
                floor = max(_temperature_c(source.minimum_outlet_temperature, "minimum source outlet temperature"), required_hot_temperature)
                gross = rate * max(0.0, tin - floor)
                if direct_cap is not None:
                    gross = min(gross, direct_cap)
            else:
                gross = float(direct_cap or 0.0)
            standalone = min(_effectiveness(source) * gross, load_power)
        if not temperature_ok or not source.available or schedule_status == "NO_OVERLAP" or source.provenance_label != load.provenance_label:
            standalone = 0.0
        return {
            "source_id": source.source_id, "load_id": load.load_id,
            "provenance_label": source.provenance_label,
            "source_inlet_temperature_c": tin, "required_load_temperature_c": target,
            "minimum_supply_temperature_c": minimum, "minimum_approach_k": self.minimum_approach_k,
            "temperature_compatible": temperature_ok, "schedule_status": schedule_status,
            "overlap_segments_hours": overlap,
            "standalone_recoverable_power_kw": standalone,
            "standalone_potential_is_non_additive": True,
            "status": "COMPATIBLE" if not reasons else "REJECTED" if not temperature_ok else "UNAVAILABLE",
            "reasons": reasons,
            "measurement_quality": {"source": source.measurement_quality, "load": load.measurement_quality},
        }

    def match(self, sources: list[HeatSource], loads: list[HeatLoad], *,
              horizon_hours: float, scenario_name: str) -> dict[str, Any]:
        if not math.isfinite(horizon_hours) or horizon_hours <= 0:
            raise ValueError("horizon_hours must be positive and finite")
        if len({source.source_id for source in sources}) != len(sources):
            raise ValueError("source identifiers must be unique")
        if len({load.load_id for load in loads}) != len(loads):
            raise ValueError("load identifiers must be unique")
        matrix = [self.compatibility(source, load) for source in sources for load in loads]
        pair_totals: dict[tuple[str, str], dict[str, float]] = {}
        total_energy = 0.0
        peak_power = 0.0
        boundaries = {0.0, horizon_hours}
        for schedule in [s.schedule for s in sources] + [l.schedule for l in loads]:
            if schedule and schedule.intervals is not None:
                for start, end in schedule.intervals:
                    if 0 <= start <= horizon_hours:
                        boundaries.add(start)
                    if 0 <= end <= horizon_hours:
                        boundaries.add(end)
        points = sorted(boundaries)
        for start, end in zip(points, points[1:]):
            if start >= end:
                continue
            midpoint, duration = (start + end) / 2, end - start
            active_sources = [s for s in sources if s.available and s.schedule and s.schedule.intervals is not None
                              and any(a <= midpoint < b for a, b in s.schedule.intervals)]
            active_loads = [l for l in loads if l.schedule and l.schedule.intervals is not None
                            and any(a <= midpoint < b for a, b in l.schedule.intervals)]
            source_temperatures = {s.source_id: _temperature_c(s.temperature_in, "source inlet temperature") for s in active_sources}
            direct_remaining: dict[str, float] = {}
            thermal_cap_remaining: dict[str, float] = {}
            source_rates: dict[str, tuple[float, float | None]] = {}
            for source in active_sources:
                source_rates[source.source_id] = self._capacity_rate(source)
                rate, cap = source_rates[source.source_id]
                if cap is not None:
                    thermal_cap_remaining[source.source_id] = cap
                if rate == 0:
                    direct_remaining[source.source_id] = _effectiveness(source) * float(cap or 0.0)
            segment_power = 0.0
            # Serve highest temperature loads first; priority resolves equal targets.
            active_loads.sort(key=lambda load: (_temperature_c(load.required_temperature, "load required temperature"), -load.priority), reverse=True)
            for load in active_loads:
                remaining_load = _check_unit(load.required_thermal_power, "required thermal power", {"kw"})
                target = _temperature_c(load.required_temperature, "load required temperature")
                min_supply = _temperature_c(load.minimum_supply_temperature, "load minimum supply temperature")
                if remaining_load < 0 or min_supply > target:
                    raise ValueError("Load power must be non-negative and minimum supply temperature <= target")
                for source in sorted(active_sources, key=lambda s: source_temperatures[s.source_id], reverse=True):
                    if remaining_load <= 0 or source.provenance_label != load.provenance_label:
                        continue
                    tin = source_temperatures[source.source_id]
                    hot_floor = target + self.minimum_approach_k
                    if tin + 1e-12 < hot_floor:
                        continue
                    effectiveness = _effectiveness(source)
                    rate, cap = source_rates[source.source_id]
                    if rate > 0:
                        outlet_floor = max(_temperature_c(source.minimum_outlet_temperature, "minimum source outlet temperature"), hot_floor)
                        gross_capacity = rate * max(0.0, tin - outlet_floor)
                        if cap is not None:
                            gross_capacity = min(gross_capacity, thermal_cap_remaining[source.source_id])
                        recoverable = effectiveness * gross_capacity
                    else:
                        recoverable = direct_remaining[source.source_id]
                        outlet_floor = None
                    delivered = min(remaining_load, recoverable)
                    if delivered <= 0:
                        continue
                    if rate > 0:
                        source_heat_used = delivered / effectiveness
                        if source.source_id in thermal_cap_remaining:
                            thermal_cap_remaining[source.source_id] = max(0.0, thermal_cap_remaining[source.source_id] - source_heat_used)
                        source_outlet = tin - source_heat_used / rate
                        if source_outlet + 1e-9 < outlet_floor:
                            raise AssertionError("source outlet crossed its minimum approach temperature")
                        source_temperatures[source.source_id] = source_outlet
                    else:
                        source_outlet = None
                        direct_remaining[source.source_id] -= delivered
                    energy = delivered * duration
                    pair = pair_totals.setdefault((source.source_id, load.load_id),
                        {"energy_kwh": 0.0, "peak_power_kw": 0.0, "matched_hours": 0.0,
                         "minimum_source_outlet_c": float("inf")})
                    pair["energy_kwh"] += energy
                    pair["peak_power_kw"] = max(pair["peak_power_kw"], delivered)
                    pair["matched_hours"] += duration
                    if source_outlet is not None:
                        pair["minimum_source_outlet_c"] = min(pair["minimum_source_outlet_c"], source_outlet)
                    total_energy += energy
                    segment_power += delivered
                    remaining_load -= delivered
            peak_power = max(peak_power, segment_power)

        source_map = {s.source_id: s for s in sources}
        matches = []
        for (source_id, load_id), values in sorted(pair_totals.items()):
            matches.append({"source_id": source_id, "load_id": load_id,
                "peak_recoverable_power_kw": values["peak_power_kw"],
                "recovered_energy_kwh": values["energy_kwh"],
                "matched_hours": values["matched_hours"],
                "minimum_source_outlet_temperature_c": (values["minimum_source_outlet_c"]
                    if math.isfinite(values["minimum_source_outlet_c"]) else None),
                "provenance_label": source_map[source_id].provenance_label,
                "quantity_status": "CALCULATED_FROM_SCENARIO_INPUTS"})
        return {
            "scenario_name": scenario_name, "horizon_hours": horizon_hours,
            "total_recoverable_power_kw_peak": peak_power,
            "total_recovered_energy_kwh": total_energy,
            "source_load_matches": matches, "compatibility_matrix": matrix,
            "unmatched_or_rejected_pairs": [pair for pair in matrix if pair["status"] != "COMPATIBLE"],
            "provenance_labels": sorted({s.provenance_label for s in sources} | {l.provenance_label for l in loads}),
            "double_counting_policy": "Within each time segment, load demand is allocated once and flow/Cp source temperature is depleted before its remaining heat can be allocated to another load. Standalone compatibility capacities are non-additive.",
            "temperature_method": "Source inlet must exceed required load temperature plus minimum approach. Flow/Cp sources stop cooling at max(declared minimum outlet, load temperature + approach).",
        }


def model_dict(model: HeatSource | HeatLoad) -> dict[str, Any]:
    return asdict(model)
