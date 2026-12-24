from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
router=APIRouter(prefix="/api/v1/digital-twin",tags=["digital-twin"])
class ConditionsPatch(BaseModel):
 model_config=ConfigDict(extra="forbid")
 boiler_output_kg_s:float|None=Field(None,ge=0)
 process_a_demand_kw:float|None=Field(None,ge=0)
 process_b_demand_kw:float|None=Field(None,ge=0)
 furnace_activity:float|None=Field(None,ge=0,le=1)
 heat_exchanger_efficiency:float|None=Field(None,ge=0,le=1)
 steam_loss_fraction:float|None=Field(None,ge=0,lt=1)
 ambient_temperature_c:float|None=Field(None,ge=-50,le=100)
 ambient_pressure_kpa:float|None=Field(None,gt=0)
 scenario:str|None=None
@router.get("")
def get_twin_state(): return insufficient_real_data()
@router.put("/conditions")
def update_conditions(patch:ConditionsPatch):
 del patch
 return insufficient_real_data("Simulator changes are disabled on the operational API.")
@router.post("/step")
def advance_simulation():return insufficient_real_data("Synthetic simulation ticks are disabled on the operational API.")
@router.get("/telemetry")
def get_telemetry(limit:int=Query(120,ge=1,le=1440)):
 del limit
 return insufficient_real_data("No verified live historian telemetry connection is available.")

def insufficient_real_data(message="No verified live historian connection or measured equipment state is available."):
 return {"status":"INSUFFICIENT_REAL_DATA","provenance":"NONE","data_available":False,
         "message":message,"missing_requirements":["authenticated read-only historian connection",
         "versioned equipment/tag mapping","timestamped measurements and quality flags"],"data":None}
