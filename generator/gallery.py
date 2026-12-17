"""Contact sheets of the city plans: one per map (seed 0, six profiles) and an overview index.

  ../../.venv/bin/python gallery.py      # reads results/maps_runs.json and images/city_*.png
                                         # -> images/gallery/map_<map>.png, images/gallery/index.png

Index rule: per map, the thumbnail is the successful seed-0 run (seed 1 if none) whose seven statistics
are closest to its own profile's real values (smallest mean absolute relative deviation), plus 0.1 for each
earlier map (in name order) that already shows that profile, so the index is not one profile throughout.
"""
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

HERE = Path(__file__).resolve().parent
IMG = HERE / "images"
OUT = IMG / "gallery"


def reason(r):
    return "failed: no core site" if r["where"] == "place_core" or "core" in r.get("error", "") else "failed: " + r["where"]


def sheet(name, runs, profiles):
    fig, axes = plt.subplots(2, 3, figsize=(12.4, 9.6))
    for ax, p in zip(axes.ravel(), profiles):
        r = runs[(name, p, 0)]
        ax.set_title(p, loc="left", fontsize=16, weight="bold")
        ax.axis("off")
        if r["status"] == "ok":
            ax.imshow(plt.imread(IMG / f"city_{name}_{p}_s0.png"))
        else:
            ax.add_patch(plt.Rectangle((0, 0), 1, 1, color="0.92", transform=ax.transAxes))
            ax.text(0.05, 0.5, reason(r), color="darkred", fontsize=15, weight="bold", transform=ax.transAxes)
    fig.suptitle(f"map {name}, seed 0, six town profiles", x=0.01, ha="left", fontsize=17)
    fig.subplots_adjust(left=0, right=1, bottom=0, top=0.93, wspace=0.02, hspace=0.08)
    fig.savefig(OUT / f"map_{name}.png", dpi=100)
    plt.close(fig)


def best(name, runs, profiles, targets, used):
    for seed in (0, 1):
        ok = [runs[(name, p, seed)] for p in profiles if runs[(name, p, seed)]["status"] == "ok"]
        if ok:
            def dev(r):
                t = targets[r["profile"]]
                return np.mean([abs(r["values"][k] - v) / v for k, v in t.items() if v and r["values"][k] is not None])
            r = min(ok, key=lambda r: dev(r) + 0.1 * used.get(r["profile"], 0))
            used[r["profile"]] = used.get(r["profile"], 0) + 1
            return r
    return None


def index(maps, runs, profiles, targets, rate):
    cols = 6
    rows = math.ceil(len(maps) / cols)
    fig, axes = plt.subplots(rows, cols, figsize=(3.2 * cols, 3.8 * rows))
    for ax in axes.ravel():
        ax.axis("off")
    used = {}
    for ax, m in zip(axes.ravel(), maps):
        r = best(m, runs, profiles, targets, used)
        if r is None:
            ax.text(0.5, 0.5, "no successful run", ha="center", color="darkred", transform=ax.transAxes)
            ax.set_title(f"{m} ({rate[m]})", fontsize=10, weight="bold")
            continue
        im = plt.imread(IMG / f"city_{m}_{r['profile']}_s{r['seed']}.png")
        h, w = im.shape[:2]
        ax.imshow(im[int(0.06 * h):, :])   # drop the small plan title
        ax.set_title(f"{m}: {r['profile']} s{r['seed']}\nruns ok {rate[m]}", fontsize=10, weight="bold")
    fig.suptitle("City mode on every map: one plan per map (closest to its town's real statistics, varied profiles)", fontsize=15)
    fig.tight_layout(rect=(0, 0, 1, 0.975))
    fig.savefig(OUT / "index.png", dpi=90)
    plt.close(fig)


def main():
    R = json.loads((HERE / "results" / "maps_runs.json").read_text())
    runs = {(r["map"], r["profile"], r["seed"]): r for r in R["runs"]}
    maps = sorted({r["map"] for r in R["runs"]})
    profiles = ["barcelona", "valencia", "genoa", "naples", "marseille", "palma"]
    OUT.mkdir(exist_ok=True)
    for m in maps:
        sheet(m, runs, profiles)
    index(maps, runs, profiles, R["targets"], R["success_rate"])
    print(f"{len(maps)} sheets and index.png in {OUT.relative_to(HERE)}")


if __name__ == "__main__":
    main()
