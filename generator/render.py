"""Draw a built village without Minecraft: isometric view and top-down map.

  ../../.venv/bin/python render.py builds/river_astar_s0     # -> images/build_<tag>_{iso,top}.png

Terrain comes from the exported layers (trees shown as one canopy layer),
then the block model is applied on top. Colours approximate the blocks.
"""

import json
import sys
from pathlib import Path

import numpy as np

from layers import load

HERE = Path(__file__).resolve().parent

C = {
    "grass": (0.37, 0.60, 0.26), "dirt": (0.45, 0.32, 0.20), "stone": (0.50, 0.50, 0.50), "sand": (0.86, 0.82, 0.60),
    "gravel": (0.58, 0.55, 0.52), "cobblestone": (0.46, 0.46, 0.46), "mossy_cobblestone": (0.40, 0.50, 0.40),
    "stonebrick": (0.60, 0.60, 0.60), "stone_brick_stairs": (0.52, 0.52, 0.52), "stone_stairs": (0.42, 0.42, 0.42),
    "stone_slab": (0.62, 0.62, 0.62), "log": (0.40, 0.29, 0.17), "log2": (0.28, 0.20, 0.12),
    "planks": (0.74, 0.60, 0.38), "wooden_slab": (0.74, 0.60, 0.38), "oak_stairs": (0.66, 0.50, 0.30),
    "spruce_stairs": (0.42, 0.30, 0.18), "dark_oak_stairs": (0.28, 0.18, 0.10), "wool": (0.92, 0.90, 0.85),
    "brick_block": (0.62, 0.30, 0.24), "glass_pane": (0.70, 0.86, 0.95), "stained_glass_pane": (0.35, 0.55, 0.85),
    "wooden_door": (0.50, 0.36, 0.18), "fence": (0.62, 0.48, 0.28), "cobblestone_wall": (0.46, 0.46, 0.46),
    "torch": (1.00, 0.85, 0.25), "farmland": (0.33, 0.21, 0.11), "wheat": (0.86, 0.76, 0.32),
    "water": (0.22, 0.42, 0.80), "hay_block": (0.86, 0.70, 0.20), "leaves": (0.18, 0.42, 0.14),
    "bed": (0.75, 0.15, 0.15), "chest": (0.60, 0.42, 0.15), "furnace": (0.35, 0.35, 0.35),
    "crafting_table": (0.55, 0.38, 0.22), "anvil": (0.25, 0.25, 0.25), "cauldron": (0.25, 0.25, 0.25),
    "bookshelf": (0.55, 0.35, 0.20), "carpet": (0.75, 0.15, 0.15),
    # Gothic mode (gotic_build.py)
    "sandstone": (0.86, 0.80, 0.58), "sandstone_stairs": (0.86, 0.80, 0.58), "hardened_clay": (0.60, 0.37, 0.27),
    "double_stone_slab": (0.68, 0.68, 0.66), "iron_bars": (0.22, 0.22, 0.22), "trapdoor": (0.50, 0.38, 0.20),
    "dark_oak_door": (0.30, 0.20, 0.10), "brick_stairs": (0.59, 0.30, 0.25),
}
CLAY_DATA = {0: (0.82, 0.70, 0.63), 1: (0.63, 0.33, 0.15), 4: (0.73, 0.52, 0.13), 8: (0.53, 0.42, 0.38)}
THIN = {"iron_bars", "trapdoor", "torch", "fence", "cobblestone_wall"}   # glass is drawn solid: see-through it shows the far wall in the same colour
PLANK_DATA = {1: (0.45, 0.33, 0.20), 5: (0.30, 0.20, 0.10)}
GLASS_DATA = {3: (0.45, 0.70, 0.90), 11: (0.20, 0.25, 0.70), 14: (0.70, 0.18, 0.15)}


def colour(name, data):
    if name in ("planks", "wooden_slab", "log") and data % 8 in PLANK_DATA:
        return PLANK_DATA[data % 8]
    if name == "stained_hardened_clay":
        return CLAY_DATA.get(data, (0.6, 0.5, 0.4))
    if name == "stained_glass_pane":
        return GLASS_DATA.get(data, C[name])
    return C.get(name, (0.55, 0.47, 0.37))


def scene(tag, plot=None):
    """Terrain plus block model. With `plot`, only that plot of a Gothic build and the
    cells one step outside it (balconies, shutters, cornice), on bare ground."""
    d = HERE / "builds" / tag
    info = json.loads((d / "build.json").read_text())
    M = np.load(d / "model.npz")
    L = load(info["map"])
    names = list(M["names"])
    xyz, nm, dt = M["xyz"], M["name"], M["data"]
    keep_cells = None
    if plot is not None:
        lab = np.load(d / "plots.npy")
        own = lab == plot
        ring = own.copy()
        ring[1:] |= own[:-1]
        ring[:-1] |= own[1:]
        ring[:, 1:] |= own[:, :-1]
        ring[:, :-1] |= own[:, 1:]
        keep_cells = own | (ring & (lab == 0))
        k = keep_cells[xyz[:, 0], xyz[:, 2]]
        xyz, nm, dt = xyz[k], nm[k], dt[k]
    solid = np.array([names[i] != "air" for i in nm])
    x_lo, z_lo = np.maximum(xyz[solid][:, [0, 2]].min(0) - 6, 0)
    x_hi, z_hi = np.minimum(xyz[solid][:, [0, 2]].max(0) + 7, L["h"].shape)
    h = L["h"][x_lo:x_hi, z_lo:z_hi].astype(int)
    y_lo = int(h.min()) - 2
    y_hi = int(max(xyz[:, 1].max(), (L["h_w"][x_lo:x_hi, z_lo:z_hi]).max(), h.max() + 6)) + 2
    X, Z, Y = x_hi - x_lo, z_hi - z_lo, y_hi - y_lo
    col = np.zeros((X, Y, Z, 3))
    occ = np.zeros((X, Y, Z), dtype=bool)
    thin = np.zeros((X, Y, Z), dtype=bool)
    surf_names = L.get("surface_name")
    cleared = np.zeros((X, Z), dtype=bool)
    cl = M["cleared"][x_lo:x_hi, z_lo:z_hi]
    for _ in range(3):   # the writer removes trees within 3 blocks of cleared columns
        cl = cl | np.roll(cl, 1, 0) | np.roll(cl, -1, 0) | np.roll(cl, 1, 1) | np.roll(cl, -1, 1)
    cleared |= cl
    for x in range(X):
        for z in range(Z):
            if keep_cells is not None:
                if keep_cells[x + x_lo, z + z_lo]:
                    occ[x, 0, z] = True
                    col[x, 0, z] = C["dirt"]
                continue
            top = h[x, z] - y_lo
            occ[x, :top + 1, z] = True
            col[x, :top, z] = C["dirt"]
            col[x, top, z] = C["grass"]
            if L["water"][x + x_lo, z + z_lo]:
                w = int(L["h_w"][x + x_lo, z + z_lo]) - y_lo
                occ[x, top + 1:w + 1, z] = True
                col[x, top + 1:w + 1, z] = C["water"]
            elif L["tree"][x + x_lo, z + z_lo] and not cleared[x, z] and top + 5 < Y:
                occ[x, top + 5, z] = True
                col[x, top + 5, z] = C["leaves"]
    for (x, y, z), i, dd in zip(xyz, nm, dt):
        x, y, z = x - x_lo, y - y_lo, z - z_lo
        if not (0 <= x < X and 0 <= z < Z and 0 <= y < Y):
            continue
        if names[i] == "air":
            occ[x, y, z] = False
            thin[x, y, z] = False
        else:
            occ[x, y, z] = True
            thin[x, y, z] = names[i] in THIN
            col[x, y, z] = colour(names[i], int(dd))
    return info, occ, col, thin


def iso(occ, col, path, title, thin=None, size=(16, 12)):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import PolyCollection

    # thin blocks (bars, panes, trapdoors) hide nothing; they are drawn see-through
    thin = np.zeros_like(occ) if thin is None else thin
    solid = occ & ~thin
    pad = np.pad(solid, 1)
    sides = (
        (1.0, ((0, 1, 0), (1, 1, 0), (1, 1, 1), (0, 1, 1)), pad[1:-1, 2:, 1:-1]),
        (0.78, ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)), pad[2:, 1:-1, 1:-1]),
        (0.62, ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)), pad[1:-1, 1:-1, 2:]),
    )
    faces = []
    for shade, corners, covered in sides:
        for mask, alpha in ((solid & ~covered, 1.0), (thin & ~covered, 0.45)):
            idx = np.argwhere(mask)
            pts = idx[:, None, :] + np.array(corners)[None]
            u = (pts[..., 0] - pts[..., 2]) * 0.866
            v = pts[..., 1] - (pts[..., 0] + pts[..., 2]) * 0.5
            rgba = np.concatenate([np.clip(col[tuple(idx.T)] * shade, 0, 1), np.full((len(idx), 1), alpha)], 1)
            faces.append((idx.sum(1), np.stack([u, v], -1), rgba))
    order = np.concatenate([f[0] for f in faces]).argsort(kind="stable")
    polys = np.concatenate([f[1] for f in faces])[order]
    cols = np.concatenate([f[2] for f in faces])[order]
    fig, ax = plt.subplots(figsize=size)
    ax.add_collection(PolyCollection(polys, facecolors=cols, edgecolors="none"))
    ax.autoscale()
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(title)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def topdown(occ, col, path, title):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    X, Y, Z = occ.shape
    hi = Y - 1 - np.argmax(occ[:, ::-1, :], axis=1)
    img = col[np.arange(X)[:, None], hi, np.arange(Z)[None, :]]
    shade = 0.75 + 0.25 * (hi - hi.min()) / max(1, np.ptp(hi))
    fig, ax = plt.subplots(figsize=(10, 10))
    ax.imshow(np.clip(img * shade[..., None], 0, 1), interpolation="nearest")
    ax.set_title(title)
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(path, dpi=100)
    plt.close(fig)


if __name__ == "__main__":
    d = Path(sys.argv[1])
    tag = d.name
    (HERE / "images").mkdir(exist_ok=True)
    if "--plot" in sys.argv:
        # one building on its own, from two sides (as built, and turned 180 degrees)
        pid = int(sys.argv[sys.argv.index("--plot") + 1])
        info, occ, col, thin = scene(tag, plot=pid)
        for k, sl in (("a", np.s_[:, :, :]), ("b", np.s_[::-1, :, ::-1])):
            iso(occ[sl], col[sl], HERE / "images" / f"build_{tag}_plot{pid}{k}.png",
                f"{tag} plot {pid} ({'as built' if k == 'a' else 'turned 180 degrees'})", thin[sl], size=(9, 9))
        print(f"images/build_{tag}_plot{pid}a.png, images/build_{tag}_plot{pid}b.png")
        sys.exit()
    info, occ, col, thin = scene(tag)
    title = f"{info['map']} / {info['method']} / seed {info['seed']}"
    topdown(occ, col, HERE / "images" / f"build_{tag}_top.png", title)
    # face the village: turn the scene 180 degrees if the buildings sit in the far half
    bx = np.mean([b["fp"][0] + b["fp"][2] / 2 for b in info["buildings"]])
    bz = np.mean([b["fp"][1] + b["fp"][3] / 2 for b in info["buildings"]])
    W, D = load(info["map"])["h"].shape
    if bx + bz < (W + D) / 2:
        occ, col, thin = occ[::-1, :, ::-1], col[::-1, :, ::-1], thin[::-1, :, ::-1]
        title += " (turned 180 degrees)"
    iso(occ, col, HERE / "images" / f"build_{tag}_iso.png", title, thin)
    print(f"images/build_{tag}_iso.png, images/build_{tag}_top.png")
