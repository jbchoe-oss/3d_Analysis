"""Footprints in global XZ (metres), centred pedestal sections in local yz."""
import math
import shapely as sh
from shapely.affinity import translate, scale
from capacity import properties
from mesh import outline


def vertices(text):
    points = [list(map(float,p.split(','))) for p in text.split(';') if p.strip()]
    if not 3 <= len(points) <= 40 or any(len(p)!=2 or not all(map(math.isfinite,p)) for p in points):
        raise ValueError("꼭짓점 3~40개를 X,Z; X,Z 형식으로 입력하세요.")
    return points


def configure(data, opts, connection):
    mat = data["mat"]
    x,z = mat["X"],mat["Z"]
    kind = opts.get("footprint","rectangle")
    shape = data["shape"] = {"type":kind}
    coords = data["nodes"]
    if kind=="polygon":
        shape["vertices"]=vertices(opts["boundary"])
    if kind=="ring":
        if connection=="H":
            raise ValueError("링월은 중심점 연결을 선택하세요.")
        shape["inner"]=inner=opts["inner"]
        r=(x+inner)/4
        for pt in coords.values():
            dx,dz=pt[0]-x/2,pt[2]-z/2
            a=math.atan2(dz,dx) if dx or dz else 0
            pt[0],pt[2]=x/2+r*math.cos(a),z/2+r*math.sin(a)
    poly=outline(mat,shape)
    if kind=="polygon" and "i" in coords and connection!="H" and not poly.contains(sh.Point(x/2,z/2)):
        pt=poly.representative_point()
        for v in coords.values():
            v[0],v[2]=pt.x,pt.y
    for px,py,pz in coords.values():
        if not py and not poly.buffer(1e-8).covers(sh.Point(px,pz)):
            raise ValueError("기둥 위치가 기초 밖입니다. 외곽선 또는 배치를 변경하세요.")
    form=opts.get("pedestal","default")
    if form=="default":
        return
    if connection=="H":
        raise ValueError("H형 연결과 별도 페데스탈 단면은 동시에 사용할 수 없습니다.")
    b,h=opts["pw"],opts["pd"]
    if not .02<=b<=5 or not .02<=h<=5:
        raise ValueError("페데스탈 치수 범위 0.02~5 m")
    if form=="rectangle":
        section=sh.box(0,0,b,h)
    elif form in ("circle","octagon"):
        section=sh.Point(0,0).buffer(b/2,quad_segs=24 if form=="circle" else 2)
    elif form=="polygon":
        section=sh.Polygon(vertices(opts["profile"]))
    else:
        raise ValueError("Invalid pedestal")
    if not section.is_valid or section.area<1e-5:
        raise ValueError("페데스탈 외곽선을 확인하세요.")
    section=translate(section,-section.centroid.x,-section.centroid.y)
    # A vertical member has local y = -X, local z = +Z.
    area,iy,iz,roll=properties(scale(section,-1000,1000,origin=(0,0)))
    members=[]
    for key,(a,c) in data["members"].items():
        u,v,w=coords[a]
        if v==0 and coords[c][1]>0:
            if not poly.buffer(1e-8).covers(translate(section,u,w)):
                raise ValueError("페데스탈이 기초 경계 또는 개구부를 넘습니다.")
            members.append(key)
    torsion=4*iy*iz/(iy+iz)
    if form=="rectangle":
        a,d=sorted((b,h))
        torsion=d*a**3*(1/3-.21*a/d*(1-a**4/(12*d**4)))
    data["foundation_options"]["pedestal"]=dict(members=members,vertices=list(section.exterior.coords)[:-1],
        A=float(area),Iy=float(iy),Iz=float(iz),J=float(torsion),roll=roll)


def elevations(data, opts):
    """Keep the solver origin at mat top. Attach dead loads to case D."""
    if not opts:
        return
    limits=dict(ground=(-10000,10000),tog=(-10000,10000),soilHeight=(0,10),
                water=(-10000,10000),grout=(0,1),gammaC=(0,100),gammaS=(0,100),gammaG=(0,100))
    for k,(lo,hi) in limits.items():
        if type(opts.get(k)) not in (int,float) or not lo<=opts[k]<=hi:
            raise ValueError(f"{k} 범위 {lo} ~ {hi}")
    top=opts["ground"]-opts["soilHeight"]
    h=opts["tog"]-opts["grout"]-top
    if not 0<h<=10 or opts["soilHeight"]>h:
        raise ValueError("페데스탈 높이는 0 초과 10 m 이하이고 상단은 지표면 이상이어야 합니다.")
    for pt in data["nodes"].values():
        if pt[1]>0:
            pt[1]=h
    options=data["foundation_options"]
    mat=data["mat"]
    poly=outline(mat,data["shape"])
    ped=options.get("pedestal")
    footprints=[]
    if ped:
        for key in ped["members"]:
            a,_=data["members"][key]
            x,_,z=data["nodes"][a]
            footprints.append(translate(sh.Polygon(ped["vertices"]),x,z))
    if not ped and (opts["grout"] or opts["soilHeight"]):
        raise ValueError("토피 또는 그라우트 적용 시 실제 페데스탈 형상을 선택하세요.")
    area=sum(s.area for s in footprints)
    if area-sh.union_all(footprints).area>1e-8:
        raise ValueError("페데스탈 단면 중첩")
    gc=opts["gammaC"] if opts.get("weight")=="on" else 0
    press=opts["gammaS"]*opts["soilHeight"]
    options["levels"]=dict(**opts,top=top,bottom=top-mat["thickness"],height=h)
    options["weights"]=dict(slab=poly.area*mat["thickness"]*gc if mat["E"]!=200000000 else 0,
        soil=(poly.area-area)*press,pedestal=area*h*gc,grout=area*opts["grout"]*opts["gammaG"])
    options["soil_pressure"]=press


def dead_loads(m,data):
    opts=data.get("foundation_options",{})
    if "weights" not in opts:
        return
    w=opts["weights"]
    ped=opts.get("pedestal",{})
    exclusions=[]
    for key,post in opts.get("posts",{}).items():
        exclusions.append(sh.Polygon(post["loop"]))
        yield m.nodes["frame_"+key+"T"],post["weight"]
    displaced=[(sh.from_wkt(g["fill"]),g["displaced"]) for g in opts.get("girders",{}).values() if g["displaced"]]
    for key in ped.get("members",[]):
        a,b=data["members"][key]
        x,_,z=data["nodes"][a]
        exclusions.append(translate(sh.Polygon(ped["vertices"]),x,z))
        b=opts.get("ties",{}).get("upper",{}).get(key,b)
        yield m.nodes["frame_"+b],(w["pedestal"]+w["grout"])/len(ped["members"])
    if not (w["slab"] or w["soil"]):
        return
    mask=sh.union_all(exclusions)
    ties=opts.get("ties",{})
    buried=sh.union_all([sh.from_wkt(v) for v in ties.get("fill",[])])
    uniform=w["slab"]/outline(data["mat"],data["shape"]).area
    # Integrate linear shape functions on the two triangles of each plate.
    for q in m.quads.values():
        for nodes in ((q.i_node,q.j_node,q.m_node),(q.i_node,q.m_node,q.n_node)):
            a,b,c=[(n.X,n.Z) for n in nodes]
            tri=sh.Polygon([a,b,c])
            for n in nodes:
                yield n,uniform*tri.area/3
            if not opts["soil_pressure"]:
                continue
            cut=tri.difference(mask)
            if cut.area<=1e-14:
                continue
            patches=[(cut,opts["soil_pressure"])]
            patches.extend((cut.intersection(poly),-load) for poly,load in displaced)
            if ties.get("displaced"):
                patches.append((cut.intersection(buried),-ties["displaced"]))
            for patch,intensity in patches:
                if patch.area<=1e-14:
                    continue
                x,z=patch.centroid.coords[0]
                def det(u,v):
                    return (u[0]-x)*(v[1]-z)-(v[0]-x)*(u[1]-z)
                for n,coeff in zip(nodes,(det(b,c),det(c,a),det(a,b))):
                    yield n,intensity*patch.area*coeff/(2*tri.area)


def drawing(data, request):
    """Horizontal outlines and true cuts, in m relative to global XZ and EL."""
    opts=data["foundation_options"]
    lvl=opts["levels"]
    mat=data["mat"]
    base=outline(mat,data["shape"])
    along_x=request.get("direction")!="Z"
    across=mat["Z" if along_x else "X"]
    at=float(request.get("fraction",.5))*across
    if not 0<=at<=across:
        raise ValueError("단면 위치 범위 초과")
    line=sh.LineString([(-1,at),(mat["X"]+1,at)] if along_x else [(at,-1),(at,mat["Z"]+1)])
    def cuts(poly):
        return [[part.bounds[0],part.bounds[2]] if along_x else [part.bounds[1],part.bounds[3]]
                for part in sh.get_parts(poly.intersection(line)) if part.length>1e-8]
    columns=[]
    profiles=[]
    ped=opts.get("pedestal")
    for key,(a,b) in data["members"].items():
        x,y,z=data["nodes"][a]
        if y or data["nodes"][b][1]<=0:
            continue
        if ped:
            poly=translate(sh.Polygon(ped["vertices"]),x,z)
        elif "Weba" in data["members"]:
            poly=sh.union_all([sh.box(x-.15,z+dz-.01,x+.15,z+dz+.01) for dz in (-.2,.2)]
                              +[sh.box(x-.006,z-.19,x+.006,z+.19)])
        else:
            poly=sh.Point(x,z).buffer(.045)
        profiles.append(poly)
        columns.append(dict(name=key,xy=[x,z],outline=list(poly.exterior.coords),cuts=cuts(poly)))
    girders=[]
    for key,loop in opts.get("ties",{}).get("beams",{}).items():
        girders.append(dict(name=key,outline=loop,cuts=cuts(sh.Polygon(loop)),
                            top=opts["ties"]["top"],bottom=opts["ties"]["bottom"]))
    return dict(girders=girders,at=at,columns=columns,levels=lvl,alongX=along_x,base=cuts(base),
                soil=cuts(base.difference(sh.union_all(profiles))),
                loops=[list(r.coords) for r in [base.exterior,*base.interiors]])


def tie_girders(data, settings):
    mode=settings.get("ties","legacy")
    if mode=="legacy":
        return
    members=data["members"]
    if "C4" not in members:
        raise ValueError("Tie-Girder는 4기둥 배치에서 선택하세요.")
    for i in range(1,5):
        del members["B"+str(i)]
    if mode=="none":
        return
    opts=data["foundation_options"]
    ped=opts.get("pedestal")
    if not ped or mode!="custom":
        raise ValueError("Tie-Girder는 실제 페데스탈 단면을 지정하세요.")
    links=settings["links"]
    if not links or len(set(links))!=len(links) or not set(links)<=set("1234"):
        raise ValueError("연결할 기둥 쌍을 선택하세요.")
    levels=opts["levels"]
    width,depth=settings["tieWidth"],settings["tieDepth"]
    top=levels["ground"]+settings["tieOffset"]
    bottom=top-depth
    if not (.05<=width<=3 and .05<=depth<=3 and bottom>=levels["top"]-1e-9
            and top<=levels["tog"]-levels["grout"]+1e-9):
        raise ValueError("보 폭·깊이 0.05~3 m, 보 상단은 양쪽 페데스탈 TOC 이하, 보 하단은 기초 상단 이상이어야 합니다.")
    y=(top+bottom)/2-levels["top"]
    nodes=data["nodes"]
    ties=opts["ties"]=dict(width=width,depth=depth,top=top,bottom=bottom,beams={},upper={})
    ped_shapes=[]
    for key in ped["members"]:
        a,b=members[key]
        x,_,z=nodes[a]
        ped_shapes.append(translate(sh.Polygon(ped["vertices"]),x,z))
        if key[1] in links or str((int(key[1])-2)%4+1) in links:
            j="J"+key[1]
            nodes[j]=[x,y,z]
            ties["upper"][key]=b
            members[key]=[a,j]
            members[key+"U"]=[j,b]
    columns=sh.union_all(ped_shapes)
    drawn=columns
    w=opts["weights"]
    w["girder"]=0.
    mat=outline(data["mat"],data["shape"])
    embedded=max(0,min(top,levels["ground"])-bottom)
    ties["displaced"]=embedded*levels["gammaS"]
    ties["fill"]=[]
    for i in links:
        k="TG"+i
        a,b="J"+i,"J"+str(int(i)%4+1)
        members[k]=[a,b]
        axis=sh.LineString([(nodes[j][0],nodes[j][2]) for j in (a,b)])
        beam=axis.buffer(width/2,cap_style="flat")
        clear=beam.difference(drawn)
        if clear.area<1e-8:
            raise ValueError("연결보 순길이가 부족합니다.")
        drawn=drawn.union(beam)
        ties["beams"][k]=list(beam.exterior.coords)[:-1]
        ties["fill"].append(sh.to_wkt(clear,rounding_precision=14))
        w["soil"]-=clear.intersection(mat).area*ties["displaced"]
        if levels["weight"]=="on":
            weight=clear.area*depth*levels["gammaC"]
            w["girder"]+=weight
            data.setdefault("member_loads",{}).setdefault("D",[]).append(
                [k,"UDL","FY",-weight/axis.length,0,1,0,0,0])
