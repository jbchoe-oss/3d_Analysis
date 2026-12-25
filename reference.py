"""Independent statics, geometry and rigid foundation checks."""
import json
import math
from pathlib import Path

ROOT = Path(__file__).with_name("references")
CASES = {
    "01_center": "01   Center load · Rigid mat",
    "02_uplift": "02   Overturning · Partial uplift",
    "03_portal": "03   XY portal · Octagon + UDL",
    "04_circle": "04   3D circular mat · Offset load",
    "05_notch": "05   Notched mat · Two soil zones",
}


def model(key):
    return json.loads((ROOT/(key+".json")).read_text(encoding="utf-8"))


def compare(key, report):
    case = report["Test"]
    s = case["summary"]
    pts = case["springs"]
    rows = []

    def check(label, expected, actual, tolerance=1e-5):
        error = abs(actual-expected)
        rows.append((label, expected, actual, error, tolerance, error<=tolerance))

    check("Vertical reaction (kN)", [100,100,40,120,100][int(key[:2])-1],s["reaction_kN"])
    check("Residual force (kN)",0,max(map(abs,case["residual"][:3])))
    check("Residual moment (kN·m)",0,max(map(abs,case["residual"][3:])))
    area = sum(p["area_m2"] for p in pts)
    mx = sum((p["x"]-2)*p["reaction_kN"][1] for p in pts)
    if key=="01_center":
        check("Contact (m²)",16,s["contact_m2"])
        check("Peak (kPa)",100/16,s["max_kPa"],.01)
        check("Settlement (mm)",100/16/30000*1000,s["max_settlement_mm"],.001)
    elif key=="02_uplift":
        width = 3*(2-120/100)
        check("Contact (m²)",4*width,s["contact_m2"],.096)
        check("Peak (kPa)",200/(4*width),s["max_kPa"],.21)
        check("Reaction arm sum (kN·m)",-120,mx)
    elif key=="03_portal":
        check("Octagon (m²)",32*(math.sqrt(2)-1),area)
        for col in ("C1","C2"):
            check(col+" axial (kN)",20,case["stations"][col][0][1])
    elif key=="04_circle":
        check("Circle (m²)",4*math.pi,area,.09)
        check("Reaction arm sum (kN·m)",-9,mx)
        check("First moment Z (kN·m)",-20,sum((p["z"]-2)*p["reaction_kN"][1] for p in pts))
    elif key=="05_notch":
        check("Net area (m²)",14,area)
        check("Spring sum (kN/m)",7*(30000+60000),sum(p["stiffness"] for p in pts))
        check("Reaction arm sum (kN·m)",0,mx)
    else:
        raise KeyError(key)
    return rows


if __name__=="__main__":
    from analyze import solve
    failed = False
    for key,title in CASES.items():
        rows = compare(key,{"Test":solve(model(key),"Test")})
        print(title)
        for label,target,actual,error,tol,ok in rows:
            failed |= not ok
            print("PASS" if ok else "FAIL",label,f"{actual:.8g} / {target:.8g} ± {tol:g}")
    raise SystemExit(int(failed))
