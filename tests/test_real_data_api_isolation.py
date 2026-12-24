"""Direct API contract tests that do not open local TCP sockets."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.api.phase9 import (  # noqa: E402
    WhatIfInput, optimisation_allocations, optimisation_scenarios, optimisation_what_if,
    measured_digital_twin_state, forecasting, system_overview, thermosync_compatibility, thermosync_loads, thermosync_recovery,
    thermosync_sources,
)
from app.api.model_development import lbnl_anomaly, model_registry, model_status  # noqa: E402
from app.modules.digital_twin.router import (  # noqa: E402
    ConditionsPatch, advance_simulation, get_telemetry, get_twin_state, update_conditions,
)
from app.modules.copilot.service import answer  # noqa: E402


class RealDataApiIsolationTests(unittest.TestCase):
    def test_overview_has_only_unavailable_plant_kpis_and_real_source_observations(self):
        result = system_overview()
        self.assertEqual(result["status"], "INSUFFICIENT_REAL_DATA")
        self.assertEqual(result["provenance"], "NONE")
        self.assertFalse(result["data_available"])
        self.assertNotIn("synthetic_scenario_kpis", result)
        for field in ("external_thermal_supply_kw", "recoverable_waste_heat_kw", "thermal_demand_kw",
                      "scenario_external_energy_reduction_kwh"):
            self.assertIsNone(result[field])
        self.assertTrue(all(row["provenance_label"] == "REAL_MEASURED" for row in result["verified_source_observations"]))

    def test_thermosync_and_optimisation_operational_routes_return_no_scenario_values(self):
        responses = [thermosync_sources(), thermosync_loads(), thermosync_compatibility(), thermosync_recovery(),
                     optimisation_scenarios(), optimisation_allocations("recovery_enabled")]
        for result in responses:
            self.assertEqual(result["status"], "INSUFFICIENT_REAL_DATA")
            self.assertEqual(result["provenance"], "NONE")
            self.assertFalse(result["data_available"])
            self.assertTrue(result["missing_requirements"])
            self.assertNotIn("DIGITAL_TWIN_SYNTHETIC", json.dumps(result))
        self.assertFalse(responses[3]["data"]["calculation_performed"])
        self.assertIsNone(responses[3]["data"]["recoverable_power_kw"])

    def test_what_if_and_digital_twin_mutations_do_not_run_simulations(self):
        result = optimisation_what_if(WhatIfInput())
        self.assertEqual(result.status, "INSUFFICIENT_REAL_DATA")
        self.assertEqual(result.provenance, "NONE")
        self.assertFalse(result.data_available)
        self.assertFalse(result.data["calculation_performed"])
        twin_responses = [get_twin_state(), update_conditions(ConditionsPatch(scenario="normal")),
                          advance_simulation(), get_telemetry()]
        for body in twin_responses:
            self.assertEqual(body["status"], "INSUFFICIENT_REAL_DATA")
            self.assertFalse(body["data_available"])
            self.assertIsNone(body["data"])

    def test_model_status_registry_and_lbnl_scoring_exclude_simulated_models(self):
        registry = model_registry()
        model_ids = {row["model_id"] for row in registry["models"]}
        self.assertEqual(model_ids, {"openml_steam_output_flow_1step", "uci_electricity_usage_1step", "plant_thermal_demand"})
        self.assertIn("lbnl_xgboost_fault_classifier", registry["excluded_benchmark_model_ids"])
        status = model_status()
        self.assertEqual(set(status["experiments"]), {"openml_steam_output_flow_1step", "uci_electricity_usage_1step"})
        self.assertNotIn("lbnl_simulated_fault_classifier", status["experiments"])
        self.assertNotIn("metrics_by_partition", json.dumps(status))
        result = lbnl_anomaly(__import__("app.api.model_development", fromlist=["LbnlAnomalyRequest"]).LbnlAnomalyRequest(
            values={key: 1.0 for key in ("BOI_SW_TEMP_1", "BOI_FLOW_1", "BOI_GAS_CSUM_1", "HWL_SW_TEMP", "HWL_DP", "SEC_POW")}))
        self.assertEqual(result["status"], "INSUFFICIENT_REAL_DATA")
        self.assertIsNone(result["prediction"])

    def test_forecasting_and_measured_twin_responses_do_not_promote_nonplant_data(self):
        forecast = forecasting(horizon_minutes=15)
        self.assertEqual(forecast["status"], "INSUFFICIENT_VERIFIED_TARGET")
        self.assertEqual(forecast["data"]["predictions"]["synthetic_variants"], {})
        self.assertFalse(forecast["data"]["predictions"]["variants"]["xinan_completed_data"]["predictions"])
        twin = measured_digital_twin_state()
        self.assertEqual(twin["status"], "MEASURED_HISTORICAL_SOURCE_RECORDS")
        self.assertTrue(twin["data_available"])
        self.assertFalse(twin["data"]["plant_telemetry"])
        self.assertEqual(twin["data"]["source_scope"], "HISTORICAL_PUBLIC_DATASET_ROLES_NOT_CUSTOMER_PLANT_ASSETS")

    def test_operational_response_bundle_contains_no_synthetic_scenario_output(self):
        responses = [system_overview(), thermosync_sources(), thermosync_loads(), thermosync_compatibility(),
                     thermosync_recovery(), optimisation_scenarios(), optimisation_allocations("recovery_enabled"),
                     optimisation_what_if(WhatIfInput())]
        serialized = json.dumps([response.model_dump() if hasattr(response, "model_dump") else response for response in responses])
        self.assertNotIn("DIGITAL_TWIN_SYNTHETIC", serialized)
        self.assertNotIn("SIMULATED_BENCHMARK", serialized)

    def test_copilot_wont_read_synthetic_reports_or_run_synthetic_what_if(self):
        request = {"source_availability_fraction": 0.5, "exchanger_efficiency_fraction": 0.7,
                   "demand_multiplier": 1.1, "recovery_enabled": True}
        result = answer("Compare recovery scenarios", what_if=request)
        self.assertEqual(result["mode"], "INSUFFICIENT_REAL_DATA")
        self.assertIsNone(result["numerical_analysis"])
        self.assertTrue(result["missing_fields"])
        for question in ("Which source and load are compatible?", "Compare optimisation allocations"):
            response = answer(question)
            self.assertEqual(response["mode"], "INSUFFICIENT_REAL_DATA")
            self.assertFalse(response["evidence"])
            self.assertTrue(response["missing_fields"])


if __name__ == "__main__":
    unittest.main()
