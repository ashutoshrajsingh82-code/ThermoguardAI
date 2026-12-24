import json
import tempfile
import unittest
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from backend.app.api import phase9
from datasets.scripts.phase10_validate import synthetic_demos
from datasets.scripts.preprocess import preprocess_rows


class Phase10ValidationTests(unittest.TestCase):
    def test_synthetic_demonstration_is_reproducible_and_labeled(self):
        first, second = synthetic_demos(), synthetic_demos()
        self.assertEqual(first, second)
        self.assertEqual(first["provenance_label"], "DIGITAL_TWIN_SYNTHETIC")
        self.assertEqual(first["scenarios"]["normal_operation"]["anomaly_events"], [])
        self.assertTrue(first["scenarios"]["combined_workflow"]["forecasting"])

    def test_preprocessor_rejects_corrupt_row_shape_without_mutation(self):
        rows = [["1"], ["2", "extra"]]
        with self.assertRaises(ValueError):
            preprocess_rows(["signal"], rows, dataset_id="fixture", source_file="bad.csv")
        self.assertEqual(rows, [["1"], ["2", "extra"]])

    def test_empty_event_report_is_valid_and_corrupt_report_fails_safely(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "empty.jsonl").write_text("\n", encoding="utf-8")
            with patch.object(phase9, "PROJECT_ROOT", root):
                self.assertEqual(phase9._jsonl_tail("empty.jsonl", 10), (0, []))
                (root / "broken.jsonl").write_text("{broken\n", encoding="utf-8")
                with self.assertRaises(Exception):
                    phase9._jsonl_tail("broken.jsonl", 10)


if __name__ == "__main__":
    unittest.main()
