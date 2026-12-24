"""Deterministic LP transportation solver for thermal allocation.

The LP is solved with a successive-shortest-augmenting-path min-cost-flow
algorithm implemented with the Python standard library. Variables are kW in
each schedule interval; reports integrate them to kWh.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class HeatSource:
    source_id: str
    available_power_kw: float
    temperature_c: float
    schedule: tuple[tuple[float, float], ...] | None
    available: bool = True


@dataclass(frozen=True)
class HeatLoad:
    load_id: str
    demand_kw: float
    required_temperature_c: float
    schedule: tuple[tuple[float, float], ...] | None


@dataclass(frozen=True)
class HeatEdge:
    source_id: str
    load_id: str
    recoverable_power_kw: float
    minimum_approach_k: float


def _nonnegative(value: float, name: str) -> None:
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be finite and nonnegative")


class _Arc:
    __slots__ = ("to", "rev", "cap", "cost", "initial_cap", "label")

    def __init__(self, to: int, rev: int, cap: float, cost: float, label: str | None = None):
        self.to, self.rev, self.cap, self.cost, self.initial_cap, self.label = to, rev, cap, cost, cap, label


def _add_arc(graph: list[list[_Arc]], left: int, right: int, cap: float, cost: float, label: str | None = None) -> _Arc:
    forward = _Arc(right, len(graph[right]), cap, cost, label)
    backward = _Arc(left, len(graph[left]), 0.0, -cost)
    graph[left].append(forward)
    graph[right].append(backward)
    return forward


def _min_cost_flow(graph: list[list[_Arc]], source: int, sink: int, wanted: float) -> tuple[float, float]:
    """Successive shortest paths with Bellman-Ford for negative reverse/cost arcs."""
    flow = cost_total = 0.0
    n = len(graph)
    eps = 1e-10
    while flow + eps < wanted:
        distances = [math.inf] * n
        previous: list[tuple[int, int] | None] = [None] * n
        distances[source] = 0.0
        # Residual network may contain negative costs; Bellman-Ford keeps this
        # dependency-free and deterministic for the small plant allocation graph.
        for _ in range(n - 1):
            updated = False
            for u, arcs in enumerate(graph):
                if not math.isfinite(distances[u]):
                    continue
                for ai, arc in enumerate(arcs):
                    if arc.cap > eps and distances[arc.to] > distances[u] + arc.cost + eps:
                        distances[arc.to] = distances[u] + arc.cost
                        previous[arc.to] = (u, ai)
                        updated = True
            if not updated:
                break
        if previous[sink] is None:
            break
        amount = wanted - flow
        node = sink
        while node != source:
            u, ai = previous[node]  # type: ignore[misc]
            amount = min(amount, graph[u][ai].cap)
            node = u
        node = sink
        while node != source:
            u, ai = previous[node]  # type: ignore[misc]
            arc = graph[u][ai]
            arc.cap -= amount
            graph[node][arc.rev].cap += amount
            node = u
        flow += amount
        cost_total += amount * distances[sink]
    return flow, cost_total


class LinearThermalOptimizer:
    """Solve time-segmented heat allocation LPs via min-cost flow."""

    def __init__(self, *, external_energy_cost: float = 1.0,
                 unused_heat_penalty: float = 0.0, unmet_demand_penalty: float = 1_000_000.0):
        for value, name in ((external_energy_cost, "external_energy_cost"),
                            (unused_heat_penalty, "unused_heat_penalty"),
                            (unmet_demand_penalty, "unmet_demand_penalty")):
            _nonnegative(value, name)
        if unmet_demand_penalty <= external_energy_cost:
            raise ValueError("unmet-demand penalty must exceed external supply cost")
        self.external_cost = external_energy_cost
        self.unused_penalty = unused_heat_penalty
        self.unmet_penalty = unmet_demand_penalty

    @staticmethod
    def _is_active(schedule: tuple[tuple[float, float], ...] | None, point: float) -> bool:
        return schedule is not None and any(start <= point < end for start, end in schedule)

    def optimize(self, sources: list[HeatSource], loads: list[HeatLoad], edges: list[HeatEdge], *,
                 horizon_hours: float, external_supply_capacity_kw: float,
                 recovery_enabled: bool = True, allow_unmet: bool = False,
                 scenario_name: str = "scenario", provenance_label: str = "DIGITAL_TWIN_SYNTHETIC") -> dict:
        if not math.isfinite(horizon_hours) or horizon_hours <= 0:
            raise ValueError("horizon_hours must be positive and finite")
        _nonnegative(external_supply_capacity_kw, "external_supply_capacity_kw")
        if len({s.source_id for s in sources}) != len(sources) or len({l.load_id for l in loads}) != len(loads):
            raise ValueError("source and load identifiers must be unique")
        source_map, load_map = {s.source_id: s for s in sources}, {l.load_id: l for l in loads}
        for source in sources:
            _nonnegative(source.available_power_kw, "source available power")
            if not math.isfinite(source.temperature_c):
                raise ValueError("source temperature must be finite degC")
            if source.schedule is None:
                return self._blocked(scenario_name, "INSUFFICIENT_INPUTS", "Source operating schedule is unavailable.")
        for load in loads:
            _nonnegative(load.demand_kw, "load demand")
            if not math.isfinite(load.required_temperature_c):
                raise ValueError("load target temperature must be finite degC")
            if load.schedule is None:
                return self._blocked(scenario_name, "INSUFFICIENT_INPUTS", "Load operating schedule is unavailable.")
        for edge in edges:
            _nonnegative(edge.recoverable_power_kw, "edge recoverable power")
            _nonnegative(edge.minimum_approach_k, "minimum approach")
            if edge.source_id not in source_map or edge.load_id not in load_map:
                raise ValueError("edge references an unknown source or load")

        boundaries = {0.0, horizon_hours}
        for schedule in [s.schedule for s in sources] + [l.schedule for l in loads]:
            assert schedule is not None
            for start, end in schedule:
                if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end):
                    raise ValueError("schedule intervals must be finite and positive")
                if start < horizon_hours:
                    boundaries.add(start)
                if end < horizon_hours:
                    boundaries.add(end)
        points = sorted(boundaries)
        allocations: dict[tuple[str, str], float] = {}
        externals: dict[str, float] = {}
        unmet: dict[str, float] = {}
        unused: dict[str, float] = {s.source_id: 0.0 for s in sources}
        schedule_rows = []
        deficits = []
        total_external_energy = total_unused_energy = total_unmet_energy = total_heat_energy = 0.0
        for start, end in zip(points, points[1:]):
            if start >= horizon_hours or end <= start:
                continue
            end = min(end, horizon_hours)
            duration, midpoint = end - start, (start + end) / 2
            active_sources = [s for s in sources if s.available and self._is_active(s.schedule, midpoint)]
            active_loads = [l for l in loads if self._is_active(l.schedule, midpoint)]
            if not active_loads:
                for s in active_sources:
                    unused[s.source_id] += s.available_power_kw * duration
                continue
            # Graph: super-source -> recoverable/external/unmet supplies -> loads -> sink.
            source_node = 0
            ss_nodes = {s.source_id: i + 1 for i, s in enumerate(active_sources)}
            ext_node = len(ss_nodes) + 1
            unmet_node = ext_node + 1
            load_offset = unmet_node + 1
            load_nodes = {load.load_id: load_offset + i for i, load in enumerate(active_loads)}
            sink = load_offset + len(load_nodes)
            graph: list[list[_Arc]] = [[] for _ in range(sink + 1)]
            edge_arcs: list[tuple[HeatEdge, _Arc]] = []
            available_caps = {s.source_id: s.available_power_kw for s in active_sources}
            if not recovery_enabled:
                available_caps = {k: 0.0 for k in available_caps}
            for s in active_sources:
                _add_arc(graph, source_node, ss_nodes[s.source_id], available_caps[s.source_id], 0.0)
            _add_arc(graph, source_node, ext_node, external_supply_capacity_kw, self.external_cost)
            total_demand = sum(l.demand_kw for l in active_loads)
            if allow_unmet:
                _add_arc(graph, source_node, unmet_node, total_demand, self.unmet_penalty)
            for edge in edges:
                source, load = source_map[edge.source_id], load_map[edge.load_id]
                if source not in active_sources or load not in active_loads:
                    continue
                if not recovery_enabled or source.temperature_c + 1e-12 < load.required_temperature_c + edge.minimum_approach_k:
                    continue
                cap = min(edge.recoverable_power_kw, available_caps[source.source_id], load.demand_kw)
                # Using one unit of recoverable heat avoids its unused-heat penalty.
                arc = _add_arc(graph, ss_nodes[source.source_id], load_nodes[load.load_id], cap, -self.unused_penalty,
                               f"{source.source_id}->{load.load_id}")
                edge_arcs.append((edge, arc))
            for load in active_loads:
                _add_arc(graph, ext_node, load_nodes[load.load_id], load.demand_kw, 0.0)
                if allow_unmet:
                    _add_arc(graph, unmet_node, load_nodes[load.load_id], load.demand_kw, 0.0)
                _add_arc(graph, load_nodes[load.load_id], sink, load.demand_kw, 0.0)
            flow, _ = _min_cost_flow(graph, source_node, sink, total_demand)
            if flow + 1e-7 < total_demand:
                deficits.append({"start_hour": start, "end_hour": end,
                                 "required_kw": total_demand, "deliverable_kw": flow,
                                 "unmet_kw": total_demand - flow,
                                 "explanation": "Available compatible waste heat plus external supply capacity is below active load demand."})
                continue
            segment_allocations = {}
            segment_external = {}
            segment_unmet = {}
            for edge, arc in edge_arcs:
                used = arc.initial_cap - arc.cap
                if used > 1e-9:
                    key = (edge.source_id, edge.load_id)
                    allocations[key] = allocations.get(key, 0.0) + used * duration
                    segment_allocations[f"{edge.source_id}->{edge.load_id}"] = used
                    total_heat_energy += used * duration
            for load in active_loads:
                ext_arc = next(a for a in graph[ext_node] if a.to == load_nodes[load.load_id])
                ext_used = ext_arc.initial_cap - ext_arc.cap
                ext_energy = ext_used * duration
                if ext_energy > 1e-9:
                    externals[load.load_id] = externals.get(load.load_id, 0.0) + ext_energy
                    segment_external[load.load_id] = ext_used
                    total_external_energy += ext_energy
                if allow_unmet:
                    miss_arc = next(a for a in graph[unmet_node] if a.to == load_nodes[load.load_id])
                    miss_energy = (miss_arc.initial_cap - miss_arc.cap) * duration
                    if miss_energy > 1e-9:
                        unmet[load.load_id] = unmet.get(load.load_id, 0.0) + miss_energy
                        segment_unmet[load.load_id] = miss_energy / duration
                        total_unmet_energy += miss_energy
            segment_unused = {}
            allocated_power = {s.source_id: sum(v for key, v in segment_allocations.items() if key.startswith(s.source_id + "->")) for s in active_sources}
            for s in active_sources:
                left_kw = max(0.0, s.available_power_kw - allocated_power[s.source_id])
                unused[s.source_id] += left_kw * duration
                segment_unused[s.source_id] = left_kw
                total_unused_energy += left_kw * duration
            schedule_rows.append({"start_hour": start, "end_hour": end, "duration_hours": duration,
                                  "waste_heat_allocation_kw": segment_allocations,
                                  "external_supply_kw_by_load": segment_external,
                                  "unmet_demand_kw_by_load": segment_unmet,
                                  "unused_recoverable_kw_by_source": segment_unused})

        infeasible = bool(deficits)
        unmet_kw_equiv = sum(unmet.values()) / horizon_hours
        objective_components = {
            "external_energy": self.external_cost * total_external_energy,
            "unused_recoverable_heat": self.unused_penalty * total_unused_energy,
            "unmet_demand": self.unmet_penalty * total_unmet_energy,
        }
        objective_value = sum(objective_components.values())
        allocated_kw = {s.source_id: allocations_for_source(allocations, s.source_id) / horizon_hours for s in sources}
        unused_kw = {k: v / horizon_hours for k, v in unused.items()}
        result = {
            "scenario_name": scenario_name,
            "solver": "ThermoGuard deterministic successive-shortest-augmenting-path min-cost-flow LP",
            "solver_status": "INFEASIBLE" if infeasible else "OPTIMAL",
            "status": "INFEASIBLE" if infeasible else "OPTIMAL",
            "provenance_label": provenance_label,
            "horizon_hours": horizon_hours,
            "allocation_schedule": schedule_rows,
            "waste_heat_allocation_energy_kwh": {f"{s}->{l}": e for (s, l), e in sorted(allocations.items())},
            "external_supply_energy_kwh_by_load": externals,
            "unused_recoverable_heat_energy_kwh_by_source": unused,
            "unmet_demand_energy_kwh_by_load": unmet,
            "average_power_kw": {"waste_heat_allocated": sum(allocations.values()) / horizon_hours,
                                 "external_supply": total_external_energy / horizon_hours,
                                 "unused_recoverable_heat": sum(unused.values()) / horizon_hours,
                                 "unmet_demand": unmet_kw_equiv},
            "source_capacity_kw": {s.source_id: s.available_power_kw if s.available else 0.0 for s in sources},
            "objective": {"value_weighted_kwh_equivalent": objective_value,
                          "coefficients": {"external_energy_per_kwh": self.external_cost,
                                           "unused_heat_penalty_per_kwh": self.unused_penalty,
                                           "unmet_demand_penalty_per_kwh": self.unmet_penalty},
                          "components_weighted_kwh_equivalent": objective_components},
            "unmet_demand_enabled": allow_unmet,
            "infeasibility_explanations": deficits,
            "constraint_validation": self.validate(sources, loads, edges, allocations, externals, unmet,
                                                    horizon_hours=horizon_hours, external_supply_capacity_kw=external_supply_capacity_kw,
                                                    recovery_enabled=recovery_enabled, infeasible=infeasible,
                                                    schedule_rows=schedule_rows),
        }
        return result

    @staticmethod
    def _blocked(name: str, status: str, reason: str) -> dict:
        return {"scenario_name": name, "solver": "not invoked", "solver_status": status, "status": status,
                "objective": None, "allocation_schedule": [], "infeasibility_explanations": [reason],
                "constraint_validation": {"valid": False, "violations": [reason]}}

    def validate(self, sources: list[HeatSource], loads: list[HeatLoad], edges: list[HeatEdge],
                 allocations_kwh: dict[tuple[str, str], float], external_kwh: dict[str, float],
                 unmet_kwh: dict[str, float], *, horizon_hours: float, external_supply_capacity_kw: float,
                 recovery_enabled: bool, infeasible: bool = False,
                 schedule_rows: list[dict] | None = None) -> dict:
        violations = []
        source_totals = {s.source_id: 0.0 for s in sources}
        load_totals = {l.load_id: external_kwh.get(l.load_id, 0.0) + unmet_kwh.get(l.load_id, 0.0) for l in loads}
        edge_map = {(e.source_id, e.load_id): e for e in edges}
        for (sid, lid), energy in allocations_kwh.items():
            if energy < -1e-9:
                violations.append(f"negative allocation for {sid}->{lid}")
            source_totals[sid] += energy
            load_totals[lid] += energy
            edge = edge_map.get((sid, lid))
            if edge is None or not recovery_enabled:
                violations.append(f"allocation uses unavailable edge {sid}->{lid}")
                continue
            source = next(s for s in sources if s.source_id == sid)
            load = next(l for l in loads if l.load_id == lid)
            if source.temperature_c + 1e-9 < load.required_temperature_c + edge.minimum_approach_k:
                violations.append(f"temperature/approach violated for {sid}->{lid}")
            if energy > edge.recoverable_power_kw * horizon_hours + 1e-6:
                violations.append(f"edge capacity exceeded for {sid}->{lid}")
        for source in sources:
            limit = (source.available_power_kw if source.available and recovery_enabled else 0.0) * horizon_hours
            if source_totals[source.source_id] > limit + 1e-6:
                violations.append(f"source capacity exceeded for {source.source_id}")
        external_total = sum(external_kwh.values())
        if external_total > external_supply_capacity_kw * horizon_hours + 1e-6:
            violations.append("external supply capacity exceeded")
        for load in loads:
            required = load.demand_kw * horizon_hours
            actual = load_totals[load.load_id]
            if not infeasible and abs(actual - required) > 1e-5:
                violations.append(f"load balance failed for {load.load_id}")
            if min(external_kwh.get(load.load_id, 0), unmet_kwh.get(load.load_id, 0)) < -1e-9:
                violations.append(f"negative supply for {load.load_id}")
        for row in schedule_rows or []:
            midpoint = (row["start_hour"] + row["end_hour"]) / 2
            source_power: dict[str, float] = {}
            load_power: dict[str, float] = {load.load_id: 0.0 for load in loads if self._is_active(load.schedule, midpoint)}
            for pair, power in row["waste_heat_allocation_kw"].items():
                sid, lid = pair.split("->", 1)
                if power < -1e-9:
                    violations.append(f"negative interval allocation for {pair}")
                source_power[sid] = source_power.get(sid, 0.0) + power
                load_power[lid] = load_power.get(lid, 0.0) + power
                source = next(item for item in sources if item.source_id == sid)
                load = next(item for item in loads if item.load_id == lid)
                edge = edge_map.get((sid, lid))
                if edge is None or power > edge.recoverable_power_kw + 1e-6:
                    violations.append(f"per-interval edge capacity exceeded for {pair}")
                elif source.temperature_c + 1e-9 < load.required_temperature_c + edge.minimum_approach_k:
                    violations.append(f"per-interval temperature/approach violated for {pair}")
                if not self._is_active(source.schedule, midpoint) or not source.available or not self._is_active(load.schedule, midpoint):
                    violations.append(f"schedule restriction violated for {sid}->{lid}")
            for lid, power in row["external_supply_kw_by_load"].items():
                load_power[lid] = load_power.get(lid, 0.0) + power
                if not self._is_active(next(item for item in loads if item.load_id == lid).schedule, midpoint):
                    violations.append(f"external schedule restriction violated for {lid}")
            for lid, power in row.get("unmet_demand_kw_by_load", {}).items():
                load_power[lid] = load_power.get(lid, 0.0) + power
            for sid, power in source_power.items():
                source = next(item for item in sources if item.source_id == sid)
                if power > (source.available_power_kw if source.available and recovery_enabled else 0.0) + 1e-6:
                    violations.append(f"per-interval source capacity exceeded for {sid}")
            if sum(row["external_supply_kw_by_load"].values()) > external_supply_capacity_kw + 1e-6:
                violations.append("per-interval external supply capacity exceeded")
            for load in loads:
                if self._is_active(load.schedule, midpoint) and not infeasible:
                    if abs(load_power.get(load.load_id, 0.0) - load.demand_kw) > 1e-5:
                        violations.append(f"per-interval load balance failed for {load.load_id}")
        return {"valid": not violations, "violations": violations,
                "checks": ["load balance", "source capacity/depletion", "source-load temperature and approach",
                           "edge compatibility/capacity", "external supply capacity", "nonnegative allocation"]}


def allocations_for_source(values: dict[tuple[str, str], float], source_id: str) -> float:
    return sum(value for (sid, _), value in values.items() if sid == source_id)
