"""Headless end-to-end Qt check. Run separately with GUI dependencies."""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import json
import time
from gui import Window, W

app = W.QApplication([])
errors = []
Window.error = lambda self,err: errors.append(str(err))
w = Window()
w.show()
app.processEvents()
w.tables["mat"].item(list(w.data["mat"]).index("ks"),1).setText("31000")
assert w.dirty and not w.results
w.write = lambda data,name: (w.folder/name).write_text(json.dumps(data))
w.save()
w.load(w.folder/"model.json")
assert w.data["mat"]["ks"] == 31000
w.run()
deadline = time.monotonic()+60
while not w.centralWidget().isEnabled() and time.monotonic()<deadline:
    app.processEvents()
    time.sleep(.02)
assert not errors and len(w.results)==3, errors
w.combo.setCurrentText("Wind")
for i in (3,1,0,2):
    w.mode.setCurrentIndex(i)
    w.canvas.draw()
    assert w.fig.axes
w.export()
assert (w.folder/"report.json").stat().st_size>100
w.close()
print("GUI OK")
