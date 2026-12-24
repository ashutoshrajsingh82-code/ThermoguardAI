import json
import unittest

from backend.app.modules.thermosync.engine import (
    HeatAssessmentEngine, HeatLoad, HeatSource, OperatingSchedule, Quantity, heat_balance_kw,
)
from backend.app.modules.thermosync.pipeline import build


P = "DIGITAL_TWIN_SYNTHETIC"
DAY = OperatingSchedule(((0, 24),), 24, "ASSUMED")


def q(value, unit, status="ASSUMED"):
    return Quantity(value, unit, status, P)


def source(*, available=True, flow=1.0, effectiveness=1.0, schedule=DAY, cap=None):
    return HeatSource("s", "test source", q(200, "degC"), schedule, P, "synthetic fixture",
                      q(flow, "kg/s"), q(4000, "J/(kg*K)"), q(50, "degC"),
                      q(cap, "kW") if cap is not None else None,
                      q(effectiveness, "fraction"), available)


def load(name="l", temp=100, power=1000, schedule=DAY):
    return HeatLoad(name, q(temp, "degC"), q(power, "kW"), q(temp, "degC"), schedule, P, "synthetic fixture")


class ThermoSyncTests(unittest.TestCase):
    def setUp(self):
        self.engine = HeatAssessmentEngine(q(10, "K"))

    def test_heat_balance_and_effectiveness(self):
        self.assertEqual(heat_balance_kw(q(2, "kg/s"), q(4000, "J/(kg*K)"), q(200, "degC"), q(100, "degC")), 800)
        result = self.engine.match([source(effectiveness=.8)], [load()], horizon_hours=1, scenario_name="e")
        # Minimum approach (110 C hot-side floor) limits duty to 360 kW gross.
        self.assertAlmostEqual(result["total_recoverable_power_kw_peak"], 288)

    def test_temperature_compatibility_and_minimum_approach(self):
        self.assertTrue(self.engine.compatibility(source(), load(temp=190))["temperature_compatible"])
        pair = self.engine.compatibility(source(), load(temp=191))
        self.assertFalse(pair["temperature_compatible"])
        self.assertEqual(pair["standalone_recoverable_power_kw"], 0)

    def test_source_outlet_respects_approach_and_floor(self):
        result = self.engine.match([source()], [load(temp=100)], horizon_hours=1, scenario_name="floor")
        outlet = result["source_load_matches"][0]["minimum_source_outlet_temperature_c"]
        self.assertGreaterEqual(outlet, 110)

    def test_unavailable_source_and_nonoverlap(self):
        self.assertEqual(self.engine.match([source(available=False)], [load()], horizon_hours=1, scenario_name="off")["total_recovered_energy_kwh"], 0)
        other = OperatingSchedule(((12, 24),), 24, "ASSUMED")
        self.assertEqual(self.engine.match([source(schedule=OperatingSchedule(((0, 12),), 24, "ASSUMED"))], [load(schedule=other)], horizon_hours=24, scenario_name="time")["total_recovered_energy_kwh"], 0)

    def test_double_counting_prevention_across_loads_and_power_cap(self):
        result = self.engine.match([source(cap=100)], [load("a", temp=80, power=1000), load("b", temp=90, power=1000)], horizon_hours=1, scenario_name="two")
        self.assertLessEqual(result["total_recoverable_power_kw_peak"], 100)
        self.assertLessEqual(sum(pair["recovered_energy_kwh"] for pair in result["source_load_matches"]), 100)

    def test_insufficient_data_and_unit_validation(self):
        missing = HeatSource("m", "unknown", Quantity(None, "degC", "UNAVAILABLE", P), DAY, P, "unknown")
        with self.assertRaisesRegex(ValueError, "INSUFFICIENT_DATA"):
            self.engine.compatibility(missing, load())
        with self.assertRaisesRegex(ValueError, "Unsupported unit"):
            heat_balance_kw(q(1, "lb/s"), q(4000, "J/(kg*K)"), q(200, "degC"), q(100, "degC"))

    def test_reproducibility(self):
        first = build()
        second = build()
        self.assertEqual(first, second)
        self.assertEqual(json.dumps(first["scenarios"], sort_keys=True), json.dumps(second["scenarios"], sort_keys=True))


if __name__ == "__main__":
    unittest.main()
