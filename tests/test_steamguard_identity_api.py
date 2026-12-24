import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from fastapi import HTTPException
from app.api.phase9 import steamguard_anomalies, steamguard_sensor_faults, steamguard_series, steamguard_lbnl_benchmark


class SteamGuardIdentityApiTests(unittest.TestCase):
    def test_operational_event_routes_attach_complete_identity_without_confidence_probabilities(self):
        for result in (steamguard_anomalies(variant="uncompleted", limit=3),
                       steamguard_sensor_faults(variant="uncompleted", limit=3)):
            self.assertTrue(result["data"]["events"])
            for event in result["data"]["events"]:
                self.assertEqual(event["source_dataset"], "scidata_boiler")
                self.assertEqual(event["provenance_label"], "REAL_MEASURED")
                self.assertEqual(event["unit_status"], "UNVERIFIED")
                self.assertEqual(event["source_timestamp"], event["detection_timestamp"])
                self.assertIsNone(event["confidence"])

    def test_chart_series_matches_selected_operational_dataset_and_original_tag(self):
        result = steamguard_series("PT_8313A.AV_0#", variant="uncompleted", limit=3)
        data = result["data"]
        self.assertEqual(data["dataset_id"], "scidata_boiler")
        self.assertEqual(data["variant"], "uncompleted")
        self.assertEqual(data["signal"], "PT_8313A.AV_0#")
        self.assertEqual(data["original_tag"], "PT_8313A.AV_0#")
        self.assertEqual(data["unit_status"], "UNVERIFIED")
        self.assertEqual(data["provenance_label"], "REAL_MEASURED")
        self.assertEqual(len(data["records"]), 3)

    def test_unknown_signal_and_invalid_date_filters_are_rejected(self):
        with self.assertRaises(HTTPException) as missing:
            steamguard_series("steam_output_flow", variant="uncompleted")
        self.assertEqual(missing.exception.status_code, 404)
        with self.assertRaises(HTTPException) as date_error:
            steamguard_series("PT_8313A.AV_0#", from_date="not-a-date")
        self.assertEqual(date_error.exception.status_code, 422)

    def test_labelled_lbnl_evaluation_is_blocked_from_operational_api(self):
        result = steamguard_lbnl_benchmark()
        self.assertEqual(result["status"], "INSUFFICIENT_REAL_DATA")
        self.assertEqual(result["provenance"], "NONE")
        self.assertEqual(result["data"]["benchmark_results"], [])


if __name__ == "__main__":
    unittest.main()
