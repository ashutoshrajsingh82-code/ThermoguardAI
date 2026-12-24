import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.api.phase9 import SystemOverview, system_overview


class SystemOverviewRealDataTests(unittest.TestCase):
    def test_plant_kpis_are_gated_and_no_scenario_values_are_returned(self):
        result = system_overview()
        self.assertEqual(result["status"], "INSUFFICIENT_REAL_DATA")
        self.assertEqual(result["provenance"], "NONE")
        self.assertFalse(result["data_available"])
        for key in ("external_thermal_supply_kw", "recoverable_waste_heat_kw", "thermal_demand_kw", "scenario_external_energy_reduction_kwh"):
            self.assertIsNone(result[key], key)
        self.assertNotIn("synthetic_scenario_kpis", result)

    def test_only_audited_mapped_source_series_are_in_real_observation_list(self):
        result = SystemOverview.model_validate(system_overview())
        rows = result.verified_source_observations
        self.assertEqual({(row["dataset_id"], row["field"]) for row in rows}, {
            ("openml_41170", "steam_output_flow"),
            ("openml_41170", "steam_output_temperature"),
            ("uci_steel", "electricity_energy_consumption"),
        })
        for row in rows:
            self.assertEqual(row["provenance_label"], "REAL_MEASURED")
            self.assertTrue(row["source_file"])
            self.assertTrue(row["source_sha256"])
            self.assertTrue(row["unit"])
            self.assertTrue(row["timestamp"])
            self.assertEqual(row["freshness_status"], "HISTORICAL_STATIC_SOURCE_NOT_LIVE")


if __name__ == "__main__":
    unittest.main()
