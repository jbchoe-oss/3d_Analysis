"""Foundation postprocessing. Settlements are positive downward, in mm."""
from mesh import weights
from itertools import combinations
from math import hypot, isfinite


def fraction(values):
    """Positive area fraction of an affine field on a triangle."""
    a, b, c = sorted(values)
    if c <= 0:
        return 0.
    if a >= 0:
        return 1.
    if b <= 0:
        return c/(c-a) * (c/(c-b))
    return 1 - a/(a-b) * (a/(a-c))


def areas(plates, springs):
    by_id = {s["node"]: s for s in springs}
    contact = uplift = 0.
    for plate in plates.values():
        points = [by_id[k] for k in plate["nodes"]]
        d = [p["settlement_mm"] if abs(p["settlement_mm"]) > 1e-7 else 0.
             for p in points]
        center = sum(d)/4
        # Four triangles avoid bias from a fixed diagonal.
        x, z = ([p[k] for p in points] for k in ("x", "z"))
        areas_i,_ = weights(x,z)
        for i in range(4):
            tri = (center, d[i-1], d[i])
            contact += areas_i[i]*fraction(tri)
            uplift += areas_i[i]*fraction([-v for v in tri])
    return contact, uplift


def evaluate(data, combo, nodes, summary):
    bases = {k: -v[1]*1000 for k, v in nodes.items() if data["nodes"][k][1] == 0}
    pairs = []
    for a, b in combinations(bases, 2):
        x, _, z = data["nodes"][a]
        u, _, w = data["nodes"][b]
        length = hypot(x-u, z-w)
        delta = abs(bases[a]-bases[b])
        pairs.append(dict(nodes=[a,b], distance_m=length, delta_mm=delta,
                          slope=delta/(1000*length)))
    demands = dict(bearing_kPa=summary["max_kPa"], settlement_mm=summary["max_settlement_mm"],
                   differential_mm=max((p["delta_mm"] for p in pairs), default=None),
                   slope=max((p["slope"] for p in pairs), default=None))
    limits = data.get("limits", {})
    if not isinstance(limits, dict) or limits.keys() - data["combinations"].keys():
        raise ValueError("limits must use defined combination names")
    selected = limits.get(combo, {})
    if not isinstance(selected, dict) or selected.keys() - demands.keys():
        raise ValueError("Unknown foundation limit")
    checks = {}
    for key, value in demands.items():
        limit = selected.get(key)
        if key in selected and (type(limit) not in (int,float) or not isfinite(limit) or limit <= 0):
            raise ValueError(f"Invalid limit: {key}")
        ratio = value/limit if limit and value is not None and summary.get("contact_m2",1)>0 else None
        status = "NOT_CHECKED" if ratio is None else ("OK" if ratio <= 1 else "NG")
        checks[key] = dict(value=value, limit=limit, ratio=ratio, status=status)
    return dict(base_mm=bases, pairs=pairs, checks=checks)
