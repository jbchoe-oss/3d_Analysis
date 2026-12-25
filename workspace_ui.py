"""Engineering workspace navigation and command ribbon."""
from PySide6 import QtWidgets as W
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QPixmap, QIcon

STYLE = """
QWidget {font-size:13px;color:#233950;background:#f2f5f9}
QLabel#brand {background:#132f52;color:white;padding:7px 14px;font-weight:bold;font-size:15px}
QLabel#pane {background:#dbe5f1;padding:6px 9px;color:#234269;font-weight:bold}
QLabel#stats {background:#e4effb;color:#143b61;padding:9px}
QTreeWidget,QTableWidget,QLineEdit,QPlainTextEdit {background:white;alternate-background-color:#f3f7fc;
 gridline-color:#d9e3ed; border:1px solid #cbd6e1;selection-background-color:#c5e3ff;selection-color:#133c6b}
QHeaderView::section {background:#e6edf6;padding:5px;border:0;border-right:1px solid #ccd6e3}
QTreeWidget::item {height:26px}
QTreeWidget::item:hover,QToolButton:hover,QPushButton:hover {background:#d9ebff}
QComboBox,QDoubleSpinBox,QPushButton {background:white;padding:5px;border:1px solid #bfcddd;border-radius:3px}
QPushButton#run {background:#006960;color:white;font-weight:bold;padding:8px 16px}
QPushButton#run:hover {background:#008678}
QTabWidget::pane {border:1px solid #c2cfdd}
QTabBar::tab {padding:6px 16px;background:#e2eaf4;color:#3a5069}
QTabBar::tab:selected {background:#fff;color:#075aa8;border-top:3px solid #177cca;font-weight:bold}
QToolButton {border:1px solid transparent;padding:3px 7px;border-radius:3px}
QStatusBar,QStatusBar QLabel {background:#173e64;color:white}
QSplitter::handle {background:#cfdae5}
"""
PATHS = {
 "open":"M2 19V5H9L12 8H21V11M2 19L5 11H23L20 19Z",
 "save":"M3 3H17L21 7V21H3ZM8 3V10H16V3M7 21V14H17V21",
 "frame":"M3 20V8L13 3L21 7V19M3 8L11 12L21 7M11 12V22M13 3V14",
 "plate":"M2 9L12 4L22 9L12 15ZM2 13L12 19L22 13M7 7L17 12M7 12L17 7",
 "load":"M3 19H21M6 3V15M3 12L6 15L9 12M17 3V15M14 12L17 15L20 12",
 "support":"M12 3V10L5 18H19L12 10M2 21H22",
 "beam":"M4 3H20V6H14V18H20V21H4V18H10V6H4Z",
 "graph":"M3 3V21H22M4 15L10 6L15 13L21 5",
 "column":"M4 2H20V22H4ZM8 6H9M15 6H16M8 12H9M15 12H16M8 18H9M15 18H16",
 "grid":"M3 3H21V21H3ZM3 9H21M3 15H21M9 3V21M15 3V21",
 "export":"M3 13V20H21V13M12 15V3M6 9L12 3L18 9",
}


def icon(name):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="48" height="48"><path d="{PATHS[name]}" fill="none" stroke="#1264a7" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/></svg>'
    pix = QPixmap()
    pix.loadFromData(svg.encode(),"SVG")
    return QIcon(pix)


def ribbon(win,box,refs):
    box.setContentsMargins(0,0,0,0)
    box.setSpacing(3)
    header = W.QLabel("FRAME  +  MAT      /      Structural Analysis")
    header.setObjectName("brand")
    box.addWidget(header)
    tabs = win.ribbon = W.QTabWidget()
    box.addWidget(tabs)
    tabs.setFixedHeight(100)

    def tab(name):
        page = W.QWidget()
        tabs.addTab(page,name)
        row = W.QHBoxLayout(page)
        row.setContentsMargins(8,2,8,2)
        row.setSpacing(3)
        return row

    def cmd(row,name,symbol,fn):
        button = W.QToolButton()
        button.setText(name)
        button.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        button.setIcon(icon(symbol))
        button.setIconSize(QSize(26,26))
        button.clicked.connect(fn)
        row.addWidget(button)

    def run(row):
        row.addStretch()
        button = W.QPushButton("Run analysis   F5")
        button.setObjectName("run")
        button.clicked.connect(win.run)
        row.addWidget(button)

    model = tab("Modeling")
    cmd(model,"Open","open",win.open_file)
    cmd(model,"Save model","save",win.save)
    for name,symbol in [("Footprint","plate"),("Materials","grid"),("Section","beam"),
                        ("RC column","column"),("Supports","support"),("Loads","load")]:
        cmd(model,name,symbol,lambda checked=False,k=name:win.properties(k))
    cmd(model,"Draft","frame",win.draft)
    cmd(model,"Preview","frame",win.preview)
    run(model)
    analysis = tab("Analysis")
    for name,key in [("Load cases","loads"),("Member loads","member_loads"),("Combinations","combinations"),
                     ("Soil zones","zones"),("Limits","limits"),("Settings","settings")]:
        cmd(analysis,name,"load" if "oad" in name else "grid",
            lambda checked=False,k=key:win.section.setCurrentText(k))
    cmd(analysis,"Preview","frame",win.preview)
    cmd(analysis,"Show loads","load",lambda:win.mode.setCurrentIndex(10))
    run(analysis)
    results = tab("Postprocessing")
    for idx,(label,symbol) in enumerate([("Model","frame"),("Deformed","frame"),("Pressure","plate"),
            ("Settlement","plate"),("Forces","graph"),("Plate plan","grid"),("Plate 3D","plate"),
            ("P–M","graph"),("Elevation","beam"),("Diagrams","graph")]):
        cmd(results,label,symbol,lambda checked=False,i=idx:win.mode.setCurrentIndex(i))
    cmd(results,"Reactions","support",lambda:win.mode.setCurrentIndex(11))
    cmd(results,"Export results","export",win.export)
    results.addStretch()
    tests = tab("Reference tests")
    tests.addLayout(refs)
    for key,fn in [("F5",win.run),("Ctrl+O",win.open_file),("Ctrl+S",win.save)]:
        win.centralWidget().addAction(key,key,fn)


def explorer(win):
    tree = win.tree = W.QTreeWidget()
    tree.setHeaderLabel("Project explorer")
    tree.setMinimumWidth(158)
    tree.setIndentation(15)
    entries = {}
    for group,items in [
        ("Geometry",["nodes","members","shape","mat"]),
        ("Properties",["frame","column","beta","zones","supports"]),
        ("Analysis",["loads","member_loads","combinations","limits","settings"]),
        ("Results",list(range(win.mode.count())))]:
        root = W.QTreeWidgetItem(tree,[group])
        font = root.font(0)
        font.setBold(True)
        root.setFont(0,font)
        for key in items:
            label = win.mode.itemText(key) if isinstance(key,int) else key.replace("_"," ").capitalize()
            item = W.QTreeWidgetItem(root,[label])
            item.setData(0,Qt.UserRole,key)
            entries[key] = item
        root.setExpanded(True)

    def navigate(item,*_):
        if item is None:
            return
        key = item.data(0,Qt.UserRole)
        if isinstance(key,int):
            win.mode.setCurrentIndex(key)
        elif key:
            win.section.setCurrentText(key)
    tree.currentItemChanged.connect(navigate)
    win.section.currentTextChanged.connect(lambda key: tree.setCurrentItem(entries[key]))
    win.mode.currentIndexChanged.connect(lambda i: tree.setCurrentItem(entries[i]))
    tree.setCurrentItem(entries["mat"])
    return tree


class Summary(W.QTableWidget):
    def __init__(self, combo):
        super().__init__(0,6)
        self.setHorizontalHeaderLabels(["Combination","Soil Ry (kN)","Contact %","Peak kPa","Max S (mm)","Bearing"])
        self.horizontalHeader().setSectionResizeMode(W.QHeaderView.Stretch)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(24)
        self.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
        self.setSelectionBehavior(W.QAbstractItemView.SelectRows)
        self.setSelectionMode(W.QAbstractItemView.SingleSelection)
        self.setAlternatingRowColors(True)
        self.cellClicked.connect(lambda row,col: combo.setCurrentIndex(row))
        combo.currentIndexChanged.connect(self.selectRow)
        self.hide()

    def update_cases(self,results):
        self.setRowCount(len(results))
        for i,(name,result) in enumerate(results.items()):
            s = result["summary"]
            check = result["foundation"]["checks"]["bearing_kPa"]["status"]
            numbers = [s[k] for k in ("reaction_kN","contact_pct","max_kPa","max_settlement_mm")]
            for j,text in enumerate([name,*(f"{v:.3f}" for v in numbers),check]):
                item = W.QTableWidgetItem(text)
                item.setToolTip(text)
                if text=="NG":
                    item.setForeground(Qt.darkRed)
                self.setItem(i,j,item)
        self.setFixedHeight(32+min(4,len(results))*self.verticalHeader().defaultSectionSize())
        self.show()
