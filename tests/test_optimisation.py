import unittest

from backend.app.modules.optimisation.engine import (
    HeatEdge, HeatLoad, HeatSource, LinearThermalOptimizer,
)
from backend.app.modules.optimisation.pipeline import build

DAY = ((0.0, 24.0),)


def source(capacity=100.0, *, temp=250.0, schedule=DAY, available=True):
    return HeatSource("waste", capacity, temp, schedule, available)


def load(name="load", demand=100.0, *, temp=100.0, schedule=DAY):
    return HeatLoad(name, demand, temp, schedule)


def edge(l="load", cap=100.0, *, approach=15.0, s="waste"):
    return HeatEdge(s, l, cap, approach)


class OptimisationTests(unittest.TestCase):
    def setUp(self):
        self.solver = LinearThermalOptimizer()

    def solve(self, sources=None, loads=None, edges=None, **kwargs):
        return self.solver.optimize(sources or [source()], loads or [load()], edges or [edge()],
                                    horizon_hours=kwargs.pop("horizon_hours", 24),
                                    external_supply_capacity_kw=kwargs.pop("external_kw", 1000), **kwargs)

    def test_feasible_allocation_satisfies_load_and_validates(self):
        result = self.solve()
        self.assertEqual(result["solver_status"], "OPTIMAL")
        self.assertEqual(result["waste_heat_allocation_energy_kwh"]["waste->load"], 2400)
        self.assertEqual(result["average_power_kw"]["external_supply"], 0)
        self.assertTrue(result["constraint_validation"]["valid"])

    def test_source_capacity_limits_and_no_double_counting(self):
        result = self.solve(loads=[load("a"), load("b")], edges=[edge("a"), edge("b")])
        self.assertLessEqual(result["average_power_kw"]["waste_heat_allocated"], 100)
        self.assertAlmostEqual(result["average_power_kw"]["external_supply"], 100)
        self.assertTrue(result["constraint_validation"]["valid"])

    def test_temperature_approach_rejects_incompatible_edge(self):
        result = self.solve(sources=[source(temp=110)], loads=[load(temp=100)], edges=[edge(approach=15)])
        self.assertEqual(result["average_power_kw"]["waste_heat_allocated"], 0)
        self.assertEqual(result["average_power_kw"]["external_supply"], 100)

    def test_schedule_restriction_and_no_overlap(self):
        result = self.solve(sources=[source(schedule=((0, 12),))],
                            loads=[load(schedule=((12, 24),))], external_kw=0)
        self.assertEqual(result["solver_status"], "INFEASIBLE")
        self.assertTrue(result["infeasibility_explanations"])

    def test_unavailable_source_and_zero_recoverable_heat(self):
        unavailable = self.solve(sources=[source(available=False)])
        zero = self.solve(sources=[source(capacity=0)])
        for result in (unavailable, zero):
            self.assertEqual(result["average_power_kw"]["waste_heat_allocated"], 0)
            self.assertEqual(result["average_power_kw"]["external_supply"], 100)

    def test_infeasible_demand_and_explicit_unmet_slack(self):
        result = self.solve(sources=[source(capacity=0)], edges=[edge(cap=0)], external_kw=25)
        self.assertEqual(result["solver_status"], "INFEASIBLE")
        slack = self.solve(sources=[source(capacity=0)], edges=[edge(cap=0)], external_kw=25, allow_unmet=True)
        self.assertEqual(slack["solver_status"], "OPTIMAL")
        self.assertEqual(slack["average_power_kw"]["unmet_demand"], 75)
        self.assertTrue(slack["constraint_validation"]["valid"])

    def test_missing_inputs_block_solver(self):
        result = self.solve(sources=[source(schedule=None)])
        self.assertEqual(result["solver_status"], "INSUFFICIENT_INPUTS")
        self.assertEqual(result["solver"], "not invoked")

    def test_recovery_improves_objective_over_baseline(self):
        baseline = self.solve(recovery_enabled=False)
        recovered = self.solve()
        self.assertLess(recovered["objective"]["value_weighted_kwh_equivalent"],
                        baseline["objective"]["value_weighted_kwh_equivalent"])
        self.assertAlmostEqual(recovered["objective"]["components_weighted_kwh_equivalent"]["external_energy"], 0)

    def test_constraint_validator_detects_violation(self):
        violations = self.solver.validate([source(capacity=20)], [load(demand=100)], [edge(cap=100)],
                    {("waste", "load"): 2400}, {}, {}, horizon_hours=24,
                    external_supply_capacity_kw=0, recovery_enabled=True)
        self.assertFalse(violations["valid"])
        self.assertTrue(any("capacity exceeded" in item for item in violations["violations"]))

    def test_pipeline_reproducibility_and_synthetic_only(self):
        first, second = build(), build()
        self.assertEqual(first, second)
        self.assertEqual(first["real_status"], "INSUFFICIENT_VERIFIED_INPUTS")
        self.assertTrue(all(s.get("provenance_label") in (None, "DIGITAL_TWIN_SYNTHETIC") for s in first["scenarios"]))
        self.assertTrue(all(s["constraint_validation"]["valid"] for s in first["scenarios"] if s["status"] == "OPTIMAL"))


if __name__ == "__main__":
    unittest.main()
