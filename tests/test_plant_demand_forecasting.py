import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.api.model_development import plant_thermal_demand_status
from app.modules.forecasting.plant_demand import build, feature_row, horizon_labels, registered_target, train_arrays


class PlantDemandForecastingTests(unittest.TestCase):
    def test_current_mapping_keeps_plant_demand_gate_closed(self):
        target, status = registered_target()
        self.assertIsNone(target)
        self.assertEqual(status["status"], "INSUFFICIENT_VERIFIED_TARGET")
        self.assertEqual(status["registered_candidates"], 0)

    def test_openml_and_uci_fields_do_not_register_as_plant_demand(self):
        payload = json.loads((ROOT / "datasets/mappings/canonical_real_fields.json").read_text(encoding="utf-8"))
        for dataset in payload["datasets"].values():
            for field in dataset["fields"]:
                field.pop("forecast_target", None)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mapping.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            target, status = registered_target(path)
        self.assertIsNone(target)
        self.assertEqual(status["status"], "INSUFFICIENT_VERIFIED_TARGET")

    def test_horizon_labels_use_cadence_specific_offsets(self):
        values = [float(i) for i in range(2000)]
        labels = horizon_labels(values, cadence_seconds=5)
        self.assertEqual(labels[15][0], (11, 191, 191.0))
        self.assertEqual(labels[30][0], (11, 371, 371.0))
        self.assertEqual(labels[60][0], (11, 731, 731.0))

    def test_features_stop_at_origin_when_future_changes(self):
        values = [float(i) for i in range(50)]
        changed = values.copy()
        changed[31:] = [9999.0] * (len(changed) - 31)
        self.assertEqual(feature_row(values, 30), feature_row(changed, 30))

    def test_missing_targets_are_rejected_without_imputation(self):
        values = [float(i) for i in range(2000)]
        values[400] = None
        with self.assertRaisesRegex(ValueError, "missing or nonfinite"):
            train_arrays(values, [f"t{i:04}" for i in range(len(values))], cadence_seconds=5,
                         unit="kW", dataset_id="test-only", canonical_field="fixture",
                         source_sha256="test-fixture")

    def test_increasing_horizon_offsets_and_chronological_test_metrics(self):
        # Artificial values exercise the algorithm only; they are never registry or plant data.
        values = [50.0 + (i % 24) + (i * 0.001) for i in range(1800)]
        timestamps = [f"2026-01-01T{i:05d}" for i in range(len(values))]
        result = train_arrays(values, timestamps, cadence_seconds=60, unit="kW",
                              dataset_id="test-only", canonical_field="test_demand",
                              source_sha256="test-fixture", seed=3)
        self.assertEqual(result["status"], "TRAINED")
        self.assertEqual([result["horizons"][str(m)]["horizon_steps"] for m in (15, 30, 60)], [15, 30, 60])
        for horizon in result["horizons"].values():
            test_rows = horizon["metrics_by_partition"]["test"]["test_predictions"]
            self.assertTrue(all(row["feature_max_index"] == row["origin_index"] < row["target_index"] for row in test_rows))
            self.assertTrue(all(test_rows[i]["target_index"] < test_rows[i + 1]["target_index"] for i in range(len(test_rows) - 1)))
            self.assertIn("random_forest", horizon["metrics_by_partition"]["test"])
            self.assertIn("persistence", horizon["metrics_by_partition"]["test"])
            self.assertIn("rolling_mean_12", horizon["metrics_by_partition"]["test"])

    def test_gated_build_does_not_write_forecast_artifacts(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "plant-demand"
            result = build(output_dir=output)
            self.assertEqual(result["status"], "INSUFFICIENT_VERIFIED_TARGET")
            self.assertFalse(output.exists())

    def test_status_route_preserves_gate(self):
        report = plant_thermal_demand_status()
        self.assertEqual(report["status"], "INSUFFICIENT_VERIFIED_TARGET")
        self.assertTrue(report["source_specific_models_are_separate"])


if __name__ == "__main__":
    unittest.main()
