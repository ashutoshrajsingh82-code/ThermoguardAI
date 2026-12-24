import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.api.phase9 import measured_digital_twin_state


class MeasuredTwinReadinessTests(unittest.TestCase):
    def test_historical_measured_mode_is_registry_backed_and_separate_from_synthetic_state(self):
        report = measured_digital_twin_state()
        self.assertEqual(report["status"], "MEASURED_HISTORICAL_SOURCE_RECORDS")
        self.assertEqual(report["provenance_label"], "REAL_MEASURED")
        self.assertTrue(report["data"]["available"])
        self.assertFalse(report["data"]["real_time_monitoring"])
        self.assertEqual(report["data"]["registry_version"], 1)
        self.assertEqual(len(report["data"]["equipment"]), 2)
        self.assertEqual(len(report["data"]["telemetry"]), 6)
        self.assertEqual(report["data"]["freshness_summary"]["status"], "HISTORICAL_STATIC_SOURCE_NOT_LIVE")
        self.assertTrue(all(row["timestamp"] and row["source_sha256"] for row in report["data"]["telemetry"]))
        self.assertTrue(all(row["freshness_status"] == "STALE_HISTORICAL_DATA" for row in report["data"]["telemetry"]))


if __name__ == "__main__":
    unittest.main()
