"""Render an analysis report as a pressure map without a display server."""
import argparse
import json
from pathlib import Path

from matplotlib.figure import Figure
from matplotlib.colors import Normalize


def render(report, output):
    fig = Figure(figsize=(4*len(report)+1, 5), layout="constrained")
    axes = fig.subplots(1, len(report), squeeze=False)[0]
    norm = Normalize(0, max(r["summary"]["max_kPa"] for r in report.values()))
    for ax, (name, case) in zip(axes, report.items()):
        points = case["springs"]
        xs = sorted({p["x"] for p in points})
        zs = sorted({p["z"] for p in points})
        ids = {p["node"]:i for i,p in enumerate(points)}
        triangles = [[ids[q["nodes"][i]] for i in face] for q in case["plates"].values()
                     for face in ((0,1,2),(0,2,3))]
        mesh = ax.tripcolor([p["x"] for p in points],[p["z"] for p in points],triangles,
                            [p["pressure_kPa"] for p in points],shading="gouraud",cmap="viridis",norm=norm)
        lifted = [p for p in points if p["uplift"]]
        ax.scatter([p["x"] for p in lifted], [p["z"] for p in lifted],
                   marker="x", color="white", s=16)
        ax.set(xlim=(0,max(xs)), ylim=(0,max(zs)), aspect="equal", xlabel="X (m)", ylabel="Z (m)")
        s = case["summary"]
        ax.set_title(f"{name}\n{s['contact_pct']:.2f}% contact   /   {s['max_kPa']:.2f} kPa peak")
    fig.suptitle("Mat bearing pressure    |    White crosses mark uplifted nodes", fontsize=14)
    fig.colorbar(mesh, ax=list(axes), label="kPa", shrink=0.8)
    fig.savefig(output, dpi=150)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("report", nargs="?", type=Path, default=Path("results/report.json"))
    path = parser.parse_args().report
    render(json.loads(path.read_text(encoding="utf-8")), path.with_suffix(".png"))
