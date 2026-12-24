import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

import numpy as np
from sklearn.ensemble import RandomForestRegressor

from backend.app.modules.model_development.pipeline import (
    ReadinessError, _lag_features, validate_series_contract,
)


class ModelDevelopmentTests(unittest.TestCase):
    def _valid_series_contract(self):
        return {"row_count": 1000, "sampling_interval_seconds": 60,
                "missing_value_count": 0, "duplicate_timestamp_count": 0,
                "observed_intervals_seconds": [60.0], "source_sha256": "a" * 64,
                "provenance_label": "REAL_MEASURED", "source_unit": "source unit"}

    def test_readiness_gate_accepts_only_complete_source_contract(self):
        validate_series_contract(self._valid_series_contract())
        missing = self._valid_series_contract(); missing["missing_value_count"] = 1
        with self.assertRaises(ReadinessError):
            validate_series_contract(missing)
        irregular = self._valid_series_contract(); irregular["observed_intervals_seconds"] = [60.0, 120.0]
        with self.assertRaises(ReadinessError):
            validate_series_contract(irregular)
        no_unit = self._valid_series_contract(); no_unit["source_unit"] = None
        with self.assertRaises(ReadinessError):
            validate_series_contract(no_unit)

    def test_autoregressive_features_do_not_read_target_or_future(self):
        values = [float(i) for i in range(30)]
        baseline = _lag_features(values, 20)
        changed = values.copy(); changed[20:] = [-999.0] * 10
        self.assertEqual(baseline, _lag_features(changed, 20))
        self.assertEqual(baseline[0], 19.0)

    def test_fixed_seed_random_forest_reproduces_predictions(self):
        x = np.asarray([[i, i % 3] for i in range(100)], dtype=float)
        y = np.asarray([i * 0.4 + (i % 3) for i in range(100)], dtype=float)
        first = RandomForestRegressor(n_estimators=20, max_depth=4, random_state=14, n_jobs=1).fit(x, y)
        second = RandomForestRegressor(n_estimators=20, max_depth=4, random_state=14, n_jobs=1).fit(x, y)
        np.testing.assert_array_equal(first.predict(x), second.predict(x))

    def test_trained_model_inference_returns_source_time_and_provenance(self):
        from backend.app.modules.model_development import pipeline
        pipeline._load_verified_artifact.cache_clear()
        with patch.object(pipeline.joblib, "load", wraps=pipeline.joblib.load) as load_model:
            result = pipeline.predict_next("openml_steam_output_flow_1step")
            repeated = pipeline.predict_next("openml_steam_output_flow_1step")
        self.assertEqual(load_model.call_count, 1)
        self.assertEqual(result["prediction"], repeated["prediction"])
        self.assertEqual(result["status"], "MODEL_PREDICTION_AVAILABLE")
        self.assertEqual(result["provenance_label"], "REAL_MEASURED")
        self.assertEqual(result["target_field"], "steam_output_flow")
        self.assertEqual(result["sampling_interval_seconds"], 60)
        self.assertTrue(result["input_source_sha256"])
        self.assertNotEqual(result["prediction_timestamp"], result["origin_timestamp"])

    def test_cached_model_artifact_is_invalidated_and_reverified_after_file_change(self):
        from backend.app.modules.model_development import pipeline
        with tempfile.TemporaryDirectory() as temporary:
            artifact = Path(temporary) / "model.joblib"
            pipeline.joblib.dump({"marker": "version-one"}, artifact)
            original_hash = pipeline._sha256(artifact)
            original_stat = artifact.stat()
            pipeline._load_verified_artifact.cache_clear()
            loaded = pipeline._load_verified_artifact(str(artifact), original_hash,
                                                       original_stat.st_size, original_stat.st_mtime_ns)
            self.assertEqual(loaded["marker"], "version-one")
            pipeline.joblib.dump({"marker": "version-two-is-different"}, artifact)
            changed_stat = artifact.stat()
            with self.assertRaises(ReadinessError):
                pipeline._load_verified_artifact(str(artifact), original_hash,
                                                  changed_stat.st_size, changed_stat.st_mtime_ns)


if __name__ == "__main__":
    unittest.main()
