"""Street-level and low-drone Chunky shots of a whole built district.

  python3-venv: ../../.venv/bin/python street_photos.py worlds/gotic_city_s14 builds/gotic256_s14 [--spp 32] [--n 6]

photos.py places street cameras a fixed distance out from a door, which lands inside the
building opposite in a 2-3 block lane. Here cameras are only placed on open street or
square cells, the first 20 blocks of the view must be free of built blocks, and a frame
that still comes out dark is dropped and the next candidate is tried.
"""
import json
import math
import shutil
import sys
from pathlib import Path

import numpy as np

from photos import HERE, render

CLEAR = 20          # blocks of free line of sight required in front of the camera
DARK = 40           # mean grey level below which a frame is treated as failed


def load(build):
    info = json.loads((build / "build.json").read_text())
    M = np.load(build / "model.npz")
    names = list(M["names"])
    solid = np.array([names[i] not in ("air", "water") for i in M["name"]])
    xyz = M["xyz"][solid]
    occ = set(map(tuple, xyz.tolist()))
    W = info["box"]["x1"] - info["box"]["x0"]
    D = info["box"]["z1"] - info["box"]["z0"]
    # paving height: the lowest built block with 3 free blocks above it (not a gate or arch overhead)
    top = np.full((W, D), -1)
    for x, y, z in sorted(occ, key=lambda v: v[1]):
        if 0 <= x < W and 0 <= z < D and top[x, z] < 0 and all((x, y + k, z) not in occ for k in (1, 2, 3)):
            top[x, z] = y
    return info, occ, top


def clear(occ, pos, target, n=CLEAR):
    """True if the first n blocks from pos towards target hit no built block."""
    d = np.subtract(target, pos, dtype=float)
    d /= np.linalg.norm(d)
    for t in np.arange(0.5, n, 0.5):
        p = np.floor(np.add(pos, d * t)).astype(int)
        for dy in (0, 1):
            if (p[0], p[1] + dy, p[2]) in occ:
                return False
    return True


def candidates(info, occ, top, P=None):
    """Shots in local coordinates, best first: the forum, long straight streets, squares.
    P is the plan the build came from; by default the gotic plan of the build's map and seed."""
    if P is None:
        from gotic import plan
        P = plan(info["map"], info["seed"])
    st = P["state"]
    open_ = st.street | st.square
    out = []

    def ground(x, z):
        return int(top[x, z])

    # 1. the forum: from a corner of the square, eye level, across it
    fx, fz = st.forum
    for sx, sz in ((-1, -1), (1, 1), (-1, 1), (1, -1)):
        cx, cz = fx + sx * 10, fz + sz * 7
        if 0 <= cx < open_.shape[0] and 0 <= cz < open_.shape[1] and open_[cx, cz]:
            y = ground(cx, cz) + 1.7
            out.append(("forum", (cx + .5, y, cz + .5), (fx - sx * 12 + .5, y + 3, fz - sz * 9 + .5)))

    # 2. straight streets: the longest open runs along x and z, looked down from one end
    for axis in (0, 1):
        a = open_ if axis == 0 else open_.T
        best = []
        for i in range(a.shape[0]):
            run, start = 0, 0
            for j in range(a.shape[1] + 1):
                if j < a.shape[1] and a[i, j]:
                    run += 1
                    continue
                if run >= 40:
                    best.append((run, i, j - run))
                run = 0
        for run, i, j0 in sorted(best, reverse=True)[:4]:
            a0, a1 = (i, j0 + 2), (i, j0 + run - 1)
            (cx, cz), (tx, tz) = (a0, a1) if axis == 0 else ((a0[1], a0[0]), (a1[1], a1[0]))
            if top[cx, cz] < 0 or top[tx, tz] < 0:
                continue
            y = ground(cx, cz) + 1.7
            out.append((f"street{axis}", (cx + .5, y, cz + .5), (tx + .5, ground(tx, tz) + 3, tz + .5)))

    # 3. other squares: from one edge across to the far side, and a low drone view down into it
    from gotic_stats import label
    lab, sizes, _ = label(st.square)
    for k in np.argsort(sizes)[::-1][:5]:
        cells = np.argwhere(lab == k + 1)
        (x0, z0), (x1, z1) = cells.min(0), cells.max(0)
        cx, cz = cells[np.argmin(((cells - cells.mean(0)) ** 2).sum(1))]
        sx, sz = cells[np.argmin(((cells - (x0, z0)) ** 2).sum(1))]      # the square cell nearest one corner
        if top[sx, sz] < 0 or top[cx, cz] < 0:
            continue
        y = ground(sx, sz) + 1.7
        out.append(("square", (sx + .5, y, sz + .5), (x1 + 6.5, y + 4, z1 + 6.5)))
        y = ground(cx, cz) + 1.7
        out.append(("drone", (cx - 25.5, y + 28, cz - 25.5), (cx + 15.5, y, cz + 15.5)))
    return [(lab_, p, t) for lab_, p, t in out if clear(occ, p, t)]


def main(world, build, spp=32, n=6):
    build = Path(build)
    info, occ, top = load(build)
    x0, z0 = info["box"]["x0"], info["box"]["z0"]
    W, D = top.shape
    chunks = [[cx, cz] for cx in range(x0 // 16 - 2, (x0 + W) // 16 + 3) for cz in range(z0 // 16 - 2, (z0 + D) // 16 + 3)]
    from PIL import Image
    quota = {"forum": 1, "street0": 1, "street1": 1, "square": 2, "drone": 1}
    done = 0
    for k, (label, p, t) in enumerate(candidates(info, occ, top)):
        if done >= n or quota.get(label, 0) <= 0:
            continue
        pos = (x0 + p[0], p[1], z0 + p[2])
        tgt = (x0 + t[0], t[1], z0 + t[2])
        png = render(f"{build.name}_street_{k}", world, pos, tgt, chunks, spp=spp, fov=70 if label != "drone" else 60)
        grey = float(np.asarray(Image.open(png).convert("L"), dtype=float).mean())
        if grey < DARK:
            print(f"dropped {label} {k}: dark ({grey:.0f})")
            continue
        out = HERE / "images" / f"street_{build.name}_{done}_{label}.png"
        shutil.copy(png, out)
        print(out.relative_to(HERE), f"(grey {grey:.0f})")
        quota[label] -= 1
        done += 1


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    a = sys.argv
    main(a[1], a[2], int(a[a.index("--spp") + 1]) if "--spp" in a else 32, int(a[a.index("--n") + 1]) if "--n" in a else 6)
