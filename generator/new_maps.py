"""Three more 256 x 256 maps cut from layers/full, and the frozen generator run on each (seed 0 only).

  ../../.venv/bin/python new_maps.py     # layers/<name>/, results/other_maps.json,
                                         # images/othermap_<name>_s0.png, images/other_maps_terrain.png

gotic256 is full[256:512, 0:256] (checked: every array equal). Windows were chosen from terrain
statistics alone, before any plan was run, among 16-block offsets overlapping gotic256 by at most 30%:
  lakes256  most water (also the lowest relief: the flat east of the map holds the lakes)
  hills256  highest relief (std of land height)
  west256   x offset 0, the only one with no overlap with gotic256; z offset 208 overlaps hills256 least
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from figs_report import plan_image, show  # noqa: E402
from gotic import plan  # noqa: E402
from gotic_stats import measure  # noqa: E402
from layers import load  # noqa: E402

HERE = Path(__file__).resolve().parent
N = 256
GOTIC = (256, 0)
WINDOWS = {"lakes256": (320, 160), "hills256": (112, 96), "west256": (0, 208)}
SEVEN = {
    "block_area_median": lambda M: M["block_area"][2],
    "footprint_short_median": lambda M: M["footprint_short"][2],
    "footprint_long_median": lambda M: M["footprint_long"][2],
    "floors_median": lambda M: M["floors"]["pct"][2],
    "square_area_median": lambda M: M["square_area"][2],
    "street_share": lambda M: M["street_share"],
    "direction_entropy": lambda M: M["direction_entropy"],
}


def overlap(a, b):
    return max(0, min(a[0], b[0]) + N - max(a[0], b[0])) * max(0, min(a[1], b[1]) + N - max(a[1], b[1])) / N ** 2


def cut():
    full = np.load(HERE / "layers" / "full" / "layers.npz")
    meta = json.loads((HERE / "layers" / "full" / "meta.json").read_text())
    g = np.load(HERE / "layers" / "gotic256" / "layers.npz")
    assert all(np.array_equal(full[k][GOTIC[0]:GOTIC[0] + N, GOTIC[1]:GOTIC[1] + N], g[k]) for k in g.files)
    for name, (x0, z0) in WINDOWS.items():
        d = HERE / "layers" / name
        d.mkdir(exist_ok=False)
        np.savez_compressed(d / "layers.npz", **{k: full[k][x0:x0 + N, z0:z0 + N] for k in g.files})
        bx, bz = meta["box"]["x0"] + x0, meta["box"]["z0"] + z0
        (d / "meta.json").write_text(json.dumps({
            "name": name, "world": "Unit3/minecraft/maps/M1Original", "dimension": meta["dimension"],
            "box": {"x0": bx, "z0": bz, "x1": bx + N, "z1": bz + N}, "shape": [N, N],
            "scan_seconds": meta["scan_seconds"], "cropped_from": "full", "offset_in_full": [x0, z0]}, indent=2))


def terrain_figure(maps):
    full = load("full")
    vmin, vmax = np.percentile(full["h"][~full["water"]], [1, 99])
    fig, ax = plt.subplots(1, 5, figsize=(26, 6), gridspec_kw={"width_ratios": [1.25, 1, 1, 1, 1]})
    hv = np.ma.masked_where(full["water"], full["h"]).T
    ax[0].imshow(np.where(full["water"], 1, np.nan).T, origin="lower", cmap="winter", vmin=1, vmax=2)
    ax[0].imshow(hv, origin="lower", cmap="YlOrBr", vmin=vmin, vmax=vmax)
    for (name, (x0, z0)), c in zip([("gotic256", GOTIC)] + list(WINDOWS.items()), ("k", "r", "m", "orange")):
        ax[0].add_patch(plt.Rectangle((x0, z0), N, N, fill=False, ec=c, lw=2))
        ax[0].text(x0 + N / 2, z0 + N / 2, name, color=c, fontsize=11, weight="bold", ha="center",
                   bbox=dict(fc="white", alpha=0.7, lw=0))
    ax[0].set_title("layers/full (576 x 464):\nwhere each 256 x 256 window lies", fontsize=10)
    ax[0].set_xlabel("x (blocks)")
    ax[0].set_ylabel("z (blocks)")
    for a, name in zip(ax[1:], ["gotic256"] + list(WINDOWS)):
        L = load(name)
        a.imshow(np.where(L["water"], 1, np.nan).T, origin="lower", cmap="winter", vmin=1, vmax=2)
        im = a.imshow(np.ma.masked_where(L["water"], L["h"]).T, origin="lower", cmap="YlOrBr", vmin=vmin, vmax=vmax)
        land = L["h"][~L["water"]]
        a.set_title(f"{name}: water {L['water'].mean():.0%}, height std {land.std():.1f},\n"
                    f"buildable {L['buildable'].mean():.0%}; " + maps.get(name, "used for all experiments"), fontsize=10)
        a.set_xlabel("x (blocks)")
    fig.colorbar(im, ax=ax, fraction=0.012, pad=0.01).set_label("ground height (y); water blue")
    fig.suptitle("Terrain of the held-out map (gotic256) and three new windows cut from the same world", fontsize=13)
    fig.savefig(HERE / "images" / "other_maps_terrain.png", dpi=90, bbox_inches="tight")


def main():
    cut()
    out, notes = {}, {}
    for name, (x0, z0) in WINDOWS.items():
        rec = {"offset_in_full": [x0, z0], "overlap_with_gotic256": round(overlap((x0, z0), GOTIC), 3),
               "overlap_with_others": {o: round(overlap((x0, z0), w), 3) for o, w in WINDOWS.items() if o != name},
               "seed": 0}
        try:
            P = plan(name, 0)
            M = measure(P)
            rec["status"] = "ok"
            rec["values"] = {k: f(M) for k, f in SEVEN.items()}
            rec["core"] = list(map(int, P["state"].core))
            fig, ax = plt.subplots(figsize=(9, 9))
            show(ax, plan_image(P["state"]), f"{name} seed 0: plots (ochre), courtyards (green), streets, squares, "
                 "water, wall and towers", 11)
            fig.savefig(HERE / "images" / f"othermap_{name}_s0.png", dpi=90, bbox_inches="tight")
            plt.close(fig)
            notes[name] = "plan ok"
        except Exception as e:   # record any failure, as the experiment rule says
            rec["status"] = "failed"
            rec["error"] = f"{type(e).__name__}: {e}"
            notes[name] = "plan failed: no core site" if "Roman core" in rec["error"] else "plan failed"
        out[name] = rec
        print(name, rec)
    real = json.loads((HERE / "results" / "gotic_real.json").read_text())
    out["real_targets"] = {k: f(real) for k, f in SEVEN.items()}
    (HERE / "results" / "other_maps.json").write_text(json.dumps(out, indent=1))
    terrain_figure(notes)


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["--figure"]:   # redraw the terrain figure from results/other_maps.json
        R = json.loads((HERE / "results" / "other_maps.json").read_text())
        terrain_figure({n: "plan ok" if R[n]["status"] == "ok" else "plan failed: no core site" for n in WINDOWS})
    else:
        main()
