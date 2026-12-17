"""Page 4 figures: the walled town (Roman core, medieval town, outer wall, aqueduct) rendered in Minecraft.

Three steps, two environments (main Python 3.11; Amulet Python 3.8):

  python tools/render_figures.py build                 # -> generator/builds/gotic256_s0_walled
  AMULET_PY tools/render_figures.py world WORLD        # writes the build into a Java 1.20 copy of the source world
  python tools/render_figures.py render WORLD [--spp 96]   # Chunky -> docs/img/render_*.png

AMULET_PY is the Unit 3 venv (amulet-core 1.9.19). WORLD must not exist for `world`; keep it
outside the repository (worlds are never committed). Cameras come from the model (wall gates,
aqueduct cells, door list), not from hand placing.
"""

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GEN = ROOT / "generator"
sys.path.insert(0, str(GEN))
TAG = "gotic256_s0_walled"
BUILD = GEN / "builds" / TAG
SOURCE = Path(os.environ.get("SOURCE_WORLD", "/home/reayd/Projects/davidcreay/msc_ai/journal/"
                             "Artificial Intelligence Programming/Unit3/minecraft/maps/M1Original"))


def build():
    import gotic_build
    import numpy as np
    import outer_wall
    P = outer_wall.plan_city("gotic256", 0, "barcelona", 95)
    m = gotic_build.build(P, 0, wall={}, aqueduct={}, furnish=True)
    out = gotic_build.save(m, P, TAG)
    info = json.loads((out / "build.json").read_text())
    info["doors"] = [[int(p), int(x), int(z), list(map(int, d)), int(y), int(s)] for p, x, z, d, y, s in m.log["doors"]]
    info["outer_wall"] = m.log.get("outer_wall")
    info["aqueduct"] = m.log.get("aqueduct")
    info["aqueduct_cells"] = [list(map(int, c)) for c in m.log.get("aqueduct_cells", [])]
    np.save(out / "hs.npy", m.hs)
    masks = outer_wall.plan_wall(P)
    np.save(out / "gate.npy", masks["gate"])
    (out / "build.json").write_text(json.dumps(info, indent=1, default=str))
    print(out, len(m.blocks), "blocks; wall", info["outer_wall"], "; aqueduct", info["aqueduct"])


def world(out):
    import write_world_v2 as w
    w.ROOT = SOURCE.parents[3]          # meta.json names the world relative to the coursework folder
    assert (w.ROOT / "Unit3/minecraft/maps/M1Original").exists()
    sys.exit(0 if w.main(out, [str(BUILD)]) else 1)


def cameras():
    """(name, eye, target, fov) in world coordinates. Eye-level cameras must have 20 clear blocks ahead
    (street_photos.clear); the street view is street_photos' first long-street candidate."""
    import numpy as np
    import street_photos as sp
    from gotic_stats import label
    info, occ, top = sp.load(BUILD)
    x0, z0 = info["box"]["x0"], info["box"]["z0"]
    M = np.load(BUILD / "model.npz")
    surf = M["surf"]
    xyz = np.array(sorted(occ))
    lo, hi = xyz.min(0), xyz.max(0)
    c = ((lo + hi) / 2)[[0, 2]]
    span = max(hi[0] - lo[0], hi[2] - lo[2])
    ground = float(np.median(surf))
    n = surf.shape[0]

    def gy(x, z):                      # walking height: paving if built, else terrain
        x, z = int(np.clip(x, 0, n - 1)), int(np.clip(z, 0, n - 1))
        return float(top[x, z] if top[x, z] >= 0 else surf[x, z])

    def w(p):
        return (x0 + p[0] + 0.5, p[1], z0 + p[2] + 0.5)
    out = []
    aq = info["aqueduct"] or {}
    src = np.array(aq.get("source", c + (-1, -1)), dtype=float)
    # 1. aerial oblique from the side the aqueduct comes from, so it leads into the town
    d = (src - c) / np.linalg.norm(src - c)
    out.append(("aerial", (c[0] + d[0] * 0.6 * span, ground + 0.45 * span, c[1] + d[1] * 0.6 * span),
                (c[0], ground, c[1]), 60))
    # 2. aqueduct: side view of the arches between the source and the wall, looking towards the town
    cells = np.array(info["aqueduct_cells"])
    if len(cells):
        xz = np.unique(cells[:, [0, 2]], axis=0).astype(float)
        dist = np.linalg.norm(xz - src, axis=1)
        near = xz[dist <= np.quantile(dist, 0.6)]
        t = np.linalg.svd(near - near.mean(0))[2][0]
        t = t if t @ (c - src) > 0 else -t
        tgt = near.mean(0)
        best = None
        for s in (1, -1):
            side = s * np.array([-t[1], t[0]])
            e = tgt + 30 * side - 18 * t
            y = gy(*e) + 12
            if best is None or y < best[1][1]:
                best = (e, (e[0], y, e[1]))
        ty = gy(*tgt) + 5
        out.append(("aqueduct", best[1], (tgt[0] + 15 * t[0], ty, tgt[1] + 15 * t[1]), 70))
    # 3. the outer-wall gate farthest from the centre, from outside and a little above
    lab, sizes, _ = label(np.load(BUILD / "gate.npy"))
    if len(sizes):
        gs = [np.argwhere(lab == k + 1).mean(0) for k in range(len(sizes))]
        g = max(gs, key=lambda q: np.linalg.norm(q - c))
        o = (g - c) / np.linalg.norm(g - c)
        e = g + 22 * o + 4 * np.array([-o[1], o[0]])
        out.append(("gate", (e[0], max(gy(*e), gy(*g)) + 7, e[1]), (g[0], gy(*g) + 4, g[1]), 70))
    # 4. a street at eye level
    import outer_wall
    P = outer_wall.plan_city("gotic256", 0, "barcelona", 95)
    cand = sp.candidates(info, occ, top, P)
    for want in ("street", "forum", "square"):           # a long straight street if one is clear, else a square
        hit = [(e, t) for lab_, e, t in cand if lab_.startswith(want)]
        if hit:
            out.append(("street", *hit[0], 75))
            print("street view from candidate:", want)
            break
    return [(nm, w(e), w(t), f) for nm, e, t, f in out], lo, hi, x0, z0


def render(world_dir, spp=96, size=(1200, 800), only=None):
    import photos
    from PIL import Image
    views, lo, hi, x0, z0 = cameras()
    chunks = [[cx, cz] for cx in range((x0 + int(lo[0])) // 16 - 4, (x0 + int(hi[0])) // 16 + 5)
              for cz in range((z0 + int(lo[2])) // 16 - 4, (z0 + int(hi[2])) // 16 + 5)]
    img = ROOT / "docs" / "img"
    img.mkdir(parents=True, exist_ok=True)
    for name, eye, target, fov in views:
        if only and name not in only:
            continue
        t = time.time()
        extra = {"exposure": 1.6} if name == "street" else None      # the square is in shade
        png = photos.render(f"fig_{TAG}_{name}", world_dir, eye, target, chunks, size=size, spp=spp, fov=fov,
                            extra=extra)
        dst = img / f"render_{'city_aerial' if name == 'aerial' else name}.png"
        im = Image.open(png).convert("RGB")
        im.save(dst.with_suffix(".full.png"))                            # not committed (docs/img/*.full.png)
        while True:                                                       # committed copy kept under 400 KB
            im.quantize(256, method=Image.Quantize.MEDIANCUT).save(dst, optimize=True)
            if dst.stat().st_size < 400_000:
                break
            im = im.resize((im.width * 7 // 8, im.height * 7 // 8), Image.LANCZOS)
        print(f"{dst.relative_to(ROOT)}: eye {tuple(round(v, 1) for v in eye)} target "
              f"{tuple(round(v, 1) for v in target)} fov {fov}, {spp} spp, {size[0]}x{size[1]}, "
              f"{time.time() - t:.0f} s, {dst.stat().st_size // 1024} KB", flush=True)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "build":
        build()
    elif cmd == "world":
        world(sys.argv[2])
    elif cmd == "render":
        spp = int(sys.argv[sys.argv.index("--spp") + 1]) if "--spp" in sys.argv else 96
        only = sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else None
        render(sys.argv[2], spp, only=only)
    elif cmd == "cameras":
        for v in cameras()[0]:
            print(v)
    else:
        sys.exit(__doc__)
