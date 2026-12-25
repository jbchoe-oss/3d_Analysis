"""Draw the solver basis, keeping the global corner triad aligned with the camera."""
import numpy as np
from matplotlib.artist import Artist
from matplotlib.patches import FancyArrowPatch
from matplotlib.text import Text
from mpl_toolkits.mplot3d import proj3d
from matplotlib.transforms import IdentityTransform

COLORS = ("#cc282e","#078147","#175cdb")


class Compass(Artist):
    def __init__(self,ax):
        super().__init__()
        self.ax=ax
        self.set_in_layout(False)
        self.set_zorder(1000)

    def draw(self,renderer):
        # The cube displays solver XYZ as XZY. Use the live projection (including
        # axis reversal) on each redraw, even while the camera is dragged.
        ax=self.ax
        bounds=np.array([ax.get_xlim(),ax.get_ylim(),ax.get_zlim()])
        origin=bounds.mean(axis=1)
        pts=np.vstack([origin,origin+np.eye(3)[[0,2,1]]])
        uv=ax.transData.transform(np.array(proj3d.proj_transform(*pts.T,ax.get_proj())[:2]).T)
        directions=uv[1:]-uv[0]
        size=renderer.points_to_pixels(26)
        directions*=size/max(np.linalg.norm(directions,axis=1).max(),1e-12)
        base=np.array([ax.figure.bbox.x0,ax.figure.bbox.y0])+1.55*size
        for name,color,v in zip("XYZ",COLORS,directions):
            tip=base+v
            arrow=FancyArrowPatch(base,tip,transform=IdentityTransform(),color=color,
                                  linewidth=1.8,arrowstyle="-|>",mutation_scale=10,shrinkA=0,shrinkB=0)
            label=Text(*(base+1.26*v),name,ha="center",va="center",weight="bold",
                       color=color,fontsize=9,transform=IdentityTransform())
            for obj in (arrow,label):
                obj.set_figure(ax.figure)
                obj.draw(renderer)


def triad(ax,p,basis,length,labels=True):
    for name,color,axis in zip("xyz",COLORS,basis):
        delta=axis[[0,2,1]]*length
        ax.quiver(*p,*delta,color=color,arrow_length_ratio=.26,linewidth=1.7)
        if labels:
            ax.text(*(p+delta*1.12),name,color=color,weight="bold",fontsize=9)


def annotate(w,ax,points):
    ax.invert_yaxis()
    if w.global_axes.isChecked():
        ax.add_artist(Compass(ax))
    selected=w.member.currentText()
    mode=w.local_axes.currentIndex()
    if mode in (1,2):
        for name,m in w.model.members.items():
            if mode==1 and name!=selected:
                continue
            a,b=w.data["members"][name]
            p=(points[a]+points[b])/2
            triad(ax,p,m.T()[:3,:3],.22*m.L(),name==selected or mode==1)


def mesh_labels(w,ax,plan=False,case=None,scale=0):
    """Show stable solver IDs; projection geometry follows the displaced mesh."""
    if not (w.mesh_nodes.isChecked() or w.plate_labels.isChecked() or w.plate_axes.currentIndex()):
        return
    from matplotlib import patheffects
    from mpl_toolkits.mplot3d import art3d
    positions={}
    disps={p["node"]:p["displacement"] for p in case["springs"]} if scale else {}
    halo=[patheffects.withStroke(linewidth=2,foreground="white")]
    def label(p,text,color):
        ax.text(*p,text,color=color,fontsize=7,ha="center",va="center",path_effects=halo)
    for q in w.model.quads.values():
        for n in (q.i_node,q.j_node,q.m_node,q.n_node):
            if n.name in positions:
                continue
            xyz=np.array([n.X,n.Y,n.Z])+scale*np.array(disps.get(n.name,[0]*3))
            pos=xyz[[0,2]] if plan else xyz[[0,2,1]]
            positions[n.name]=pos
            if w.mesh_nodes.isChecked():
                label(pos,n.name,"#133878")
    segments=[]
    colors=[]
    for k,q in w.model.quads.items():
        v=np.array([positions[n.name] for n in (q.i_node,q.j_node,q.m_node,q.n_node)])
        p=v.mean(axis=0)
        if w.plate_labels.isChecked():
            label(p,k,"#803211")
        mode=w.plate_axes.currentIndex()
        if not mode or (mode==1 and k!=w.plate_id.currentText()):
            continue
        basis=q.T()[:3,:3]
        size=min(np.linalg.norm(v-np.roll(v,1,axis=0),axis=1))*(.83 if mode==1 else .33)
        if k==w.plate_id.currentText():
            ax.plot(*np.vstack([v,v[0]]).T,color="#a74409",lw=1.6)
        if not plan and mode==1:
            triad(ax,p,basis,size)
        else:
            for index,unit in enumerate(basis):
                end=p+size*unit[[0,2] if plan else [0,2,1]]
                if plan and index==2:
                    label(p,"⊙" if unit[1]<0 else "⊗",COLORS[2])
                    continue
                if plan:
                    ax.annotate("",xy=end,xytext=p,arrowprops=dict(arrowstyle="->",color=COLORS[index],shrinkA=0,shrinkB=0))
                else:
                    cross=basis[(index+1)%3][[0,2,1]]
                    segments.append([p,end])
                    for sign in (-1,1):
                        segments.append([end,end-.24*(end-p)+sign*.11*size*cross])
                    colors.extend([COLORS[index]]*3)
                if mode==1:
                    label(end,"xyz"[index],COLORS[index])
    if segments:
        ax.add_collection3d(art3d.Line3DCollection(segments,colors=colors,linewidths=1.15))
