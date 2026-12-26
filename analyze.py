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
    if set(data) - {"limits","zones","supports","settings","column","shape","member_loads","beta","foundation_options"} != {"mat", "frame", "nodes", "members", "loads", "combinations"}:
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
    xs, zs = set(xs), set(zs)
    options = data.get("foundation_options", {})
    mode = options.get("spring", "compression")
    direction = {"compression": "-", "both": None, "tension": "+"}[mode]
    anchors = options.get("anchor", 0)
    if anchors:
        positive(anchors)
        xs.update((X/4, 3*X/4))
        zs.update((Z/4, 3*Z/4))
    zones = []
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

    elif data["shape"]["type"]=="ring":
        soil = mesher.ring_mesh(m,mat,data["shape"])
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
    pedestal = options.get("pedestal")
    if pedestal:
        m.add_material("pedestal",30e6,12.5e6,.2,0)
        m.add_section("pedestal",*(positive(pedestal[k]) for k in ("A","Iy","Iz","J")))
    ties=options.get("ties",{})
    if ties:
        b,d=ties["width"],ties["depth"]
        u,v=sorted((b,d))
        j=v*u**3*(1/3-.21*u/v*(1-u**4/(12*v**4)))
        m.add_section("tie",b*d,d*b**3/12,b*d**3/12,j)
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
        if name in options.get("sections",{}):
            area,iy,iz,j,angle=options["sections"][name]
            m.add_section("S"+name,area,iy,iz,j)
            m.add_member(name,ids[a],ids[b],"frame","S"+name,rotation=angle)
        elif name in ties.get("beams",{}):
            m.add_member(name,ids[a],ids[b],"pedestal","tie")
        elif pedestal and (name in pedestal["members"] or name in [k+"U" for k in ties.get("upper",{})]):
            m.add_member(name,ids[a],ids[b],"pedestal","pedestal",rotation=pedestal["roll"]+roll)
        elif name in targets:
            m.add_member(name,ids[a],ids[b],"frame","column",rotation=angle+roll)
        else:
            m.add_member(name, ids[a], ids[b], "frame", "section",rotation=roll)
    if not edges or set.union(set(), *edges) != set(ids):
        raise ValueError("Unused frame node or empty frame")
    mesher.validate_plates(
        (key, [(n.X, n.Z) for n in (q.i_node, q.j_node, q.m_node, q.n_node)])
        for key, q in m.quads.items()
    )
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
        m.def_support_spring(n.name,"DY",stiffness,direction)
    if anchors:
        for ix,x in enumerate((X/4, 3*X/4)):
            for iz,z in enumerate((Z/4, 3*Z/4)):
                ax,az=x,z
                if data.get("shape",{}).get("type")=="ring":
                    offset=(X+data["shape"]["inner"])/(4*math.sqrt(2))
                    ax,az=X/2+(2*ix-1)*offset,Z/2+(2*iz-1)*offset
                key = f"Anchor{ix+1}{iz+1}"
                m.add_node(key,ax,-t,az)
                m.def_support(key,True,True,True,True,True,True)
                m.add_spring(key,key,joint(ax,az),anchors,tension_only=True)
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
        if case=="D" and "weights" in data.get("foundation_options",{}):
            from shapes import dead_loads
            loads={}
            for node,value in dead_loads(m,data):
                loads[node.name]=loads.get(node.name,0.)+value*factor
            expected=sum(v for k,v in data["foundation_options"]["weights"].items() if k!="girder")*factor
            if not math.isclose(sum(loads.values()),expected,abs_tol=1e-6,rel_tol=1e-7):
                raise ValueError("Dead load area mismatch")
            for name,value in loads.items():
                if value:
                    m.add_node_load(name,"FY",-value,case="combined")
                    accumulate(m.nodes[name],np.array([0,-value,0,0,0,0]))
        for item in data.get("member_loads",{}).get(case,[]):
            member_load(m,item,factor,data.get("settings",{}).get("plane","3D"),accumulate)
        for key, dof, load in data["loads"].get(case,[]):
            value = number(load) * number(factor)
            m.add_node_load(ids[key], dof, value, case="combined")
            accumulate(m.nodes[ids[key]], np.eye(6)[DOFS.index(dof)] * value)
    vertical_support = any(n.support_DY for n in m.nodes.values())
    mode = data.get("foundation_options", {}).get("spring", "compression")
    compression = mode == "compression"
    if mode == "tension" and residual[1] <= 0 and not any(n.support_DY for n in soil):
        raise ValueError("Tension-only springs require net upward loading")
    if compression and residual[1] >= 0 and not vertical_support:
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
        if not math.isclose(r[1], k*({"compression":max(s,0),"both":s,"tension":min(s,0)}[mode]), rel_tol=1e-6, abs_tol=1e-7):
            raise ValueError("Inconsistent spring reaction")

        springs.append(dict(node=n.name, x=n.X, z=n.Z, area_m2=area,
                            settlement_mm=s*1000, signed_kPa=r[1]/area, pressure_kPa=max(0, r[1])/area,
                            peak_kPa=0. if mode=="tension" else max(ks*max(s,0) for _,ks in parts[n.name]),
                            stiffness=k, displacement=[n.DX["result"],-s,n.DZ["result"]],
                            reaction_kN=r[:3], uplift=bool(s < -1e-10)))
    if not np.all(np.abs(residual) <= 1e-6 * scale):
        raise ValueError(f"Unbalanced forces/moments: {residual}")
    pressure = [p["pressure_kPa"] for p in springs]
    area = sum(p["area_m2"] for p in springs)
    lumped = sum(p["area_m2"] for p in springs if p["settlement_mm"] > 1e-7)
    if compression and lumped == 0 and not vertical_support:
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
    if compression and contact <= 0 and not vertical_support:
        raise ValueError("No contact area")
    summary.update(contact_m2=contact, contact_pct=100*contact/area,
                   uplift_m2=uplift, uplift_pct=100*uplift/area,
                   mean_contact_kPa=sum(max(0,p["reaction_kN"][1]) for p in springs)/contact if contact else None,
                   fixed_vertical_kN=sum(n.RxnFY["result"] for n in m.nodes.values() if n.support_DY))
    for name, reaction in reactions.items():
        if name in m.springs and name.startswith("Anchor"):
            expected = -data["foundation_options"]["anchor"] * max(0, m.springs[name].j_node.DY["result"])
            if not math.isclose(reaction["total"][1],expected,rel_tol=1e-6,abs_tol=1e-6):
                raise ValueError("Anchor equilibrium failed")
    axes = {"members":{k:v.T()[:3,:3].tolist() for k,v in m.members.items()},
            "plates":{k:v.T()[:3,:3].tolist() for k,v in m.quads.items()}}
    return dict(axes=axes,summary=summary, foundation=evaluate(data, combo, nodes, summary), residual=residual.tolist(), springs=springs,
                nodal_results={n.name: dict(xyz=[n.X,n.Y,n.Z],
                    dofs=[getattr(n,d)["result"] for d in ("DX","DY","DZ","RX","RY","RZ")])
                    for n in m.nodes.values()},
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
