import json
import unittest
from pathlib import Path

from analyze import solve


def example():
    return json.loads(Path(__file__).with_name("example.json").read_text())


class Integration(unittest.TestCase):
    def test_gravity(self):
        r = solve(example(), "Gravity")
        self.assertEqual(len(r["members"]), 8)
        self.assertEqual(len(r["plates"]), 64)
        self.assertAlmostEqual(r["summary"]["contact_m2"], 16)
        self.assertEqual(r["summary"]["uplift_nodes"], 0)
        self.assertAlmostEqual(r["summary"]["reaction_kN"], 100)
        self.assertAlmostEqual(abs(r["members"]["C1"][0][0]), 25)
        self.assertLess(r["nodes"]["E"][1], r["nodes"]["A"][1])
        for p in r["springs"]:
            self.assertAlmostEqual(p["pressure_kPa"], 30*p["settlement_mm"])

    def test_overturning_and_reversal(self):
        a, b = [solve(example(), c) for c in ("Wind", "Reverse")]
        for r in (a, b):
            s = r["summary"]
            self.assertGreater(s["uplift_nodes"], 0)
            self.assertAlmostEqual(s["reaction_kN"], 100)
            self.assertAlmostEqual(s["contact_m2"]+s["uplift_m2"], 16)
            self.assertLess(max(map(abs, r["residual"])), 1e-6)
            for p in r["springs"]:
                self.assertGreaterEqual(p["reaction_kN"][1], -1e-8)
                if p["uplift"]:
                    self.assertAlmostEqual(p["pressure_kPa"], 0)
        mirror = {(4-p["x"],p["z"]):p for p in b["springs"]}
        for p in a["springs"]:
            self.assertAlmostEqual(p["pressure_kPa"],mirror[p["x"],p["z"]]["pressure_kPa"])
        self.assertAlmostEqual(sum((p["x"]-2)*p["reaction_kN"][1] for p in a["springs"]),120)

    def test_single_column_eccentric(self):
        d = example()
        d.update(nodes={"i":[2,0,2],"j":[2,3,2]}, members={"column":["i","j"]},
                 loads={"D":[["j","FY",-100],["j","MZ",120]]})
        d["mat"]["mesh"] = 1
        r = solve(d, "Gravity")
        self.assertEqual(r["summary"]["uplift_nodes"], 10)
        self.assertAlmostEqual(sum((p["x"]-2)*p["reaction_kN"][1] for p in r["springs"]),-120)

    def test_invalid_soil(self):
        d = example()
        d["mat"]["ks"] = -1
        with self.assertRaises(ValueError):
            solve(d, "Gravity")

    def test_no_downward_force(self):
        d = example()
        d["combinations"]["Wind"] = {"W":1}
        with self.assertRaisesRegex(ValueError, "downward"):
            solve(d, "Wind")
