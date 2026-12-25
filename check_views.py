"""Exercise the desktop forms and all new plot types offscreen."""
import os
os.environ["QT_QPA_PLATFORM"]="offscreen"
from PySide6.QtCore import QTimer
from gui import W,Window,ROOT
from analyze import solve

app=W.QApplication([])
w=Window()
errors=[]
w.error=lambda e: errors.append(str(e))
w.show()
w.load(ROOT/"portal.json")
for kind in ["Materials","Section","Supports","Footprint","RC column","Loads"]:
    QTimer.singleShot(20,lambda:app.activeModalWidget().accept())
    w.properties(kind)
    assert not errors,errors
w.data["shape"]={"type":"octagon"}
w.fill(w.data)
w.results={"Wind":solve(w.data,"Wind")}
w.combo.addItems(["Wind"])
for i in [0,4,5,6,7,8]:
    w.mode.setCurrentIndex(i)
    for j in range(max(1,w.detail.count())):
        w.detail.setCurrentIndex(j)
        w.draw()
        assert w.fig.axes, w.stats.text()
        if (i,j) in [(0,0),(4,4),(5,0),(6,6),(7,0),(7,2),(7,3),(8,0)]:
            app.processEvents()
            w.canvas.draw()
            (ROOT/"results").mkdir(exist_ok=True)
            w.grab().save(str(ROOT/"results"/f"view{i}_{j}.png"))
w.dirty=False
w.close()
print("Forms and result views OK")
