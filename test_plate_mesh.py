import unittest

from analyze import build
from mesh import validate_plates
from test_web_models import BASE, model


class PlateMesh(unittest.TestCase):
    def test_octagon_boundary(self):
        data = model(dict(BASE, FY=-100, MZ=120, mesh=.25, footprint="octagon"))
        m, _, soil, _ = build(data)
        self.assertEqual(len(m.quads), 292)
        self.assertEqual(len(soil), 329)
        for q in m.quads.values():
            self.assertEqual(len({n.name for n in (q.i_node,q.j_node,q.m_node,q.n_node)}), 4)

    def test_faces(self):
        square = [(0,0),(1,0),(1,1),(0,1)]
        validate_plates([("Q",square),("T",[(1,0),(2,0),(1,1)])])
        for bad in [square+[(0,.5)], [(0,0),(1,0),(1,1),(.8,.3)], square[:3]+[(0,0)]]:
            with self.assertRaises(ValueError):
                validate_plates([("bad",bad)])
        with self.assertRaises(ValueError):
            validate_plates([("Q",square),("T",[(1,0),(2,0),(1,.5)])])
