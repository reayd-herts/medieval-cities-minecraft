"""Chunky pictures of the v2 city (landmarks, 1.20 lights): LOG D74-D77.

  CHUNKY_THREADS=8 ../../.venv/bin/python photos_v2.py shots [NAME ...]   # images/v2_*.png and before/after pairs
  CHUNKY_THREADS=8 ../../.venv/bin/python photos_v2.py closeups [KIND ...] # images/furniture_closeups_v2/<kind>.png
  ../../.venv/bin/python photos_v2.py catalogue                              # images/furniture_catalogue_v2.png
  ../../.venv/bin/python photos_v2.py light                                  # images/light_map_s14_v2.png

Cameras come from the v2 build (plaza rectangle, church spec, park masks in build.json) or are
read back from the saved v1 Chunky scenes, so each "before" (v1 furnished world, 1.12) and "after"
(v2 world, 1.20) pair is taken from exactly the same position. Every scene and image gets a new
v2_ name; existing files are never overwritten.
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np

from furniture_photos import NIGHT, near_chunks, occupied, saved, unblock
from photos import HERE, SCENES, look, render

V1, V2 = HERE / "builds" / "gotic256_s14_furnished", HERE / "builds" / "gotic256_s14_v2"
W1, W2 = HERE / "worlds" / "gotic_city_s14_furnished", HERE / "worlds" / "gotic_city_s14_v2"
IMG = HERE / "images"


def info2():
    return json.loads((V2 / "build.json").read_text())


def cam(pos, tgt, fov=70.0):
    """A Chunky camera at local build coordinates pos, looking at tgt."""
    b = info2()["box"]
    p = (b["x0"] + pos[0], pos[1], b["z0"] + pos[2])
    t = (b["x0"] + tgt[0], tgt[1], b["z0"] + tgt[2])
    yaw, pitch = look(p, t)
    return {"name": "camera 1", "position": dict(zip("xyz", p)), "orientation": {"roll": 0.0, "pitch": pitch, "yaw": yaw},
            "projectionMode": "PINHOLE", "fov": fov, "dof": "Infinity", "focalOffset": 2.0}


def shot(name, world, camera, spp, night=False, r=6, size=(1280, 800)):
    out = IMG / f"{name}.png"
    assert not out.exists(), f"{out} exists"
    png = render(name, world, (0, 0, 0), (1, 0, 0), near_chunks(camera["position"], r), size=size, spp=spp,
                 fov=camera["fov"], extra={"camera": camera, **(NIGHT if night else {})})
    shutil.copy(png, out)
    print(out.relative_to(HERE))


def views():
    """{name: (camera, night, also_before)} in local coordinates from the v2 build."""
    I = info2()
    hs = np.load(V2 / "hs.npy")
    x0, z0, sx, sz = I["plaza_rect"]
    cx, cz = x0 + sx / 2, z0 + sz / 2
    y = float(np.nanmedian(hs[x0:x0 + sx, z0:z0 + sz]))
    if sz >= sx:                      # just inside one short end, above the parasols, along the square
        p_pos, p_tgt = (cx + 2.5, y + 5.5, z0 + 3.5), (cx - 1, y + 4, z0 + sz - 3)
    else:
        p_pos, p_tgt = (x0 + 3.5, y + 5.5, cz + 2.5), (x0 + sx - 3, y + 4, cz - 1)
    ch = I["sites"]["church"]
    (fx, fz), d, p = ch["front"], ch["axis"], ch["tower_side"]
    y0 = I["church"]["floor_y"]
    mid = (fx + d[0] * 14 + p[0] * 3, fz + d[1] * 14 + p[1] * 3)
    street = (fx - d[0] * 24 - p[0] * 4 + .5, y0 + 1.7, fz - d[1] * 24 - p[1] * 4 + .5)
    above = (fx - d[0] * 30 - p[0] * 34 + .5, y0 + 62, fz - d[1] * 30 - p[1] * 34 + .5)
    park = np.load(V2 / "park.npy")
    sizes = np.bincount(park.ravel())[1:]
    k = int(np.argmax(sizes)) + 1
    pc = np.argwhere(park == k).mean(0)
    py = float(np.nanmedian(hs[park == k]))
    return {
        "v2_plaza_day": (cam(p_pos, p_tgt), False, False),
        "v2_plaza_night": (cam(p_pos, p_tgt), True, False),
        "v2_plaza_above": (cam((cx - 10, y + 42, cz - 16), (cx, y, cz + 2), 60.0), False, True),
        "v2_church_street": (cam(street, (fx + d[0] * 2, y0 + 16, fz + d[1] * 2), 75.0), False, True),
        "v2_church_above": (cam(above, (mid[0], y0 + 12, mid[1]), 60.0), False, True),
        "v2_park": (cam((pc[0] - 14, py + 26, pc[1] - 14), (pc[0], py, pc[1]), 60.0), False, True),
    }


def shots(names=None):
    v = views()
    occ = occupied(V2)
    aerial, chunks, fov = saved("gotic256_s14_0")             # the v1 aerial camera, read back from its scene
    lane = json.loads((IMG / "lane_camera_s14.json").read_text())
    forum = json.loads((SCENES / "street_gotic256_s14_furnished_0_forum" / "street_gotic256_s14_furnished_0_forum.json")
                       .read_text())["camera"]
    jobs = []
    for name, (c, night, before) in v.items():
        jobs.append((name, W2, c, 256 if night else 64, night))
        if before:
            jobs.append((name + "_before", W1, c, 64, night))
    jobs.append(("v2_aerial_day", W2, aerial, 64, False))
    jobs.append(("v2_lane_night", W2, unblock(lane, occ)[0], 256, True))
    jobs.append(("v2_forum_night", W2, unblock(forum, occ)[0], 256, True))
    for name, world, c, spp, night in jobs:
        if names and name not in names:
            continue
        if name == "v2_aerial_day":
            out = IMG / f"{name}.png"
            assert not out.exists()
            png = render(name, world, (0, 0, 0), (1, 0, 0), chunks, spp=spp, fov=fov, extra={"camera": c})
            shutil.copy(png, out)
            print(out.relative_to(HERE))
        else:
            shot(name, world, c, spp, night)


def closeups(kinds=None, spp=96):
    """One instance of each v2 prefab, as furniture_photos.closeups, from the v2 world."""
    from gotic_build import build
    from landmarks import plan_v2
    P = plan_v2("gotic256", 14)
    m = build(P, 14, furnish=True)
    F = m.furniture
    occ = {k for k, (n, _) in m.blocks.items() if n not in ("air", "water")}
    out = IMG / "furniture_closeups_v2"
    out.mkdir(exist_ok=True)
    size = {"palm_bed": (11, 5, 5), "park_bed": (10, 6, 1), "fountain": (8, 3.5, 1), "terrace": (6, 2.5, 1.5),
            "lantern": (5, 0.5, 3), "fanal": (6, 1.5, 3), "gaudi": (8, 2.0, 4), "palm2": (11, 5, 5), "post": (5, 1.5, 2)}
    for kind in kinds or ("lantern", "fanal", "gaudi", "palm_bed", "palm2", "park_bed", "fountain"):
        dist, up, look_y = size.get(kind, (4.5, 1.8, 0.5))
        best = None
        for k, x, z in F.placed:
            if k != kind or (kind == "fountain" and (x, z) != tuple(np.array(m.furniture.st.plaza_rect[:2]) +
                                                                     np.array(m.furniture.st.plaza_rect[2:]) // 2)):
                continue
            y = F.hs[x, z] + 1
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1)):
                cx, cz = int(round(x + dx * dist / np.hypot(dx, dz))), int(round(z + dz * dist / np.hypot(dx, dz)))
                if not (0 <= cx < F.net.shape[0] and 0 <= cz < F.net.shape[1]) or not F.walk[cx, cz]:
                    continue
                pos = (cx + .5, F.hs[cx, cz] + 1 + up, cz + .5)
                tgt = (x + .5, y + look_y, z + .5)
                dd = np.subtract(tgt, pos)
                ok = all(tuple(np.floor(np.add(pos, dd * t)).astype(int)) not in occ for t in np.linspace(0, 0.8, 40))
                score = F.edge[x, z] + 0.1 * F.edge[cx, cz]
                if ok and (best is None or score > best[0]):
                    best = (score, pos, tgt)
        if best is None:
            print("no clear view of", kind)
            continue
        _, pos, tgt = best
        c = cam(pos, tgt, 60.0)
        png = render(f"v2_furniture_{kind}", W2, (0, 0, 0), (1, 0, 0), near_chunks(c["position"], 2), size=(480, 400),
                     spp=spp, extra={"camera": c})
        shutil.copy(png, out / f"{kind}.png")
        print((out / f"{kind}.png").relative_to(HERE))
    # church portal and rose window, from the square
    I = info2()
    ch = I["sites"]["church"]
    (fx, fz), d = ch["front"], ch["axis"]
    y0 = I["church"]["floor_y"]
    c = cam((fx - d[0] * 16 + .5, y0 + 4, fz - d[1] * 16 + .5), (fx + .5, y0 + 12, fz + .5), 70.0)
    png = render("v2_furniture_church", W2, (0, 0, 0), (1, 0, 0), near_chunks(c["position"], 3), size=(480, 400), spp=spp,
                 extra={"camera": c})
    shutil.copy(png, out / "church.png")
    print((out / "church.png").relative_to(HERE))


PHOTOS = HERE.parent / "style_reference" / "barri_gotic" / "photos"
# (v2 prefab, v1 close-up or None, photo, crop box, note)
CAT = [
    ("lantern", "lantern", "Gothic_Quarter_Barcelona_-_panoramio.jpg", (900, 860, 1920, 1780),
     "wall lantern on an iron bracket"),
    ("fanal", "fanal", "058_Fanal_florit_a_la_pla_a_de_Sant_Jaume_vora_el_carrer_del_Bisbe_Bar.jpg", (180, 300, 900, 1440),
     "fanal, Pl. de Sant Jaume"),
    ("gaudi", None, "067_Pla_a_Reial_Barcelona_fanal_de_Gaud_.jpg", None, "Gaudí lamp post, Pl. Reial"),
    ("palm_bed", "palm", "135_Pla_a_Reial_Barcelona_.jpg", (0, 0, 600, 1430), "palms, Pl. Reial"),
    ("park_bed", "plane", "153_Muralla_i_torre_romana_de_la_pla_a_dels_Traginers_Barcelona_.jpg", None,
     "trees and a planted bed, Pl. dels Traginers"),
    ("church", None, "Basilique_Ste_Marie_Pin_Barcelone_6.jpg", None, "Santa Maria del Pi, west front"),
]


def catalogue():
    import csv
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from PIL import Image
    src = {r["file"].split("/")[-1]: r for r in csv.DictReader(open(PHOTOS.parent / "sources.csv", encoding="utf-8"))}
    fig, axs = plt.subplots(len(CAT), 3, figsize=(11, 3.3 * len(CAT)), layout="constrained")
    for row, (kind, old, photo, box, note) in zip(axs, CAT):
        im = Image.open(PHOTOS / photo)
        row[0].imshow(im.crop(box) if box else im)
        r = src.get(photo, {})
        row[0].set_title(f"{note}\n{r.get('author', '')[:28]}, {r.get('licence', '')} (Wikimedia Commons)", fontsize=8)
        v1 = HERE / "images" / "furniture_closeups" / f"{old}.png" if old else None
        if v1 and v1.exists():
            row[1].imshow(Image.open(v1))
            row[1].set_title(f"v1 prefab: {old} (1.12, LOG D65-D68)", fontsize=8)
        else:
            row[1].text(0.5, 0.5, "new in v2", ha="center", va="center", fontsize=10)
            row[1].set_title("v1 prefab", fontsize=8)
        row[2].imshow(Image.open(IMG / "furniture_closeups_v2" / f"{kind}.png"))
        row[2].set_title(f"v2 prefab: {kind} (Java 1.20, Chunky, seed 14" + (", night lane crop)" if kind == "lantern" else ")"), fontsize=8)
        for ax in row:
            ax.set_xticks([]); ax.set_yticks([])
    fig.suptitle("Barri Gòtic street furniture v2: reference photo, v1 prefab, v2 prefab", fontsize=12)
    out = IMG / "furniture_catalogue_v2.png"
    assert not out.exists()
    fig.savefig(out, dpi=100)
    print(out.relative_to(HERE))


def light():
    """Night light map of the v2 build (feet-level block light on every walkable open cell)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from types import SimpleNamespace
    from gotic_furniture import EMIT, TARGET, feet_light, walkable
    from landmarks import plan_v2
    I = info2()
    st = plan_v2(I["map"], I["seed"])["state"]
    hs = np.load(V2 / "hs.npy")
    net = st.street | st.square
    M = np.load(V2 / "model.npz")
    m = SimpleNamespace(blocks={tuple(k): (str(M["names"][i]), int(d)) for k, i, d in zip(M["xyz"].tolist(), M["name"], M["data"])})
    f = feet_light(m, st, hs, net)
    walk = walkable(m, net, hs)
    ok = f[walk] >= TARGET
    lamps = sum(1 for n, _ in m.blocks.values() if n in EMIT)
    print(f"v2: {ok.mean():.2%} of {int(walk.sum())} walkable cells >= {TARGET} (min {np.nanmin(f[walk]):.0f}, "
          f"median {np.nanmedian(f[walk]):.0f}); {lamps} light-emitting blocks")
    fig, ax = plt.subplots(figsize=(8, 7.4), layout="constrained")
    ax.imshow(np.where((st.plots > 0) | st.church, 1, np.where(net & ~walk, 2.2, np.nan)).T, cmap="Greys", vmin=0, vmax=3,
              origin="lower")
    im = ax.imshow(np.where(walk, f, np.nan).T, cmap="magma", vmin=0, vmax=15, origin="lower")
    ax.imshow(np.where(walk & (f < TARGET), 1, np.nan).T, cmap=ListedColormap(["#00c8ff"]), origin="lower")
    ax.set_title(f"Seed 14 v2 (Java 1.20 lanterns): {ok.mean():.1%} of {int(walk.sum())} walkable cells ≥ {TARGET}\n"
                 f"cyan: below {TARGET}; dark grey: furniture or building at feet height", fontsize=10)
    ax.set_xticks([]); ax.set_yticks([])
    fig.colorbar(im, ax=ax, shrink=0.8, label="block light at feet level (night)")
    out = IMG / "light_map_s14_v2.png"
    assert not out.exists()
    fig.savefig(out, dpi=110)
    print(out.relative_to(HERE))


if __name__ == "__main__":
    a = sys.argv[1:]
    {"shots": lambda: shots(a[1:]), "closeups": lambda: closeups(a[1:]), "catalogue": catalogue, "light": light}[a[0]]()
