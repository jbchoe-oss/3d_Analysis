"""Exercise load entry and axes overlays using the real offscreen window."""
import os
os.environ["QT_QPA_PLATFORM"]="offscreen"
from PySide6.QtCore import QTimer
from gui import W,Window,ROOT
from analyze import solve
from dialogs import edit

app=W.QApplication([])
w=Window()
w.resize(1540,990)
w.show()
out=ROOT/"results"
out.mkdir(exist_ok=True)


def shot(name):
    app.processEvents()
    w.canvas.draw()
    w.grab().save(str(out/(name+".png")))


data=w.read()
for kind in ("Vertical force","Horizontal force","Moment","UDL"):
    def enter():
        dialog=app.activeModalWidget()
        boxes=dialog.findChildren(W.QComboBox)
        load_type=next(b for b in boxes if b.findText("Vertical force")>=0)
        load_type.setCurrentText(kind)
        next(b for b in boxes if b.findText("GravityTest")>=0 or b.isEditable()).setCurrentText("Demo")
        vals=[v for v in dialog.findChildren(W.QLineEdit) if v.parent()==dialog]
        vals[0].setText("-8")
        if kind=="UDL":
            next(b for b in boxes if b.findText("B1")>=0).setCurrentText("B1")
        dialog.accept()
    QTimer.singleShot(50,enter)
    assert edit(w,data,"Loads")
assert [r[1] for r in data["member_loads"]["Demo"]]==["Point","Point","Moment","UDL"]
data["combinations"]["Demo"]={"D":1,"Demo":1}
w.fill(data)
w.mode.setCurrentIndex(10)
w.detail.setCurrentText("Demo")
shot("load_directions")
w.mode.setCurrentIndex(0)
w.mesh_nodes.setChecked(True)
w.plate_labels.setChecked(True)
w.plate_axes.setCurrentIndex(1)
w.plate_id.setCurrentIndex(26)
shot("mesh_axes")
r=solve(data,"Demo")
assert abs(r["summary"]["reaction_kN"]-124)<1e-6
w.results={"Demo":r}
w.combo.addItem("Demo")
w.mode.setCurrentIndex(5)
w.plate_axes.setCurrentIndex(2)
w.mesh_nodes.setChecked(False)
w.plate_labels.setChecked(False)
shot("plate_axes")
w.mode.setCurrentIndex(0)
w.canvas.draw()
w.browser.kind.setCurrentIndex(2)
w.browser.global_force.setChecked(True)
import numpy as np
np.testing.assert_allclose(w.browser.values[0][3:6],np.array(r["members"]["C1"][0][:3])@np.array(r["axes"]["members"]["C1"]))
w.close()
print("Axis overlays, end force transformation and four loads OK")
