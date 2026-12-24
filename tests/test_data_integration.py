import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.app.modules.data_integration import service
from backend.app.modules.data_integration.service import (
    DatasetIntegrityError,
    UnsupportedSeriesError,
    build_capabilities,
    build_catalog,
    read_canonical_series,
)


class DatasetAdapterTests(unittest.TestCase):
    def test_catalog_uses_existing_audited_datasets_and_source_hashes(self):
        catalog = build_catalog()
        datasets = {item["dataset_id"]: item for item in catalog["datasets"]}
        self.assertEqual(set(datasets), {"scidata_boiler", "openml_41170", "zenodo_ies", "hotmaps", "uci_steel", "lbnl_boiler", "slide"})
        self.assertEqual(datasets["lbnl_boiler"]["origin"], "SIMULATED_BENCHMARK")
        self.assertGreaterEqual(datasets["openml_41170"]["present_file_count"], 2)
        self.assertTrue(any(row["sha256"] for row in datasets["uci_steel"]["files"]))
        self.assertTrue(any("binhai_G" in table["source_file"] for table in datasets["zenodo_ies"]["tables"]))
        self.assertTrue(any(field["canonical_field"] == "electricity_energy_consumption" for field in datasets["uci_steel"]["verified_fields"]))
        self.assertFalse(datasets["zenodo_ies"]["verified_fields"])
        openml_flow = next(field for field in datasets["openml_41170"]["mapped_fields"] if field["canonical_field"] == "steam_output_flow")
        self.assertEqual(openml_flow["verification_status"], "SEMANTICALLY_MAPPED_UNIT_UNRESOLVED")

    def test_openml_adapter_preserves_source_provenance_and_chronological_time(self):
        source = Path("data/raw/openml_boiler/extracted/41170-master/41170-master/dataset/tables/data.csv")
        before = hashlib.sha256(source.read_bytes()).hexdigest()
        result = read_canonical_series("openml_41170", "steam_output_flow", offset=0, limit=3)
        after = hashlib.sha256(source.read_bytes()).hexdigest()
        self.assertEqual(before, after)
        self.assertEqual(result["row_count"], 44643)
        self.assertEqual(result["observed_intervals_seconds"], [60.0])
        self.assertEqual(result["records"][0]["timestamp"], "2013-01-08 18:58:00")
        self.assertEqual(result["records"][0]["original_column"], "sf.rate.ton.h.")
        self.assertEqual(result["records"][0]["provenance_label"], "REAL_MEASURED")
        self.assertIn("ton/h", result["records"][0]["unit"])
        self.assertEqual(result["records"][0]["source_sha256"], before)

    def test_uci_adapter_reports_electricity_without_thermal_reinterpretation(self):
        result = read_canonical_series("uci_steel", "electricity_energy_consumption", limit=2)
        self.assertEqual(result["row_count"], 35040)
        self.assertEqual(result["sampling_interval_seconds"], 900)
        self.assertEqual(result["records"][0]["timestamp"], "2018-01-01 00:00:00")
        self.assertEqual(result["records"][0]["original_column"], "Usage_kWh")
        self.assertEqual(result["records"][0]["unit"], "kWh")
        self.assertEqual(result["records"][0]["provenance_label"], "REAL_MEASURED")

    def test_unknown_dataset_or_unverified_field_is_rejected_without_fallback(self):
        with self.assertRaises(KeyError):
            read_canonical_series("not_a_dataset", "steam_output_flow")
        with self.assertRaises(UnsupportedSeriesError):
            read_canonical_series("zenodo_ies", "steam_demand")
        with self.assertRaises(UnsupportedSeriesError):
            read_canonical_series("scidata_boiler", "boiler_outlet_temperature")

    def test_adapter_reports_missing_values_and_irregular_cadence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rel = "fixture.csv"
            path = root / rel
            path.write_text("date,value\n01/01/2024 00:00,1\n01/01/2024 00:02,\n", encoding="utf-8")
            mapping = {"datasets": {"fixture": {
                "source_file": rel,
                "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "provenance_label": "REAL_MEASURED",
                "timestamp": {"source_column": "date", "format": "%d/%m/%Y %H:%M", "sampling_interval_seconds": 60, "timezone": None},
                "fields": [{"source_column": "value", "canonical_field": "fixture_signal", "meaning": "documented fixture field", "source_unit": "source unit", "unit_status": "source_documented"}],
                "transformation_history": ["fixture read"]
            }}}
            mapping_path = root / "mapping.json"
            mapping_path.write_text(json.dumps(mapping), encoding="utf-8")
            with patch.object(service, "ROOT", root), patch.object(service, "MAPPING_PATH", mapping_path):
                service._parse_series_rows_cached.cache_clear()
                result = read_canonical_series("fixture", "fixture_signal", limit=10)
                repeated = read_canonical_series("fixture", "fixture_signal", offset=None, limit=1)
                cache_info = service._parse_series_rows_cached.cache_info()
            self.assertEqual(result["missing_value_count"], 1)
            self.assertEqual(result["data_quality_status"], "SOURCE_CHECKSUM_MATCH_WITH_IRREGULAR_CADENCE")
            self.assertTrue(result["records"][1]["missing"])
            self.assertIsNone(result["records"][1]["value"])
            self.assertEqual(repeated["records"][0]["source_row_number"], 3)
            self.assertEqual(cache_info.misses, 1)
            self.assertEqual(cache_info.hits, 1)

    def test_checksum_and_schema_failures_are_explicit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "fixture.csv"
            path.write_text("date,other\n01/01/2024 00:00,1\n", encoding="utf-8")
            mapping_path = root / "mapping.json"
            mapping = {"datasets": {"fixture": {
                "source_file": "fixture.csv", "source_sha256": "0" * 64, "provenance_label": "REAL_MEASURED",
                "timestamp": {"source_column": "date", "format": "%d/%m/%Y %H:%M", "sampling_interval_seconds": 60},
                "fields": [{"source_column": "value", "canonical_field": "fixture_signal", "meaning": "fixture", "source_unit": "unknown"}],
                "transformation_history": []
            }}}
            mapping_path.write_text(json.dumps(mapping), encoding="utf-8")
            with patch.object(service, "ROOT", root), patch.object(service, "MAPPING_PATH", mapping_path):
                with self.assertRaisesRegex(DatasetIntegrityError, "SHA-256 mismatch"):
                    read_canonical_series("fixture", "fixture_signal")
                mapping["datasets"]["fixture"]["source_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
                mapping_path.write_text(json.dumps(mapping), encoding="utf-8")
                with self.assertRaisesRegex(DatasetIntegrityError, "source columns are absent"):
                    read_canonical_series("fixture", "fixture_signal")

    def test_capability_gates_keep_demand_and_physical_claims_blocked(self):
        report = build_capabilities()
        self.assertEqual(report["status"], "AUDIT_DERIVED_CAPABILITY_MATRIX")
        capabilities = {item["feature_id"]: item for item in report["features"]}
        self.assertTrue(all(item["status_derivation"] for item in capabilities.values()))
        self.assertFalse(any(item["status"] == "REAL_DATA_READY" and not item["verified_field_evidence"] for item in capabilities.values()))
        self.assertEqual(capabilities["boiler_demand_forecasting"]["status"], "INSUFFICIENT_DATA")
        self.assertEqual(capabilities["steam_leakage_assessment"]["status"], "INSUFFICIENT_DATA")
        self.assertEqual(capabilities["financial_savings_estimation"]["status"], "INSUFFICIENT_DATA")
        self.assertEqual(capabilities["heat_recovery_estimation"]["status"], "SIMULATED_DATA_ONLY")

    def test_copilot_explains_capabilities_from_current_matrix(self):
        from backend.app.modules.copilot.service import answer
        result = answer("Which capabilities are supported by the datasets?")
        self.assertIn("steam_leakage_assessment: INSUFFICIENT_DATA", result["answer"])
        self.assertIn("datasets/audits/feature_capability_matrix.json", result["sources"])
        self.assertEqual(result["provenance_label"], "AUDIT_DERIVED")
        self.assertEqual(result["mode"], "AUDIT_CAPABILITY_RETRIEVAL")
        self.assertTrue(result["evidence"])

    def test_copilot_reports_phase14_models_and_source_specific_metrics(self):
        from backend.app.modules.copilot.service import answer
        result = answer("What are the trained model statuses and metrics?")
        self.assertIn("openml_41170", result["answer"])
        self.assertIn("uci_steel", result["answer"])
        self.assertIn("test MAE", result["answer"])
        self.assertIn("Neither model forecasts plant thermal demand", result["answer"])
        self.assertEqual(result["mode"], "MODEL_EVALUATION_RETRIEVAL")
        for row in result["evidence"]:
            self.assertEqual(row["evaluation_split"], "chronological test")
            self.assertTrue(row["time_range"][0] and row["time_range"][1])
            self.assertTrue(row["unit"])
            self.assertEqual(row["provenance"], "REAL_MEASURED")

    def test_copilot_retrieves_latest_explicit_source_observation_with_unit_and_provenance(self):
        from backend.app.modules.copilot.service import answer
        result = answer("What is the latest stored UCI electricity consumption observation?")
        self.assertIn("uci_steel/electricity_energy_consumption", result["answer"])
        self.assertIn("kWh", result["answer"])
        self.assertIn("not a live reading", result["answer"])
        self.assertEqual(result["provenance_label"], "REAL_MEASURED")
        self.assertTrue(any("Steel_industry_data.csv" in source for source in result["sources"]))
        self.assertEqual(result["mode"], "MEASURED_SERIES_RETRIEVAL")
        self.assertEqual(result["evidence"][0]["unit"], "kWh")
        self.assertEqual(result["evidence"][0]["time_range"][0], result["evidence"][0]["time_range"][1])

    def test_copilot_lists_dataset_catalogue_with_provenance(self):
        from backend.app.modules.copilot.service import answer
        result = answer("List the audited datasets and provenance")
        self.assertIn("zenodo_ies", result["answer"])
        self.assertIn("REAL_MEASURED", result["answer"])
        self.assertEqual(result["provenance_label"], "MIXED_SOURCE_PROVENANCE")
        self.assertTrue(all(row["audit_time"] and row["unit"] and row["time_range"] for row in result["evidence"]))

    def test_copilot_gives_required_ingestion_fields_for_unavailable_plant_demand(self):
        from backend.app.modules.copilot.service import answer
        result = answer("What is our plant thermal demand?")
        self.assertEqual(result["mode"], "INSUFFICIENT_REAL_DATA")
        self.assertIn("plant thermal/steam demand target", result["missing_fields"])
        self.assertIn("staging audit", result["ingestion_action"])
        self.assertNotIn("DIGITAL_TWIN_SYNTHETIC", result["answer"])

    def test_copilot_blocks_what_if_without_measured_source_load_data(self):
        from backend.app.modules.copilot.service import answer
        result = answer("Compare the scenario", what_if={"source_availability_fraction": 1,
                        "exchanger_efficiency_fraction": 0.72, "demand_multiplier": 1, "recovery_enabled": True})
        self.assertEqual(result["mode"], "INSUFFICIENT_REAL_DATA")
        self.assertTrue(result["missing_fields"])
        self.assertNotIn("DIGITAL_TWIN_SYNTHETIC", result["answer"])

    def test_copilot_api_response_schema_preserves_evidence_and_ingestion_fields(self):
        import sys
        from pathlib import Path
        backend_path = str(Path(__file__).resolve().parents[1] / "backend")
        if backend_path not in sys.path:
            sys.path.insert(0, backend_path)
        from app.api.phase9 import CopilotResponse
        from backend.app.modules.copilot.service import answer
        result = answer("What is our plant thermal demand?")
        response = CopilotResponse.model_validate(result)
        self.assertEqual(response.mode, "INSUFFICIENT_REAL_DATA")
        self.assertTrue(response.missing_fields)
        self.assertTrue(response.ingestion_action)


if __name__ == "__main__":
    unittest.main()
