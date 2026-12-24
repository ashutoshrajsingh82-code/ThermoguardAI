"""API contract, insufficient-data, and copilot grounding tests.

FastAPI is declared by backend/requirements.txt. Tests skip cleanly when that
optional backend dependency has not yet been installed into the test runtime.
"""
import importlib.util
import pathlib
import sys
import unittest
import tempfile
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

if importlib.util.find_spec("fastapi") is not None:
    from fastapi.testclient import TestClient
    from app.main import app as integrated_app
else:  # pragma: no cover - depends on environment setup
    TestClient = None
    integrated_app = None


@unittest.skipIf(TestClient is None, "FastAPI is not installed in this interpreter")
class Phase9ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(integrated_app)

    def test_overview_contains_no_synthetic_scenario_values(self):
        response = self.client.get("/api/v1/system/overview")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertFalse(data["real_time_monitoring"])
        self.assertEqual(data["status"], "INSUFFICIENT_REAL_DATA")
        self.assertFalse(data["data_available"])
        self.assertEqual(data["provenance"], "NONE")
        self.assertEqual(
           data["provenance_label"],
           "REAL_MEASURED_SOURCE_SERIES_ONLY",
        )
        self.assertNotIn("synthetic_scenario_kpis", data)
        self.assertIsNone(data["recoverable_waste_heat_kw"])

    def test_database_unavailable_is_reported_as_degraded_while_file_backed_overview_works(self):
        with patch("app.main.engine") as database_engine:
            database_engine.connect.side_effect = OSError("simulated database outage")
            health = self.client.get("/api/v1/health")
            overview = self.client.get("/api/v1/system/overview")
        self.assertEqual(health.status_code, 503)
        self.assertEqual(health.json(), {"status": "degraded", "database": "unavailable"})
        self.assertEqual(overview.status_code, 200)

    def test_vite_fallback_localhost_origin_is_allowed_by_cors(self):
        response = self.client.get("/api/v1/system/overview", headers={"Origin": "http://127.0.0.1:5174"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("access-control-allow-origin"), "http://127.0.0.1:5174")
        denied = self.client.get("/api/v1/system/overview", headers={"Origin": "https://example.invalid"})
        self.assertNotIn("access-control-allow-origin", denied.headers)

    def test_forecasting_returns_insufficient_target_with_no_predictions(self):
        response = self.client.get("/api/v1/forecasting?horizon_minutes=15")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "INSUFFICIENT_VERIFIED_TARGET")
        self.assertEqual(body["data"]["predictions"]["variants"]["xinan_uncompleted_data"]["predictions"], [])

    def test_query_validation_and_synthetic_allocation_block(self):
        self.assertEqual(self.client.get("/api/v1/forecasting?horizon_minutes=20").status_code, 422)
        self.assertEqual(self.client.get("/api/v1/steamguard/anomalies?variant=other").status_code, 422)
        unknown = self.client.get("/api/v1/optimisation/allocations/not-a-scenario")
        self.assertEqual(unknown.status_code, 200)
        self.assertEqual(unknown.json()["status"], "INSUFFICIENT_REAL_DATA")
        self.assertEqual(unknown.json()["data"]["allocation_schedule"], [])

    def test_candidate_reports_retain_limitation_and_schema(self):
        response = self.client.get("/api/v1/steamguard/anomalies?variant=completed&limit=2")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "CANDIDATES_ONLY")
        self.assertEqual(body["data"]["returned_count"], 2)
        self.assertIn("not confirmed", body["limitations"][0])
        self.assertTrue(body["data"]["events"])

    def test_digital_twin_operational_state_is_blocked_without_measured_connection(self):
        response = self.client.get("/api/v1/digital-twin/state")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "INSUFFICIENT_REAL_DATA")
        self.assertFalse(response.json()["data_available"])
        self.assertIsNone(response.json()["data"])

    def test_integrated_read_endpoints_return_typed_payloads(self):
        endpoints = [
            "/api/v1/thermosync/heat-sources", "/api/v1/thermosync/heat-loads",
            "/api/v1/thermosync/compatibility", "/api/v1/thermosync/recovery-potential",
            "/api/v1/steamguard/sensor-faults?variant=uncompleted&limit=3",
            "/api/v1/optimisation/scenarios", "/api/v1/optimisation/allocations/recovery_enabled",
            "/api/v1/data-quality",
        ]
        for endpoint in endpoints:
            with self.subTest(endpoint=endpoint):
                response = self.client.get(endpoint)
                self.assertEqual(response.status_code, 200, response.text[:200])
                self.assertIn("status", response.json())
                self.assertIn("data", response.json())

    def test_thermosync_and_optimisation_routes_do_not_return_scenario_values(self):
        endpoints = ["/api/v1/thermosync/heat-sources", "/api/v1/thermosync/heat-loads",
                     "/api/v1/thermosync/compatibility", "/api/v1/thermosync/recovery-potential",
                     "/api/v1/optimisation/scenarios"]
        for endpoint in endpoints:
            body = self.client.get(endpoint).json()
            self.assertEqual(body["status"], "INSUFFICIENT_REAL_DATA")
            self.assertEqual(body["provenance"], "NONE")
            self.assertFalse(body["data_available"])
            self.assertTrue(body["missing_requirements"])
        recovery = self.client.get("/api/v1/thermosync/recovery-potential").json()["data"]
        self.assertFalse(recovery["calculation_performed"])
        self.assertIsNone(recovery["recoverable_power_kw"])

    def test_lbnl_benchmark_endpoint_is_not_operational(self):
        body = self.client.get("/api/v1/steamguard/benchmark/lbnl").json()
        self.assertEqual(body["status"], "INSUFFICIENT_REAL_DATA")
        self.assertEqual(body["data"]["benchmark_results"], [])

    def test_copilot_is_grounded_on_report_values_and_candidates(self):
        response = self.client.post("/api/v1/copilot/ask", json={"question": "Explain anomaly candidates"})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertIn("candidate", body["answer"].lower())
        self.assertTrue(any("detection_summary" in source for source in body["sources"]))
        self.assertIn("not confirmed", body["answer"].lower())

    def test_copilot_does_not_run_synthetic_what_if(self):
        response = self.client.post("/api/v1/copilot/ask", json={
            "question": "Calculate an illustrative recovery case",
            "what_if": {"source_availability_fraction": 0.5, "exchanger_efficiency_fraction": 0.72,
                        "demand_multiplier": 1, "recovery_enabled": True},
        })
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["mode"], "INSUFFICIENT_REAL_DATA")
        self.assertIsNone(body["numerical_analysis"])
        self.assertTrue(body["missing_fields"])

    def test_copilot_rejects_out_of_range_what_if(self):
        response = self.client.post("/api/v1/copilot/ask", json={
            "question": "Run what if", "what_if": {"source_availability_fraction": 3}
        })
        self.assertEqual(response.status_code, 422)

    def test_missing_report_returns_meaningful_503(self):
        with tempfile.TemporaryDirectory() as empty_root, patch("app.api.phase9.PROJECT_ROOT", pathlib.Path(empty_root)):
            response = self.client.get("/api/v1/forecasting")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"]["code"], "report_unavailable")

    def test_openapi_documents_response_schema_and_read_only_routes(self):
        schema = self.client.get("/openapi.json").json()
        self.assertIn("/api/v1/thermosync/compatibility", schema["paths"])
        self.assertIn("get", schema["paths"]["/api/v1/system/overview"])
        self.assertNotIn("put", schema["paths"]["/api/v1/system/overview"])
        self.assertIn("ReportEnvelope", schema["components"]["schemas"])


if __name__ == "__main__":
    unittest.main()
