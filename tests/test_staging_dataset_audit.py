import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from datasets.scripts.stage_audit import audit_path, main


class StagingDatasetAuditTests(unittest.TestCase):
    def test_csv_audit_preserves_source_and_reports_unresolved_mapping(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "sample.csv"
            source.write_text("timestamp,signal\n2025-01-01 00:00:00,1\n2025-01-01 00:00:05,2\n", encoding="utf-8")
            before = source.read_bytes()
            output = root / "audit"
            self.assertEqual(main(["--source", str(source), "--dataset-id", "fixture", "--output-dir", str(output)]), 0)
            self.assertEqual(source.read_bytes(), before)
            report = json.loads((output / "fixture_staging_audit.json").read_text(encoding="utf-8"))
            self.assertEqual(report["origin"], "UNKNOWN_PENDING_REVIEW")
            self.assertEqual(report["field_mappings"], "UNVERIFIED_PENDING_DOCUMENTATION_REVIEW")
            self.assertEqual(report["files"][0]["tables"][0]["timestamp_fields"][0]["timezone_status"], "NAIVE_UNSPECIFIED")
            schema = json.loads((output / "fixture_schema_report.json").read_text(encoding="utf-8"))
            self.assertEqual(schema["tables"][0]["sample_rows"][0]["signal"], 1)
            mapping = json.loads((output / "fixture_field_mapping_report.json").read_text(encoding="utf-8"))
            self.assertEqual(mapping["fields"], [])
            capability = json.loads((output / "fixture_capability_matrix.json").read_text(encoding="utf-8"))
            self.assertEqual(capability["real_data_ready_capabilities"], [])
            self.assertIn("signal", capability["observed_numeric_columns"])
            provenance = json.loads((output / "fixture_provenance_classification.json").read_text(encoding="utf-8"))
            self.assertEqual(provenance["status"], "REVIEW_REQUIRED")

    def test_zip_crc_is_reported_and_existing_audit_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "fixture.zip"
            with zipfile.ZipFile(source, "w") as archive:
                archive.writestr("readme.txt", "fixture")
            audited = audit_path(source)
            self.assertEqual(audited["archive_integrity"], "CRC_OK")
            output = root / "audit"
            args = ["--source", str(source), "--dataset-id", "fixture", "--output-dir", str(output)]
            self.assertEqual(main(args), 0)
            with self.assertRaises(SystemExit):
                main(args)

    def test_numeric_field_and_name_do_not_verify_mapping_without_documentary_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "sample.csv"
            source.write_text("steam_flow,temperature\n12.5,98\n", encoding="utf-8")
            mapping = root / "mapping.json"
            mapping.write_text(json.dumps({"fields": [{
                "source_column": "steam_flow", "canonical_field": "steam_flow",
                "meaning": "steam flow", "unit": "kg/h", "unit_status": "verified"
            }]}), encoding="utf-8")
            output = root / "audit"
            self.assertEqual(main(["--source", str(source), "--dataset-id", "fixture",
                                   "--mapping", str(mapping), "--output-dir", str(output)]), 0)
            report = json.loads((output / "fixture_field_mapping_report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["fields"][0]["status"], "UNVERIFIED_PENDING_REVIEW")
            self.assertEqual(report["fields"][0]["meaning"], None)
            self.assertEqual(report["fields"][0]["unit"], None)
            self.assertEqual(report["fields"][0]["capability_ids"], [])

    def test_output_cannot_target_project_raw_or_processed_directories(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "sample.csv"
            source.write_text("value\n1\n", encoding="utf-8")
            for output in ("data/raw/unsafe-audit", "data/processed/unsafe-audit"):
                with self.assertRaises(SystemExit):
                    main(["--source", str(source), "--dataset-id", "fixture", "--output-dir", output])


if __name__ == "__main__":
    unittest.main()
