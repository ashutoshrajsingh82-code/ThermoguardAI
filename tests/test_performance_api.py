import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from fastapi.testclient import TestClient
from backend.app.main import app


class PerformanceApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_historical_endpoint_returns_phase16_values_with_historical_label(self):
        response = self.client.get("/api/v1/performance/benchmarks")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["provenance_label"], "HISTORICAL_PHASE16_BENCHMARK")
        data = body["data"]
        series = {item["id"]: item for item in data["api_latency"]}
        self.assertEqual((series["uci_series_tail_api"]["before"], series["uci_series_tail_api"]["after"]), (318.40, 7.28))
        self.assertEqual((series["uci_series_tail_adapter"]["before"], series["uci_series_tail_adapter"]["after"]), (254.33, 2.75))
        self.assertEqual(data["dashboard_loading"]["initial_api_requests"], {"before": 24, "after": 8})
        self.assertEqual(data["api_latency"][0]["sample_count"], 4)
        self.assertEqual(data["dashboard_loading"]["sample_count_status"], "NOT_RECORDED_IN_PHASE16_REPORT")
        self.assertEqual(data["cold_inference"]["status"], "HISTORICAL_MEASUREMENT_NO_COMPARABLE_BASELINE")

    def test_runtime_endpoint_reports_live_cache_counters_and_unavailable_metrics_separately(self):
        response = self.client.get("/api/v1/performance/runtime")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["provenance_label"], "LIVE_RUNTIME")
        self.assertEqual(body["data"]["model_cache"]["capacity"], 2)
        self.assertIn(body["data"]["model_cache"]["status"], {"AVAILABLE", "UNAVAILABLE"})
        self.assertEqual(body["data"]["api_latency"]["status"], "UNAVAILABLE")
        self.assertIsNone(body["data"]["api_latency"]["value"])
        self.assertEqual(body["data"]["api_latency"]["sample_count"], 0)
        self.assertEqual(body["data"]["process_memory"]["status"], "UNAVAILABLE")
        self.assertIsNone(body["data"]["process_memory"]["value"])
        self.assertTrue(body["data"]["collected_at_utc"])
        self.assertIn("label", body["data"]["environment"])
        self.assertEqual(body["data"]["model_cache"]["sample_count"], 1)
        self.assertNotIn("D:\\", response.text)

    def test_runtime_inspection_does_not_load_model_artifacts(self):
        with patch("app.modules.model_development.pipeline.joblib.load", side_effect=AssertionError("must not load a model")):
            response = self.client.get("/api/v1/performance/runtime")
        self.assertEqual(response.status_code, 200)


if __name__ == "__main__":
    unittest.main()
