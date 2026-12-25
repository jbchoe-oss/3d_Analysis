"""Result browser, retaining the solver's axes and native force signs."""
import csv
import numpy as np
from PySide6 import QtWidgets as W
from PySide6.QtCore import Qt
from views import FORCES
from frame import force_axis

TYPES = ["Node Displacements","Support Reactions","Beam End Forces","Beam Section Forces",
         "Plate centers","Base Pressure · global Y","Beam envelope","Soil Bearing Capacity","Shear & Moment Min/Max"]
FORCE = ["Fx kN","Fy kN","Fz kN","Mx kNm","My kNm","Mz kNm"]


def rows(results, combo, kind, member):
    r = results[combo]
    names = {v:k for k,v in r["node_ids"].items()}
    def label(k):
        return names.get(k,"mesh:"+k)
    if kind==0:
        nodes = dict(r["nodes"])
        nodes.update({label(k):v for k,v in r["mesh_dofs"].items() if k not in names})
        return ["Node","X mm","Y mm","Z mm","Resultant mm","rX rad","rY rad","rZ rad"], [
            [key,*[x*1000 for x in d[:3]],np.linalg.norm(d[:3])*1000,*d[3:]] for key,d in nodes.items()]
    if kind==1:
        return ["Node",*FORCE,"X m","Y m","Z m"], [
            [label(k),*d["total"],*d["xyz"]] for k,d in r["restraints"].items()]
    if kind==2:
        return ["Beam","End",*FORCE], [[k,end,*vec] for k,f in r["members"].items()
                                      for end,vec in (("i",f[0][:6]),("j",f[-1][6:]))]
    if kind==3:
        return ["Beam","x m",*FORCE],[
            [member,s[0],s[1],s[2],s[3],s[6],s[4],s[5]] for s in r["stations"][member]]
    if kind==4:
        return ["Plate","Mx kNm/m","My kNm/m","Mxy kNm/m","Qx kN/m","Qy kN/m"],[
            [k,*q["moment"],*q["shear"]] for k,q in r["plates"].items()]
    if kind==5:
        return ["Node","X m","Z m","Ry kN","Avg kPa","Peak kPa","S mm","Uplift"],[
            [label(p["node"]),p["x"],p["z"],p["reaction_kN"][1],p["pressure_kPa"],
             p["peak_kPa"],p["settlement_mm"],"Yes" if p["uplift"] else "No"] for p in r["springs"]]
    if kind==7:
        summary=r["summary"]
        peak=max(r["springs"],key=lambda p:p["peak_kPa"])
        check=r["foundation"]["checks"]["bearing_kPa"]
        return ["Peak node","Max kPa","Allow kPa","D/C","Check","Min kPa","Contact avg kPa",
                "Contact m²","Contact %","Uplift %","Soil Ry kN","Fixed Ry kN"], [
            [label(peak["node"]),summary["max_kPa"],check["limit"],check["ratio"],check["status"],
             summary["min_kPa"],summary["mean_contact_kPa"],summary["contact_m2"],summary["contact_pct"],
             summary["uplift_pct"],summary["reaction_kN"],summary["fixed_vertical_kN"]]]
    if kind==8:
        out=[]
        for key,stations in r["stations"].items():
            for i in (2,3,4,5):
                col=[(s[i],s[0]) for s in stations]
                out.append([key,FORCES[i-1],*min(col),*max(col),"kN" if i<4 else "kNm"])
        return ["Beam","Component","Min","At m","Max","At m","Unit"],out
    out = []
    for k in r["stations"]:
        for i,field in enumerate(FORCES,1):
            values = [(s[i],c,s[0]) for c,v in results.items() for s in v["stations"][k]]
            for label,fn in [("Min",min),("Max",max)]:
                value,c,x = fn(values)
                out.append([k,field,label,value,c,x,"kN" if i<4 else "kNm"])
    return ["Beam","Component","Limit","Value","Case","x m","Unit"],out


class Browser(W.QWidget):
    def __init__(self,win):
        super().__init__()
        self.win = win
        self.locating = False
        layout = W.QVBoxLayout(self)
        self.kind = W.QComboBox()
        self.kind.addItems(TYPES)
        layout.addWidget(self.kind)
        self.all_cases=W.QCheckBox("All load combinations")
        tools=W.QHBoxLayout()
        layout.addLayout(tools)
        tools.addWidget(self.all_cases)
        wide=W.QPushButton("Expand table")
        wide.setCheckable(True)
        tools.addWidget(wide)
        def resize_table(expanded):
            wide.setText("Restore view" if expanded else "Expand table")
            win.side.parentWidget().setSizes([0,0,1000] if expanded else [180,650,450])
        wide.toggled.connect(resize_table)
        self.all_cases.toggled.connect(self.refresh)
        self.global_force = W.QCheckBox("Global XYZ end forces")
        self.global_force.toggled.connect(self.refresh)
        self.global_force.hide()
        layout.addWidget(self.global_force)
        self.search = W.QLineEdit()
        self.search.setPlaceholderText("Filter rows…")
        layout.addWidget(self.search)
        self.table = W.QTableWidget()
        self.table.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(W.QAbstractItemView.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        layout.addWidget(self.table)
        self.label = W.QLabel()
        self.label.setWordWrap(True)
        layout.addWidget(self.label)
        save = W.QPushButton("Export visible rows · CSV")
        layout.addWidget(save)
        save.clicked.connect(self.export)
        self.search.textChanged.connect(self.filter)
        self.kind.currentIndexChanged.connect(self.search.clear)
        self.kind.currentIndexChanged.connect(self.refresh)
        self.table.cellDoubleClicked.connect(self.locate)
        self.table.horizontalHeader().sectionClicked.connect(self.sort)
        self.order = None
        self.values = []

    def refresh(self):
        w = self.win
        self.order = None
        self.values = []
        self.table.clearContents()
        self.table.setRowCount(0)
        combo = w.combo.currentText()
        if combo not in w.results or not w.member.currentText():
            self.label.setText("Run analysis (F5) to populate results.")
            return
        kind = self.kind.currentIndex()
        self.global_force.setVisible(kind==2)
        global_end=kind==2 and self.global_force.isChecked()
        self.all_cases.setEnabled(kind!=6)
        for c in (w.results if self.all_cases.isChecked() and kind!=6 else [combo]):
            labels,values = rows(w.results,c,kind,w.member.currentText())
            if global_end:
                for row in values:
                    basis=np.asarray(w.results[c]["axes"]["members"][row[0]])
                    row[2:]=(np.array(row[2:]).reshape(2,3) @ basis).flatten().tolist()
                labels=labels[:2]+["Global "+label for label in labels[2:]]
            self.headers = ["Load",*labels]
            self.values.extend([["All" if kind==6 else c,*row] for row in values])
        scope = "All combinations" if kind==6 or self.all_cases.isChecked() else combo
        self.label.setText(scope+"  ·  "+["Global axes","Total including springs","Local axes · i and j",
            "Local axes · x from i","Element local axes","Positive settlement","Sampled extrema","Peak / allowable · soil only","Sampled member extrema"][kind])
        if global_end:
            self.label.setText(scope+" · Global end forces · double click opens local section diagram")
        self.populate()

    def populate(self):
        t = self.table
        t.setColumnCount(len(self.headers))
        t.setHorizontalHeaderLabels(self.headers)
        t.setRowCount(len(self.values))
        for i,row in enumerate(self.values):
            for j,x in enumerate(row):
                item = W.QTableWidgetItem("—" if x is None else x if isinstance(x,str) else f"{x:.7g}")
                item.setToolTip(str(x))
                if x in ("OK","NG"):
                    item.setForeground(Qt.darkGreen if x=="OK" else Qt.red)
                if not isinstance(x,str):
                    item.setTextAlignment(Qt.AlignRight|Qt.AlignVCenter)
                t.setItem(i,j,item)
        t.resizeColumnsToContents()
        self.filter()

    def filter(self):
        text = self.search.text().lower()
        for i,row in enumerate(self.values):
            self.table.setRowHidden(i,text not in " ".join(map(str,row)).lower())

    def sort(self,j):
        if self.values:
            desc = self.order==(j,False)
            self.order = (j,desc)
            self.values.sort(key=lambda r:(r[j] is None,r[j]),reverse=desc)
            self.populate()

    def locate(self,i,j):
        self.locating=True
        try:
            self._locate(i,j)
        finally:
            self.locating=False

    def _locate(self,i,j):
        w,row,k = self.win,self.values[i],self.kind.currentIndex()
        if k!=6:
            w.combo.setCurrentText(row[0])
        row,j=row[1:],j-1
        if k in (2,3,6,8):
            if k==6:
                w.combo.setCurrentText(row[4])
            w.member.setCurrentText(row[0])
            w.mode.setCurrentIndex(4)
            if k in (6,8):
                w.detail.setCurrentText(row[1])
            elif j>=2:
                w.detail.setCurrentIndex([0,1,2,5,3,4][j-2])
            if k in (3,6,8):
                w.draw()
                w.fig.axes[0].axvline(row[1 if k==3 else 3 if k==8 and j<4 else 5],color="#e88112",ls="--")
                w.canvas.draw_idle()
        elif k in (0,1):
            r=w.results[w.combo.currentText()]
            if k==1:
                xyz=np.array(row[-3:])
                w.mode.setCurrentIndex(11)
            else:
                xyz=np.array(w.data["nodes"][row[0]] if row[0] in w.data["nodes"] else
                             r["restraints"][row[0].removeprefix("mesh:")]["xyz"],dtype=float)
                xyz+=np.array(row[1:4])*w.factor.value()/1000
                w.mode.setCurrentIndex(1)
            w.draw()
            w.fig.axes[0].scatter(*xyz[[0,2,1]],s=145,facecolors="none",edgecolors="red",lw=2)
            w.canvas.draw_idle()
        elif k==4:
            w.mode.setCurrentIndex(5)
            w.detail.setCurrentIndex(max(j-1,0))
            w.draw()
            q=w.model.quads[row[0]]
            v=[(n.X,n.Z) for n in (q.i_node,q.j_node,q.m_node,q.n_node,q.i_node)]
            w.fig.axes[0].plot(*zip(*v),color="black",lw=2)
            w.canvas.draw_idle()
        else:
            if k==5:
                x,z=row[1:3]
            else:
                key=w.results[w.combo.currentText()]["node_ids"].get(row[0],row[0].removeprefix("mesh:"))
                x,_,z=w.results[w.combo.currentText()]["restraints"][key]["xyz"]
            w.mode.setCurrentIndex(2)
            w.draw()
            w.fig.axes[0].scatter(x,z,s=120,facecolors="none",edgecolors="red",lw=2)
            w.canvas.draw_idle()

    def export(self):
        if not self.values:
            return
        path,_=W.QFileDialog.getSaveFileName(self,"Export table","results.csv","CSV (*.csv)")
        if path:
            try:
                with open(path,"w",encoding="utf-8-sig",newline="") as file:
                    writer=csv.writer(file)
                    writer.writerow(self.headers)
                    for i,row in enumerate(self.values):
                        if not self.table.isRowHidden(i):
                            writer.writerow(["'"+v if isinstance(v,str) and v.startswith(("=","+","-","@")) else v
                                             for v in row])
            except OSError as exc:
                self.win.error(exc)


def diagrams(ax,w,case,field):
    idx=FORCES.index(field)+1
    peak=max(abs(s[idx]) for values in case["stations"].values() for s in values)
    size=max(m.L() for m in w.model.members.values())*.16
    for key,member in w.model.members.items():
        stations=np.array(case["stations"][key])
        axes=member.T()[:3,:3]
        n=member.i_node
        baseline=np.array([n.X,n.Y,n.Z])+stations[:,0,None]*axes[0]
        direction=axes[2 if idx in (3,4) else 1]
        values=stations[:,idx]
        tips=baseline+direction*values[:,None]*size/(peak or 1)
        color="#006aaf" if key!=w.member.currentText() else "#b04808"
        ax.plot(*tips.T[[0,2,1]],color=color,lw=1.8,picker=4,gid=("members",key))
        for i in range(0,len(tips),max(1,len(tips)//10)):
            ax.plot(*np.stack([baseline[i],tips[i]]).T[[0,2,1]],lw=.65,color=color)
        i=np.argmax(abs(values))
        ax.text(*tips[i,[0,2,1]],f"{key} {values[i]:.3g}",color=color,fontsize=8)
    ax.set_title(field+"   /   local "+("kN" if idx<4 else "kN·m")+"   /   sampled peaks")


def moment_arrow(ax,point,moment,length,text):
    # Construct the arc in physical XYZ, then map to the XZY display.
    unit=moment/np.linalg.norm(moment)
    u=np.cross(unit,np.eye(3)[np.argmin(abs(unit))])
    u/=np.linalg.norm(u)
    v=np.cross(unit,u)
    t=np.linspace(0,1.55*np.pi,48)
    curve=(point+length*.46*(np.outer(np.cos(t),u)+np.outer(np.sin(t),v)))[:,[0,2,1]]
    color="#952591"
    ax.plot(*curve.T,color=color,lw=2)
    ax.quiver(*curve[-4],*(curve[-1]-curve[-4]),color=color,arrow_length_ratio=.8,lw=2)
    ax.text(*curve[12],text,color=color,fontsize=8)


def vectors(ax,w,case,load):
    data=w.data
    length=.17*max(data["mat"]["X"],data["mat"]["Z"])
    arrows=[]
    moments=[]
    if load is None:
        for k,row in case["restraints"].items():
            force=np.array(row["total"][:3])
            arrows.append((row["xyz"],force,f"{np.linalg.norm(force):.3g} kN",None))
            for i,m in enumerate(row["total"][3:]):
                if abs(m)>1e-7:
                    moments.append((row["xyz"],np.eye(3)[i]*m,f"M{'XYZ'[i]} {m:+.3g} kNm"))
    else:
        for key,axis,value in data["loads"].get(load,[]):
            pt=data["nodes"][key]
            vec=np.eye(3)["XYZ".index(axis[1])]*value
            if axis.startswith("M"):
                moments.append((pt,vec,f"{axis} {value:+g} kNm"))
            else:
                arrows.append((pt,vec,f"G{axis[1]} {value:+g} kN",None))
        for group,(key,kind,axis,value,a,b,*e) in enumerate(data.get("member_loads",{}).get(load,[])):
            i,j=data["members"][key]
            vec=force_axis(w.model.members[key],axis)*value
            direction="G"+axis[1] if axis[1].isupper() else "local "+axis[1]
            for index,t in enumerate(np.linspace(a,b,9) if kind=="UDL" else [a]):
                pt=(1-t)*np.array(data["nodes"][i])+t*np.array(data["nodes"][j])+e
                if kind=="Moment":
                    moments.append((pt,vec,f"{direction} {value:+g} kNm"))
                elif kind=="UDL":
                    arrows.append((pt,vec,f"{direction} {value:+g} kN/m" if index==4 else "",group))
                else:
                    arrows.append((pt,vec,f"{direction} {value:+g} kN",None))
    peak=max((np.linalg.norm(f) for _,f,_,g in arrows if g is None),default=0)
    rails={}
    for pt,force,label,group in arrows:
        mag=np.linalg.norm(force)
        if mag<1e-8:
            continue
        p=np.array(pt)[[0,2,1]]
        vec=force[[0,2,1]]/mag*length*(.7 if group is not None else .4+.6*mag/peak)
        tail=p-vec if load is not None else p
        color="#c13620" if load is not None else "#00656a"
        if group is not None:
            rails.setdefault(group,[]).append(tail)
        ax.quiver(*tail,*vec,color=color,linewidth=1.4,arrow_length_ratio=.22)
        if label and (load is not None or mag>=peak*.995):
            ax.text(*(tail if load is not None else tail+vec),label,color=color,fontsize=8)
    for line in rails.values():
        ax.plot(*np.array(line).T,color="#c13620",lw=1.6)
    for pt,vec,text in moments:
        if np.linalg.norm(vec)>1e-8:
            moment_arrow(ax,pt,vec,length,text)
    ax.set_title(f"Applied loads   /   {load}" if load is not None else "Support reactions   /   kN")
