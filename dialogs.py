"""Typed Qt editors for model properties."""
import json
from PySide6 import QtWidgets as W
from capacity import DEFAULT, section
from frame import AXES
from analyze import DOFS, number


def choice(items, selected=None):
    box = W.QComboBox()
    box.addItems(list(items))
    if selected is not None:
        box.setCurrentText(selected)
    return box


def edit(parent, model, kind):
    dlg = W.QDialog(parent)
    dlg.setWindowTitle(kind)
    form = W.QFormLayout(dlg)
    dlg.setMinimumWidth(400)
    if kind in ("Materials","Section","RC column"):
        groups = {
            "Materials":[("mat","E","Plate E (kPa)"),("mat","nu","Plate Poisson ratio"),
                         ("frame","E","Frame E (kPa)"),("frame","nu","Frame Poisson ratio")],
            "Section":[("frame",k,k+" ("+unit+")") for k,unit in
                       [("A","m²"),("Iy","m⁴"),("Iz","m⁴"),("J","m⁴")]]+
                      [("mat","thickness","Mat thickness (m)")],
            "RC column":[("column",k,k+suffix) for k,suffix in zip(DEFAULT,
                          [" along y (mm)"," along z (mm)"," to bar center (mm)",
                           " bars along y"," bars along z"," (mm)"," (MPa)"," (MPa)"," (MPa)","",""])]
        }
        if kind=="RC column":
            col = model["column"]
            kind_box = choice(["rectangle","circle","octagon","polygon"],col.get("type","rectangle"))
            form.addRow("Shape",kind_box)
            form.addRow(W.QLabel("b = width or diameter across vertices (mm). E and J from frame."))
            extra = {}
            for key,label,default in [
                ("targets","Apply to members",[]),("count","Ring bar count",8),
                ("vertices","Polygon [y,z] mm",[[-200,-250],[200,-250],[200,250],[-200,250]]),
                ("bars","Bar centers [y,z] mm",[[-150,-200],[150,-200],[150,200],[-150,200]])]:
                widget = W.QLineEdit(json.dumps(col.get(key,default)))
                extra[key] = widget
                form.addRow(label,widget)
            extra["targets"].setPlaceholderText('["C1","C2"]')
        fields = {}
        for group,key,label in groups[kind]:
            widget = W.QLineEdit(str(model[group].get(key,DEFAULT.get(key))))
            fields[group,key] = widget
            form.addRow(label,widget)

        def apply():
            for (group,key),widget in fields.items():
                model[group][key] = number(float(widget.text()))
            if kind=="RC column":
                col["type"] = kind_box.currentText()
                for key,w in extra.items():
                    col[key] = json.loads(w.text())
                section(col)
    elif kind=="Footprint":
        mat, shape = model["mat"],model["shape"]
        selector = choice(["rectangle","octagon","circle","polygon"],shape.get("type","rectangle"))
        form.addRow("Foundation",selector)
        dims = {}
        for key,label in [("X","X / diameter (m)"),("Z","Z (m)"),("mesh","Target plate size (m)")]:
            dims[key] = W.QLineEdit(str(mat[key]))
            form.addRow(label,dims[key])
        points = W.QPlainTextEdit(json.dumps(shape.get("vertices",[[0,0],[mat["X"],0],
                                          [mat["X"],mat["Z"]],[0,mat["Z"]]])))
        form.addRow("Polygon [X,Z] vertices",points)
        def toggle():
            points.setEnabled(selector.currentText()=="polygon")
            dims["Z"].setEnabled(selector.currentText()!="circle")
        selector.currentTextChanged.connect(toggle)
        toggle()

        def apply():
            for k,w in dims.items():
                if w.isEnabled():
                    mat[k] = number(float(w.text()))
            shape.clear()
            shape["type"] = selector.currentText()
            if shape["type"]=="circle":
                mat["Z"] = mat["X"]
            if shape["type"]=="polygon":
                shape["vertices"] = json.loads(points.toPlainText())
    elif kind=="Loads":
        entries = [(group,case,i,row) for group in ("member_loads","loads")
                   for case,loads in model[group].items() for i,row in enumerate(loads)]
        selected = choice(["New load"]+[f"{case} / {i+1}  {row}" for _,case,i,row in entries])
        case = choice(dict.fromkeys([*model["loads"],*model["member_loads"]]))
        case.setEditable(True)
        load_type = choice(["Point","UDL","Joint"])
        member,node = choice(model["members"]),choice(model["nodes"])
        direction = choice(DOFS[:3],"FY")
        fields = {}
        form.addRow("Entry",selected)
        form.addRow("Load case",case)
        form.addRow("Type",load_type)
        form.addRow("Member",member)
        form.addRow("Joint",node)
        form.addRow("Global direction",direction)
        for key,label,default in [("value","Force / intensity (kN, kN/m)",0),
                                  ("start","Start or point (0=i, 1=j)",.5),("end","UDL end",1),
                                  ("ex","Offset X (m)",0),("ey","Offset Y (m)",0),("ez","Offset Z (m)",0)]:
            fields[key] = W.QLineEdit(str(default))
            form.addRow(label,fields[key])
        remove = W.QCheckBox("Delete selected load")
        form.addRow(remove)

        def switch():
            joint = load_type.currentText()=="Joint"
            member.setEnabled(not joint)
            node.setEnabled(joint)
            direction.clear()
            direction.addItems(DOFS if joint else DOFS[:3])
            direction.setCurrentText("FY")
            for k,w in fields.items():
                w.setEnabled(k=="value" or (not joint and (k!="end" or load_type.currentText()=="UDL")))
            fields["start"].setText("0" if load_type.currentText()=="UDL" else "0.5")
        load_type.currentIndexChanged.connect(switch)
        switch()

        def populate(index):
            remove.setChecked(False)
            if index:
                group,name,_,row = entries[index-1]
                case.setCurrentText(name)
                if group=="loads":
                    load_type.setCurrentText("Joint")
                    node.setCurrentText(row[0])
                    direction.setCurrentText(row[1])
                    fields["value"].setText(str(row[2]))
                else:
                    load_type.setCurrentText(row[1])
                    member.setCurrentText(row[0])
                    direction.setCurrentText(row[2])
                    for w,v in zip(fields.values(),row[3:]):
                        w.setText(str(v))
            else:
                load_type.setCurrentText("Point")
                for w,v in zip(fields.values(),[0,.5,1,0,0,0]):
                    w.setText(str(v))
        selected.currentIndexChanged.connect(populate)

        def apply():
            idx = selected.currentIndex()
            name = case.currentText().strip()
            if not name or (not idx and remove.isChecked()):
                raise ValueError("Choose a case or load")
            if idx:
                group,old,i,_ = entries[idx-1]
                model[group][old].pop(i)
            if not remove.isChecked():
                if load_type.currentText()=="Joint":
                    row = [node.currentText(),direction.currentText(),number(float(fields["value"].text()))]
                    model["loads"].setdefault(name,[]).append(row)
                else:
                    row = [member.currentText(),load_type.currentText(),direction.currentText(),
                           *(number(float(w.text())) for w in fields.values())]
                    model["member_loads"].setdefault(name,[]).append(row)
    else:
        settings = model["settings"]
        plane = choice(["3D","XY","ZY"],settings.get("plane","3D"))
        auto = W.QCheckBox("Automatic horizontal restraints")
        auto.setChecked(settings.get("auto",True))
        form.addRow("Frame plane",plane)
        form.addRow(auto)
        form.addRow(W.QLabel("Checked = fixed. Plane and automatic restraints are additive."))
        table = W.QTableWidget(len(model["nodes"]),6)
        table.setHorizontalHeaderLabels(AXES)
        table.setVerticalHeaderLabels(list(model["nodes"]))
        checks = {}
        for i,key in enumerate(model["nodes"]):
            checks[key] = {}
            for j,d in enumerate(AXES):
                cb = W.QCheckBox()
                cb.setChecked(d in model["supports"].get(key,[]))
                table.setCellWidget(i,j,cb)
                checks[key][d] = cb
        table.horizontalHeader().setSectionResizeMode(W.QHeaderView.Stretch)
        form.addRow(table)

        def apply():
            settings.update(plane=plane.currentText(),auto=auto.isChecked())
            model["supports"] = {key:[d for d,w in row.items() if w.isChecked()]
                                 for key,row in checks.items() if any(w.isChecked() for w in row.values())}
    buttons = W.QDialogButtonBox(W.QDialogButtonBox.Ok|W.QDialogButtonBox.Cancel)
    form.addRow(buttons)
    buttons.accepted.connect(dlg.accept)
    buttons.rejected.connect(dlg.reject)
    if dlg.exec():
        apply()
        return True
    return False
