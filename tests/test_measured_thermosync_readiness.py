import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.api.phase9 import thermosync_measured_readiness
from app.modules.thermosync.measured import assess_measured_pair


class MeasuredThermoSyncReadinessTests(unittest.TestCase):
    def test_measured_pair_is_blocked_without_verified_inputs(self):
        report = thermosync_measured_readiness()
        self.assertEqual(report["status"], "INSUFFICIENT_REAL_DATA")
        self.assertEqual(report["provenance_label"], "NONE")
        self.assertEqual(report["provenance"], "NONE")
        self.assertFalse(report["data_available"])
        self.assertFalse(report["data"]["available"])
        self.assertGreaterEqual(len(report["missing_requirements"]), 5)
        self.assertIn("No plant recovery calculation is performed", " ".join(report["limitations"]))
        self.assertEqual(report["data"]["source_inventory"], [])
        self.assertEqual(report["data"]["load_inventory"], [])
        self.assertIsNone(report["data"]["plant_recovery_potential"]["power_kw"])
        self.assertFalse(report["data"]["plant_recovery_potential"]["calculation_performed"])
        self.assertGreaterEqual(len(report["data"]["rejected_pairs"]), 4)
        for pair in report["data"]["rejected_pairs"]:
            self.assertFalse(pair["calculation_performed"])
            self.assertTrue(pair["missing_measurements"])

    def test_candidate_pair_gate_lists_field_level_missing_evidence(self):
        result = assess_measured_pair(
            {"source_id": "candidate", "provenance_label": "REAL_MEASURED"},
            {"load_id": "candidate", "provenance_label": "REAL_MEASURED"},
            {},
        )
        self.assertEqual(result["status"], "REJECTED_INCOMPLETE_OR_UNVERIFIED")
        self.assertFalse(result["calculation_performed"])
        self.assertIsNone(result["recoverable_power_kw"])
        self.assertIn("source.temperature_in", result["missing_measurements"])
        self.assertIn("load.required_thermal_power", result["missing_measurements"])
        self.assertIn("minimum_approach.quantity", result["missing_measurements"])

    def test_non_measured_provenance_is_rejected_independently_per_quantity(self):
        fixture = {"value": 100, "unit": "degC", "status": "MEASURED",
                   "provenance": {"label": "DIGITAL_TWIN_SYNTHETIC", "source_file": "test fixture", "source_column": "temperature", "source_sha256": "fixture"}}
        result = assess_measured_pair(
            {"source_id": "s", "temperature_in": fixture, "provenance_label": "REAL_MEASURED"},
            {"load_id": "l", "required_temperature": fixture, "provenance_label": "REAL_MEASURED"},
            {},
        )
        self.assertIn("source.temperature_in.provenance requires REAL_MEASURED label, source_file, source_column and source_sha256", result["missing_measurements"])
        self.assertIn("load.required_temperature.provenance requires REAL_MEASURED label, source_file, source_column and source_sha256", result["missing_measurements"])


if __name__ == "__main__":
    unittest.main()
