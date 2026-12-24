"""Direct route tests for environments where TestClient cannot open local sockets."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from fastapi import HTTPException
from app.api.model_development import forecast_evaluation, forecast_next, lbnl_anomaly, LbnlAnomalyRequest


class ForecastRouteDirectTests(unittest.TestCase):
    def test_real_openml_and_uci_one_step_inference(self):
        for model_id, expected_interval in (("openml_steam_output_flow_1step", 60),
                                            ("uci_electricity_usage_1step", 900)):
            result = forecast_next(model_id, expected_interval // 60)
            self.assertEqual(result["status"], "MODEL_PREDICTION_AVAILABLE")
            self.assertEqual(result["sampling_interval_seconds"], expected_interval)
            self.assertEqual(result["provenance_label"], "REAL_MEASURED")
            self.assertTrue(result["input_source_sha256"])
            self.assertNotEqual(result["origin_timestamp"], result["prediction_timestamp"])

    def test_unsupported_horizons_are_rejected(self):
        with self.assertRaises(HTTPException) as caught:
            forecast_next("openml_steam_output_flow_1step", 15)
        self.assertEqual(caught.exception.status_code, 422)
        self.assertEqual(caught.exception.detail["code"], "unsupported_horizon")
        with self.assertRaises(HTTPException) as unknown:
            forecast_next("made_up_model", None)
        self.assertEqual(unknown.exception.status_code, 404)

    def test_evaluation_uses_real_held_out_rows_with_target_metadata(self):
        for model_id, unit in (("openml_steam_output_flow_1step", "ton/h (source notation; ton basis unspecified)"),
                               ("uci_electricity_usage_1step", "kWh")):
            result = forecast_evaluation(model_id, 4)
            self.assertEqual(result["evaluation_split"], "chronological_test")
            self.assertEqual(result["unit"], unit)
            self.assertEqual(result["provenance_label"], "REAL_MEASURED")
            self.assertEqual(len(result["historical_test_predictions"]), 4)
            self.assertTrue(all("actual" in row and "prediction" in row for row in result["historical_test_predictions"]))

    def test_lbnl_classifier_is_blocked_from_operational_inference(self):
        values = {"BOI_SW_TEMP_1": 124.927963257, "BOI_FLOW_1": 364.566101074,
                  "BOI_GAS_CSUM_1": 1726.88233005, "HWL_SW_TEMP": 124.921813965,
                  "HWL_DP": 336.04746384684813, "SEC_POW": 501.202392225}
        result = lbnl_anomaly(LbnlAnomalyRequest(values=values))
        self.assertEqual(result["status"], "INSUFFICIENT_REAL_DATA")
        self.assertEqual(result["provenance"], "NONE")
        self.assertIsNone(result["prediction"])


if __name__ == "__main__":
    unittest.main()
