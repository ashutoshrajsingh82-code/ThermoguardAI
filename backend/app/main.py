from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from app.core.config import settings
from app.core.logging import configure_logging
from app.db.session import engine
from app.modules.digital_twin.router import router as twin_router
from app.api.phase9 import router as phase9_router, system_overview
from app.api.data_integration import router as data_integration_router
from app.api.model_development import router as model_development_router
from app.api.performance import router as performance_router
import logging
configure_logging(settings.log_level); log=logging.getLogger("thermoguard.api")
app=FastAPI(title="ThermoGuard AI API",version="0.2.0",description="Industrial thermal energy intelligence API")
app.add_middleware(CORSMiddleware,allow_origins=[x.strip() for x in settings.cors_origins.split(",")],allow_origin_regex=r"^https?://(?:localhost|127\.0\.0\.1):517\d{0,2}$",allow_methods=["*"],allow_headers=["*"])
app.include_router(twin_router)
app.include_router(phase9_router)
app.include_router(data_integration_router)
app.include_router(model_development_router)
app.include_router(performance_router)
@app.middleware("http")
async def log_requests(request:Request,call_next):
 try:
  response=await call_next(request);log.info("request",extra={"method":request.method,"path":request.url.path,"status":response.status_code});return response
 except Exception:
  log.exception("unhandled request error");return JSONResponse(status_code=500,content={"error":{"code":"internal_error","message":"An unexpected error occurred"}})
@app.get("/api/v1/health",tags=["health"])
def health():
 if engine is None:
  return JSONResponse(status_code=503,content={"status":"degraded","database":"unavailable"})
 try:
  with engine.connect() as conn:conn.execute(text("SELECT 1"))
  return {"status":"ok","database":"ok","version":app.version}
 except Exception:
  log.exception("health check failed");return JSONResponse(status_code=503,content={"status":"degraded","database":"unavailable"})
@app.get("/api/v1/health/live",tags=["health"],summary="API process liveness (does not require PostgreSQL)")
def liveness():
 return {"status":"ok","api":"available","version":app.version}
@app.get("/api/v1/modules",tags=["platform"])
def modules():
 return {"modules":[
  {"id":"steamguard","status":"MEASURED_SOURCE_CANDIDATES_ONLY","operational_fault_validation":False,"contract":"/api/v1/steamguard/*"},
  {"id":"thermosync","status":"INSUFFICIENT_REAL_DATA","contract":"/api/v1/thermosync/*"},
  {"id":"forecasting","status":"SOURCE_SPECIFIC_MODELS_ONLY_PLANT_DEMAND_BLOCKED","contract":"/api/v1/forecasting/*"},
  {"id":"optimisation","status":"INSUFFICIENT_REAL_DATA","contract":"/api/v1/optimisation/*"},
  {"id":"digital-twin","status":"NO_VERIFIED_LIVE_TELEMETRY","contract":"/api/v1/digital-twin/*"},
  {"id":"copilot","status":"AUDIT_AND_MEASURED_SOURCE_RETRIEVAL_ONLY","contract":"/api/v1/copilot/*"},
 ]}
@app.get("/api/v1/dashboard",tags=["dashboard"])
def dashboard():return system_overview()
