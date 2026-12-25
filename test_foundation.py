import unittest
from benchmark import study
from foundation import evaluate, fraction
from test_analysis import example
from analyze import solve


class Foundation(unittest.TestCase):
    def test_triangles(self):
        for tri, expected in [((0,0,0),0), ((0,0,1),1), ((-1,-1,1),.25),
                              ((-1,1,1),.75), ((-1,0,1),.5)]:
            self.assertEqual(fraction(tri), expected)

    def test_limits_and_units(self):
        data = example()
        data["limits"]["Gravity"]["slope"] = .001
        result = evaluate(data, "Gravity", {"A":[0,-.001], "B":[0,-.005]},
                          dict(max_kPa=15, max_settlement_mm=5))
        checks = result["checks"]
        self.assertEqual(checks["bearing_kPa"]["status"], "OK")
        self.assertEqual(checks["slope"]["ratio"], 2)
        self.assertEqual(checks["differential_mm"]["value"], 4)
        self.assertEqual(checks["slope"]["status"], "NG")

    def test_optional_and_invalid_limits(self):
        data = example()
        summary = dict(max_kPa=20, max_settlement_mm=5)
        data.pop("limits")
        result = evaluate(data, "Gravity", {"A":[0,0]}, summary)
        self.assertTrue(all(c["status"]=="NOT_CHECKED" for c in result["checks"].values()))
        data["limits"] = {"Gravity":{"bearing_kPa":0}}
        with self.assertRaises(ValueError):
            evaluate(data, "Gravity", {}, summary)

    def test_mesh_convergence(self):
        rows = list(study())
        width = 3*(2-120/100)
        for i, exact in [(1, 4*width), (2, 2*100/(4*width))]:
            errors = [abs(row[i]/exact-1) for row in rows]
            self.assertGreater(errors[0], errors[1])
            self.assertGreater(errors[1], errors[2])
            self.assertLess(errors[2], .01)

    def test_report(self):
        r = solve(example(), "Wind")
        self.assertEqual(len(r["foundation"]["pairs"]), 6)
        self.assertEqual(r["foundation"]["checks"]["bearing_kPa"]["status"], "NG")
        self.assertAlmostEqual(r["summary"]["contact_pct"], 62.22, places=2)
