"""Check the ribbon, tree, shortcuts and selectable load case summary."""
import os
os.environ["QT_QPA_PLATFORM"]="offscreen"
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from gui import W, Window, ROOT

app=W.QApplication([])
w=Window()
w.show()
app.processEvents()
out=ROOT/"results"
out.mkdir(exist_ok=True)
w.grab().save(str(out/"workspace.png"))
w.tree.setCurrentItem(w.tree.topLevelItem(0).child(1))
assert w.section.currentText()=="members"
w.ribbon.setCurrentIndex(1)
app.processEvents()
QTest.keyClick(w,Qt.Key_F5)
assert not w.centralWidget().isEnabled()
for _ in range(1200):
    QTest.qWait(50)
    if w.centralWidget().isEnabled():
        break
assert w.summary.isVisible() and w.ribbon.currentIndex()==2
assert w.combo.currentText()=="Gravity" and w.fig.axes
cell=w.summary.visualItemRect(w.summary.item(1,0))
QTest.mouseClick(w.summary.viewport(),Qt.LeftButton,pos=cell.center())
assert w.combo.currentText()=="Wind"
w.tree.setCurrentItem(w.tree.topLevelItem(3).child(4))
assert w.mode.currentIndex()==4
w.detail.setCurrentText("Moment Mz")
app.processEvents()
w.canvas.draw()
w.grab().save(str(out/"postprocessing.png"))
w.invalidate()
assert not w.summary.isVisible()
w.dirty=False
w.close()
print("Workspace OK")
