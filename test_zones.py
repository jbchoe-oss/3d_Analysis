import unittest
from test_analysis import example
from analyze import solve


class SoilZones(unittest.TestCase):
    def test_boundary(self):
        d = example()
        d["zones"] = {"east": [2,4,0,4,60000]}
        r = solve(d,"Gravity")
        points = r["springs"]
        self.assertAlmostEqual(sum(p["stiffness"] for p in points),720000)
        self.assertAlmostEqual(r["summary"]["reaction_kN"],100)
        for p in points:
            if p["x"] == 2:
                self.assertAlmostEqual(p["stiffness"]/p["area_m2"],45000)
                self.assertAlmostEqual(p["peak_kPa"],60*p["settlement_mm"])

    def test_overlap(self):
        d = example()
        d["zones"] = {"a":[0,2,0,4,1],"b":[1,3,0,2,1]}
        with self.assertRaisesRegex(ValueError,"Overlapping"):
            solve(d,"Gravity")
