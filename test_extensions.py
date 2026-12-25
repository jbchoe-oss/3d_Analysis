import json
import unittest
import math
from pathlib import Path
import numpy as np
from test_analysis import example
from analyze import solve,build
from capacity import DEFAULT,section,properties,surface


class Extensions(unittest.TestCase):
    def test_planar(self):
        d=json.loads(Path(__file__).with_name("portal.json").read_text())
        for plane in ["XY","ZY"]:
            if plane=="ZY":
                d["nodes"]={k:[z,y,x] for k,(x,y,z) in d["nodes"].items()}
                d["settings"]["plane"]=plane
                for row in d["loads"]["W"]:
                    row[1]="FZ"
            r=solve(d,"Wind")
            self.assertAlmostEqual(r["summary"]["reaction_kN"],100)
            self.assertEqual(r["nodes"]["C"][2 if plane=="XY" else 0],0)
        d["loads"]["D"].append(["C","FX",10])
        with self.assertRaises(ValueError):
            build(d)

    def test_boundary(self):
        d=example()
        d["settings"]={"auto":False}
        with self.assertRaises(ValueError):
            build(d)
        d["supports"]={"A":["DX","DZ"],"B":["DZ"]}
        r=solve(d,"Wind")
        self.assertAlmostEqual(sum(p["total"][0] for p in r["restraints"].values()),-40)

    def test_fixed_base(self):
        d=example()
        d["supports"]={k:["DX","DY","DZ","RX","RY","RZ"] for k in "ABCD"}
        r=solve(d,"Gravity")
        self.assertAlmostEqual(r["summary"]["fixed_vertical_kN"],100)
        self.assertIsNone(r["summary"]["mean_contact_kPa"])
        self.assertEqual(r["foundation"]["checks"]["bearing_kPa"]["status"],"NOT_CHECKED")

    def test_shapes(self):
        d=example()
        for kind,expected in [("octagon",32*(math.sqrt(2)-1)),("circle",64*math.sin(math.pi/16)),("polygon",14)]:
            d["shape"]=dict(type=kind,vertices=[[0,0],[4,0],[4,4],[2.5,4],[2.5,2],[1.5,2],[1.5,4],[0,4]])
            r=solve(d,"Gravity")
            self.assertAlmostEqual(r["summary"]["contact_m2"],expected)
            self.assertAlmostEqual(sum(p["area_m2"] for p in r["springs"]),expected)
            self.assertLess(max(map(abs,r["residual"])),1e-6)

    def test_sections(self):
        for kind in ("rectangle","circle","octagon","polygon"):
            spec=dict(DEFAULT,type=kind,vertices=[[0,0],[500,0],[450,400],[0,400]],
                      bars=[[50,50],[420,50],[50,350],[370,350]])
            poly,bars=section(spec)
            grid=surface(spec)
            steel=len(bars)*math.pi*100
            self.assertAlmostEqual(grid[0,0,0],-steel*.4)
            self.assertAlmostEqual(grid[0,-1,0],((poly.area-steel)*.85*28+steel*400)/1000)
            np.testing.assert_allclose(grid[0],grid[-1],atol=1e-7)
            if kind=="rectangle":
                self.assertAlmostEqual(properties(poly)[1],.4*.5**3/12)

    def test_member_loads(self):
        d=example()
        for kind,p in [("Point",10),("UDL",15)]:
            d["member_loads"]={"D":[["C1",kind,"FY",-10,.5,1,.1,0,0]]}
            r=solve(d,"Gravity")
            pts=r["springs"]
            self.assertAlmostEqual(sum(t["reaction_kN"][1] for t in pts),100+p)
            self.assertAlmostEqual(sum(t["x"]*t["reaction_kN"][1] for t in pts),200+1.1*p)
            self.assertGreater(len(r["stations"]["C1"]),40)
