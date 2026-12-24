import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.api.phase9 import measured_optimisation_readiness


class MeasuredOptimisationReadinessTests(unittest.TestCase):
    def test_measured_mode_is_blocked_without_using_twin_inputs(self):
        result = measured_optimisation_readiness()
        self.assertEqual(result["status"], "INSUFFICIENT_REAL_DATA")
        self.assertFalse(result["data"]["available"])
        self.assertGreaterEqual(len(result["data"]["missing_requirements"]), 5)
        self.assertEqual(result["provenance_label"], "NONE")


if __name__ == "__main__":
    unittest.main()
