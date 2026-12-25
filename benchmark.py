"""Centered column on a nearly rigid 4 m square mat, P=100 kN, M=120 kNm."""
import json
from pathlib import Path
from analyze import solve


def study():
    data = json.loads(Path(__file__).with_name("example.json").read_text())
    data.update(nodes={"i":[2,0,2],"j":[2,3,2]}, members={"column":["i","j"]},
                loads={"D":[["j","FY",-100],["j","MZ",120]]},
                combinations={"Gravity":{"D":1}})
    data.pop("limits", None)
    data["mat"]["E"] = 3e10
    for mesh in (1, 0.5, 0.25):
        data["mat"]["mesh"] = mesh
        s = solve(data,"Gravity")["summary"]
        yield mesh, s["contact_m2"], s["max_kPa"]


if __name__ == "__main__":
    print("mesh_m contact_m2 peak_kPa")
    for row in study():
        print(*row)
