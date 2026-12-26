"""Clip a control grid to a simple XZ footprint and form conforming quads."""
import math
import numpy as np
import shapely as sh


def outline(mat, shape):
    x,z = mat["X"],mat["Z"]
    kind = shape.get("type","rectangle")
    if kind=="ring":
        rings = annulus(mat,shape)
        return sh.Polygon(rings[-1], [rings[0]])
    if set(shape)-{"type","vertices"}:
        raise ValueError("Unknown footprint option")
    if kind=="rectangle":
        return sh.box(0,0,x,z)
    if kind=="circle":
        if x!=z:
            raise ValueError("Circle requires X = Z (diameter)")
        sides = 4*max(8,math.ceil(math.pi*x/(4*mat["mesh"])))
        pts = [(x/2*(1+math.cos(a)),z/2*(1+math.sin(a)))
               for a in np.linspace(0,2*math.pi,sides,endpoint=False)]
    elif kind=="octagon":
        a = 1/(2+math.sqrt(2))
        pts = [(x*i,z*j) for i,j in [(a,0),(1-a,0),(1,a),(1,1-a),(1-a,1),(a,1),(0,1-a),(0,a)]]
    elif kind=="polygon":
        pts = shape["vertices"]
        if any(not(0<=i<=x and 0<=j<=z) for i,j in pts):
            raise ValueError("Vertices must be within X and Z")
    else:
        raise ValueError("Invalid footprint type")
    poly = sh.Polygon(np.round(pts,10))
    if not poly.is_valid or poly.area<=0:
        raise ValueError("Invalid or crossing footprint")
    return poly


def axis(values,size):
    limits = sorted(values)
    for a,b in zip(limits,limits[1:]):
        yield from np.linspace(a,b,math.ceil((b-a)/(2*size)),endpoint=False)
    yield limits[-1]


def generate(m,poly,mat,xs,zs):
    size = mat["mesh"]
    x,z = mat["X"],mat["Z"]
    xx = list(axis(xs|{0,x,x/2},size))
    zz = list(axis(zs|{0,z,z/2},size))
    ids = {}

    def node(pt):
        key = tuple(np.round(pt,10))
        if key not in ids:
            ids[key] = m.add_node(f"N{len(ids)+1}",float(key[0]),0,float(key[1]))
        return ids[key]

    for a,b in zip(xx,xx[1:]):
        for c,d in zip(zz,zz[1:]):
            cut = poly.intersection(sh.box(a,c,b,d))
            for part in sh.get_parts(cut):
                if part.area<=1e-14:
                    continue
                pieces = ([part] if len(part.exterior.coords)==5 and part.equals(part.convex_hull)
                          else sh.get_parts(sh.constrained_delaunay_triangles(part)))
                for piece in pieces:
                    v = np.array(sh.orient_polygons(piece).exterior.coords[:-1])
                    center = v.mean(axis=0)
                    for i,p in enumerate(v):
                        quad = np.array([p,(p+v[(i+1)%len(v)])/2,center,(p+v[i-1])/2])
                        # Prefer the edge most nearly aligned with global X.
                        edge = np.roll(quad,-1,axis=0)-quad
                        j = np.argmax(edge[:,0]/np.linalg.norm(edge,axis=1))
                        names = [node(pt) for pt in np.roll(quad,-j,axis=0)]
                        if len(set(names))!=4:
                            raise ValueError("Degenerate mesh. Adjust footprint or mesh spacing.")
                        m.add_quad(f"Q{len(m.quads)+1}",*names,mat["thickness"],"concrete")
    return list(m.nodes.values())


def weights(x,z):
    """Areas of center-edge triangles and corner control volumes."""
    cx,cz = sum(x)/4,sum(z)/4
    tri = [((x[i-1]-cx)*(z[i]-cz)-(x[i]-cx)*(z[i-1]-cz))/2 for i in range(4)]
    if min(tri)<=0:
        raise ValueError("Invalid quadrilateral")
    return tri,[(tri[i]+tri[(i+1)%4])/2 for i in range(4)]


def annulus(mat, shape):
    diameter = mat["X"]
    inner = shape["inner"]
    if diameter != mat["Z"] or not 0 < inner < diameter:
        raise ValueError("링월 내경은 외경보다 작고 0보다 커야 합니다.")
    n = 8 * max(4, math.ceil(math.pi * diameter / (8 * mat["mesh"])))
    layers = 2 * math.ceil((diameter-inner)/(4*mat["mesh"]))
    theta = np.arange(n)*2*math.pi/n
    unit = np.column_stack((np.cos(theta), np.sin(theta)))
    return diameter/2 + np.linspace(inner/2,diameter/2,layers+1)[:,None,None]*unit


def ring_mesh(m, mat, shape):
    rings = annulus(mat, shape)
    prev = None
    for points in rings:
        row = [m.add_node(f"N{len(m.nodes)+1}",float(x),0,float(z)) for x,z in points]
        if prev:
            for i in range(len(row)):
                m.add_quad(f"Q{len(m.quads)+1}",prev[i-1],row[i-1],row[i],prev[i],
                           mat["thickness"],"concrete")
        prev = row
    return list(m.nodes.values())


def validate_plates(cells):
    """Validate open XZ corner lists before assigning soil springs."""
    faces = []
    for name, vertices in cells:
        if len(vertices) not in (3, 4):
            raise ValueError(f"{name}: Plate는 삼각형 또는 사각형만 허용합니다.")
        # A strictly convex face has one hull vertex per distinct corner.
        face = sh.Polygon(vertices)
        if (not face.is_valid or face.area <= 0 or
                len(face.convex_hull.exterior.coords) != len(vertices) + 1):
            raise ValueError(f"{name}: 중복·일직선·오목·교차 절점을 확인하세요.")
        faces.append(face)
    if not faces or not sh.coverage_is_valid(faces):
        raise ValueError("Plate 겹침 또는 인접 요소의 공통 변 절점 불일치")
