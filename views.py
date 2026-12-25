"""Member, plate and nominal column interaction plots."""
import numpy as np
from matplotlib.colors import Normalize
from matplotlib.cm import ScalarMappable
from matplotlib import colormaps
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

FORCES = ["Axial","Shear Fy","Shear Fz","Moment My","Moment Mz","Torsion Mx"]
PLATES = ["Mx","My","Mxy","Qx","Qy","DX","DY","DZ","Pressure","Settlement"]
PM = ["P–My","P–Mz","P–My–Mz","Section"]


def member_plot(fig,case,name,field):
    ax = fig.subplots()
    data = np.array(case["stations"][name])
    x,y = data[:,0],data[:,1+FORCES.index(field)]
    ax.axhline(0,color="#526883",lw=1)
    ax.plot(x,y,"-",color="#006e69")
    ax.fill_between(x,y,alpha=.2,color="#008179")
    for idx in sorted({int(np.argmax(y)),int(np.argmin(y))}):
        s,v = x[idx],y[idx]
        ax.annotate(f"{v:.3g}",(s,v),xytext=(0,7),textcoords="offset points",ha="center")
    ax.margins(.15)
    ax.set(title=f"{name}   /   {field}",xlabel="Distance from i (m)",
           ylabel="kN·m" if field.startswith(("Moment","Torsion")) else "kN")
    ax.grid(alpha=.18)


def plate_plot(fig,case,field,spatial):
    points = {p["node"]:p for p in case["springs"]}
    index = PLATES.index(field)
    faces, values = [],[]
    for q in case["plates"].values():
        group = [points[key] for key in q["nodes"]]
        faces.append([(p["x"],p["z"]) for p in group])
        if index<5:
            value = (q["moment"]+q["shear"])[index]
            values.append([value]*4)
        else:
            values.append([p["settlement_mm"] if index==9 else p["pressure_kPa"] if index==8 else p["displacement"][index-5]*1000
                           for p in group])
    values = np.array(values)
    unit = "kN·m/m" if index<3 else "kN/m" if index<5 else "kPa" if index==8 else "mm"
    ax = fig.add_subplot(projection="3d" if spatial else None)
    cmap = colormaps["coolwarm" if values.min()<0 else "viridis"]
    norm = Normalize(values.min(),values.max())
    if spatial:
        polygons = [[(x,z,h) for (x,z),h in zip(face,v)] for face,v in zip(faces,values)]
        ax.add_collection3d(Poly3DCollection(polygons,facecolors=cmap(norm(values.mean(axis=1))),
                                             edgecolors="#334155",linewidths=.35))
        ax.auto_scale_xyz(*np.array(polygons).reshape(-1,3).T)
        ax.set_zlabel(unit)
    else:
        if index<5:
            from matplotlib.collections import PolyCollection
            ax.add_collection(PolyCollection(faces,facecolors=cmap(norm(values[:,0]))))
            ax.autoscale_view()
        else:
            # Each rectangle is split along its i-m diagonal for nodal fields.
            pts = np.array(faces).reshape(-1,2)
            tri = [[4*i+j for j in pattern] for i in range(len(faces))
                   for pattern in [(0,1,2),(0,2,3)]]
            ax.tripcolor(*pts.T,tri,values.flatten(),shading="gouraud",norm=norm,cmap=cmap)
        if field in ("Pressure","Settlement"):
            lifted = [p for p in points.values() if p["uplift"]]
            ax.scatter([p["x"] for p in lifted],[p["z"] for p in lifted],marker="x",color="white")
        ax.set_aspect("equal")
    fig.colorbar(ScalarMappable(norm=norm,cmap=cmap),ax=ax,label=unit,shrink=.75)
    ax.set(xlabel="X (m)",ylabel="Z (m)",title=f"{field} {'· element local' if index<5 else ''}  /  {values.min():.4g} to {values.max():.4g} {unit}")


def interaction(fig,grid,field,forces):
    p,my,mz = grid.transpose(2,0,1)
    if field==PM[2]:
        ax = fig.add_subplot(projection="3d")
        ax.plot_surface(my,mz,p,cmap="viridis",alpha=.68,linewidth=0)
        ax.set(xlabel="My (kN·m)",ylabel="Mz (kN·m)",zlabel="P (kN)")
        if forces is not None:
            ax.scatter(forces[:,4],forces[:,5],forces[:,1],color="#c63215",depthshade=False)
    else:
        ax = fig.subplots()
        j = 4 if field==PM[0] else 5
        # Intersect the triangulated capacity surface with the other moment = 0.
        from matplotlib.collections import LineCollection
        a,b,c,d = grid[:-1,:-1],grid[:-1,1:],grid[1:,1:],grid[1:,:-1]
        tri = np.concatenate([np.stack(t,axis=-2).reshape(-1,3,3) for t in ((a,b,c),(a,c,d))])
        lines = []
        for points in tri:
            cuts = []
            for k,v in enumerate(points):
                u = points[k-1]
                lo,hi = u[6-j],v[6-j]
                if (lo<0)!=(hi<0):
                    cuts.append((u+lo/(lo-hi)*(v-u))[[j-3,0]])
            if len(cuts)==2:
                lines.append(cuts)
        ax.add_collection(LineCollection(lines,colors="#006e69",linewidths=2))
        ax.autoscale_view()
        if forces is not None:
            ax.scatter(forces[:,j],forces[:,1],color="#c63215")
        ax.set(xlabel=field[-2:]+" (kN·m)",ylabel="P (kN)  /  compression positive")
        ax.grid(alpha=.25)
    ax.set_title("Nominal RC section   /   Unfactored capacity")
