import sys
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.api.phase9 import MeasuredOptimisationInput, measured_optimisation, measured_optimisation_readiness
from app.modules.optimisation.measured import optimize_measured, readiness


class MeasuredOptimisationTests(unittest.TestCase):
    def test_missing_measured_inventory_blocks_before_solver(self):
        with tempfile.TemporaryDirectory() as directory:
            report = readiness(Path(directory) / "missing.json")
            result = optimize_measured(["source"], ["load"], inventory_path=Path(directory) / "missing.json")
        self.assertFalse(report["available"])
        self.assertEqual(result["status"], "INSUFFICIENT_VERIFIED_INPUTS")
        self.assertEqual(result["solver_status"], "not invoked")
        self.assertFalse(result["solver_invoked"])
        self.assertFalse(result["synthetic_inputs_used"])
        self.assertIsNone(result["objective"])

    def test_readiness_reports_missing_fields_without_scenario_availability(self):
        report = measured_optimisation_readiness()
        self.assertFalse(report["data"]["available"])
        self.assertFalse(report["data"]["solver_invoked"])
        self.assertEqual(report["status"], "INSUFFICIENT_REAL_DATA")
        self.assertEqual(report["provenance_label"], "NONE")
        self.assertNotIn("synthetic_scenarios_available", report["data"])
        self.assertIn("validated source and load record", " ".join(report["data"]["missing_requirements"]))

    def test_post_endpoint_only_takes_ids_not_measurements_and_blocks(self):
        request = MeasuredOptimisationInput(source_ids=["s"], load_ids=["l"])
        response = measured_optimisation(request)
        self.assertEqual(response.status, "INSUFFICIENT_REAL_DATA")
        self.assertFalse(response.data["solver_invoked"])
        self.assertNotIn("sources", request.model_dump())
        self.assertNotIn("loads", request.model_dump())

    def test_synthetic_inventory_is_never_accepted_by_measured_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "measured_inventory.json"
            path.write_text(json.dumps({"provenance_label": "DIGITAL_TWIN_SYNTHETIC",
                                        "sources": [{"source_id": "synthetic_source"}],
                                        "loads": [{"load_id": "synthetic_load"}],
                                        "engineering_constraints": {"minimum_approach": {}, "external_supply_capacity": {}, "horizon_hours": 24}}), encoding="utf-8")
            result = optimize_measured(["synthetic_source"], ["synthetic_load"], inventory_path=path)
        self.assertEqual(result["solver_status"], "not invoked")
        self.assertFalse(result["solver_invoked"])
        self.assertFalse(result["synthetic_inputs_used"])
        self.assertIn("REAL_MEASURED", " ".join(result["missing_requirements"]))


if __name__ == "__main__":
    unittest.main()
