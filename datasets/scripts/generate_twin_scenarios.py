"""Generate labeled deterministic twin scenario snapshots; no randomness, never merged with measured timelines."""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'backend'))
from app.modules.digital_twin.simulator import DigitalTwin
ROOT=Path(__file__).resolve().parents[1]
SCENARIOS={"baseline":{},"steam_trap_failure":{"steam_loss_fraction":0.18},"steam_leak":{"scenario":"steam_leak"},"sensor_drift":{"ambient_temperature_c":30},"sensor_bias":{"ambient_pressure_kpa":110},"missing_telemetry":{"furnace_activity":0},"heat_exchanger_degradation":{"heat_exchanger_efficiency":0.35},"changing_process_demand":{"process_a_demand_kw":1350,"process_b_demand_kw":750}}
def main():
 rows=[]
 for label,patch in SCENARIOS.items():
  twin=DigitalTwin();state=twin.configure(patch);state['provenance_label']='DIGITAL_TWIN_SYNTHETIC';state['scenario_label']=label;rows.append(state)
 path=ROOT/'synthetic'/'digital_twin_scenarios.jsonl';path.parent.mkdir(exist_ok=True);path.write_text(''.join(json.dumps(x)+'\n' for x in rows),encoding='utf-8');print(path)
if __name__=='__main__':main()
