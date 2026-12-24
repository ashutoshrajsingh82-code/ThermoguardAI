import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from backend.app.modules.forecasting.engine import (
    chronological_split, evaluate_baselines, horizon_steps, lag_features, regression_metrics,
)
from backend.app.modules.forecasting.pipeline import build


class ForecastingTests(unittest.TestCase):
    def test_horizon_offsets_at_verified_five_second_cadence(self):
        self.assertEqual([horizon_steps(m, 5) for m in (15, 30, 60)], [180, 360, 720])
        with self.assertRaises(ValueError):
            horizon_steps(15, 7)

    def test_chronological_partitions_are_ordered_and_disjoint(self):
        split = chronological_split(100)
        self.assertEqual(split, {"train": (0, 70), "validation": (70, 85), "test": (85, 100)})
        self.assertLessEqual(split["train"][1], split["validation"][0])
        self.assertLessEqual(split["validation"][1], split["test"][0])

    def test_features_are_causal(self):
        before = [float(i) for i in range(50)]
        changed_future = before.copy()
        changed_future[31:] = [9999.0] * (len(before) - 31)
        self.assertEqual(lag_features(before, 30), lag_features(changed_future, 30))
        self.assertEqual(lag_features(before, 30, lags=(0, 1))["lag_0"], 30.0)

    def test_missing_targets_are_skipped_and_baselines_are_defined(self):
        values = [float(i) for i in range(900)]
        values[800] = None
        result = evaluate_baselines(values, sampling_interval_seconds=5)
        for horizon in ("15", "30", "60"):
            self.assertIn("persistence", result["baseline_comparisons"][horizon])
            self.assertIn("rolling_mean", result["baseline_comparisons"][horizon])
        self.assertFalse(any(row["target_index"] == 800 for row in result["predictions"]))
        self.assertTrue(all(row["feature_max_index"] <= row["origin_index"] < row["target_index"] for row in result["predictions"]))

    def test_metric_calculations_and_mape_zero_handling(self):
        metrics = regression_metrics([1, 2, 3], [2, 2, 2])
        self.assertAlmostEqual(metrics["mae"], 2 / 3)
        self.assertAlmostEqual(metrics["rmse"], (2 / 3) ** 0.5)
        self.assertAlmostEqual(metrics["r_squared"], 0)
        zeros = regression_metrics([0, 0], [1, 2])
        self.assertIsNone(zeros["mape_pct"])
        self.assertIsNone(zeros["r_squared"])

    def test_evaluation_reproducibility(self):
        values = [float((i % 24) + i / 1000) for i in range(1200)]
        self.assertEqual(evaluate_baselines(values, sampling_interval_seconds=5), evaluate_baselines(values, sampling_interval_seconds=5))

    def test_production_pipeline_blocks_unverified_target(self):
        # This pipeline writes JSON reports; keep test output isolated from the
        # protected, checked-in/audited data/processed artifacts.
        with tempfile.TemporaryDirectory(prefix="thermoguard-forecast-test-") as output_dir:
            with patch("backend.app.modules.forecasting.pipeline.OUT", Path(output_dir)):
                first, second = build(), build()
                self.assertTrue((Path(output_dir) / "data_suitability_assessment.json").is_file())
        self.assertEqual(first, second)
        self.assertEqual(first["status"], "INSUFFICIENT_VERIFIED_TARGET")
        self.assertTrue(all(row["metrics"] is None for row in first["horizons"].values()))


if __name__ == "__main__":
    unittest.main()
