"""Exercise the same Qt controls and subprocess as a desktop user."""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import time
from gui import ROOT, Window, W
import reference

app = W.QApplication([])
window = Window()
errors = []
window.error = lambda exc: errors.append(str(exc))
window.show()
(ROOT/"results").mkdir(exist_ok=True)
for i,key in enumerate(reference.CASES):
    window.references.setCurrentIndex(i)
    window.test_button.click()
    deadline = time.monotonic()+90
    while not window.centralWidget().isEnabled() and time.monotonic()<deadline:
        app.processEvents()
        time.sleep(.02)
    app.processEvents()
    assert not errors,errors
    assert window.reference_key==key and window.checks.isVisible()
    assert window.checks.rowCount()==6
    assert all(window.checks.item(j,5).text()=="PASS" for j in range(6))
    print(key,window.verdict.text(),flush=True)
    window.canvas.draw()
    window.grab().save(str(ROOT/"results"/(key+".png")))
window.results["Test"]["summary"]["reaction_kN"] += 1
window.show_checks()
assert window.checks.item(0,5).text()=="FAIL"
window.tables["mat"].item(0,1).setText("5")
assert not window.checks.isVisible() and not window.results
window.dirty = False
window.close()
