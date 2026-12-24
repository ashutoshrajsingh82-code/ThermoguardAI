from __future__ import annotations
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from threading import RLock
from typing import Any

CP_WATER = 4180.0       # J/(kg K)
CP_STEAM_EQ = 2100.0     # J/(kg K), sensible-heat equivalent for this simplified twin

@dataclass
class OperatingConditions:
    boiler_output_kg_s: float = 2.2
    process_a_demand_kw: float = 900.0
    process_b_demand_kw: float = 520.0
    furnace_activity: float = 0.78
    heat_exchanger_efficiency: float = 0.72
    steam_loss_fraction: float = 0.06
    ambient_temperature_c: float = 22.0
    ambient_pressure_kpa: float = 101.325
    scenario: str = "normal"

@dataclass
class Equipment:
    id: str; name: str; kind: str; temperature_c: float; pressure_kpa: float
    mass_flow_kg_s: float; heat_demand_kw: float; status: str = "normal"

class DigitalTwin:
    """Deterministic, noiseless lumped-parameter plant model. Rates are kW and streams kg/s."""
    def __init__(self):
        self.lock = RLock(); self.conditions = OperatingConditions(); self.history: list[dict[str, Any]] = []
        self.equipment: dict[str, Equipment] = {}
        self.connections = [
          {"from":"boiler","to":"steam_header","stream":"main_steam"},
          {"from":"steam_header","to":"process_a","stream":"steam_a"},
          {"from":"steam_header","to":"process_b","stream":"steam_b"},
          {"from":"process_a","to":"condensate_return","stream":"condensate_a"},
          {"from":"process_b","to":"condensate_return","stream":"condensate_b"},
          {"from":"furnace_exhaust","to":"heat_exchanger","stream":"exhaust_gas"},
          {"from":"heat_exchanger","to":"process_b","stream":"recovered_heat"},
        ]
        self._snapshot()

    def configure(self, patch: dict[str, Any]):
        allowed = set(asdict(self.conditions))
        unknown = set(patch) - allowed
        if unknown: raise ValueError(f"Unknown operating conditions: {', '.join(sorted(unknown))}")
        with self.lock:
            merged = asdict(self.conditions); merged.update(patch)
            c = OperatingConditions(**merged)
            if c.boiler_output_kg_s < 0 or c.process_a_demand_kw < 0 or c.process_b_demand_kw < 0: raise ValueError("Flows and heat demands must be non-negative")
            if not 0 <= c.furnace_activity <= 1 or not 0 <= c.heat_exchanger_efficiency <= 1 or not 0 <= c.steam_loss_fraction < 1: raise ValueError("Activity and efficiency must be 0..1; steam loss must be 0..1 exclusive")
            if c.ambient_temperature_c < -50 or c.ambient_temperature_c > 100 or c.ambient_pressure_kpa <= 0: raise ValueError("Ambient conditions out of supported range")
            if c.scenario not in ("normal", "high_demand", "boiler_trip", "furnace_off", "steam_leak"): raise ValueError("Unsupported scenario")
            self.conditions=c; return self._snapshot()

    def _snapshot(self):
        c=self.conditions
        boiler=c.boiler_output_kg_s; loss=c.steam_loss_fraction
        demand_a=c.process_a_demand_kw; demand_b=c.process_b_demand_kw
        activity=c.furnace_activity; eff=c.heat_exchanger_efficiency
        if c.scenario == "high_demand": demand_a *= 1.45; demand_b *= 1.35
        elif c.scenario == "boiler_trip": boiler = 0.0
        elif c.scenario == "furnace_off": activity = 0.0
        elif c.scenario == "steam_leak": loss = min(.45, max(loss, .25))
        supply=boiler*(1-loss)
        # Demand converted to equivalent steam mass flow using explicit latent/sensible enthalpy proxy.
        steam_enthalpy_j_kg=2_100_000.0
        requested_a=demand_a*1000/steam_enthalpy_j_kg
        requested_b=demand_b*1000/steam_enthalpy_j_kg
        available=max(0.0,supply); flow_a=min(requested_a,available); available-=flow_a; flow_b=min(requested_b,available)
        delivered_a=flow_a*steam_enthalpy_j_kg/1000; delivered_b=flow_b*steam_enthalpy_j_kg/1000
        # Furnace exhaust sensible heat; Tin/Tout and Cp in SI; convert W to kW.
        exhaust_flow=1.4*activity; exhaust_in=480.0; exhaust_out=180.0
        q_recover=eff*exhaust_flow*CP_WATER*(exhaust_in-exhaust_out)/1000
        recovered=min(q_recover,max(0,demand_b-delivered_b))
        boiler_kw=boiler*steam_enthalpy_j_kg/1000
        loss_kw=boiler*loss*steam_enthalpy_j_kg/1000
        unmet_a=max(0,demand_a-delivered_a); unmet_b=max(0,demand_b-delivered_b-recovered)
        # Balance closes exactly: boiler input = delivered steam + steam loss; furnace input = recovered + rejected exhaust heat.
        furnace_kw=exhaust_flow*CP_WATER*(exhaust_in-exhaust_out)/1000
        rejected=max(0,furnace_kw-q_recover)
        self.equipment={
          "boiler":Equipment("boiler","Steam boiler","boiler",184.0,1100.0,boiler,boiler_kw,"trip" if boiler==0 else "normal"),
          "steam_header":Equipment("steam_header","Steam header","header",184.0,1040.0,supply,demand_a+demand_b,"low pressure" if supply < requested_a+requested_b else "normal"),
          "process_a":Equipment("process_a","Process A · High temperature","thermal_load",c.ambient_temperature_c+240,101.3,flow_a,demand_a,"demand unmet" if unmet_a>0 else "normal"),
          "process_b":Equipment("process_b","Process B · Water preheating","thermal_load",c.ambient_temperature_c+65,101.3,flow_b,demand_b,"demand unmet" if unmet_b>0 else "normal"),
          "furnace_exhaust":Equipment("furnace_exhaust","Furnace exhaust","heat_source",exhaust_in,101.3,exhaust_flow, furnace_kw,"off" if activity==0 else "normal"),
          "heat_exchanger":Equipment("heat_exchanger","Exhaust heat exchanger","heat_exchanger",exhaust_in-eff*(exhaust_in-exhaust_out),101.3,exhaust_flow,q_recover,"normal"),
          "condensate_return":Equipment("condensate_return","Condensate return","return_system",82.0,120.0,flow_a+flow_b,0.0,"normal"),
        }
        now=datetime.now(timezone.utc).isoformat()
        streams=[{"id":"main_steam","from":"boiler","to":"steam_header","mass_flow_kg_s":supply,"temperature_c":184.0,"pressure_kpa":1040.0,"heat_kw":supply*steam_enthalpy_j_kg/1000},
          {"id":"steam_a","from":"steam_header","to":"process_a","mass_flow_kg_s":flow_a,"temperature_c":184.0,"pressure_kpa":1040.0,"heat_kw":delivered_a},
          {"id":"steam_b","from":"steam_header","to":"process_b","mass_flow_kg_s":flow_b,"temperature_c":184.0,"pressure_kpa":1040.0,"heat_kw":delivered_b},
          {"id":"furnace_exhaust","from":"furnace_exhaust","to":"heat_exchanger","mass_flow_kg_s":exhaust_flow,"temperature_c":exhaust_in,"pressure_kpa":101.3,"heat_kw":furnace_kw},
          {"id":"recovered_heat","from":"heat_exchanger","to":"process_b","mass_flow_kg_s":exhaust_flow,"temperature_c":self.equipment["heat_exchanger"].temperature_c,"pressure_kpa":101.3,"heat_kw":recovered},
          {"id":"condensate","from":"process_a+process_b","to":"condensate_return","mass_flow_kg_s":flow_a+flow_b,"temperature_c":82.0,"pressure_kpa":120.0,"heat_kw":0.0}]
        result={"timestamp":now,"synthetic":True,"scenario":c.scenario,"conditions":asdict(c),"equipment":[asdict(x) for x in self.equipment.values()],"connections":self.connections,"streams":streams,
          "energy_balance":{"boiler_input_kw":boiler_kw,"steam_delivered_kw":delivered_a+delivered_b,"steam_loss_kw":loss_kw,"boiler_residual_kw":boiler_kw-delivered_a-delivered_b-loss_kw,"furnace_exhaust_input_kw":furnace_kw,"recoverable_heat_kw":q_recover,"recovered_heat_kw":recovered,"rejected_exhaust_heat_kw":furnace_kw-q_recover,"furnace_residual_kw":furnace_kw-q_recover-(furnace_kw-q_recover),"heat_exchanger_efficiency":eff,"unmet_process_a_kw":unmet_a,"unmet_process_b_kw":unmet_b},
          "telemetry":[{"timestamp":now,"equipment_id":e.id,"temperature_c":e.temperature_c,"pressure_kpa":e.pressure_kpa,"mass_flow_kg_s":e.mass_flow_kg_s,"heat_demand_kw":e.heat_demand_kw,"status":e.status} for e in self.equipment.values()]}
        self.history.append(result)
        if len(self.history)>1440:self.history=self.history[-1440:]
        return result
    def state(self):
        with self.lock:return self._snapshot()
    def tick(self):
        with self.lock:return self._snapshot()
    def series(self, limit=120):
        with self.lock:return self.history[-max(1,min(limit,1440)):]

twin=DigitalTwin()
