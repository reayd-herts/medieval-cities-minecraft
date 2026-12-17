"""P1 terrain preprocessing: fixed layers computed once per map.

    from layers import load
    L = load("river")          # dict of 2D arrays, all shape (W, D), indexed [x, z]

Input is the raw scan written by export_layers.py. Everything here is
numpy; no Minecraft or Amulet is needed. The Unit 3 TerrainFeatures
functions are reused where they exist.

Layers (planning README section B gives the source of each rule):

  h, h_w           ground height (trees excluded by the scan); water surface height
  water, river, lake
  tree             canopy above ground
  d_water          4-connected distance to the nearest water cell
  water_level_near water surface height of that nearest water cell
  river_width      at river cells: 2 x distance to the nearest land cell - 1
  ford             river centreline cells within FORD_SLACK of that river's narrowest width
  slope            max height step to a 4-neighbour (TerrainFeatures.computeSlope)
  rough            std of h over 3 x 3
  steep            slope >= 3: not buildable (TerrainFeatures.detectMountains)
  no_walk          slope >= 2: a step a player cannot walk
  hazard           lava at the surface
  flood            dry, at most 1 block above nearby water, within 8 blocks of it
  fertile, forest  TerrainFeatures.detectFertileLand / detectForestDensity
  buildable        not water, not steep, not hazard
  flat_<k>         cut-and-fill per cell for a k x k footprint centred on each
                   cell: mean |h - median(h)|; inf where it does not fit
                   or covers unbuildable ground

Run:
  ../../.venv/bin/python layers.py --selftest
  ../../.venv/bin/python layers.py --figure      # images/layers_<map>.png
"""

import sys
import types
from collections import deque
from pathlib import Path

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "Unit3" / "minecraft" / "plugins" / "operations"))
# TerrainFeatures imports AmuletUtilities only for scanSurface, which is not
# used here; a stub lets the pure-numpy functions load without Amulet.
sys.modules.setdefault("AmuletUtilities", types.ModuleType("AmuletUtilities"))
import TerrainFeatures as TF  # noqa: E402

FOOTPRINTS = (5, 7, 9, 15)
STEEP = 3       # TerrainFeatures default
FLOOD_RISE = 1
FLOOD_DIST = 8
FORD_SLACK = 2  # blocks wider than the narrowest crossing that still count as a ford


def bfs(sources, allowed=None):
    """4-connected multi-source BFS. Returns (dist, nearest_source_x, nearest_source_z).
    dist is inf where unreachable. `allowed` limits which cells may be entered."""
    W, D = sources.shape
    dist = np.full((W, D), np.inf)
    near = np.full((2, W, D), -1, dtype=int)
    q = deque()
    for x, z in zip(*np.nonzero(sources)):
        dist[x, z] = 0
        near[:, x, z] = x, z
        q.append((x, z))
    while q:
        x, z = q.popleft()
        for nx, nz in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
            if 0 <= nx < W and 0 <= nz < D and dist[nx, nz] == np.inf and (allowed is None or allowed[nx, nz]):
                dist[nx, nz] = dist[x, z] + 1
                near[:, nx, nz] = near[:, x, z]
                q.append((nx, nz))
    return dist, near[0], near[1]


def cut_fill(h, k, ok):
    """Mean |h - median| over every k x k window, centred; inf where the
    window leaves the map or contains a cell that is not ok."""
    out = np.full(h.shape, np.inf)
    win = sliding_window_view(h.astype(float), (k, k))
    med = np.median(win, axis=(2, 3))
    cost = np.abs(win - med[..., None, None]).mean(axis=(2, 3))
    fits = sliding_window_view(ok, (k, k)).all(axis=(2, 3))
    r = k // 2
    out[r:r + cost.shape[0], r:r + cost.shape[1]] = np.where(fits, cost, np.inf)
    return out


def compute(raw):
    h = raw["ground_y"].astype(int)
    water = raw["is_water"].astype(bool)
    h_w = np.where(water, raw["water_top_y"], 0).astype(int)
    W, D = h.shape
    L = {"h": h, "h_w": h_w, "water": water, "tree": raw["has_canopy"].astype(bool)}

    river = np.zeros_like(water)
    for body in TF.detectWaterBodies(water):
        if body["type"] == "river":
            xs, zs = zip(*body["cells"])
            river[list(xs), list(zs)] = True
    L["river"], L["lake"] = river, water & ~river

    d_water, nx, nz = bfs(water)
    L["d_water"] = d_water
    L["water_level_near"] = np.where(nx >= 0, h_w[np.clip(nx, 0, None), np.clip(nz, 0, None)], 0)

    # ponytail: 4-connected (Manhattan) distances overstate diagonal widths
    # by up to sqrt(2); use a Euclidean transform if ford choice looks wrong.
    to_land, _, _ = bfs(~water, allowed=water)
    width = np.where(river, 2 * to_land - 1, 0)
    L["river_width"] = width
    ford = np.zeros_like(water)
    padded = np.pad(to_land, 1, constant_values=0)
    centre = river.copy()
    for dx in (-1, 0, 1):
        for dz in (-1, 0, 1):
            centre &= to_land >= padded[1 + dx:1 + dx + W, 1 + dz:1 + dz + D]
    for body in TF.detectWaterBodies(river):
        cells = tuple(np.array(body["cells"]).T)
        c = centre[cells]
        if c.any():
            ford[cells] = c & (width[cells] <= width[cells][c].min() + FORD_SLACK)
    L["ford"] = ford

    slope = TF.computeSlope(h)
    L["slope"] = slope
    L["rough"] = np.pad(sliding_window_view(h.astype(float), (3, 3)).std(axis=(2, 3)), 1, mode="edge")
    L["steep"], _ = TF.detectMountains(h, slope, steep_threshold=STEEP)
    L["no_walk"] = slope >= 2
    names = raw["surface_name"].astype(str)
    L["hazard"] = np.isin(names, ("lava", "flowing_lava"))
    L["flood"] = ~water & (h - L["water_level_near"] <= FLOOD_RISE) & (d_water <= FLOOD_DIST)
    L["fertile"] = TF.detectFertileLand(names, water)
    L["forest"] = TF.detectForestDensity(L["tree"])
    L["buildable"] = ~water & ~L["steep"] & ~L["hazard"]
    for k in FOOTPRINTS:
        L[f"flat_{k}"] = cut_fill(h, k, L["buildable"])
    return L


def load(name):
    d = np.load(HERE / "layers" / name / "layers.npz")
    return compute({k: d[k] for k in d.files})


def synthetic():
    """64 x 64: plane rising 1 block per x, a river along x = 30..38 (9 wide,
    surface at y = 90) narrowing to 3 wide (x = 33..35) for z = 40..44."""
    W = D = 64
    h = np.add.outer(np.arange(W) + 60, np.zeros(D, dtype=int))
    water = np.zeros((W, D), dtype=bool)
    water[30:39, :] = True
    water[30:33, 40:45] = water[36:39, 40:45] = False
    h[water] = 55
    return {
        "ground_y": h, "is_water": water, "water_top_y": np.where(water, 90, h),
        "has_canopy": np.zeros((W, D), dtype=bool),
        "surface_name": np.full((W, D), "grass_block"),
    }


def selftest():
    L = compute(synthetic())
    land = ~L["water"]
    inner = np.zeros_like(land)
    inner[1:-1, 1:-1] = True
    # slope 1 everywhere on land away from the banks and the map edge
    away = inner & (L["d_water"] >= 2)
    assert (L["slope"][away] == 1).all()
    assert L["river"].sum() == L["water"].sum(), "the channel spans the map, so it is a river"
    assert L["river_width"][34, 10] == 9 and L["river_width"][34, 42] == 3
    fz = np.nonzero(L["ford"])[1]
    assert fz.size and (40 <= fz).all() and (fz <= 44).all(), f"ford at z={sorted(set(fz))}"
    assert not L["buildable"][L["water"]].any()
    # a plane has cut-and-fill > 0 that grows with k; inf over the river
    assert 0 < L["flat_5"][10, 10] < L["flat_9"][10, 10]
    assert L["flat_5"][34, 10] == np.inf
    # flood: dry, at most 1 above the water (h_w = 90, h = 60 + x) and within 8 of it
    assert L["flood"][29, 10] and L["flood"][25, 10]
    assert not L["flood"][39, 10]  # 9 above the water
    assert not L["flood"][20, 10]  # 10 from the water
    print("layers selftest ok")


def figure():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    show = [("h", "terrain"), ("slope", "magma"), ("buildable", "Greens"), ("flat_9", "viridis_r"),
            ("d_water", "Blues_r"), ("flood", "Reds"), ("fertile", "YlGn"), ("forest", "Greens")]
    (HERE / "images").mkdir(exist_ok=True)
    for name in ("flat", "steep", "river"):
        L = load(name)
        fig, axes = plt.subplots(2, 4, figsize=(14, 7))
        for ax, (key, cmap) in zip(axes.flat, show):
            a = L[key].astype(float)
            if key == "flat_9":
                a = np.where(np.isfinite(a), np.minimum(a, 3), np.nan)
            im = ax.imshow(a, cmap=cmap)
            fig.colorbar(im, ax=ax, shrink=0.75)
            if key in ("h", "buildable"):
                ax.contour(L["water"], [0.5], colors="blue", linewidths=0.6)
            if key == "h":
                fx, fz = np.nonzero(L["ford"])
                ax.scatter(fz, fx, s=6, c="red", label="ford")
            ax.set_title({"flat_9": "cut-and-fill, 9 x 9 (capped at 3)"}.get(key, key))
            ax.set_xticks([])
            ax.set_yticks([])
        fig.suptitle(f"{name}: buildable {L['buildable'].mean():.0%}, river {L['river'].mean():.0%}, "
                     f"ford cells {L['ford'].sum()}")
        fig.tight_layout()
        fig.savefig(HERE / "images" / f"layers_{name}.png", dpi=80)
        plt.close(fig)
        print(f"images/layers_{name}.png")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    if "--figure" in sys.argv:
        figure()
