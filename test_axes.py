import unittest
import numpy as np
from test_analysis import example
from analyze import build,solve


class AxisTests(unittest.TestCase):
    def test_solver_basis(self):
        d=example()
        d["members"].update(down=["G","C"],inclined=["A","F"])
        del d["members"]["C3"]
        m,*_=build(d)
        for part in [*m.members.values(),*m.quads.values()]:
            r=part.T()[:3,:3]
            np.testing.assert_allclose(r@r.T,np.eye(3),atol=1e-12)
            self.assertAlmostEqual(np.linalg.det(r),1)
        np.testing.assert_allclose(m.members["C1"].T()[:3,:3],[[0,1,0],[-1,0,0],[0,0,1]])
        np.testing.assert_allclose(m.members["down"].T()[:3,:3],[[0,-1,0],[1,0,0],[0,0,1]])
        np.testing.assert_allclose(m.members["B1"].T()[:3,:3],np.eye(3))
        r=m.members["inclined"].T()
        self.assertGreater(r[1,1],0)
        self.assertAlmostEqual(r[2,1],0)
        np.testing.assert_allclose(next(iter(m.quads.values())).T()[:3,:3],
                                   [[1,0,0],[0,0,1],[0,-1,0]])

    def test_beta_and_local_loads(self):
        d=example()
        d["beta"]={"C1":90}
        d["frame"]["Iy"]*=2
        d["member_loads"]={"D":[["C1","Point","Fy",3,1,1,0,0,0],
                                ["C1","UDL","Fy",2,0,1,0,0,0]]}
        r=solve(d,"Gravity")
        np.testing.assert_allclose(r["axes"]["members"]["C1"],[[0,1,0],[0,0,1],[1,0,0]],atol=1e-12)
        for load in d["member_loads"]["D"]:
            load[2]="FZ"
        other=solve(d,"Gravity")
        np.testing.assert_allclose(r["nodes"]["E"],other["nodes"]["E"],atol=1e-10)
        d["beta"]={}
        self.assertGreater(np.linalg.norm(np.subtract(other["nodes"]["E"],solve(d,"Gravity")["nodes"]["E"])),1e-9)
