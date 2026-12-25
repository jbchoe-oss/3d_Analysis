"""Desktop model editor and solver, with a separate analysis process."""
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from PySide6 import QtWidgets as W
from PySide6.QtCore import QProcess, Qt
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

import reference
import postprocess
import axes_ui
import workspace_ui as ui
from PySide6.QtGui import QColor
from analyze import build
from capacity import surface, section, properties
from dialogs import edit
from views import FORCES,PLATES,PM,member_plot,plate_plot,interaction

ROOT = Path(__file__).resolve().parent
FIELDS = {
    "shape": "Use Footprint to set size and boundary",
    "beta": "Member name : rotation about local x (degrees)",
    "settings": "Plane and automatic restraints",
    "supports": "Restrained DOFs at frame nodes",
    "column": "RC section for nominal interaction only",
    "mat": "Dimensions in m  /  E in kPa  /  ks in kN/m³",
    "frame": "E in kPa  /  A in m²  /  Iy, Iz, J in m⁴",
    "nodes": "Node : [X, Y, Z] in m. Y is up.",
    "members": "Member : [start node, end node]",
    "member_loads": "Use Loads for point or uniform line loads",
    "loads": "Case : [[node, FX/FY/FZ/MX/MY/MZ, value], ...]",
    "combinations": "Combination : {case: factor, ...}",
    "zones": "Zone : [xmin, xmax, zmin, zmax, ks]",
    "limits": "Per combination. See README for units."
}


def decode(text):
    def unique(items):
        d = dict(items)
        if len(d) != len(items):
            raise ValueError("Duplicate JSON key")
        return d
    return json.loads(text, object_pairs_hook=unique)


class Window(W.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Frame + Mat   /   PyNite")
        self.resize(1280, 820)
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.proc = QProcess(self)
        self.proc.finished.connect(self.finished)
        self.proc.errorOccurred.connect(self.process_error)
        self.results = {}
        self.dirty = False
        self.setStyleSheet(ui.STYLE)
        central = W.QWidget()
        self.setCentralWidget(central)
        box = W.QVBoxLayout(central)
        refbar = W.QHBoxLayout()
        refbar.addWidget(W.QLabel("REFERENCE TESTS"))
        self.references = W.QComboBox()
        self.references.addItems(list(reference.CASES.values()))
        refbar.addWidget(self.references)
        self.test_button = W.QPushButton("Load && run test")
        self.test_button.clicked.connect(self.run_reference)
        refbar.addWidget(self.test_button)
        self.verdict = W.QLabel("Choose a benchmark to compare against theory")
        refbar.addWidget(self.verdict,1)
        self.reference_key = None
        ui.ribbon(self,box,refbar)
        split = W.QSplitter()
        box.addWidget(split,1)
        left = W.QWidget()
        layout = W.QVBoxLayout(left)
        layout.setContentsMargins(4,3,4,3)
        caption = W.QLabel("Properties")
        caption.setObjectName("pane")
        layout.addWidget(caption)
        self.section = W.QComboBox()
        self.section.addItems(FIELDS)
        layout.addWidget(self.section)
        self.hint = W.QLabel()
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self.stack = W.QStackedWidget()
        layout.addWidget(self.stack)
        self.tables = {}
        for key in FIELDS:
            t = W.QTableWidget(0,2)
            t.setHorizontalHeaderLabels(["Name","JSON value"])
            t.horizontalHeader().setStretchLastSection(True)
            t.setColumnWidth(0,105)
            t.setAlternatingRowColors(True)
            t.itemChanged.connect(self.invalidate)
            self.tables[key] = t
            self.stack.addWidget(t)
        self.section.currentIndexChanged.connect(self.stack.setCurrentIndex)
        self.section.currentTextChanged.connect(lambda k:self.hint.setText(FIELDS[k]))
        self.section.setCurrentText("mat")
        for label,fn in [("+  Add row", self.add_row), ("Remove current row",self.remove_row)]:
            b = W.QPushButton(label)
            b.clicked.connect(fn)
            layout.addWidget(b)
        right = W.QWidget()
        split.addWidget(right)
        self.side = W.QTabWidget()
        self.side.addTab(left,"Properties")
        split.addWidget(self.side)
        view = W.QVBoxLayout(right)
        view.setContentsMargins(3,3,3,3)
        row = W.QHBoxLayout()
        view.addLayout(row)
        self.mode = W.QComboBox()
        self.mode.addItems(["3D model","Deformed","Pressure · kPa","Settlement · mm"])
        self.mode.addItems(["Member forces","Plate plan","Plate 3D","RC interaction","Frame elevation","Beam diagrams","Applied loads","Reactions"])
        self.detail = W.QComboBox()
        self.member = W.QComboBox()
        self.combo = W.QComboBox()
        self.factor = W.QDoubleSpinBox()
        self.factor.setRange(1,100000)
        self.factor.setValue(100)
        self.factor.setPrefix("Scale × ")
        for widget in (self.mode,self.combo,self.factor):
            row.addWidget(widget)
        select = W.QHBoxLayout()
        view.addLayout(select)
        for w in (self.member,self.detail):
            select.addWidget(w)
            w.currentIndexChanged.connect(self.draw)
        self.mode.currentIndexChanged.connect(self.options)
        self.axisbar=W.QWidget()
        axes=W.QHBoxLayout(self.axisbar)
        axes.setContentsMargins(0,0,0,0)
        self.global_axes=W.QCheckBox("Global XYZ")
        self.global_axes.setChecked(True)
        self.local_axes=W.QComboBox()
        self.local_axes.addItems(["Local off","Member xyz","All members"])
        self.local_axes.setCurrentIndex(1)
        self.plate_id=W.QComboBox()
        self.beta_btn=W.QPushButton("BETA °")
        self.beta_btn.clicked.connect(self.assign_beta)
        for widget in (self.global_axes,self.local_axes,self.beta_btn):
            axes.addWidget(widget)
        self.global_axes.toggled.connect(self.draw)
        self.local_axes.currentIndexChanged.connect(self.draw)
        self.plate_id.currentIndexChanged.connect(self.draw)
        view.addWidget(self.axisbar)
        self.labelbar=W.QWidget()
        labels=W.QHBoxLayout(self.labelbar)
        labels.setContentsMargins(0,0,0,0)
        self.joint_labels=W.QCheckBox("Joint ID")
        self.joint_labels.setChecked(True)
        self.mesh_nodes=W.QCheckBox("Node ID")
        self.plate_labels=W.QCheckBox("Plate ID")
        for cb in (self.joint_labels,self.mesh_nodes,self.plate_labels):
            labels.addWidget(cb)
            cb.toggled.connect(self.draw)
        self.plate_axes=W.QComboBox()
        self.plate_axes.addItems(["Plate axes off","Plate xyz","All plate axes"])
        self.plate_axes.currentIndexChanged.connect(self.draw)
        labels.addWidget(self.plate_axes)
        labels.addWidget(self.plate_id)
        view.addWidget(self.labelbar)
        self.options()
        self.fig = Figure(layout="constrained")
        self.canvas = FigureCanvasQTAgg(self.fig)
        self.canvas.mpl_connect("pick_event",self.pick)
        view.addWidget(self.canvas,1)
        view.addWidget(NavigationToolbar2QT(self.canvas,self))
        self.stats = W.QLabel()
        self.stats.setObjectName("stats")
        self.stats.setWordWrap(True)
        view.addWidget(self.stats)
        self.summary = ui.Summary(self.combo)
        view.addWidget(self.summary)
        self.checks = W.QTableWidget(0,6)
        self.checks.setHorizontalHeaderLabels(["Check","Reference","Computed","Abs. error","Tolerance","Status"])
        self.checks.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
        self.checks.horizontalHeader().setSectionResizeMode(W.QHeaderView.Stretch)
        self.checks.horizontalHeader().setSectionResizeMode(0,W.QHeaderView.ResizeToContents)
        self.checks.verticalHeader().hide()
        self.checks.verticalHeader().setDefaultSectionSize(25)
        self.checks.setFixedHeight(187)
        self.checks.hide()
        view.addWidget(self.checks)
        split.insertWidget(0,ui.explorer(self))
        split.setSizes([180,650,450])
        split.setStretchFactor(1,1)
        self.combo.setToolTip("Load combination")
        self.statusBar().addPermanentWidget(W.QLabel("kN    |    m    |    Y up     "))
        self.mode.currentIndexChanged.connect(self.draw)
        self.combo.currentIndexChanged.connect(self.draw)
        self.factor.valueChanged.connect(self.draw)
        self.browser = postprocess.Browser(self)
        self.side.addTab(self.browser,"Result tables")
        self.browser.refresh()
        self.mode.currentIndexChanged.connect(self.sync_table)
        self.section.currentTextChanged.connect(lambda _:self.side.setCurrentIndex(0))
        self.member.currentTextChanged.connect(self.browser.refresh)
        self.combo.currentTextChanged.connect(self.browser.refresh)
        self.load(ROOT/"example.json")

    def run_reference(self):
        if not self.discard():
            return
        key = list(reference.CASES)[self.references.currentIndex()]
        try:
            self.load(reference.ROOT/(key+".json"))
            self.reference_key = key
            self.run()
        except Exception as exc:
            self.error(exc)

    def show_checks(self):
        key = self.reference_key
        if not key:
            return
        rows = reference.compare(key,self.results)
        self.checks.setRowCount(len(rows))
        for i,(label,target,actual,error,tol,ok) in enumerate(rows):
            cells = [label,*(f"{x:.7g}" for x in (target,actual,error,tol)),"PASS" if ok else "FAIL"]
            for j,text in enumerate(cells):
                item = W.QTableWidgetItem(text)
                if j==5:
                    item.setForeground(QColor("#00675b" if ok else "#bc3025"))
                self.checks.setItem(i,j,item)
        passed = sum(int(row[-1]) for row in rows)
        self.verdict.setText(f"Test {key[:2]}   ·   {passed}/{len(rows)} passed")
        self.checks.show()

    def clear_checks(self):
        self.reference_key = None
        self.checks.hide()
        self.verdict.setText("Choose a benchmark to compare against theory")

    def sync_table(self,mode):
        index={1:0,2:7,3:5,4:3,5:4,6:4,9:8,11:1}.get(mode)
        if self.results and index is not None and not self.browser.locating:
            self.side.setCurrentIndex(1)
            self.browser.kind.setCurrentIndex(index)

    def assign_beta(self):
        try:
            data=self.read()
            key=self.member.currentText()
            angle,ok=W.QInputDialog.getDouble(self,"Member BETA",key+"   /   rotation about local x (degrees)",
                                              data["beta"].get(key,0),-360,360,4)
            if ok:
                data["beta"][key]=angle
                build(data)
                self.fill(data)
                self.member.setCurrentText(key)
                self.section.setCurrentText("beta")
                self.dirty=True
        except Exception as exc:
            self.error(exc)

    def draft(self):
        from drafting import Draft
        try:
            data=self.read()
            build(data)
            dlg=Draft(self,data)
            if dlg.exec():
                self.fill(dlg.data)
                self.dirty=True
                self.mode.setCurrentIndex(0)
                self.section.setCurrentText("members")
        except Exception as exc:
            self.error(exc)

    def properties(self,kind):
        try:
            model = self.read()
            if edit(self,model,kind):
                build(model)
                self.fill(model)
                self.dirty = True
                self.section.setCurrentText({"Footprint":"mat","Materials":"frame","Section":"frame",
                                             "Loads":"member_loads","Supports":"supports","RC column":"column"}[kind])
        except Exception as exc:
            self.error(exc)

    def options(self):
        mode = self.mode.currentIndex()
        self.member.setVisible(mode in (0,1,4,7,9,10,11))
        self.axisbar.setVisible(mode in (0,1,9,10,11))
        self.labelbar.setVisible(mode in (0,1,2,3,5,9,10,11))
        self.joint_labels.setVisible(mode not in (2,3,5))
        self.detail.setVisible(4<=mode<=10)
        self.detail.blockSignals(True)
        self.detail.clear()
        self.detail.addItems({10:list(dict.fromkeys([*getattr(self,"data",{}).get("loads",{}),*getattr(self,"data",{}).get("member_loads",{})])),9:FORCES,4:FORCES,5:PLATES,6:PLATES,7:PM,8:["XY","ZY","XZ"]}.get(mode,[]))
        self.detail.blockSignals(False)

    def invalidate(self):
        self.clear_checks()
        self.dirty = True
        self.dirty_view = True
        self.summary.hide()
        self.results = {}
        self.browser.refresh()
        self.stats.setText("Model changed. Preview or run to update.")
        self.fig.clear()
        self.canvas.draw_idle()

    def add_row(self):
        t = self.stack.currentWidget()
        t.insertRow(t.rowCount())
        self.invalidate()

    def remove_row(self):
        t = self.stack.currentWidget()
        if t.currentRow() >= 0:
            t.removeRow(t.currentRow())
            self.invalidate()

    def read(self):
        data = {}
        for k,t in self.tables.items():
            rows = {}
            for i in range(t.rowCount()):
                try:
                    name = t.item(i,0).text().strip()
                    if not name or name in rows:
                        raise ValueError("Missing or duplicate name")
                    rows[name] = decode(t.item(i,1).text())
                except Exception as exc:
                    self.section.setCurrentText(k)
                    raise ValueError(f"{k} row {i+1}: {exc}") from exc
            data[k] = rows
        if not data["combinations"]:
            raise ValueError("Missing combinations")
        json.dumps(data,allow_nan=False)
        return data

    def load(self,path):
        data = decode(path.read_text(encoding="utf-8-sig"))
        if set(data)-FIELDS.keys() or not all(isinstance(v,dict) for v in data.values()):
            raise ValueError("Unknown or malformed model fields")
        build(data)
        self.fill(data)
        self.dirty = False
        self.statusBar().showMessage(str(path))

    def fill(self,data):
        self.clear_checks()
        for k,t in self.tables.items():
            t.blockSignals(True)
            rows = data.get(k,{})
            t.setRowCount(len(rows))
            for i,(name,value) in enumerate(rows.items()):
                t.setItem(i,0,W.QTableWidgetItem(name))
                t.setItem(i,1,W.QTableWidgetItem(json.dumps(value,ensure_ascii=False)))
            t.blockSignals(False)
        self.preview()

    def discard(self):
        return not self.dirty or W.QMessageBox.question(self,"Unsaved model","Discard edits?") == W.QMessageBox.Yes

    def open_file(self):
        path,_ = W.QFileDialog.getOpenFileName(self,"Open model","","JSON (*.json)")
        if path and self.discard():
            try:
                self.load(Path(path))
            except Exception as exc:
                self.error(exc)

    def error(self,exc):
        W.QMessageBox.warning(self,"Frame + Mat",str(exc))

    def write(self,data,name):
        path,_ = W.QFileDialog.getSaveFileName(self,"Save",name,"JSON (*.json)")
        if path:
            if Path(path).resolve().is_relative_to(reference.ROOT.resolve()):
                raise ValueError("Save outside the references folder")
            Path(path).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
            return True

    def save(self):
        try:
            data = self.read()
            build(data)
            if self.write(data,"model.json"):
                self.dirty = False
        except Exception as exc:
            self.error(exc)

    def export(self):
        try:
            if not self.results:
                raise ValueError("Run analysis first")
            self.write(self.results,"report.json")
        except Exception as exc:
            self.error(exc)

    def preview(self):
        try:
            data = self.read()
            model,_,_,_ = build(data)
            self.summary.hide()
            self.checks.hide()
            if self.reference_key:
                self.verdict.setText("Ready to run")
            self.dirty_view = True
            self.grid = None
            self.plate_id.clear()
            self.plate_id.addItems(list(model.quads))
            self.member.clear()
            self.member.addItems(list(data["members"]))
            self.model,self.data = model,data
            self.setWindowTitle(f"Frame + Mat    /    {len(data['nodes'])} joints    {len(model.members)} members    {len(model.quads)} plates")
            self.results = {}
            self.combo.clear()
            self.mode.setCurrentIndex(0)
            self.dirty_view = False
            self.draw()
            return True
        except Exception as exc:
            self.error(exc)
            return False

    def run(self):
        if not self.preview():
            return
        self.centralWidget().setEnabled(False)
        self.stats.setText("Solving all combinations…")
        if self.reference_key:
            self.verdict.setText("Running…")
        (self.folder/"input.json").write_text(json.dumps(self.data),encoding="utf-8")
        self.proc.setWorkingDirectory(str(self.folder))
        self.proc.start(sys.executable,[str(ROOT/"analyze.py"),"input.json","-o","output.json"])

    def process_error(self,code):
        if code == QProcess.FailedToStart:
            self.centralWidget().setEnabled(True)
            self.error(self.proc.errorString())

    def finished(self,code,status):
        self.centralWidget().setEnabled(True)
        try:
            if code or status != QProcess.NormalExit:
                raise ValueError(bytes(self.proc.readAllStandardError()).decode(errors="replace") or "Solver stopped")
            self.results = decode((self.folder/"output.json").read_text(encoding="utf-8"))
            if not self.reference_key:
                self.summary.update_cases(self.results)
                self.ribbon.setCurrentIndex(2)
            self.combo.addItems(list(self.results))
            self.side.setCurrentIndex(1)
            self.mode.setCurrentIndex(2)
            self.draw()
            self.show_checks()
        except Exception as exc:
            self.clear_checks()
            self.stats.setText("Analysis failed")
            self.error(exc)

    def closeEvent(self,event):
        if self.proc.state()!=QProcess.NotRunning or not self.discard():
            event.ignore()
        else:
            self.temp.cleanup()

    def pick(self,event):
        tag = event.artist.get_gid()
        if not tag:
            return
        field,key = tag
        self.section.setCurrentText(field)
        if self.results:
            self.side.setCurrentIndex(1)
            self.browser.kind.setCurrentIndex(3 if field=="members" else 0)
            if field=="nodes":
                self.browser.search.clear()
                for row,values in enumerate(self.browser.values):
                    if values[1]==key and values[0]==self.combo.currentText():
                        self.browser.table.selectRow(row)
                        self.browser.table.scrollToItem(self.browser.table.item(row,1))
                        break
        if field=="members":
            self.member.setCurrentText(key)
        t = self.tables[field]
        for i in range(t.rowCount()):
            if t.item(i,0).text()==key:
                t.selectRow(i)
                self.statusBar().showMessage(f"{key}  {t.item(i,1).text()}")
                break

    def draw(self):
        if getattr(self,"dirty_view",True):
            return
        self.plate_id.setVisible(self.plate_axes.currentIndex()==1)
        self.beta_btn.setText(f"BETA {self.data.get('beta',{}).get(self.member.currentText(),0):g}°")
        self.fig.clear()
        case = self.results.get(self.combo.currentText())
        mode = self.mode.currentIndex()
        self.factor.setEnabled(mode in (1,8))
        if case:
            s = case["summary"]
            checks = "    ".join(f"{k}  {c['status']}" for k,c in case["foundation"]["checks"].items())
            self.stats.setText(f"Contact  {s['contact_pct']:.2f}%     Peak  {s['max_kPa']:.3f} kPa     "
                               f"Settlement  {s['max_settlement_mm']:.3f} mm\n{checks}")
        else:
            self.stats.setText("Run analysis for displacement and pressure results.   |   kN · m · Y up")
        field = self.detail.currentText()
        name = self.member.currentText()
        if not case and mode not in (0,7,8,10):
            self.fig.text(.5,.5,"Run analysis (F5) to display results",ha="center")
            self.canvas.draw_idle()
            return
        if mode==7:
            if not self.data["column"]:
                self.stats.setText("Define a section in RC column first.")
            else:
                try:
                    if self.grid is None:
                        self.grid = surface(self.data["column"])
                    spec = self.data["column"]
                    poly,bars = section(spec)
                    forces = None
                    if case and name in spec.get("targets",[]):
                        forces = np.array(case["stations"][name])
                        angle = np.radians(properties(poly)[3])
                        c,s = np.cos(angle),np.sin(angle)
                        forces[:,4:6] = forces[:,4:6] @ np.array([[c,s],[-s,c]])
                    if field=="Section":
                        ax = self.fig.subplots()
                        ax.fill(*poly.exterior.xy,color="#c2d7df",edgecolor="#174563")
                        from matplotlib.patches import Circle
                        for pt in bars:
                            ax.add_patch(Circle(pt,spec["diameter"]/2,color="#174563"))
                        ax.set(aspect="equal",xlabel="y (mm)",ylabel="z (mm)",
                               title=f"Gross area {poly.area:.1f} mm²   /   {len(bars)} bars")
                    else:
                        interaction(self.fig,self.grid,field,forces)
                    self.stats.setText("Red: assigned member demands (2D projections). No design check. "
                                       "Use targets to assign gross stiffness.")
                except Exception as exc:
                    self.stats.setText(str(exc))
        elif mode==8:
            ax = self.fig.subplots()
            i,j = ["XYZ".index(k) for k in field]
            for a,b in self.data["members"].values():
                pts = np.array([self.data["nodes"][k] for k in (a,b)],dtype=float)
                ax.plot(*pts[:,[i,j]].T,"o-",color="#174563")
                if case:
                    pts += self.factor.value()*np.array([case["nodes"][k][:3] for k in (a,b)])
                    ax.plot(*pts[:,[i,j]].T,"--",color="#d8651d")
            for q in self.model.quads.values():
                v = [[n.X,0,n.Z] for n in (q.i_node,q.j_node,q.m_node,q.n_node,q.i_node)]
                ax.plot(*np.array(v)[:,[i,j]].T,color="#409e9b",lw=.7)
            ax.set(aspect="equal",xlabel=field[0]+" (m)",ylabel=field[1]+" (m)")
        elif mode==4 and case:
            member_plot(self.fig,case,name,field)
        elif mode in (2,3,5,6) and case:
            if mode==3:
                field="Settlement"
            plate_plot(self.fig,case,"Pressure" if mode==2 else field,mode==6)
        else:
            ax = self.fig.add_subplot(projection="3d")
            scale = self.factor.value() if case and mode==1 else 0
            disps = {p["node"]:p["displacement"] for p in case["springs"]} if scale else {}

            def position(xyz,delta):
                return (np.array(xyz)+scale*np.array(delta[:3]))[[0,2,1]]

            def corner(n):
                return position([n.X,n.Y,n.Z],disps.get(n.name,[0]*3))

            faces,colors = [],[]
            for q in self.model.quads.values():
                face = [corner(n) for n in (q.i_node,q.j_node,q.m_node,q.n_node)]
                faces.append(face)
                x,z = np.mean([(n.X,n.Z) for n in (q.i_node,q.j_node,q.m_node,q.n_node)],axis=0)
                colors.append("#f5c880" if any(a<x<b and c<z<d for a,b,c,d,k in self.data["zones"].values()) else "#bae3e8")
            ax.add_collection3d(Poly3DCollection(faces,facecolors=colors,edgecolors="#6296a6",linewidths=.65,alpha=.75))
            pts = {k:position(v,case["nodes"][k] if case else [0]*3) for k,v in self.data["nodes"].items()}
            for name,(a,b) in self.data["members"].items():
                spec = self.data["column"]
                if name in spec.get("targets",[]):
                    poly,_ = section(spec)
                    member = self.model.members[name]
                    principal = member.T()[1:3,:3]
                    theta = np.radians(properties(poly)[3])
                    c,s = np.cos(theta),np.sin(theta)
                    yz = np.array([[c,-s],[s,c]]) @ principal
                    offsets = (np.asarray(poly.exterior.coords) @ yz)[:,[0,2,1]] / 1000
                    base,top = pts[a]+offsets,pts[b]+offsets
                    sides = [[base[i-1],base[i],top[i],top[i-1]] for i in range(1,len(base))]
                    ax.add_collection3d(Poly3DCollection(sides,facecolors="#507a97",alpha=.42,linewidths=0))
                    for rim in (base,top):
                        ax.plot(*rim.T,color="#345673",lw=.8)
                if scale:
                    ax.plot(*np.array([self.data["nodes"][i] for i in (a,b)]).T[[0,2,1]],"--",color="#8593a4")
                ax.plot(*zip(pts[a],pts[b]),color="#174563",lw=3,picker=4,gid=("members",name))
            for name,p in pts.items():
                ax.plot(*p,"o",color="#ed803b",picker=6,gid=("nodes",name))
                if self.joint_labels.isChecked():
                    ax.text(*p,"  "+name,fontsize=9)
            span = np.ptp(np.vstack([np.vstack(faces),list(pts.values())]),axis=0)
            ax.set_box_aspect(np.maximum(span,span.max()*.15))
            ax.set(xlabel="X (m)",ylabel="Z (m)",zlabel="Y (m)")
            ax.view_init(24,-52)
            ax.set_title("Drag to rotate   /   Middle: pan   /   Right: zoom   /   Click a joint or member")
            if mode==10:
                postprocess.vectors(ax,self,case,field)
            if mode==11 and case:
                postprocess.vectors(ax,self,case,None)
            if mode==9 and case:
                postprocess.diagrams(ax,self,case,field)
            axes_ui.annotate(self,ax,pts)
            axes_ui.mesh_labels(self,ax,case=case,scale=scale)
        if case and mode in (2,3,5):
            axes_ui.mesh_labels(self,self.fig.axes[0],plan=True)
        self.canvas.draw_idle()


if __name__ == "__main__":
    app = W.QApplication(sys.argv)
    window = Window()
    window.show()
    sys.exit(app.exec())
