import unittest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from fastapi.testclient import TestClient

from backend.app.main import app


class DataIntegrationApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_dataset_catalog_reports_actual_files_and_provenance(self):
        response = self.client.get("/api/v1/data-integration/datasets")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "AUDITED_LOCAL_DATASETS")
        datasets = {item["dataset_id"]: item for item in body["data"]["datasets"]}
        self.assertGreaterEqual(datasets["openml_41170"]["present_file_count"], 2)
        self.assertEqual(datasets["lbnl_boiler"]["origin"], "SIMULATED_BENCHMARK")
        self.assertEqual(datasets["slide"]["origin"], "SIMULATED_BENCHMARK")

    def test_capability_matrix_is_exposed_with_explicit_states(self):
        response = self.client.get("/api/v1/data-integration/capabilities")
        self.assertEqual(response.status_code, 200)
        rows = {item["feature_id"]: item for item in response.json()["data"]["features"]}
        self.assertEqual(rows["boiler_demand_forecasting"]["status"], "INSUFFICIENT_DATA")
        self.assertEqual(rows["heat_recovery_estimation"]["status"], "SIMULATED_DATA_ONLY")
        self.assertIn("required_units", rows["steam_leakage_assessment"])

    def test_real_series_has_source_hash_and_no_synthetic_label(self):
        response = self.client.get("/api/v1/data-integration/datasets/uci_steel/series/electricity_energy_consumption?limit=2")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "REAL_DATA_READY")
        self.assertEqual(body["provenance_label"], "REAL_MEASURED")
        self.assertEqual(body["data"]["source_unit"], "kWh")
        self.assertEqual(len(body["data"]["records"]), 2)
        self.assertTrue(body["data"]["source_sha256"])

    def test_unverified_series_is_gated_without_synthetic_fallback(self):
        response = self.client.get("/api/v1/data-integration/datasets/zenodo_ies/series/steam_demand")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["detail"]["code"], "verified_series_unavailable")

    def test_tail_series_is_bounded_and_retains_historical_timestamps(self):
        response = self.client.get("/api/v1/data-integration/datasets/uci_steel/series/electricity_energy_consumption/tail?limit=7")
        self.assertEqual(response.status_code, 200)
        rows = response.json()["data"]["records"]
        self.assertEqual(len(rows), 7)
        self.assertTrue(rows[0]["timestamp"])
        self.assertEqual(response.json()["provenance_label"], "REAL_MEASURED")

    def test_data_quality_endpoint_includes_dataset_catalog_and_capabilities(self):
        response = self.client.get("/api/v1/data-quality")
        self.assertEqual(response.status_code, 200)
        body = response.json()["data"]
        self.assertEqual(body["dataset_catalog_status"], "AUDITED_LOCAL_DATASETS")
        self.assertGreaterEqual(len(body["datasets"]), 7)
        self.assertGreaterEqual(len(body["capabilities"]), 11)


if __name__ == "__main__":
    unittest.main()
