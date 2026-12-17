"""Report figures that need no change to the frozen generator (gotic.py and friends are only imported).

  ../../.venv/bin/python figs_report.py holdout     # images/holdout_plans_sheet.png
  ../../.venv/bin/python figs_report.py stages      # images/pipeline_stages.png (seed 14), checked against plan()
  ../../.venv/bin/python figs_report.py real        # images/real_vs_seed14.png
  ../../.venv/bin/python figs_report.py othermaps   # images/othermap_{lakes,hills}256_s0.png at report size
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

import gotic as G  # noqa: E402
from gotic_stats import label, measure  # noqa: E402
from layers import load  # noqa: E402

HERE = Path(__file__).resolve().parent
IMG = HERE / "images"
CREDIT = "© OpenStreetMap contributors (ODbL)"


def plan_image(st):
    """The left-hand panel of gotic.figure(), same colours."""
    W, D = st.street.shape
    img = np.ones((W, D, 3)) * (0.78, 0.86, 0.70)
    pal = np.random.default_rng(1).uniform(0.45, 0.85, size=(st.plots.max() + 1, 3)) * (1.0, 0.8, 0.6)
    img[st.plots > 0] = pal[st.plots[st.plots > 0]]
    img[st.courtyard] = (0.62, 0.74, 0.52)
    img[st.street] = (0.97, 0.95, 0.88)
    img[st.square] = (0.93, 0.85, 0.60)
    img[st.L["water"]] = (0.35, 0.55, 0.85)
    img[st.street & st.L["water"]] = (0.55, 0.40, 0.25)
    img[st.wall] = (0.30, 0.30, 0.30)
    img[st.tower] = (0.10, 0.10, 0.10)
    return img


def show(ax, img, title, fontsize=10):
    ax.imshow(img.transpose(1, 0, 2), origin="lower", interpolation="nearest")
    ax.set_title(title, fontsize=fontsize)
    ax.set_xlabel("x (blocks)", fontsize=8)
    ax.set_ylabel("z (blocks)", fontsize=8)
    ax.tick_params(labelsize=7)


def holdout_sheet():
    c1 = json.loads((HERE / "results" / "holdout.json").read_text())["criterion1"]["per_seed"]
    L = load("gotic256")
    fig, axs = plt.subplots(4, 3, figsize=(6.3, 8.4))
    for ax, s in zip(axs.ravel(), range(10, 20)):
        F = sum(not v for v in c1[str(s)].values())
        short = {"block_area": "block", "street_share": "share", "direction_entropy": "entropy"}
        failed = ", ".join(short.get(k, k) for k, v in c1[str(s)].items() if not v)
        show(ax, plan_image(G.plan("gotic256", s, L)["state"]), f"seed {s}: {F} fail ({failed})", 7)
        ax.set_xlabel(""); ax.set_ylabel("")
        if s < 17:
            ax.tick_params(labelbottom=False)
    for ax in axs.ravel()[10:]:
        ax.axis("off")
    fig.tight_layout(h_pad=1.2, w_pad=1.5)
    fig.savefig(IMG / "holdout_plans_sheet.png", dpi=200, bbox_inches="tight")


def staged_plan(name, seed, L=None):
    """gotic.plan() step by step, same calls, same rng; returns (P, snapshots)."""
    L = L if L is not None else load(name)
    rng = np.random.default_rng(seed)
    shape = L["h"].shape
    st = SimpleNamespace(L=L, street=np.zeros(shape, dtype=bool), square=np.zeros(shape, dtype=bool), segs=[])
    snaps = []

    def snap(step):
        snaps.append((step, {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in vars(st).items() if k != "L"}))

    st.core = G.place_core(L, rng)
    G.roman_core(st, rng)
    snap("core")
    G.gate_lanes(st, rng)
    snap("lanes")
    G.subdivide(st, rng)
    snap("subdivide")
    G.connect(st)
    n_blocks = len(G.groups(label(~st.street & ~st.square & ~L["water"] & ~st.walled)[0]))
    G.squares(st, rng, n_blocks)
    snap("connect+squares")
    G.plots(st, rng)
    snap("plots")
    floors = G.heights(st, rng)
    st.placed = [{"type": "square", "fp": [st.forum[0] - G.FORUM[0] // 2, st.forum[1] - G.FORUM[1] // 2, *G.FORUM]}]
    for i, cells in G.groups(st.plots).items():
        (x0, z0), (x1, z1) = cells.min(0), cells.max(0)
        st.placed.append({"type": "plot", "id": i, "fp": [int(x0), int(z0), int(x1 - x0 + 1), int(z1 - z0 + 1)],
                          "floors": int(floors[i]), "material": G.MATERIALS[int(rng.integers(len(G.MATERIALS)))],
                          "roof": "pitched" if rng.random() < G.PITCHED else "flat"})
    snap("floors")
    return {"map": name, "seed": seed, "method": "gotic", "state": st}, snaps, floors


def terrain(L):
    """Grey hill shade by height, water blue."""
    h = L["h"].astype(float)
    g = 0.55 + 0.4 * (h - h.min()) / max(1, np.ptp(h))
    img = np.stack([g, g, g * 0.95], -1)
    img[L["water"]] = (0.35, 0.55, 0.85)
    return img


def overlay(img, s, L, plots=False):
    img = img.copy()
    if plots:
        pal = np.random.default_rng(1).uniform(0.45, 0.85, size=(s["plots"].max() + 1, 3)) * (1.0, 0.8, 0.6)
        img[s["plots"] > 0] = pal[s["plots"][s["plots"] > 0]]
        img[s["courtyard"]] = (0.62, 0.74, 0.52)
    img[s["street"]] = (0.97, 0.95, 0.88)
    img[s["square"]] = (0.93, 0.85, 0.60)
    img[s["street"] & L["water"]] = (0.55, 0.40, 0.25)
    img[s["wall"]] = (0.30, 0.30, 0.30)
    img[s["tower"]] = (0.10, 0.10, 0.10)
    return img


def stages(seed=14):
    L = load("gotic256")
    P, snaps, floors = staged_plan("gotic256", seed, L)
    # verification against the frozen plan()
    Q = G.plan("gotic256", seed, L)
    a, b = P["state"], Q["state"]
    same = {k: bool(np.array_equal(getattr(a, k), getattr(b, k)))
            for k in ("street", "square", "plots", "block", "courtyard", "wall", "tower", "walled")}
    same["segs"] = [tuple(map(tuple, map(np.asarray, s))) for s in a.segs] == \
                   [tuple(map(tuple, map(np.asarray, s))) for s in b.segs]
    same["placed"] = a.placed == b.placed
    same["summary"] = G.summary(P) == G.summary(Q)
    same["measure"] = json.dumps(measure(P), sort_keys=True) == json.dumps(measure(Q), sort_keys=True)
    print("matches plan():", same)
    assert all(same.values()), same

    base = terrain(L)
    S = dict(snaps)
    x0, z0, cw, cd = S["core"]["core"]
    fig, axs = plt.subplots(3, 2, figsize=(6.6, 9.4))
    ax = axs.ravel()
    show(ax[0], overlay(base, S["core"], L), "1. Roman core (red dashed) on a flat site near the centre:\n"
         "walls, towers, cardo and decumanus, forum, ring lane")
    ax[0].add_patch(plt.Rectangle((x0 - .5, z0 - .5), cw, cd, fill=False, ec="red", lw=1.2, ls="--"))
    show(ax[1], overlay(base, S["lanes"], L), "2. Lanes from the four gates to the map edge,\nrouted over the terrain (bridges brown)")
    sub = overlay(base, S["subdivide"], L)
    show(ax[2], sub, "3. Land outside the walls cut by lanes\ninto blocks of the real quarter's size")
    show(ax[3], overlay(base, S["connect+squares"], L), "4. Loose street pieces joined to the network;\n"
         "small squares added at junctions")
    show(ax[4], overlay(base, S["plots"], L, plots=True), "5. Blocks filled with plots along the street front;\n"
         "courtyards (green) behind")
    fl = np.where(S["floors"]["plots"] > 0, floors[S["floors"]["plots"]], np.nan)
    show(ax[5], overlay(base, S["floors"], L), "6. Floors per plot, drawn from the real\ndistribution and smoothed between neighbours")
    cmap = plt.get_cmap("viridis", 5)
    im = ax[5].imshow(fl.T, origin="lower", interpolation="nearest", cmap=cmap, vmin=3.5, vmax=8.5)
    cb = fig.colorbar(im, ax=ax[5], fraction=0.046, pad=0.02, ticks=range(4, 9))
    cb.set_label("floors")
    for a_ in ax:
        a_.title.set_fontsize(8)
        a_.set_xlabel(""); a_.set_ylabel("")
    cb.set_label("floors", fontsize=8)
    cb.ax.tick_params(labelsize=7)
    fig.tight_layout(h_pad=1.0)
    fig.savefig(IMG / "pipeline_stages.png", dpi=200, bbox_inches="tight")
    return same


def real_vs(seed=14, size=256):
    """Real streets rasterised as in gotic_stats.real() (centrelines widened to 3 m, pedestrian
    areas filled), a size x size m window centred on Plaça de Sant Jaume, beside the plan."""
    from matplotlib.collections import PolyCollection
    from matplotlib.path import Path as MP
    from gotic_stats import OSM, STREETS, _xy
    E = json.load(open(OSM / "gotic.json"))["elements"]
    ways = [e for e in E if e["type"] == "way" and e.get("tags", {}).get("highway") in STREETS and "geometry" in e]
    lines = [e for e in ways if e["tags"].get("area") != "yes"]
    sqs = [e for e in ways if e["tags"].get("area") == "yes" and e["tags"]["highway"] == "pedestrian"]
    h = size // 2
    st = np.zeros((size, size), dtype=bool)
    for e in lines:
        P = _xy(e["geometry"])
        for a, b in zip(P[:-1], P[1:]):
            for s in np.linspace(0, 1, max(2, int(np.linalg.norm(b - a) * 2))):
                q = np.floor(a + (b - a) * s + h).astype(int)
                if 0 <= q[0] < size and 0 <= q[1] < size:
                    st[max(q[0] - 1, 0):q[0] + 2, max(q[1] - 1, 0):q[1] + 2] = True
    X, Y = np.meshgrid(np.arange(size), np.arange(size), indexing="ij")
    pts = np.c_[X.ravel(), Y.ravel()] + 0.5
    sq = np.zeros_like(st)
    for e in sqs:
        sq |= MP(_xy(e["geometry"]) + h).contains_points(pts).reshape(size, size)
    img = np.ones((size, size, 3)) * (0.80, 0.70, 0.55)     # blocks
    img[st] = (0.97, 0.95, 0.88)
    img[sq] = (0.93, 0.85, 0.60)
    bld = [_xy(e["geometry"]) + h for e in E if e["type"] == "way" and "building" in e.get("tags", {})]

    fig, ax = plt.subplots(1, 2, figsize=(10, 5.3))
    show(ax[0], img, "Real Barri Gòtic (OpenStreetMap)", fontsize=10)
    ax[0].add_collection(PolyCollection(bld, facecolors="none", edgecolors="#6b5a45", linewidths=0.3))
    ax[0].set_xlim(-0.5, size - 0.5)
    ax[0].set_ylim(-0.5, size - 0.5)
    ax[0].set_xlabel("east (m)", fontsize=9)
    ax[0].set_ylabel("north (m)", fontsize=9)

    ax[0].text(0.01, 0.01, CREDIT, transform=ax[0].transAxes, fontsize=8, bbox=dict(fc="white", alpha=0.8, lw=0))
    P = G.plan("gotic256", seed)
    show(ax[1], plan_image(P["state"]), f"Generated, held-out seed {seed}", fontsize=10)
    ax[1].set_xlabel("x (blocks = m)", fontsize=9)
    ax[1].set_ylabel("z (blocks = m)", fontsize=9)
    for a_ in ax:
        a_.tick_params(labelsize=8)
    for a_ in ax:   # 50 m scale bar
        a_.plot([10, 60], [14, 14], color="k", lw=3)
        a_.text(35, 19, "50 m", ha="center", fontsize=9)
    fig.tight_layout()
    fig.savefig(IMG / "real_vs_seed14.png", dpi=200, bbox_inches="tight")


def othermaps():
    """Report-size redraw of images/othermap_<name>_s0.png (new_maps.py draws them at 9 x 9 in); plans only."""
    for name in ("lakes256", "hills256"):
        fig, ax = plt.subplots(figsize=(3.6, 3.6))
        show(ax, plan_image(G.plan(name, 0)["state"]), f"{name}, seed 0", 9)
        fig.savefig(IMG / f"othermap_{name}_s0.png", dpi=200, bbox_inches="tight")
        plt.close(fig)


if __name__ == "__main__":
    {"holdout": holdout_sheet, "stages": stages, "real": real_vs, "othermaps": othermaps}[sys.argv[1]]()
