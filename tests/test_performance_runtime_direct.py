import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.modules.performance.service import build_benchmarks, build_runtime


class PerformanceRuntimeDirectTests(unittest.TestCase):
    def test_runtime_values_are_instrumented_or_explicitly_unavailable(self):
        result = build_runtime()
        self.assertEqual(result["provenance_label"], "LIVE_RUNTIME")
        self.assertTrue(result["collected_at_utc"])
        self.assertIn("label", result["environment"])
        for key in ("api_latency", "process_memory"):
            self.assertEqual(result[key]["status"], "UNAVAILABLE")
            self.assertIsNone(result[key]["value"])
            self.assertEqual(result[key]["sample_count"], 0)
        for key in ("model_cache", "series_parse_cache"):
            self.assertEqual(result[key]["status"], "AVAILABLE")
            self.assertEqual(result[key]["sample_count"], 1)

    def test_historical_values_remain_in_report_with_recorded_sample_counts(self):
        result = build_benchmarks()
        self.assertEqual(result["provenance_label"], "HISTORICAL_PHASE16_BENCHMARK")
        self.assertEqual(result["captured_at"], "2026-12-20")
        self.assertTrue(result["environment"]["backend"])
        self.assertEqual(result["api_latency"][0]["before"], 318.40)
        self.assertEqual(result["api_latency"][0]["after"], 7.28)
        self.assertEqual(result["api_latency"][0]["sample_count"], 4)
        self.assertIsNone(result["dashboard_loading"]["sample_count"])
        self.assertEqual(result["dashboard_loading"]["sample_count_status"], "NOT_RECORDED_IN_PHASE16_REPORT")


if __name__ == "__main__":
    unittest.main()
