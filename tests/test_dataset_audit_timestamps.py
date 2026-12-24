import unittest

try:
    import pandas as pd
except ImportError:  # The audit module intentionally keeps pandas optional until execution.
    pd = None

from datasets.scripts.audit import audit_frame


@unittest.skipIf(pd is None, "pandas is not installed in the project environment")
class DatasetTimestampAuditTests(unittest.TestCase):
    def test_naive_timestamps_are_not_silently_localized_to_utc(self):
        result = audit_frame(pd.DataFrame({
            "timestamp": ["2025-01-01 00:00:00", "2025-01-01 00:00:05", "2025-01-01 00:00:10"],
            "sensor": [1.0, 2.0, 3.0],
        }))
        item = result["timestamp_fields"][0]
        self.assertEqual(item["timezone_status"], "NAIVE_UNSPECIFIED")
        self.assertIsNone(item["source_timezone"])
        self.assertEqual(item["start"], "2025-01-01T00:00:00")
        self.assertEqual(item["median_sampling_seconds"], 5.0)
        self.assertTrue(item["source_order_monotonic"])

    def test_order_duplicates_and_invalid_timestamps_are_reported(self):
        result = audit_frame(pd.DataFrame({
            "timestamp": ["2025-01-01 00:00:05", "bad", "2025-01-01 00:00:00", "2025-01-01 00:00:00"],
            "sensor": [1.0, 2.0, 3.0, 4.0],
        }))
        item = result["timestamp_fields"][0]
        self.assertEqual(item["invalid_count"], 1)
        self.assertEqual(item["duplicate_timestamps"], 1)
        self.assertFalse(item["source_order_monotonic"])

    def test_timezone_aware_values_retain_their_source_offset(self):
        result = audit_frame(pd.DataFrame({
            "timestamp": ["2025-01-01T00:00:00+05:30", "2025-01-01T00:00:05+05:30"],
            "sensor": [1.0, 2.0],
        }))
        item = result["timestamp_fields"][0]
        self.assertEqual(item["timezone_status"], "SOURCE_TIMEZONE_AWARE")
        self.assertIn("+05:30", item["start"])
        self.assertEqual(item["source_timezone"], "UTC+05:30")


if __name__ == "__main__":
    unittest.main()
