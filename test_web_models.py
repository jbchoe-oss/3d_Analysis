import unittest
from webapp import model
from analyze import solve

BASE = dict(layout="single",X=4,Z=4,height=3,thickness=.6,ks=30000,
            mesh=.5,FY=100,FX=0,MZ=0,allowable=25)


class SupportCases(unittest.TestCase):
    def run_case(self, **options):
        return solve(model({**BASE,**options}),"Service")

    def test_compression_rejects_uplift(self):
        with self.assertRaisesRegex(ValueError,"downward"):
            self.run_case()

    def test_tension_rejects_downward(self):
        with self.assertRaisesRegex(ValueError,"upward"):
            self.run_case(spring="tension",FY=-100)

    def test_pull(self):
        for spring in ("both","tension"):
            r=self.run_case(spring=spring)
            self.assertAlmostEqual(r["summary"]["reaction_kN"],-100,4)
            self.assertAlmostEqual(r["summary"]["max_kPa"],0,5)

    def test_mixed(self):
        r=self.run_case(spring="both",FY=-100,MZ=120)
        q=[n["signed_kPa"] for n in r["springs"]]
        self.assertLess(min(q),0)
        self.assertGreater(max(q),0)

    def test_anchor(self):
        r=self.run_case(anchor=100000)
        self.assertAlmostEqual(r["summary"]["reaction_kN"],0,5)
        for name in ("Anchor11","Anchor12","Anchor21","Anchor22"):
            self.assertAlmostEqual(r["restraints"][name]["total"][1],-25,4)
        r=self.run_case(anchor=100000,FY=-100)
        self.assertAlmostEqual(r["summary"]["fixed_vertical_kN"],0,5)

    def test_transfer(self):
        r=self.run_case(connection="H",FY=-100)
        self.assertEqual(len(r["members"]),7)
        self.assertAlmostEqual(r["summary"]["reaction_kN"],100,4)

class WebFootprints(unittest.TestCase):
    def case(self,**kwargs):
        return model({**BASE,"FY":-100,"gammaC":24,"gammaS":18,"gammaG":22,
                      "ground":0,"tog":1.05,"water":-.5,"soilHeight":1,"grout":.05,
                      "weight":"on","showLevels":"on","showWater":"on","pedestal":"rectangle",
                      "pw":.4,"pd":.5,**kwargs})

    def test_dead_loads(self):
        d=self.case()
        self.assertEqual(d["nodes"]["j"][1],2)
        r=solve(d,"Service")
        self.assertAlmostEqual(r["summary"]["reaction_kN"],
                               100+16*.6*24+15.8*18+.2*2*24+.2*.05*22,4)
        self.assertAlmostEqual(d["foundation_options"]["pedestal"]["A"],.2)

    def test_shapes_and_balance(self):
        for f,p in [("circle","octagon"),("octagon","circle"),("polygon","polygon"),("ring","rectangle")]:
            with self.subTest(footprint=f):
                d=self.case(footprint=f,inner=2,pedestal=p,profile="0,0;.5,0;.3,.4;0,.4",
                            boundary="0,0;4,0;4,3;3,3;3,4;0,4")
                r=solve(d,"Service")
                self.assertAlmostEqual(r["summary"]["reaction_kN"],
                                       100+sum(d["foundation_options"]["weights"].values()),3)
                if f=="ring":
                    self.assertTrue(all((n["x"]-2)**2+(n["z"]-2)**2>=.99999 for n in r["springs"]))

    def test_size(self):
        p=self.case()["foundation_options"]["pedestal"]
        wide=self.case(pw=.8)["foundation_options"]["pedestal"]
        self.assertAlmostEqual(wide["A"],2*p["A"])
        self.assertAlmostEqual(wide["Iz"],8*p["Iz"])
        with self.assertRaises(ValueError):
            self.case(footprint="ring",inner=4)

    def test_tie_connections(self):
        d=self.case(layout="frame",links="12",ties="custom",tieWidth=.3,tieDepth=.45,tieOffset=.2)
        options=d["foundation_options"]
        self.assertAlmostEqual(options["ties"]["top"],.2)
        self.assertEqual(d["members"]["TG1"],["J1","J2"])
        self.assertAlmostEqual(d["nodes"]["J2"][1],.975)
        self.assertNotIn("TG3",d["members"])
        self.assertAlmostEqual(options["weights"]["girder"],(1.6+1.5)*.3*.45*24)
        r=solve(d,"Service")
        self.assertAlmostEqual(r["summary"]["reaction_kN"],400+sum(options["weights"].values()),4)
