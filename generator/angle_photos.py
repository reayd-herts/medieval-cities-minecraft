"""Four Chunky views of a whole built city, from the build's model and plan (no hand placing).

  ../../.venv/bin/python angle_photos.py MAP PROFILE SEED [--spp 28] [--views oblique,street]   # world worlds/city_<map>_<profile>_s<seed>
  ../../.venv/bin/python angle_photos.py --sheets                      # contact sheets only

Views, each with an ordered list of candidate cameras; a frame darker than street_photos.DARK is dropped
and the next candidate is rendered (for the street view, the brightest of the first three usable frames is kept):
  aerial_sw  high aerial from the south-west corner (-x, +z), as photos.py's aerial
  aerial_ne  the same from the north-east corner (+x, -z)
  oblique    4 blocks out from the middle of one edge (kept inside the map window), looking across the town at a shallow angle
             (10-20 degrees down), 30 blocks above the ground; where buildings block the first 70 blocks of
             view (or the terrain does), 38 or 46 blocks up. Sides are tried lowest camera first (south, east, north, west)
  street     street_photos.py's street-level cameras (forum, squares, long streets) with 20 blocks of
             clear line of sight, on the city plan the build came from, and also 8 clear blocks along rays
             turned 26 degrees either side (so no wall fills half the frame), eye at most 6 above the terrain

Chunky runs with 8 threads and only when no other Chunky process is running (one render at a time).
Output: images/angles/<map>_<profile>_s<seed>_<view>.png, <city>_sheet.png per city, all_cities_sheet.png.
"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

os.environ["CHUNKY_THREADS"] = "8"
from photos import HERE, render  # noqa: E402
from street_photos import DARK, candidates, clear, load  # noqa: E402

OUT = HERE / "images" / "angles"
VIEWS = ("aerial_sw", "aerial_ne", "oblique", "street")


def wait_for_chunky():
    while subprocess.run(["pgrep", "-f", "^java .*se.llbit.chunky.main.Chunky"], capture_output=True).returncode == 0:
        time.sleep(10)


def wide(occ, pos, target, turn=0.45, n=8):
    """The view is also clear for n blocks along rays turned +-turn radians: no wall filling one side."""
    d = np.subtract(target, pos, dtype=float)
    for a in (-turn, turn):
        c, s = np.cos(a), np.sin(a)
        t = (pos[0] + c * d[0] - s * d[2], target[1], pos[2] + s * d[0] + c * d[2])
        if not clear(occ, pos, t, n):
            return False
    return True


def above_ground(h, pos, target, n):
    """True if the first n blocks from pos towards target stay above the terrain (rock pillars, hills)."""
    d = np.subtract(target, pos, dtype=float)
    d /= np.linalg.norm(d)
    for s in np.arange(0.5, n, 0.5):
        x, y, z = np.add(pos, d * s)
        if 0 <= x < h.shape[0] and 0 <= z < h.shape[1] and y < h[int(x), int(z)] + 1:
            return False
    return True


def cameras(build, info, occ, top, P):
    """{view: [(pos, target, fov), ...]} in world coordinates."""
    x0, z0 = info["box"]["x0"], info["box"]["z0"]
    xyz = np.array(sorted(occ))
    lo, hi = xyz.min(0), xyz.max(0)
    cx, cz = (lo[0] + hi[0]) / 2, (lo[2] + hi[2]) / 2
    span = max(hi[0] - lo[0], hi[2] - lo[2])
    ground = float(np.median(top[top >= 0]))
    h = P["L"]["h"] if "L" in P else __import__("layers").load(info["map"])["h"]
    tgt = (x0 + cx, lo[1] + 0.3 * (hi[1] - lo[1]), z0 + cz)
    out = {"aerial_sw": [], "aerial_ne": [], "oblique": [], "street": []}
    for f in (0.35, 0.25, 0.45):
        out["aerial_sw"].append(((x0 + lo[0] - f * span, hi[1] + 0.6 * span, z0 + hi[2] + f * span), tgt, 60))
        out["aerial_ne"].append(((x0 + hi[0] + f * span, hi[1] + 0.6 * span, z0 + lo[2] - f * span), tgt, 60))
    # oblique: 4 blocks out from the middle of one edge, towards the far third of the town; the camera
    # stands 30 blocks above the ground if its first 70 blocks of view are clear of buildings, else higher
    obl = []
    for (ex, ez), (dx, dz) in (((cx, hi[2]), (0, -1)), ((hi[0], cz), (-1, 0)), ((cx, lo[2]), (0, 1)), ((lo[0], cz), (1, 0))):
        # 4 blocks out, but never outside the window: M1Original has its own stone-brick towers beyond it
        px, pz = np.clip(ex - 4 * dx, 3, top.shape[0] - 4), np.clip(ez - 4 * dz, 3, top.shape[1] - 4)
        lx, lz = int(np.clip(ex + 4 * dx, 0, top.shape[0] - 1)), int(np.clip(ez + 4 * dz, 0, top.shape[1] - 1))
        g = max(top[lx, lz], ground)
        far = (ex + dx * 0.6 * span, ground + 4, ez + dz * 0.6 * span)
        for up in (30, 38, 46):
            if clear(occ, (px, g + up, pz), far, 70) and above_ground(h, (px, g + up, pz), far, 70):
                obl.append((up, ((x0 + px, g + up, z0 + pz), (x0 + far[0], far[1], z0 + far[2]), 70)))
                break
    out["oblique"] = [c for up, c in sorted(obl, key=lambda u: u[0])]
    order = {"forum": 0, "square": 1, "street0": 2, "street1": 2}
    shots = [c for c in candidates(info, occ, top, P) if c[0] in order and wide(occ, c[1], c[2])
             and c[1][1] - h[int(c[1][0]), int(c[1][2])] <= 6]   # eye at most 6 above the terrain: not on a wall top
    for label, p, t in sorted(shots, key=lambda c: order[c[0]]):
        out["street"].append(((x0 + p[0], p[1], z0 + p[2]), (x0 + t[0], t[1], z0 + t[2]), 70))
    return out


def shoot(name, prof, seed, spp=28, views=VIEWS):
    from PIL import Image
    from city import plan, profile
    tag = f"city_{name}_{prof}_s{seed}"
    build = HERE / "builds" / tag
    world = HERE / "worlds" / tag
    info, occ, top = load(build)
    P = plan(name, seed, profile(prof))
    x0, z0 = info["box"]["x0"], info["box"]["z0"]
    W, D = top.shape
    m = 8   # chunk margin: the oblique view looks past the far edge of the town
    chunks = [[cx, cz] for cx in range(x0 // 16 - m, (x0 + W) // 16 + m + 1) for cz in range(z0 // 16 - m, (z0 + D) // 16 + m + 1)]
    OUT.mkdir(parents=True, exist_ok=True)
    city = f"{name}_{prof}_s{seed}"
    log = []
    for view, cams in cameras(build, info, occ, top, P).items():
        if view not in views:
            continue
        want = 3 if view == "street" else 1   # street: the brightest of up to 3 usable frames
        got = []
        for k, (pos, target, fov) in enumerate(cams[:8]):
            if len(got) >= want:
                break
            pos, target = tuple(map(float, pos)), tuple(map(float, target))
            wait_for_chunky()
            t = time.time()
            try:
                png = render(f"angles_{city}_{view}_{k}", world, pos, target, chunks, spp=spp, fov=fov)
            except SystemExit as e:   # Chunky gave no image: try the next camera
                log.append((view, k, "no image", str(e)[:200]))
                continue
            grey = float(np.asarray(Image.open(png).convert("L"), dtype=float).mean())
            log.append((view, k, round(grey), round(time.time() - t), pos, target))
            print(f"{city} {view} camera {k}: grey {grey:.0f}{' (dark, dropped)' if grey < DARK else ''}, "
                  f"{time.time() - t:.0f} s", flush=True)
            if grey >= DARK:
                got.append((grey, k, png))
        if got:
            grey, k, png = max(got)
            shutil.copy(png, OUT / f"{city}_{view}.png")
            print(f"{city} {view}: kept camera {k}", flush=True)
        else:
            print(f"{city} {view}: no usable frame", flush=True)
    f = OUT / f"{city}_log.json"
    old = json.loads(f.read_text()) if f.exists() else []
    f.write_text(json.dumps(old + log, default=float))


def sheets():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    cities = sorted({p.name[:-len(f"_{v}.png")] for v in VIEWS for p in OUT.glob(f"*_{v}.png")})
    for c in cities:
        fig, axes = plt.subplots(2, 2, figsize=(16, 10.6))
        for ax, v in zip(axes.ravel(), VIEWS):
            ax.axis("off")
            f = OUT / f"{c}_{v}.png"
            if f.exists():
                ax.imshow(plt.imread(f))
            ax.set_title(v.replace("_", " "), fontsize=14, loc="left")
        fig.suptitle(c.replace("_", " / ", 2), fontsize=17, x=0.01, ha="left")
        fig.subplots_adjust(left=0, right=1, bottom=0, top=0.93, wspace=0.01, hspace=0.07)
        fig.savefig(OUT / f"{c}_sheet.png", dpi=80)
        plt.close(fig)
    fig, axes = plt.subplots(len(cities), 4, figsize=(16, 2.75 * len(cities)))
    for row, c in zip(np.atleast_2d(axes), cities):
        for ax, v in zip(row, VIEWS):
            ax.axis("off")
            f = OUT / f"{c}_{v}.png"
            if f.exists():
                ax.imshow(plt.imread(f))
        row[0].set_title(c, fontsize=11, loc="left", weight="bold")
    fig.subplots_adjust(left=0, right=1, bottom=0, top=0.965, wspace=0.01, hspace=0.15)
    fig.suptitle("Eight cities, four views each: aerial SW, aerial NE, low oblique, street", fontsize=14, y=0.995)
    fig.savefig(OUT / "all_cities_sheet.png", dpi=80)
    plt.close(fig)
    print(f"{len(cities)} city sheets and all_cities_sheet.png in {OUT.relative_to(HERE)}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["--sheets"]:
        sheets()
    elif len(a) >= 3:
        shoot(a[0], a[1], int(a[2]), int(a[a.index("--spp") + 1]) if "--spp" in a else 28,
              a[a.index("--views") + 1].split(",") if "--views" in a else VIEWS)
        sheets()
    else:
        sys.exit(__doc__)
