"""Single-mat mixed section example. Coordinates in the mat XZ basis."""
import math
import re
import shapely as sh
from shapely.affinity import translate,rotate
from capacity import properties
from shapes import vertices
from mesh import outline


def num(v,low,high):
    if type(v) not in (int,float) or not low<=v<=high:
        raise ValueError(f"입력 범위 {low} ~ {high}")
    return v


def build_example(p):
    X,Z,t,mesh,soil,grout,ks,gc,gs,gg,ground=[num(p[k],a,b) for k,a,b in (
        ("X",1,12),("Z",1,12),("t",.1,3),("mesh",.2,2),("soil",0,5),
        ("grout",0,.5),("ks",100,1e7),("gc",0,50),("gs",0,50),("gg",0,50),("ground",-1000,1000))]
    mat=dict(X=X,Z=Z,thickness=t,mesh=mesh,ks=ks,E=30e6,nu=.2)
    shape=dict(type=p["shape"])
    if shape["type"]=="polygon":
        shape["vertices"]=vertices(p["boundary"])
    if shape["type"] not in ("rectangle","polygon","octagon","circle"):
        raise ValueError("기초 형상 확인")
    base=outline(mat,shape)
    top=ground-soil
    ps,gspec=p["columns"],p["beams"]
    if not 1<=len(ps)<=16 or len(gspec)>24:
        raise ValueError("기둥 1~16개, 보 최대 24개")
    ids=set()
    for prefix,rows in (("P",ps),("TG",gspec)):
        for r in rows:
            if not re.fullmatch(prefix+r"[1-9]\d{0,3}",r["id"]) or r["id"] in ids:
                raise ValueError("부재 번호 중복 또는 형식 오류")
            ids.add(r["id"])
    nodes, members, sections, posts, beams = {},{},{},{},{}
    loads,distributed=[],[]
    opts=dict(posts=posts,girders=beams,sections=sections,anchor=0,spring="compression")
    data=dict(mat=mat,shape=shape,frame=dict(E=30e6,nu=.2,A=.2,Iy=.01,Iz=.01,J=.01),
              foundation_options=opts,nodes=nodes,members=members,loads={"D":loads},
              member_loads={"D":distributed},combinations={"Service":{"D":1}})
    occupied=sh.Polygon()
    w=dict(slab=base.area*t*gc,pedestal=0.,grout=0.,girder=0.)
    joints={}
    for r in ps:
        k=r["id"]
        x,z=num(r["x"],0,X),num(r["z"],0,Z)
        b,d=num(r["b"],.05,4),num(r["d"],.05,4)
        el=num(r["tog"],ground+grout,top+10)
        h=el-grout-top
        if h<.05:
            raise ValueError("페데스탈 높이 확인")
        form=r["shape"]
        if form=="rectangle":
            poly=sh.box(-b/2,-d/2,b/2,d/2)
        elif form in ("octagon","circle"):
            poly=sh.Point(0,0).buffer(b/2,quad_segs=2 if form=="octagon" else 24)
        elif form=="polygon":
            poly=sh.Polygon(vertices(r["profile"]))
            if not poly.is_valid or poly.area<.005:
                raise ValueError("비정형 단면 좌표 확인")
            poly=translate(poly,-poly.centroid.x,-poly.centroid.y)
        else:
            raise ValueError("단면 형상 오류")
        poly=rotate(poly,num(r["angle"],-360,360),origin=(0,0))
        footprint=translate(poly,x,z)
        if not base.covers(footprint) or not base.contains(sh.Point(x,z)) or occupied.intersects(footprint):
            raise ValueError(k+" 기초 경계 또는 단면 중첩 확인")
        occupied=occupied.union(footprint)
        area,iy,iz,roll=properties(sh.Polygon([(-u*1000,v*1000) for u,v in poly.exterior.coords]))
        j=4*iy*iz/(iy+iz)
        if form=="rectangle":
            u,v=sorted((b,d))
            j=v*u**3*(1/3-.21*u/v*(1-u**4/(12*v**4)))
        sec=list(map(float,[area,iy,iz,j,roll]))
        w["pedestal"]+=h*area*gc
        w["grout"]+=area*grout*gg
        posts[k]=dict(loop=list(footprint.exterior.coords)[:-1],h=h,sec=sec,tog=el,
                      weight=area*(h*gc+grout*gg))
        nodes[k+"B"]=[x,0,z]
        nodes[k+"T"]=[x,h,z]
        joints[k]={0:k+"B",h:k+"T"}
        loads.append([k+"T","FY",num(r["fy"],-1e5,1e5)])
    w["soil"]=(base.area-occupied.area)*soil*gs
    paths=[]
    for r in gspec:
        k,a,b=r["id"],r["start"],r["end"]
        if a not in posts or b not in posts or a==b:
            raise ValueError(k+" 시작 및 끝 기둥 확인")
        width,d=num(r["b"],.05,2),num(r["d"],.05,3)
        upper=ground+num(r["el"],-10,10)
        level=upper-top-d/2
        for end in (a,b):
            toc=posts[end]["tog"]-grout
            if upper>toc+1e-9:
                raise ValueError(f"{k} 상단 EL {upper:+.3f} m · {end} TOC {toc:+.3f} m보다 {(upper-toc)*1000:.2f} mm 높습니다.")
        if upper-d<top-1e-9:
            raise ValueError(k+" 보 하단이 기초 상단보다 낮습니다.")
        ends=[]
        for key in (a,b):
            name=joints[key].setdefault(round(level,8),key+"J"+str(len(joints[key])))
            x,_,z=nodes[key+"B"]
            nodes[name]=[x,level,z]
            ends.append(name)
        axis=sh.LineString([nodes[n][::2] for n in ends])
        poly=axis.buffer(width/2,cap_style="flat")
        clear=poly.difference(occupied)
        if clear.area<1e-6 or any(clear.intersection(q).area>1e-8 for q in paths):
            raise ValueError(k+" 연결보 중첩 또는 교차 확인")
        if any(poly.intersects(sh.Polygon(s["loop"])) for key,s in posts.items() if key not in (a,b)):
            raise ValueError(k+" 중간 기둥에서 보를 분할하세요.")
        paths.append(clear)
        force=clear.area*d*gc
        displaced=max(0,min(ground,upper)-upper+d)*gs
        w["soil"]-=clear.intersection(base).area*displaced
        w["girder"]+=force
        distributed.append([k,"UDL","FY",-force/axis.length,0,1,0,0,0])
        members[k]=ends
        u,v=sorted((width,d))
        sections[k]=[width*d,d*width**3/12,width*d**3/12,v*u**3*(1/3-.21*u/v*(1-u**4/(12*v**4))),0]
        beams[k]=dict(loop=list(poly.exterior.coords)[:-1],bottom=upper-d-top,depth=d,
                      fill=sh.to_wkt(clear,rounding_precision=14),displaced=displaced)
    for key,stations in joints.items():
        chain=[stations[y] for y in sorted(stations)]
        for i,(a,b) in enumerate(zip(chain,chain[1:])):
            if nodes[b][1]-nodes[a][1]<.001:
                raise ValueError("인접 연결보 중심 높이 차이가 1 mm 미만입니다.")
            name=f"{key}_{i+1}"
            members[name]=[a,b]
            sections[name]=posts[key]["sec"]
    opts.update(weights=w,soil_pressure=gs*soil,levels=dict(top=top,bottom=top-t,ground=ground,
        height=max(q["h"] for q in posts.values()),grout=grout,tog=max(q["tog"] for q in posts.values()),
        showWater="off",showLevels="on"))
    def count(dim,i):
        grid=sorted({0,dim/2,dim,*[r[i] for r in ps]})
        if min(b-a for a,b in zip(grid,grid[1:]))<.01:
            raise ValueError("페데스탈 좌표와 기준선을 일치시키거나 10 mm 이상 이격하세요.")
        return sum(math.ceil((b-a)/mesh) for a,b in zip(grid,grid[1:]))
    if count(X,"x")*count(Z,"z")>576:
        raise ValueError("요소 크기를 키워 주세요.")
    return data
