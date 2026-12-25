"""Nominal RC section interaction, SI (mm, MPa -> kN, kNm)."""
import numpy as np
import shapely as sh

DEFAULT = dict(b=400,h=500,cover_axis=50,ny=3,nz=4,diameter=20,
               fc=28,fy=400,Es=200000,eps_c=0.003,beta=0.85)


def rectangle(spec):
    if set(spec)!=set(DEFAULT) or any(type(v) not in (int,float) or not np.isfinite(v) or v<=0
                                     for v in spec.values()):
        raise ValueError("Check positive RC inputs")
    b,h,c,d = (spec[k] for k in ("b","h","cover_axis","diameter"))
    ny,nz = spec["ny"],spec["nz"]
    if any(int(n)!=n or not 2<=n<=100 for n in (ny,nz)) or spec["beta"]>1:
        raise ValueError("Check bar counts (2..100) and beta (0..1)")
    if c<=d/2 or min((b-2*c)/(ny-1),(h-2*c)/(nz-1))<=d:
        raise ValueError("Invalid bar spacing or cover")
    bars = np.array([(y,z) for i,y in enumerate(np.linspace(c-b/2,b/2-c,int(ny)))
                     for j,z in enumerate(np.linspace(c-h/2,h/2-c,int(nz)))
                     if i in (0,ny-1) or j in (0,nz-1)])
    return np.array([[-b,-h],[b,-h],[b,h],[-b,h]])/2,bars



def section(spec):
    base = {k:spec[k] for k in DEFAULT}
    kind = spec.get("type","rectangle")
    if set(spec)-set(DEFAULT)-{"type","vertices","bars","count","targets"}:
        raise ValueError("Unknown RC column option")
    if kind=="rectangle":
        verts,bars = rectangle(base)
        return sh.Polygon(verts),bars
    if any(type(v) not in (int,float) or not np.isfinite(v) or v<=0 for v in base.values()) or base["beta"]>1:
        raise ValueError("Invalid column parameters")
    if kind=="polygon":
        poly = sh.Polygon(spec["vertices"])
        bars = np.array(spec["bars"],dtype=float)
    elif kind in ("circle","octagon"):
        radius = spec["b"]/2
        n = 128 if kind=="circle" else 8
        def ring(size,r):
            theta = np.arange(size)*2*np.pi/size
            return r*np.column_stack((np.cos(theta),np.sin(theta)))
        poly = sh.Polygon(ring(n,radius))
        count = spec.get("count",8)
        if int(count)!=count or not 3<=count<=200:
            raise ValueError("Bar count must be 3..200")
        r = radius-spec["cover_axis"]
        if r<=0:
            raise ValueError("Invalid bar radius")
        bars = ring(int(count),r)
    else:
        raise ValueError("Unknown column type")
    if not poly.is_valid or poly.area<=0 or bars.ndim!=2 or bars.shape[1]!=2 or len(bars)<3:
        raise ValueError("Invalid section or reinforcement coordinates")
    if not np.all(sh.contains(poly.buffer(-spec["diameter"]/2),sh.points(bars))):
        raise ValueError("Bars must lie inside section")
    for i,b in enumerate(bars):
        if np.any(np.linalg.norm(bars[:i]-b,axis=1)<spec["diameter"]):
            raise ValueError("Overlapping bars")
    origin = np.array(poly.centroid.coords[0])
    return sh.Polygon(np.array(poly.exterior.coords)-origin),bars-origin


def properties(poly):
    # Centroidal gross properties in m. Return principal-axis rotation too.
    y,z = np.array(sh.orient_polygons(poly).exterior.coords[:-1]).T/1000
    u,v = np.roll(y,-1),np.roll(z,-1)
    cross = y*v-z*u
    iy = sum(cross*(z*z+z*v+v*v))/12
    iz = sum(cross*(y*y+y*u+u*u))/12
    iyz = sum(cross*(2*y*z+y*v+u*z+2*u*v))/24
    theta = 0 if abs(iyz)<1e-12 else .5*np.arctan2(-2*iyz,iy-iz)
    c,s = np.cos(theta),np.sin(theta)
    return (poly.area/1e6,iy*c*c+iz*s*s-2*c*s*iyz,
            iz*c*c+iy*s*s+2*c*s*iyz,float(np.degrees(theta)))


def surface(spec):
    poly,bars = section(spec)
    verts = np.array(poly.exterior.coords)
    steel = np.pi*spec["diameter"]**2/4
    fc,fy = .85*spec["fc"],spec["fy"]
    stiffness = spec["Es"]*spec["eps_c"]
    total = len(bars)*steel
    def uniform(net_stress, axial):
        sy,sz = steel*net_stress*bars.sum(axis=0)
        return [axial,-sz,sy]

    rows = []
    span = np.linalg.norm(verts,axis=1).max()*3
    for angle in np.linspace(0,2*np.pi,49):
        normal = np.array([np.cos(angle),np.sin(angle)])
        tangent = np.array([-normal[1],normal[0]])
        r,pos = verts@normal,bars@normal
        c = np.geomspace(.001,5,96)*np.ptp(r)
        cut = r.max()-spec["beta"]*c
        start = np.maximum(cut,-span)[:,None]*normal
        far = np.broadcast_to(span*normal,start.shape)
        side = tangent*span
        clips = sh.polygons(np.stack([start-side,far-side,far+side,start+side],axis=1))
        blocks = sh.intersection(poly,clips)
        conc = fc*sh.area(blocks)
        centers = sh.get_coordinates(sh.centroid(blocks))
        stress = np.clip(stiffness*(1-(r.max()-pos)/c[:,None]),-fy,fy)
        forces = steel*(stress-fc*(pos>=cut[:,None]))
        sy,sz = (conc[:,None]*centers + forces@bars).T
        curve = np.column_stack((conc+forces.sum(axis=1),-sz,sy))
        pure = (poly.area-total)*fc+total*min(stiffness,fy)
        rows.append(np.vstack((uniform(-fy,-total*fy),curve,uniform(min(stiffness,fy)-fc,pure))))
    return np.array(rows)/[1000,1e6,1e6]
