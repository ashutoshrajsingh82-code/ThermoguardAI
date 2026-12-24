import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.api.phase9 import digital_twin_state, measured_digital_twin_state
from app.modules.digital_twin.router import get_twin_state, update_conditions, advance_simulation, get_telemetry, ConditionsPatch
from app.modules.digital_twin import measured_telemetry


class MeasuredDigitalTwinTests(unittest.TestCase):
    def test_registry_backed_measured_state_preserves_source_identity_and_time(self):
        response = measured_digital_twin_state()
        data = response["data"]
        self.assertEqual(response["status"], "MEASURED_HISTORICAL_SOURCE_RECORDS")
        self.assertTrue(response["data_available"])
        self.assertEqual(data["registry_version"], 1)
        self.assertEqual(data["provenance_label"], "REAL_MEASURED")
        self.assertEqual(data["source_scope"], "HISTORICAL_PUBLIC_DATASET_ROLES_NOT_CUSTOMER_PLANT_ASSETS")
        self.assertFalse(data["plant_telemetry"])
        self.assertFalse(data["real_time_monitoring"])
        self.assertEqual(len(data["telemetry"]), 6)
        for row in data["telemetry"]:
            self.assertTrue(row["tag"])
            self.assertTrue(row["equipment_id"].startswith("openml_41170."))
            self.assertTrue(row["timestamp"])
            self.assertTrue(row["source_sha256"])
            self.assertIn("SOURCE_TIMEZONE_UNSPECIFIED", row["quality_flags"])
            self.assertEqual(row["freshness_status"], "STALE_HISTORICAL_DATA")
        self.assertEqual(data["freshness_summary"]["status"], "HISTORICAL_STATIC_SOURCE_NOT_LIVE")
        self.assertIn("not telemetry from a connected customer plant", response["message"])

    def test_missing_latest_reading_is_reported_as_missing_not_filled(self):
        def missing(dataset_id, field_name, *, offset=None, limit=500):
            return {"source_column": "wf.rate.ton.h.", "sampling_interval_seconds": 60,
                    "records": [{"timestamp": "2024-01-01 00:00:00", "source_row_number": 2,
                                 "value": None}], "data_quality_status": "SOURCE_CHECKSUM_MATCH_SCHEMA_AND_CADENCE_VALIDATED"}
        mapping = {"registry_id": "fixture", "status": "HISTORICAL_DATASET_SCOPED_MAPPING", "version": 1,
                   "dataset_id": "openml_41170", "equipment": [{"equipment_id": "eq", "name": "eq"}],
                   "tags": [{"tag": "wf.rate.ton.h.", "equipment_id": "eq", "field": "water_input_flow",
                             "meaning": "flow", "unit": "unit", "unit_status": "source_documented"}],
                   "timestamp": {"timezone": None, "sampling_interval_seconds": 60},
                   "provenance_label": "REAL_MEASURED", "limitations": []}
        with patch.object(measured_telemetry, "read_canonical_series", side_effect=missing), \
             patch.object(measured_telemetry, "REGISTRY_PATH") as registry_path:
            registry_path.read_text.return_value = __import__("json").dumps(mapping)
            result = measured_telemetry.measured_telemetry_state()
        self.assertIsNone(result["telemetry"][0]["value"])
        self.assertIn("MISSING_READING", result["telemetry"][0]["quality_flags"])
        self.assertEqual(result["missing_sensors"][0]["tag"], "wf.rate.ton.h.")

    def test_operational_twin_endpoint_does_not_expose_synthetic_state(self):
        measured = measured_digital_twin_state()["data"]
        self.assertEqual(measured["mode"], "MEASURED_HISTORICAL")
        blocked = digital_twin_state()
        self.assertEqual(blocked["status"], "INSUFFICIENT_REAL_DATA")
        self.assertFalse(blocked["data_available"])
        self.assertIsNone(blocked["data"])

    def test_all_digital_twin_router_operations_fail_closed_without_real_telemetry(self):
        responses = [get_twin_state(), update_conditions(ConditionsPatch(scenario="normal")),
                     advance_simulation(), get_telemetry()]
        for response in responses:
            self.assertEqual(response["status"], "INSUFFICIENT_REAL_DATA")
            self.assertFalse(response["data_available"])
            self.assertIsNone(response["data"])


if __name__ == "__main__":
    unittest.main()
