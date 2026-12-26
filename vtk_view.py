"""Offscreen VTK rendering for the browser."""
import base64
import io
import math
import numpy as np
import pyvista as pv
from PIL import Image
from capacity import DEFAULT, surface


def solid(poly, height):
    import shapely as sh
    pts = np.array([list(t.exterior.coords)[:3] for t in
                    sh.get_parts(sh.constrained_delaunay_triangles(poly))]).reshape(-1,2)
    faces = np.column_stack((np.full(len(pts)//3,3),np.arange(len(pts)).reshape(-1,3)))
    skin = pv.PolyData(np.column_stack((pts[:,0],np.zeros(len(pts)),pts[:,1])),faces)
    return skin.clean().extrude((0,height,0),capping=True).triangulate().compute_normals(auto_orient_normals=True)


def render(data, result, request):
    angle = math.radians(float(request.get("angle",35)))
    if not math.isfinite(angle):
        raise ValueError("Invalid angle")
    p = pv.Plotter(off_screen=True,window_size=(1120,620))
    p.set_background("#f6f9fc")
    out = {}
    try:
        if data is None:
            spec = DEFAULT.copy()
            for key, value in request["section"].items():
                if key not in ("b","h","cover_axis","ny","nz","diameter","fc","fy") or not 0 < value <= 5000:
                    raise ValueError("Invalid RC section")
                if key in ("ny","nz") and not 2 <= value <= 20:
                    raise ValueError("Bar counts 2–20")
                spec[key] = value
            if spec["cover_axis"] <= spec["diameter"]/2 or any(
                (spec[d]-2*spec["cover_axis"])/(spec[n]-1)<=spec["diameter"]
                for d,n in (("b","ny"),("h","nz"))):
                raise ValueError("Check bar spacing and cover")
            a = surface(spec)
            out["curves"] = [np.vstack((a[i],a[i+24,::-1])).tolist() for i in (12,0)]
            grid = pv.StructuredGrid(a[:,:,1], a[:,:,2], a[:,:,0])
            grid["P"] = a[:,:,0].ravel(order="F")
            p.add_mesh(grid,scalars="P",cmap="viridis",show_edges=True,edge_opacity=.2)
            p.set_scale(zscale=max(np.ptp(a[:,:,1]),np.ptp(a[:,:,2]))/np.ptp(a[:,:,0]))
            p.show_grid(xtitle="My (kNm)",ytitle="Mz (kNm)",ztitle="P (kN)",font_size=10)
            p.camera_position=[(math.cos(angle),math.sin(angle),.45),(0,0,0),(0,0,1)]
        else:
            mat = data["mat"]
            x,z,t = mat["X"],mat["Z"],mat["thickness"]
            if result:
                nodes = result["springs"]
                idx = {s["node"]:i for i,s in enumerate(nodes)}
                faces = [[3]+[idx[q["nodes"][i]] for i in tri] for q in result["plates"].values()
                         for tri in ((0,1,2),(0,2,3))]
                grid = pv.PolyData(np.array([[s["x"],0.,s["z"]] for s in nodes]),np.array(faces))
                grid["q"] = np.array([s["pressure_kPa"] for s in nodes])
                lo,hi = grid.get_data_range("q")
                p.add_mesh(grid,scalars="q",lighting=False,cmap=["#26359d","#1867d1","#139be0","#16c6cd","#37c885","#a0d849","#f1dd41","#ffa031","#ee532b","#ba192f"],n_colors=10,
                           clim=(lo,hi) if hi-lo>1e-9 else (0,max(hi,1)),
                           interpolate_before_map=True,show_edges=request.get("edges",False),
                           scalar_bar_args=dict(title="q (kPa)",n_labels=11,fmt="%.2f",width=.7,position_x=.15,height=.09,title_font_size=15,label_font_size=14))
                if hi-lo>1e-7:
                    lines=grid.contour(np.linspace(lo,hi,11)[1:-1],scalars="q")
                    if lines.n_points:
                        p.add_mesh(lines,color="#344657",opacity=.55)
            else:
                from mesh import outline
                import shapely as sh
                from shapely.affinity import translate
                base=solid(outline(mat,data.get("shape",{})),-t)
                p.add_mesh(base,color="#b8c9dc",split_sharp_edges=True)
                p.add_mesh(base.extract_feature_edges(feature_angle=35),color="#385274")
                pedestal=data["foundation_options"].get("pedestal")
                options=data["foundation_options"]
                if "posts" in options:
                    for name,post in options["posts"].items():
                        profile=sh.Polygon(post["loop"])
                        p.add_mesh(solid(profile,post["h"]),color="#217789",split_sharp_edges=True)
                        if options["levels"]["grout"]:
                            cap=solid(profile,options["levels"]["grout"])
                            cap.translate((0,post["h"],0),inplace=True)
                            p.add_mesh(cap,color="#ec9e36")
                        p.add_point_labels([(profile.centroid.x,post["h"]+.08,profile.centroid.y)],
                          [f"{name}  {post['tog']:+.2f}"],font_size=16,always_visible=True,show_points=False)
                    for beam in options["girders"].values():
                        body=solid(sh.Polygon(beam["loop"]),beam["depth"])
                        body.translate((0,beam["bottom"],0),inplace=True)
                        p.add_mesh(body,color="#516ea4",split_sharp_edges=True)
                elif "Weba" in data["members"]:
                    cx,cz=x/2,z/2
                    height=data["nodes"]["j"][1]
                    for dz in (-.2,.2):
                        p.add_mesh(pv.Box(bounds=(cx-.15,cx+.15,0,height,cz+dz-.01,cz+dz+.01)),color="#325981",show_edges=True)
                    p.add_mesh(pv.Box(bounds=(cx-.006,cx+.006,0,height,cz-.19,cz+.19)),color="#486d90")
                else:
                    ties=data["foundation_options"].get("ties",{})
                    for key,(a,b) in data["members"].items():
                        if key in ties.get("beams",{}):
                            beam=solid(sh.Polygon(ties["beams"][key]),ties["depth"])
                            beam.translate((0,data["nodes"][a][1]-ties["depth"]/2,0),inplace=True)
                            p.add_mesh(beam,color="#536da4",split_sharp_edges=True)
                            continue
                        if key in [k+"U" for k in ties.get("upper",{})]:
                            continue
                        b=ties.get("upper",{}).get(key,b)
                        if pedestal and key in pedestal["members"]:
                            u,_,w=data["nodes"][a]
                            profile=translate(sh.Polygon(pedestal["vertices"]),u,w)
                            p.add_mesh(solid(profile,data["nodes"][b][1]),color="#367892",split_sharp_edges=True)
                            continue
                        p.add_mesh(pv.Line(data["nodes"][a],data["nodes"][b]).tube(radius=.045),color="#235578")
                if data["foundation_options"]["anchor"]:
                    for i in (.25,.75):
                        for j in (.25,.75):
                            u,w=i*x,j*z
                            if data["shape"]["type"]=="ring":
                                d=(x+data["shape"]["inner"])/math.sqrt(2)
                                u,w=x/2+(i-.5)*d,z/2+(j-.5)*d
                            p.add_mesh(pv.Line((u,-t*1.4,w),(u,.1,w)).tube(radius=.035),color="orange")
                levels=data["foundation_options"].get("levels")
                if levels:
                    if pedestal and levels["grout"]:
                        for key in pedestal["members"]:
                            a,b=data["members"][key]
                            u,_,w=data["nodes"][a]
                            grout=solid(translate(sh.Polygon(pedestal["vertices"]),u,w),levels["grout"])
                            grout.translate((0,levels["height"],0),inplace=True)
                            p.add_mesh(grout,color="#ea9437")
                    if levels["showLevels"]=="on":
                        marks=[("MAX TOG" if "posts" in options else "TOG",levels["tog"],"#be610a"),("GROUND",levels["ground"],"#865731"),
                               ("MAT TOP",levels["top"],"#243f62"),("MAT BOTTOM",levels["bottom"],"#243f62")]
                        if "ties" in data["foundation_options"]:
                            marks.append(("TIE TOP",data["foundation_options"]["ties"]["top"],"#394f87"))
                        if levels["showWater"]=="on":
                            marks.append(("GWL",levels["water"],"#0679b6"))
                        # Reference planes are graphical only.
                        for i,(name,el,col) in enumerate(marks):
                            y=el-levels["top"]
                            edge=(0,y,z)
                            if name in ("GROUND","GWL"):
                                p.add_mesh(pv.Plane(center=(x/2,y,z/2),direction=(0,1,0),
                                                   i_size=z*1.08,j_size=x*1.08),color=col,opacity=.15)
                            p.add_mesh(pv.Line(edge,(-x*.16,y,z)),color=col,line_width=3)
                            p.add_point_labels([(-x*.16,y,z)],[name],text_color=col,font_size=13,
                                               always_visible=True,show_points=False,shape_opacity=.75)
                            p.add_text(f"{name}  EL {el:+.3f} m",position=(12,590-i*25),font_size=10,color=col)
            p.camera_position=[(math.sin(angle),.85,math.cos(angle)),(0,0,0),(0,1,0)]
            if result or request.get("plan"):
                p.camera_position=[(0,1,0),(0,0,0),(0,0,-1)]
            p.add_axes()
        p.enable_parallel_projection()
        p.reset_camera()
        p.camera.zoom(min(5,max(.4,float(request.get("zoom",1)))))
        with io.BytesIO() as buf:
            Image.fromarray(p.screenshot(return_img=True)).save(buf,format="PNG")
            out["png"]=base64.b64encode(buf.getvalue()).decode()
        return out
    finally:
        p.close()
