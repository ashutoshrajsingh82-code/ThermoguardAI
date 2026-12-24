import unittest
from copy import deepcopy

from datasets.scripts.preprocess import preprocess_rows


class PreprocessingTests(unittest.TestCase):
    def setUp(self):
        self.header = ["date", "opaque_sensor", "second_sensor"]
        self.rows = [
            [f"2025-01-01 00:00:{i * 5:02d}", str(i), str(2 * i)]
            for i in range(12)
        ]
        # Use a valid minute boundary for the remaining sample timestamps.
        self.rows = [[f"2025-01-01 00:{(i * 5) // 60:02d}:{(i * 5) % 60:02d}", str(i), str(2 * i)] for i in range(16)]

    def transform(self, rows=None, features=True):
        return preprocess_rows(
            self.header, self.rows if rows is None else rows,
            dataset_id="test_boiler", source_file="fixture.csv",
            timestamp_column="date", sampling_seconds=5.0,
            causal_features=features,
        )

    def test_causal_features_use_only_prior_samples_and_are_reproducible(self):
        original = deepcopy(self.rows)
        header1, first, _, _ = self.transform()
        header2, second, _, _ = self.transform()
        self.assertEqual(header1, header2)
        self.assertEqual(first, second)
        self.assertEqual(self.rows, original)
        row = dict(zip(header1, first[12]))
        self.assertEqual(row["opaque_sensor__lag_1"], "11")
        self.assertEqual(row["opaque_sensor__lag_12"], "0")
        self.assertEqual(float(row["opaque_sensor__past_12_mean"]), 5.5)
        self.assertAlmostEqual(float(row["opaque_sensor__rate_per_second"]), 0.2)
        self.assertEqual(dict(zip(header1, first[0]))["opaque_sensor__lag_1"], "")

        changed = [list(row) for row in self.rows]
        changed[15][1] = "99999"
        _, transformed, _, _ = self.transform(changed)
        feature_cols = [i for i, name in enumerate(header1) if "__" in name]
        self.assertEqual([r[i] for r in first[:15] for i in feature_cols],
                         [r[i] for r in transformed[:15] for i in feature_cols])

    def test_missing_duplicate_outlier_and_source_row_retention(self):
        rows = [list(row) for row in self.rows]
        rows[3][1] = ""
        rows[4][1] = "10000"
        rows[5] = list(rows[4])
        out_header, out_rows, report, _ = self.transform(rows, features=False)
        self.assertEqual(len(out_rows), len(rows))
        self.assertEqual(out_rows[3][out_header.index("opaque_sensor")], "")
        self.assertEqual(out_rows[4][out_header.index("opaque_sensor")], "10000")
        self.assertEqual(report["exact_duplicate_rows_flagged"], 1)
        self.assertEqual(out_rows[5][out_header.index("duplicate_exact_row")], "true")
        self.assertEqual(report["missing_values_before"]["opaque_sensor"], 1)
        self.assertGreaterEqual(report["outlier_iqr_counts_by_column"]["opaque_sensor"], 1)
        self.assertEqual(report["timezone_handling"], "naive_source_timezone_unknown")

    def test_causal_features_require_verified_timebase(self):
        with self.assertRaisesRegex(ValueError, "require a source timestamp"):
            preprocess_rows(["signal"], [["1"], ["2"]], dataset_id="test",
                            source_file="test.csv", causal_features=True)

    def test_nonfinite_values_are_flagged_and_nullified(self):
        rows = [list(row) for row in self.rows[:4]]
        rows[2][1] = "inf"
        header, transformed, report, _ = self.transform(rows)
        row = dict(zip(header, transformed[2]))
        self.assertEqual(row["opaque_sensor"], "")
        self.assertEqual(row["invalid_nonfinite_numeric_count"], "1")
        self.assertEqual(report["invalid_nonfinite_values_by_column"]["opaque_sensor"], 1)


if __name__ == "__main__":
    unittest.main()
