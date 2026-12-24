import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from fastapi.testclient import TestClient
from backend.app.main import app


class ModelDevelopmentApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_model_status_excludes_simulated_benchmark_metrics(self):
        response = self.client.get("/api/v1/models/status")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        models = {row["model_id"]: row for row in body["capability_matrix"]["models"]}
        self.assertEqual(models["openml_steam_output_flow_1step"]["status"], "TRAINED")
        self.assertEqual(models["uci_electricity_usage_1step"]["status"], "TRAINED")
        self.assertNotIn("lbnl_simulated_fault_classifier", models)
        self.assertNotIn("metrics_by_partition", body)
        self.assertIn("lbnl_xgboost_fault_classifier", body["excluded_benchmark_model_ids"])

    def test_source_forecast_inference_uses_actual_trained_model(self):
        response = self.client.get("/api/v1/models/forecast/openml_steam_output_flow_1step/next")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "MODEL_PREDICTION_AVAILABLE")
        self.assertEqual(body["unit"], "ton/h (source notation; ton basis unspecified)")
        self.assertEqual(body["provenance_label"], "REAL_MEASURED")
        self.assertIn("not live monitoring", " ".join(body["limitations"]))

    def test_source_forecasts_reject_horizons_not_supported_by_one_step_model(self):
        openml = self.client.get("/api/v1/models/forecast/openml_steam_output_flow_1step/next?horizon_minutes=15")
        self.assertEqual(openml.status_code, 422)
        self.assertEqual(openml.json()["detail"]["code"], "unsupported_horizon")
        self.assertEqual(openml.json()["detail"]["supported_horizon_minutes"], 1)
        uci = self.client.get("/api/v1/models/forecast/uci_electricity_usage_1step/next?horizon_minutes=15")
        self.assertEqual(uci.status_code, 200)
        self.assertEqual(uci.json()["sampling_interval_seconds"], 900)
        invalid = self.client.get("/api/v1/models/forecast/uci_electricity_usage_1step/next?horizon_minutes=60")
        self.assertEqual(invalid.status_code, 422)

    def test_source_evaluation_reports_target_split_units_and_provenance(self):
        for model_id, expected_unit in (("openml_steam_output_flow_1step", "ton/h (source notation; ton basis unspecified)"),
                                        ("uci_electricity_usage_1step", "kWh")):
            response = self.client.get(f"/api/v1/models/forecast/{model_id}/evaluation?limit=2")
            self.assertEqual(response.status_code, 200)
            body = response.json()
            self.assertEqual(body["unit"], expected_unit)
            self.assertEqual(body["provenance_label"], "REAL_MEASURED")
            self.assertEqual(len(body["historical_test_predictions"]), 2)
            self.assertIn("random_forest", body["test_metrics"])
            self.assertIn("actual", body["historical_test_predictions"][0])

    def test_forecast_evaluation_exposes_a_bounded_tail_of_test_predictions(self):
        response = self.client.get("/api/v1/models/forecast/openml_steam_output_flow_1step/evaluation?limit=8")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["provenance_label"], "REAL_MEASURED")
        self.assertEqual(len(body["historical_test_predictions"]), 8)
        self.assertIn("persistence", body["test_metrics"])
        self.assertEqual(self.client.get("/api/v1/models/forecast/unknown/evaluation").status_code, 404)

    def test_optimisation_what_if_is_blocked_without_measured_inputs(self):
        response = self.client.post("/api/v1/optimisation/what-if", json={
            "source_availability_fraction": 0.5, "exchanger_efficiency_fraction": 0.6,
            "demand_multiplier": 1.1, "recovery_enabled": True,
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "INSUFFICIENT_REAL_DATA")
        self.assertFalse(response.json()["data"]["calculation_performed"])
        rejected = self.client.post("/api/v1/optimisation/what-if", json={"source_availability_fraction": 2})
        self.assertEqual(rejected.status_code, 422)

    def test_unknown_model_and_invalid_benchmark_features_are_rejected(self):
        self.assertEqual(self.client.get("/api/v1/models/forecast/missing/next").status_code, 404)
        response = self.client.post("/api/v1/models/anomaly/lbnl-boiler", json={"values": {"wrong": 1}})
        self.assertEqual(response.status_code, 422)

    def test_simulated_benchmark_inference_is_blocked(self):
        values = {"BOI_SW_TEMP_1": 124.927963257, "BOI_FLOW_1": 364.566101074,
                  "BOI_GAS_CSUM_1": 1726.88233005, "HWL_SW_TEMP": 124.921813965,
                  "HWL_DP": 336.04746384684813, "SEC_POW": 501.202392225}
        response = self.client.post("/api/v1/models/anomaly/lbnl-boiler", json={"values": values})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "INSUFFICIENT_REAL_DATA")
        self.assertIsNone(response.json()["prediction"])


if __name__ == "__main__":
    unittest.main()
