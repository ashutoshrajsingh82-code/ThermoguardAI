"""Conservative mass-balance interface; no dataset currently satisfies its inputs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable


REQUIRED_MASS_BALANCE_INPUTS = [
    "one verified steam mass-flow inlet to a declared control volume",
    "all verified outlet/use mass flows crossing the same control volume",
    "each flow in kg/s with verified sensor-to-variable mapping",
    "aligned timestamps and a source-supported time interval",
    "documented complete-boundary and steady-state/inventory-change assumption",
]


@dataclass(frozen=True)
class BoundaryFlow:
    name: str
    direction: str  # "in" or "out"
    value: float
    unit: str
    verified_mapping: bool
    timestamp: str
    boundary_id: str


def assess_steam_loss(
    flows: Iterable[BoundaryFlow] | None,
    *,
    boundary_complete: bool = False,
    steady_state: bool = False,
    assumptions: list[str] | None = None,
) -> dict[str, Any]:
    """Return residual kg/s only if all flow and control-volume preconditions hold.

    The residual is explicitly unaccounted mass flow, not a confirmed steam leak.
    """
    data = list(flows or [])
    reasons = []
    if len(data) < 2:
        reasons.append("At least one inlet and one outlet flow are required.")
    if not boundary_complete:
        reasons.append("Completeness of all control-volume boundary flows is not established.")
    if not steady_state:
        reasons.append("Steady state or a measured inventory-change term is required.")
    if data and any(not flow.verified_mapping for flow in data):
        reasons.append("One or more flow variables lack a verified sensor-to-variable mapping.")
    if data and any(flow.unit != "kg/s" for flow in data):
        reasons.append("All flows must have verified kg/s units; no conversion is attempted.")
    if data and len({flow.boundary_id for flow in data}) != 1:
        reasons.append("Flows do not share the same declared system boundary.")
    if data and len({flow.timestamp for flow in data}) != 1:
        reasons.append("Flow timestamps are not aligned.")
    if data and any(flow.direction not in ("in", "out") for flow in data):
        reasons.append("Flow direction must be specified as 'in' or 'out'.")
    if data and any(flow.value < 0 for flow in data):
        reasons.append("Flow values must be non-negative magnitudes with direction recorded separately.")
    if reasons:
        return {"status": "INSUFFICIENT_DATA", "unaccounted_mass_flow_kg_s": None,
                "confirmed_steam_loss": False, "reasons": reasons,
                "required_inputs": REQUIRED_MASS_BALANCE_INPUTS,
                "assumptions": assumptions or [],
                "interpretation": "No physical loss estimate is produced."}
    residual = sum(flow.value for flow in data if flow.direction == "in") - sum(
        flow.value for flow in data if flow.direction == "out")
    return {"status": "RESIDUAL_ESTIMATED", "unaccounted_mass_flow_kg_s": residual,
            "confirmed_steam_loss": False, "reasons": [],
            "required_inputs": REQUIRED_MASS_BALANCE_INPUTS,
            "assumptions": assumptions or [],
            "interpretation": "Mass-balance residual only; not evidence of a steam leak without independent validation."}


def dataset_mass_balance_status(dataset_id: str, available_mappings: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Describe why the locally audited datasets cannot currently support a balance."""
    mappings = available_mappings or []
    return {
        "dataset_id": dataset_id,
        "status": "INSUFFICIENT_DATA",
        "unaccounted_mass_flow_kg_s": None,
        "confirmed_steam_loss": False,
        "verified_boundary_flows": [m for m in mappings if m.get("verified_mapping") and m.get("unit") == "kg/s"],
        "reasons": [
            "No verified mapping from the available boiler tag columns to inlet, outlet/use, or condensate mass-flow measurements.",
            "The boiler sensor-tag units are not documented/verified.",
            "A complete shared mass-balance boundary and aligned measurements are unavailable.",
        ],
        "required_inputs": REQUIRED_MASS_BALANCE_INPUTS,
    }
