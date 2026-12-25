"""Planar editing of a 3D frame. The editor works on a detached model."""
from copy import deepcopy
import numpy as np
from PySide6 import QtWidgets as W
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.patches import Rectangle
from mesh import outline
from analyze import build


def unique(mapping,prefix):
    i=1
    while prefix+str(i) in mapping:
        i+=1
    return prefix+str(i)


def joint(data,point):
    for name,v in data["nodes"].items():
        if np.linalg.norm(np.subtract(v,point))<1e-8:
            return name
    name=unique(data["nodes"],"J")
    data["nodes"][name]=list(point)
    return name


def link(data,a,b):
    if a==b or any(set(edge)=={a,b} for edge in data["members"].values()):
        raise ValueError("Zero length or duplicate member")
    name=unique(data["members"],"M")
    data["members"][name]=[a,b]
    return name


def translate(data,selected,shift,copy):
    if not selected or not np.any(shift):
        raise ValueError("Select joints and specify a non-zero shift")
    moved={n:np.add(data["nodes"][n],shift).tolist() for n in selected}
    if copy:
        edges=[(name,a,b) for name,(a,b) in data["members"].items() if a in moved and b in moved]
        if not edges:
            raise ValueError("Select both ends of at least one member")
        mapping={n:joint(data,moved[n]) for n in selected if any(n in (a,b) for _,a,b in edges)}
        targets=data.get("column",{}).get("targets",[])
        for name,a,b in edges:
            new=link(data,mapping[a],mapping[b])
            if name in data.get("beta",{}):
                data["beta"][new]=data["beta"][name]
            if name in targets:
                targets.append(new)
        return set(mapping.values())
    data["nodes"].update(moved)
    return selected


class Draft(W.QDialog):
    def __init__(self,parent,data):
        super().__init__(parent)
        self.setWindowTitle("Frame editor   /   m")
        self.resize(990,710)
        self.data=deepcopy(data)
        self.selected=set()
        self.history=[]
        self.start=None
        layout=W.QVBoxLayout(self)
        bar=W.QHBoxLayout()
        layout.addLayout(bar)
        self.plane=W.QComboBox()
        self.plane.addItems(["XZ","XY","ZY"])
        self.tool=W.QComboBox()
        self.tool.addItems(["Box select","Draw member"])
        self.depth=W.QDoubleSpinBox()
        self.depth.setRange(-1e5,1e5)
        self.step=W.QDoubleSpinBox()
        self.step.setDecimals(3)
        self.step.setRange(.001,1e4)
        self.step.setValue(.5)
        for title,widget in [("Plane",self.plane),("Fixed coordinate",self.depth),("Snap (m)",self.step),("Tool",self.tool)]:
            bar.addWidget(W.QLabel(title))
            bar.addWidget(widget)
            (widget.valueChanged if hasattr(widget,"valueChanged") else widget.currentIndexChanged).connect(self.reset)
        self.figure=Figure(layout="constrained")
        self.canvas=FigureCanvasQTAgg(self.figure)
        layout.addWidget(self.canvas)
        self.canvas.mpl_connect("button_press_event",self.press)
        self.canvas.mpl_connect("motion_notify_event",self.drag)
        self.canvas.mpl_connect("button_release_event",self.release)
        self.note=W.QLabel()
        layout.addWidget(self.note)
        row=W.QHBoxLayout()
        layout.addLayout(row)
        self.shift=[]
        for axis in "XYZ":
            spin=W.QDoubleSpinBox()
            spin.setDecimals(3)
            spin.setRange(-1e5,1e5)
            spin.setPrefix("Δ"+axis+"  ")
            self.shift.append(spin)
            row.addWidget(spin)
        for label,fn in [("Move",lambda:self.change(False)),("Copy geometry",lambda:self.change(True)),
                         ("Undo",self.undo),("Apply",self.apply),("Cancel",self.reject)]:
            button=W.QPushButton(label)
            button.setAutoDefault(False)
            button.clicked.connect(fn)
            row.addWidget(button)
        self.reset()

    def reset(self):
        self.selected.clear()
        self.start=None
        self.draw()

    def draw(self):
        self.figure.clear()
        ax=self.ax=self.figure.subplots()
        plane=self.plane.currentText()
        self.axes=["XYZ".index(k) for k in plane]
        self.fixed=3-sum(self.axes)
        self.depth.setPrefix("XYZ"[self.fixed]+" = ")
        self.points={n:np.array(v)[self.axes] for n,v in self.data["nodes"].items()
                     if abs(v[self.fixed]-self.depth.value())<1e-8}
        poly=outline(self.data["mat"],self.data.get("shape",{}))
        if plane=="XZ":
            ax.fill(*poly.exterior.xy,color="#dbedf4",edgecolor="#4f8999")
        else:
            ax.plot([0,self.data["mat"][plane[0]]],[0,0],lw=4,color="#78acbc")
        for a,b in self.data["members"].values():
            if a in self.points and b in self.points:
                ax.plot(*zip(self.points[a],self.points[b]),lw=2,color="#24547d")
        for n,p in self.points.items():
            ax.plot(*p,"o",color="#d45c19" if n in self.selected else "#126e89")
            ax.annotate(n,p,xytext=(4,5),textcoords="offset points")
        height=max(4,max(v[1] for v in self.data["nodes"].values()))
        for dim,lim in zip(plane,(ax.set_xlim,ax.set_ylim)):
            upper=self.data["mat"].get(dim,height)
            vals=[v["XYZ".index(dim)] for v in self.data["nodes"].values()]
            lim(min(0,min(vals))-1,max(upper,max(vals))+1)
        from matplotlib.ticker import MultipleLocator
        for axis,span in [(ax.xaxis,np.ptp(ax.get_xlim())),(ax.yaxis,np.ptp(ax.get_ylim()))]:
            axis.set_major_locator(MultipleLocator(self.step.value()*max(1,np.ceil(span/self.step.value()/20))))
        ax.set(aspect="equal",xlabel=plane[0]+" (m)",ylabel=plane[1]+" (m)")
        ax.grid(alpha=.4)
        self.note.setText(f"{len(self.selected)} selected   /   Drag a box or draw from start to end. Only joints on this plane are editable.")
        self.canvas.draw_idle()

    def press(self,e):
        if e.inaxes==self.ax and e.button==1:
            self.start=np.array([e.xdata,e.ydata])
            self.box=Rectangle(self.start,0,0,edgecolor="#115bb2",facecolor="#146eff20")
            self.ax.add_patch(self.box)

    def drag(self,e):
        if self.start is not None and e.inaxes==self.ax:
            self.box.set_width(e.xdata-self.start[0])
            self.box.set_height(e.ydata-self.start[1])
            self.canvas.draw_idle()

    def snap(self,p):
        for xy in self.points.values():
            if np.linalg.norm(self.ax.transData.transform(xy)-self.ax.transData.transform(p))<10:
                p=xy
                break
        else:
            p=np.round(p/self.step.value())*self.step.value()
        xyz=np.zeros(3)
        xyz[self.axes]=p
        xyz[self.fixed]=self.depth.value()
        return xyz.tolist()

    def release(self,e):
        if self.start is None:
            return
        a,self.start=self.start,None
        if e.inaxes!=self.ax:
            self.draw()
            return
        b=np.array([e.xdata,e.ydata])
        if self.tool.currentIndex()==0:
            self.selected={n for n,p in self.points.items() if np.all((p-a)*(p-b)<=0)}
        else:
            draft=deepcopy(self.data)
            try:
                link(draft,joint(draft,self.snap(a)),joint(draft,self.snap(b)))
            except ValueError as exc:
                self.draw()
                self.note.setText(str(exc))
                return
            self.history.append(self.data)
            self.data=draft
        self.draw()

    def change(self,copy):
        draft=deepcopy(self.data)
        try:
            selected=translate(draft,self.selected,[s.value() for s in self.shift],copy)
        except ValueError as exc:
            self.note.setText(str(exc))
            return
        self.history.append(self.data)
        self.data=draft
        self.selected=selected
        self.draw()

    def undo(self):
        if self.history:
            self.data=self.history.pop()
            self.reset()

    def apply(self):
        try:
            build(self.data)
        except Exception as exc:
            self.note.setText(str(exc))
            return
        self.accept()
