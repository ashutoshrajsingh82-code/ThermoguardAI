import unittest
from datetime import datetime, timedelta

from backend.app.modules.steamguard.classification import FaultClassifier
from backend.app.modules.steamguard.detectors import (
    PastOnlyStatisticalDetector,
    SensorFaultDetector,
    detect_timestamp_irregularities,
)
from backend.app.modules.steamguard.mass_balance import BoundaryFlow, assess_steam_loss


def times(count):
    start = datetime(2025, 1, 1)
    return [start + timedelta(seconds=5 * i) for i in range(count)]


class SteamGuardTests(unittest.TestCase):
    def setUp(self):
        self.stat = PastOnlyStatisticalDetector(window=30, min_history=10, threshold=4.0)
        self.fault = SensorFaultDetector(stuck_window=6, spike_window=30,
                                         drift_window=6, change_threshold=4.0)

    def test_normal_signal_has_no_anomaly_or_fault(self):
        values = [10.0 + (i % 3) * 0.01 for i in range(80)]
        ts = times(len(values))
        anomalies, _ = self.stat.detect(values, ts, signal="sensor")
        faults = self.fault.detect(values, ts, signal="sensor")
        self.assertEqual(anomalies, [])
        self.assertFalse(any(event["detection_type"] in {"stuck_sensor_candidate", "gradual_drift_candidate"}
                             for event in faults))

    def test_missing_and_nonfinite_readings_are_sensor_data_quality_events(self):
        values = [float(i % 3) for i in range(40)]
        values[20] = None
        values[25] = float("inf")
        events = self.fault.detect(values, times(len(values)), signal="sensor")
        kinds = [event["detection_type"] for event in events]
        self.assertIn("missing_reading", kinds)
        self.assertIn("nonfinite_reading", kinds)
        self.assertTrue(all(event["category"] == "sensor_data_quality"
                            for event in events if event["detection_type"] in {"missing_reading", "nonfinite_reading"}))

    def test_stuck_sensor_candidate_requires_prior_variation(self):
        values = [float(i % 5) for i in range(12)] + [7.0] * 12
        events = self.fault.detect(values, times(len(values)), signal="sensor")
        stuck = [event for event in events if event["detection_type"] == "stuck_sensor_candidate"]
        self.assertEqual(len(stuck), 1)
        self.assertEqual(stuck[0]["observed_evidence"]["constant_samples"], 6)

    def test_spike_and_gradual_drift_are_candidates(self):
        spike_values = [float(i) * 0.1 + (i % 3) * 0.01 for i in range(40)] + [100.0] + [10.0] * 10
        spike_events = self.fault.detect(spike_values, times(len(spike_values)), signal="sensor")
        self.assertIn("sudden_change_candidate", [event["detection_type"] for event in spike_events])

        drift_values = [0.0] * 12 + [float(i) for i in range(1, 13)]
        drift_events = self.fault.detect(drift_values, times(len(drift_values)), signal="sensor")
        self.assertIn("gradual_drift_candidate", [event["detection_type"] for event in drift_events])

    def test_timestamp_gaps_are_distinct_data_quality_events(self):
        ts = times(5)
        ts[3] += timedelta(seconds=5)
        events = detect_timestamp_irregularities(ts, expected_interval_seconds=5)
        self.assertEqual(len(events), 2)
        self.assertTrue(all(event["category"] == "sensor_data_quality" for event in events))

    def test_mass_balance_returns_insufficient_data_without_verified_inputs(self):
        result = assess_steam_loss(None)
        self.assertEqual(result["status"], "INSUFFICIENT_DATA")
        self.assertIsNone(result["unaccounted_mass_flow_kg_s"])
        self.assertFalse(result["confirmed_steam_loss"])

    def test_mass_balance_requires_verified_same_boundary_aligned_kg_s(self):
        flows = [
            BoundaryFlow("supply", "in", 10, "kg/s", True, "t0", "boundary-a"),
            BoundaryFlow("delivery", "out", 8, "kg/s", True, "t0", "boundary-a"),
        ]
        self.assertEqual(assess_steam_loss(flows)["status"], "INSUFFICIENT_DATA")
        estimate = assess_steam_loss(flows, boundary_complete=True, steady_state=True,
                                     assumptions=["all outflows metered", "steady state"])
        self.assertEqual(estimate["status"], "RESIDUAL_ESTIMATED")
        self.assertEqual(estimate["unaccounted_mass_flow_kg_s"], 2)
        self.assertFalse(estimate["confirmed_steam_loss"])

    def test_anomaly_detection_has_no_future_data_leakage_and_is_reproducible(self):
        values = [10.0 + (i % 2) * 0.1 for i in range(50)] + [50.0, 10.0, 10.1]
        ts = times(len(values))
        first, summary1 = self.stat.detect(values, ts, signal="sensor")
        second, summary2 = self.stat.detect(values, ts, signal="sensor")
        self.assertEqual(first, second)
        self.assertEqual(summary1, summary2)
        altered_future = list(values)
        altered_future[-1] = -999999.0
        changed, _ = self.stat.detect(altered_future, ts, signal="sensor")
        boundary = ts[-2].isoformat(sep=" ")
        prefix = [event for event in first if event["detection_timestamp"] < boundary]
        changed_prefix = [event for event in changed if event["detection_timestamp"] < boundary]
        self.assertEqual(prefix, changed_prefix)

    def test_sensor_fault_rules_do_not_use_future_samples(self):
        values = [float(i) * 0.1 + (i % 3) * 0.01 for i in range(40)] + [100.0] + [10.0] * 30
        ts = times(len(values))
        original = self.fault.detect(values, ts, signal="sensor")
        changed_values = list(values)
        changed_values[-1] = -1_000_000.0
        altered = self.fault.detect(changed_values, ts, signal="sensor")
        boundary = ts[-2].isoformat(sep=" ")
        self.assertEqual([event for event in original if event["detection_timestamp"] < boundary],
                         [event for event in altered if event["detection_timestamp"] < boundary])

    def test_fault_classifier_refuses_undocumented_labels(self):
        classifier = FaultClassifier(model=lambda features: "steam_leak",
                                     model_metadata={"training_provenance": "SIMULATED_BENCHMARK"})
        result = classifier.classify({"x": 1.0}, provenance_label="REAL_MEASURED", labels_documented=False)
        self.assertEqual(result["status"], "UNAVAILABLE")
        self.assertIsNone(result["classification"])


if __name__ == "__main__":
    unittest.main()
