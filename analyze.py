"""3D frame and compression-only mat analysis. Units: kN, m, rad."""
import mesh as mesher
from frame import restraints, stations, member_load
from foundation import areas, evaluate
import argparse
import json
import math
from pathlib import Path

import numpy as np
from Pynite import FEModel3D

DOFS = ("FX", "FY", "FZ", "MX", "MY", "MZ")


def number(x):
    if type(x) not in (int, float) or not math.isfinite(x):
        raise ValueError(f"Invalid number: {x}")
    return x


def positive(x):
    if number(x) <= 0:
        raise ValueError(f"Expected positive value: {x}")
    return x


def build(data):
    if set(data) - {"limits","zones","supports","settings","column","shape","member_loads","beta"} != {"mat", "frame", "nodes", "members", "loads", "combinations"}:
        raise ValueError("Check model keys against example.json")
    if set(data["mat"]) != {"X","Z","thickness","mesh","ks","E","nu"} or set(data["frame"]) != {"E","nu","A","Iy","Iz","J"}:
        raise ValueError("Check mat and frame properties against example.json")
    m = FEModel3D()
    mat, frame = data["mat"], data["frame"]
    for name, prop in [("concrete", mat), ("frame", frame)]:
        e, nu = positive(prop["E"]), number(prop["nu"])
        if not -1 < nu < 0.5:
            raise ValueError("Invalid Poisson ratio")
        m.add_material(name, e, e / (2 * (1 + nu)), nu, 0)
    m.add_section("section", *(positive(frame[k]) for k in ("A", "Iy", "Iz", "J")))
    X, Z, t, mesh, ks = (positive(mat[k]) for k in ("X", "Z", "thickness", "mesh", "ks"))
    coords = data["nodes"]
    bases = []
    for xyz in coords.values():
        x, y, z = map(number, xyz)
        if y < 0 or (y == 0 and not (0 <= x <= X and 0 <= z <= Z)):
            raise ValueError("Invalid frame base or elevation")
        if y == 0:
            bases.append((x, z))
    if not bases or len(set(map(tuple, coords.values()))) != len(coords):
        raise ValueError("Missing base or duplicate coordinates")
    xs, zs = zip(*bases)
    zones = []
    xs, zs = set(xs), set(zs)
    for rect in data.get("zones", {}).values():
        a,b,c,d,k = map(number,rect)
        if not (0 <= a < b <= X and 0 <= c < d <= Z and k > 0):
            raise ValueError("Expected zone [xmin,xmax,zmin,zmax,ks] within mat")
        for i,j,u,v,_ in zones:
            if max(i,a)<min(j,b) and max(c,u)<min(d,v):
                raise ValueError("Overlapping soil zones")
        zones.append((a,b,c,d,k))
        xs.update((a,b))
        zs.update((c,d))
    polygon = mesher.outline(mat,data.get("shape",{}))
    if data.get("shape",{}).get("type","rectangle")=="rectangle":
        m.add_mat_foundation("mat", mesh, X, Z, t, "concrete", ks,
                             x_control=sorted(set(xs) | {X/2}), y_control=sorted(set(zs) | {Z/2}))
        mat_model = m.mats["mat"]
        mat_model.generate()
        soil = list(mat_model.nodes.values())

    else:
        soil = mesher.generate(m,polygon,mat,xs,zs)

    def joint(x, z):
        matches = [n.name for n in soil if abs(n.X-x) < 1e-8 and abs(n.Z-z) < 1e-8]
        if len(matches) != 1:
            raise ValueError(f"Ambiguous or missing mat node at {x}, {z}")
        return matches[0]

    ids = {}
    for key, (x, y, z) in coords.items():
        ids[key] = joint(x, z) if y == 0 else m.add_node("frame_" + key, x, y, z)
    def nearest(x,z):
        return min(soil,key=lambda n:(n.X-x)**2+(n.Z-z)**2).name
    restraints(m,data,ids,nearest)
    column = data.get("column",{})
    targets = column.get("targets",[])
    if column:
        from capacity import section,properties
        if not isinstance(targets,list) or set(targets)-data["members"].keys():
            raise ValueError("Invalid column member names")
        poly,_ = section(column)
        area,iy,iz,angle = properties(poly)
        m.add_section("column",area,iy,iz,frame["J"])
    beta=data.get("beta",{})
    if not isinstance(beta,dict) or beta.keys()-data["members"].keys():
        raise ValueError("BETA must map existing members to degrees")
    edges = set()
    for name, (a, b) in data["members"].items():
        edge = frozenset((a, b))
        if a == b or edge in edges:
            raise ValueError("Zero length or duplicate member")
        edges.add(edge)
        roll = number(beta.get(name,0))
        if name in targets:
            m.add_member(name,ids[a],ids[b],"frame","column",rotation=angle+roll)
        else:
            m.add_member(name, ids[a], ids[b], "frame", "section",rotation=roll)
    if not edges or set.union(set(), *edges) != set(ids):
        raise ValueError("Unused frame node or empty frame")
    # Sum the contributions on each side of a material boundary separately.
    parts = {n.name: [] for n in soil}
    for q in m.quads.values():
        corners = (q.i_node,q.j_node,q.m_node,q.n_node)
        x,z = sum(n.X for n in corners)/4,sum(n.Z for n in corners)/4
        modulus = next((k for a,b,c,d,k in zones if a<x<b and c<z<d), ks)
        _, weights = mesher.weights([n.X for n in corners],[n.Z for n in corners])
        for n,a in zip(corners,weights):
            parts[n.name].append((a,modulus))
    if not math.isclose(sum(a for items in parts.values() for a,_ in items),polygon.area,rel_tol=1e-8):
        raise ValueError("Tributary area mismatch")
    for n in soil:
        stiffness = sum(a*k for a,k in parts[n.name])
        m.def_support_spring(n.name,"DY",stiffness,"-")
    return m, ids, soil, parts


def solve(data, combo):
    # Separate models prevent carrying an active set across load combinations.
    m, ids, soil, parts = build(data)
    residual = np.zeros(6)
    scale = np.ones(6)

    def accumulate(n, forces):
        v = np.array(forces, dtype=float)
        v[3:] += np.cross([n.X, n.Y, n.Z], v[:3])
        residual[:] += v
        scale[:] += abs(v)

    for case, factor in data["combinations"][combo].items():
        number(factor)
        if case not in data["loads"] and case not in data.get("member_loads",{}):
            raise ValueError("Unknown load case "+case)
        for item in data.get("member_loads",{}).get(case,[]):
            member_load(m,item,factor,data.get("settings",{}).get("plane","3D"),accumulate)
        for key, dof, load in data["loads"].get(case,[]):
            value = number(load) * number(factor)
            m.add_node_load(ids[key], dof, value, case="combined")
            accumulate(m.nodes[ids[key]], np.eye(6)[DOFS.index(dof)] * value)
    vertical_support = any(n.support_DY for n in m.nodes.values())
    if residual[1] >= 0 and not vertical_support:
        raise ValueError("Compression-only mat requires net downward loading")
    m.add_load_combo("result", {"combined": 1})
    m.analyze(max_iter=100)
    reactions = {}
    for n in m.nodes.values():
        vector = [getattr(n,"Rxn"+d)["result"] for d in DOFS]
        accumulate(n,vector)
        if n.name in parts or any(getattr(n,"support_"+d) for d in ("DX","DY","DZ","RX","RY","RZ")):
            reactions[n.name] = dict(xyz=[n.X,n.Y,n.Z], total=vector)
    springs = []
    for n in soil:
        k = n.spring_DY[0]
        area = sum(a for a,_ in parts[n.name])
        s = -n.DY["result"]
        r = [getattr(n, "Rxn"+d)["result"] for d in DOFS]
        if n.support_DY:
            r[1] = 0.
        if not math.isclose(r[1], k*max(0, s), rel_tol=1e-6, abs_tol=1e-7):
            raise ValueError("Inconsistent spring reaction")

        springs.append(dict(node=n.name, x=n.X, z=n.Z, area_m2=area,
                            settlement_mm=s*1000, pressure_kPa=max(0, r[1])/area,
                            peak_kPa=max(ks*max(s,0) for _,ks in parts[n.name]),
                            stiffness=k, displacement=[n.DX["result"],-s,n.DZ["result"]],
                            reaction_kN=r[:3], uplift=bool(s < -1e-10)))
    if not np.all(np.abs(residual) <= 1e-6 * scale):
        raise ValueError(f"Unbalanced forces/moments: {residual}")
    pressure = [p["pressure_kPa"] for p in springs]
    area = sum(p["area_m2"] for p in springs)
    lumped = sum(p["area_m2"] for p in springs if p["settlement_mm"] > 1e-7)
    if lumped == 0 and not vertical_support:
        raise ValueError("No compressive contact")
    summary = dict(reaction_kN=sum(p["reaction_kN"][1] for p in springs),
                   lumped_contact_m2=lumped,
                   uplift_nodes=sum(p["uplift"] for p in springs),
                   lumped_uplift_m2=sum(p["area_m2"] for p in springs if p["uplift"]),
                   min_kPa=min(pressure), max_kPa=max(p["peak_kPa"] for p in springs),
                   max_settlement_mm=max(p["settlement_mm"] for p in springs))
    nodes = {key: [getattr(m.nodes[node], d)["result"] for d in
                   ("DX","DY","DZ","RX","RY","RZ")] for key, node in ids.items()}
    members = {key: [sub.f("result").flatten().tolist() for sub in member.sub_members.values()]
               for key, member in m.members.items()}
    plates = {key: dict(nodes=[n.name for n in (q.i_node,q.j_node,q.m_node,q.n_node)],
                        moment=q.moment(combo_name="result").flatten().tolist(),
                        shear=q.shear(combo_name="result").flatten().tolist())
              for key, q in m.quads.items()}
    contact, uplift = areas(plates, springs)
    if contact <= 0 and not vertical_support:
        raise ValueError("No contact area")
    summary.update(contact_m2=contact, contact_pct=100*contact/area,
                   uplift_m2=uplift, uplift_pct=100*uplift/area,
                   mean_contact_kPa=summary["reaction_kN"]/contact if contact else None,
                   fixed_vertical_kN=sum(n.RxnFY["result"] for n in m.nodes.values() if n.support_DY))
    axes = {"members":{k:v.T()[:3,:3].tolist() for k,v in m.members.items()},
            "plates":{k:v.T()[:3,:3].tolist() for k,v in m.quads.items()}}
    return dict(axes=axes,summary=summary, foundation=evaluate(data, combo, nodes, summary), residual=residual.tolist(), springs=springs,
                nodes=nodes, members=members, plates=plates, restraints=reactions,
                mesh_dofs={n.name:[getattr(n,d)["result"] for d in ("DX","DY","DZ","RX","RY","RZ")]
                           for n in soil},
                node_ids=ids, stations={k:stations(v) for k,v in m.members.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", nargs="?", type=Path, default=Path(__file__).with_name("example.json"))
    parser.add_argument("-o", type=Path, default=Path("results/report.json"))
    args = parser.parse_args()
    try:
        data = json.loads(args.model.read_text(encoding="utf-8-sig"))
        if not data["combinations"] or args.model.resolve() == args.o.resolve():
            raise ValueError("Check load combinations and output path")
        result = {c: solve(data, c) for c in data["combinations"]}
        report = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2)
        args.o.parent.mkdir(parents=True, exist_ok=True)
        args.o.write_text(report, encoding="utf-8")
        for name, case in result.items():
            s = case["summary"]
            print(f"{name}: soil Ry={s['reaction_kN']:.3f}, fixed Ry={s['fixed_vertical_kN']:.3f} kN, contact={s['contact_pct']:.2f}%, "
                  f"uplift={s['uplift_nodes']} nodes, q_max={s['max_kPa']:.3f} kPa")
            for key, check in case["foundation"]["checks"].items():
                if check["ratio"] is not None:
                    print(f"  {key}: {check['status']} (D/C {check['ratio']:.4f})")
        print(args.o)
    except Exception as exc:
        parser.exit(1, f"Analysis failed: {type(exc).__name__}: {exc}\n")


if __name__ == "__main__":
    main()
