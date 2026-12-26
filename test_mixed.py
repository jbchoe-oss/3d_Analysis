import json
from pathlib import Path
import unittest
from mixed import build_example
from analyze import solve


class MixedModel(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads(Path(__file__).with_name("web").joinpath("example.json").read_text())

    def test_balance(self):
        model = build_example(self.spec)
        result = solve(model, "Service")
        expected = sum(model["foundation_options"]["weights"].values()) + 1300
        self.assertAlmostEqual(result["summary"]["reaction_kN"], expected, places=4)
        self.assertEqual(len(result["plates"]), 192)
        self.assertEqual(len(model["foundation_options"]["posts"]), 4)

    def test_both_ends(self):
        build_example(self.spec)
        self.spec["beams"][1]["el"] = .31
        with self.assertRaisesRegex(ValueError, "P2 TOC"):
            build_example(self.spec)
        self.spec["beams"][1]["el"] = .30
        self.spec["grout"] = .01
        with self.assertRaisesRegex(ValueError, "P2 TOC"):
            build_example(self.spec)

    def test_different_tie_axes(self):
        self.spec["beams"][1]["el"] = .28
        m = build_example(self.spec)
        self.assertNotEqual(m["members"]["TG1"][1], m["members"]["TG2"][0])
