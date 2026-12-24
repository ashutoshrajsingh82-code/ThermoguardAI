import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.modules.ml_architecture.registry import build_registry
from app.modules.ml_architecture.sequences import (SequenceReadinessError, build_sequences,
                                                   chronological_split, horizon_offsets, scale_from_training)


class MLArchitectureTests(unittest.TestCase):
    def test_operational_registry_contains_only_measured_source_models(self):
        registry = build_registry()
        by_id = {item["model_id"]: item for item in registry["models"]}
        self.assertEqual(by_id["openml_steam_output_flow_1step"]["status"], "TRAINED")
        self.assertEqual(by_id["uci_electricity_usage_1step"]["status"], "TRAINED")
        self.assertEqual(by_id["plant_thermal_demand"]["status"], "INSUFFICIENT_VERIFIED_TARGET")
        self.assertTrue(all(item.get("provenance_label") in ("REAL_MEASURED", "NONE") for item in by_id.values()))
        self.assertIn("lbnl_xgboost_fault_classifier", registry["excluded_benchmark_model_ids"])

    def test_horizons_use_verified_cadence_and_reject_fractional_offsets(self):
        self.assertEqual(horizon_offsets(60, [15, 30, 60]), {15: 15, 30: 30, 60: 60})
        self.assertEqual(horizon_offsets(900, [15, 30, 60]), {15: 1, 30: 2, 60: 4})
        with self.assertRaises(SequenceReadinessError):
            horizon_offsets(700, [15])

    def test_sequences_are_past_only_and_targets_are_future_actuals(self):
        start = datetime(2025, 1, 1)
        timestamps = [(start + timedelta(minutes=i)).isoformat() for i in range(80)]
        values = list(map(float, range(80)))
        x, y, origins, offsets = build_sequences(values, timestamps, cadence_seconds=60,
                                                 window_samples=5, horizons_minutes=[15, 30, 60])
        self.assertEqual(offsets, {15: 15, 30: 30, 60: 60})
        self.assertEqual(x.shape[1], 5)
        self.assertTrue(np.array_equal(x[0], np.array([0, 1, 2, 3, 4], dtype=np.float32)))
        self.assertEqual(y[0].tolist(), [19.0, 34.0, 64.0])
        self.assertEqual(origins[0], start + timedelta(minutes=4))

    def test_missing_values_irregular_timestamps_and_short_series_fail_closed(self):
        start = datetime(2025, 1, 1)
        regular = [(start + timedelta(minutes=i)).isoformat() for i in range(80)]
        missing = list(map(float, range(80))); missing[-1] = float("nan")
        with self.assertRaises(SequenceReadinessError):
            build_sequences(missing, regular, cadence_seconds=60, window_samples=10, horizons_minutes=[15])
        irregular = regular.copy(); irregular[20] = (start + timedelta(minutes=21)).isoformat()
        with self.assertRaises(SequenceReadinessError):
            build_sequences(list(map(float, range(80))), irregular, cadence_seconds=60,
                            window_samples=10, horizons_minutes=[15])
        with self.assertRaises(SequenceReadinessError):
            build_sequences(list(map(float, range(10))), regular[:10], cadence_seconds=60,
                            window_samples=10, horizons_minutes=[15])

    def test_chronological_partitions_and_train_only_scaling(self):
        self.assertEqual(chronological_split(100), {"train": (0, 70), "validation": (70, 85), "test": (85, 100)})
        train_scaled, test_scaled, meta = scale_from_training([0, 2, 4], [100])
        self.assertEqual(meta["fit_partition"], "train")
        self.assertAlmostEqual(float(train_scaled.mean()), 0.0)
        self.assertGreater(float(test_scaled[0]), 50)


if __name__ == "__main__":
    unittest.main()
