"""Integrated result, plot, CSV and drawing UI regression checks."""
import os
os.environ["QT_QPA_PLATFORM"]="offscreen"
from types import SimpleNamespace
from unittest.mock import patch
import csv
from gui import Window,W,ROOT
from drafting import Draft
from analyze import solve
from postprocess import TYPES
from PySide6.QtTest import QTest

app=W.QApplication([])
w=Window()
w.show()
out=ROOT/"results"
out.mkdir(exist_ok=True)
w.run()
for _ in range(1200):
    QTest.qWait(50)
    if w.centralWidget().isEnabled():
        break
b=w.browser
assert len(w.results)==3
b.all_cases.setChecked(True)
for kind in range(len(TYPES)):
    b.kind.setCurrentIndex(kind)
    assert b.values and all(len(v)==len(b.headers) for v in b.values)
    if kind==0:
        assert len(b.values)==85*3
        assert abs(b.values[0][3]-1000*w.results["Gravity"]["nodes"]["A"][1])<1e-9
    if kind==1:
        for c in w.results:
            assert abs(sum(v[3] for v in b.values if v[0]==c)-100)<1e-6
    if kind==7:
        assert [v[5] for v in b.values]==["OK","NG","NG"]
    b.sort(2)
    b.locate(0,2)
    w.canvas.draw()
    with patch.object(W.QFileDialog,"getSaveFileName",return_value=(str(out/f"table{kind}.csv"),"")):
        b.export()
    with (out/f"table{kind}.csv").open(encoding="utf-8-sig") as f:
        assert len(list(csv.reader(f)))==len(b.values)+1
w.combo.setCurrentText("Wind")
for mode in (9,10,11,2):
    w.mode.setCurrentIndex(mode)
    if mode==9:
        w.detail.setCurrentText("Moment Mz")
    if mode==10:
        w.detail.setCurrentText("W")
    app.processEvents()
    w.canvas.draw()
    w.grab().save(str(out/f"result{mode}.png"))
button=next(x for x in b.findChildren(W.QPushButton) if x.text()=="Expand table")
button.click()
app.processEvents()
w.grab().save(str(out/"bearing.png"))
button.click()
d=Draft(w,w.data)
d.show()
app.processEvents()
def drag(a,b):
    d.press(SimpleNamespace(inaxes=d.ax,button=1,xdata=a[0],ydata=a[1]))
    d.release(SimpleNamespace(inaxes=d.ax,xdata=b[0],ydata=b[1]))
d.tool.setCurrentIndex(1)
drag((1,1),(3,3))
assert len(d.data["members"])==9
d.tool.setCurrentIndex(0)
drag((.8,.8),(3.2,3.2))
assert len(d.selected)==4
d.shift[1].setValue(1)
d.change(True)
assert len(d.data["members"])==10
d.apply()
assert d.result()==W.QDialog.Accepted
assert abs(solve(d.data,"Gravity")["summary"]["reaction_kN"]-100)<1e-5
w.close()
print("Nine tables, CSV exports, diagrams, draft and solve OK")
