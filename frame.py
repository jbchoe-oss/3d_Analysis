"""Explicit restraints and local member station forces."""
import numpy as np

AXES = ("DX","DY","DZ","RX","RY","RZ")


def restraints(m, data, ids, joint):
    settings = data.get("settings", {})
    mode = settings.get("plane","3D")
    auto = settings.get("auto", True)
    if set(settings)-{"plane","auto"} or type(auto) is not bool or mode not in ("XY","ZY","3D"):
        raise ValueError("Expected plane XY, ZY or 3D and boolean auto")
    x,z = data["mat"]["X"]/2,data["mat"]["Z"]/2
    fixed = {}
    if auto:
        fixed[joint(x,z)] = {"DX","DZ"}
        fixed[joint(x,0)] = {"DX"}
    if mode != "3D":
        idx, locked, allowed = ((2,{"DZ","RX","RY"},{"FX","FY","MZ"}) if mode=="XY"
                                else (0,{"DX","RY","RZ"},{"FZ","FY","MX"}))
        if len({v[idx] for v in data["nodes"].values()}) != 1:
            raise ValueError("Frame nodes must lie in one "+mode+" plane")
        for loads in data["loads"].values():
            if any(d not in allowed and f != 0 for _,d,f in loads):
                raise ValueError("Out-of-plane load in "+mode)
        for node in ids.values():
            fixed.setdefault(node,set()).update(locked)
    for key, dofs in data.get("supports",{}).items():
        if key not in ids or not isinstance(dofs,list) or set(dofs)-set(AXES):
            raise ValueError(f"Invalid support {key}")
        fixed.setdefault(ids[key],set()).update(dofs)
    # In-plane rigid motions must be restrained independently of vertical springs.
    rows = []
    for name, dofs in fixed.items():
        n = m.nodes[name]
        for dof,row in [("DX",[1,0,n.Z]),("DZ",[0,1,-n.X]),("RY",[0,0,1])]:
            if dof in dofs:
                rows.append(row)
        m.def_support(name, *(d in dofs for d in AXES))
    if not rows or np.linalg.matrix_rank(rows)<3:
        raise ValueError("Insufficient horizontal restraints. Enable auto or restrain DX, DZ and yaw.")


def stations(member):
    """Sample both sides of point loads and include UDL boundaries."""
    offset = 0.
    rows = []
    for sub in member.sub_members.values():
        steps = set(np.linspace(0,sub.L(),41))
        for load in sub.PtLoads:
            steps.update((max(0.,load[2]-1e-8*sub.L()),min(sub.L(),load[2]+1e-8*sub.L())))
        for load in sub.DistLoads:
            steps.update(load[3:5])
        for x in sorted(steps):
            rows.append([offset+x, sub.axial(x,"result"),
                         sub.shear("Fy",x,"result"),sub.shear("Fz",x,"result"),
                         sub.moment("My",x,"result"),sub.moment("Mz",x,"result"),sub.torque(x,"result")])
        offset += sub.L()
    return rows


def force_axis(member,direction):
    index = "XYZ".index(direction[1].upper())
    axis = member.T()[index,:3].copy() if direction[1].islower() else np.eye(3)[index]
    axis[np.abs(axis)<1e-14]=0
    return axis


def member_load(m, item, factor, plane, accumulate):
    """Global force intensity at an offset from the centroidal line."""
    name,kind,direction,value,start,end,ex,ey,ez = item
    is_moment=kind=="Moment"
    if is_moment:
        if direction not in ("MX","MY","MZ","Mx","My","Mz") or any((ex,ey,ez)):
            raise ValueError("Point moment requires a moment axis and zero offsets")
    elif direction not in ("FX","FY","FZ","Fx","Fy","Fz") or kind not in ("Point","UDL"):
        raise ValueError("Expected Point or UDL with FX/FY/FZ or local Fx/Fy/Fz")
    if any(type(v) not in (int,float) or not np.isfinite(v)
           for v in (value,start,end,ex,ey,ez)):
        raise ValueError("Invalid member load number")
    if not 0<=start<=1 or (kind=="UDL" and not start<end<=1):
        raise ValueError("Member stations must be fractions from i to j")
    member = m.members[name]
    length = member.L()
    n = member.i_node
    j = member.j_node
    axis = np.subtract([j.X,j.Y,j.Z],[n.X,n.Y,n.Z])
    vector = force_axis(member,direction)*value*factor
    force = np.zeros(3) if is_moment else vector
    couple = vector if is_moment else np.cross([ex,ey,ez],force)
    if ((plane=="XY" and (force[2] or couple[0] or couple[1])) or
            (plane=="ZY" and (force[0] or couple[1] or couple[2]))):
        raise ValueError("Out-of-plane member load")
    if is_moment:
        center,total,samples=start,1,[(start,1)]
    elif kind=="Point":
        center,total = start,1
        samples = [(start,1)]
        if start in (0,1):
            for d,v in zip(("FX","FY","FZ"),force):
                if v:
                    m.add_node_load((n if start==0 else j).name,d,v,"combined")
        else:
            m.add_member_pt_load(name,direction,value*factor,start*length,"combined")
    else:
        center,total = (start+end)/2,(end-start)*length
        m.add_member_dist_load(name,direction,value*factor,value*factor,
                               start*length,end*length,"combined")
        # Integrate eccentric line couples with two Gauss points per interval.
        samples = [(start+(k+.5+sign/np.sqrt(12))*(end-start)/8,total/16)
                   for k in range(8) for sign in (-1,1)]
    for pos,weight in samples:
        for d,v in zip(("MX","MY","MZ"),couple):
            if v:
                if pos in (0,1):
                    m.add_node_load((n if pos==0 else j).name,d,v*weight,"combined")
                else:
                    m.add_member_pt_load(name,d,v*weight,pos*length,"combined")
    accumulate(n,total*np.r_[force,couple+np.cross(center*axis,force)])
