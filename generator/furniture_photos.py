"""Chunky pictures of the furnished district: before/after from the same cameras, night
shots with the lamps on, and prefab close-ups for the furniture catalogue.

  ../../.venv/bin/python furniture_photos.py day        # images/street_gotic256_s14_furnished_*.png, photo_..._aerial
  ../../.venv/bin/python furniture_photos.py night      # images/night_gotic256_s14{,_furnished}_{forum,lane}.png
  ../../.venv/bin/python furniture_photos.py closeups [KIND ...]  # images/furniture_closeups/<kind>.png
  ../../.venv/bin/python furniture_photos.py catalogue  # images/furniture_catalogue.png
  ../../.venv/bin/python furniture_photos.py v2         # after the paving-light redesign (LOG D68): forum by day
                                                        # and night, another square at night, the cover test

The bare shots were made by street_photos.py and photos.py; their cameras are read back
from the saved Chunky scenes, so the furnished world is pictured from exactly the same
positions. All new files get new names; nothing existing is overwritten.
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np

from photos import HERE, SCENES, render

BARE, FURN = HERE / "builds" / "gotic256_s14", HERE / "builds" / "gotic256_s14_furnished"
WBARE, WFURN = HERE / "worlds" / "gotic_city_s14", HERE / "worlds" / "gotic_city_s14_furnished"
SAVED = {"street_gotic256_s14_furnished_0_forum": "gotic256_s14_street_0",
         "street_gotic256_s14_furnished_1_square": "gotic256_s14_street_7",
         "street_gotic256_s14_furnished_2_drone": "gotic256_s14_street_8",
         "street_gotic256_s14_furnished_3_square": "gotic256_s14_street_9",
         "photo_gotic256_s14_furnished_0_aerial": "gotic256_s14_0"}
NIGHT = {"sunEnabled": False, "emittersEnabled": True, "emitterIntensity": 13.0, "emitterSamplingStrategy": "ONE",
         "exposure": 1.0, "sun": {"altitude": -0.5, "azimuth": 0.9, "intensity": 0.0,
                                  "color": {"red": 1, "green": 1, "blue": 1}, "drawTexture": False},
         "sky": {"mode": "SIMULATED", "simulatedSky": "Preetham", "skyLight": 0.05, "skyYaw": 0.0,
                 "skyMirrored": True, "horizonOffset": 0.0, "cloudsEnabled": False}}


def saved(scene):
    d = json.loads((SCENES / scene / f"{scene}.json").read_text())
    return d["camera"], d["chunkList"], d["camera"]["fov"]


def near_chunks(pos, r=5):
    cx, cz = int(pos["x"]) // 16, int(pos["z"]) // 16
    return [[a, b] for a in range(cx - r, cx + r + 1) for b in range(cz - r, cz + r + 1)]


def shot(name, world, camera, chunks, spp, fov, size=(1280, 800), extra=None):
    png = render(name, world, (0, 0, 0), (1, 0, 0), chunks, size=size, spp=spp, fov=fov,
                 extra={"camera": camera, **(extra or {})})
    out = HERE / "images" / f"{name}.png"
    assert not out.exists() or name.startswith(("night_", "furniture_")), f"{out} exists"
    shutil.copy(png, out)
    back = json.loads((SCENES / name / f"{name}.json").read_text())     # Chunky rewrites the scene: check it kept ours
    for k, v in (extra or {}).items():
        if not isinstance(v, dict):
            assert back.get(k) == v, f"Chunky changed {k}: {back.get(k)} != {v}"
    print(out.relative_to(HERE))
    return out


def lane_camera():
    """A straight lane 2-3 wide and at least 18 long, looked along from one end at eye height:
    the one with the most lanterns along it in the furnished build."""
    from gotic import plan
    from gotic_build import build
    from street_photos import clear, load
    info, occ, top = load(BARE)
    P = plan("gotic256", 14)
    st = P["state"]
    m = build(P, 14, furnish=True)
    lam = {(x, z) for k, x, z in m.furniture.placed if k == "lantern"}
    s = st.street & ~st.square
    best = None
    for axis in (0, 1):
        a = s if axis == 0 else s.T
        for i in range(2, a.shape[0] - 2):
            j = 0
            while j < a.shape[1]:
                k = j
                while k < a.shape[1] and a[i, k] and 2 <= int(a[i - 2:i + 3, k].sum()) <= 3:
                    k += 1
                if k - j >= 18:
                    cells = [(i, t) if axis == 0 else (t, i) for t in range(j, k)]
                    n = sum(1 for c in cells for dd in (-1, 0, 1)
                            if ((c[0] + dd, c[1]) if axis == 1 else (c[0], c[1] + dd)) in lam)
                    (cx, cz), (tx, tz) = cells[1], cells[-1]
                    y = top[cx, cz] + 1.7
                    pos, tgt = (cx + .5, y, cz + .5), (tx + .5, top[tx, tz] + 3, tz + .5)
                    if top[cx, cz] > 0 and clear(occ, pos, tgt, n=min(20, k - j - 2)) and (best is None or n > best[0]):
                        best = (n, pos, tgt)
                j = k + 1
    from photos import look
    n, pos, tgt = best
    yaw, pitch = look(pos, tgt)
    x0, z0 = info["box"]["x0"], info["box"]["z0"]
    print(f"lane camera: {n} lantern cells along it, local {pos}")
    return {"name": "camera 1", "position": {"x": x0 + pos[0], "y": pos[1], "z": z0 + pos[2]},
            "orientation": {"roll": 0.0, "pitch": pitch, "yaw": yaw}, "projectionMode": "PINHOLE", "fov": 70.0,
            "dof": "Infinity", "focalOffset": 2.0}


def occupied(build):
    M = np.load(build / "model.npz")
    names = list(M["names"])
    x0, z0 = (lambda b: (b["x0"], b["z0"]))(json.loads((build / "build.json").read_text())["box"])
    keep = np.array([names[i] not in ("air", "water") for i in M["name"]])
    return {(x + x0, y, z + z0) for x, y, z in M["xyz"][keep].tolist()}


def unblock(cam, occ):
    """If a furniture block now stands where a saved camera was (it was placed on an open
    cell), move the camera forward along its own view line to the first free spot."""
    import math
    p, o = cam["position"], cam["orientation"]
    yaw, pitch = o["yaw"], o["pitch"]
    d = (-math.cos(yaw) * math.cos(-pitch - math.pi / 2), math.sin(-pitch - math.pi / 2), math.sin(yaw) * math.cos(-pitch - math.pi / 2))
    for t in np.arange(0, 6, 0.25):
        q = [p["x"] + d[0] * t, p["y"] + d[1] * t, p["z"] + d[2] * t]
        cells = {tuple(np.floor([q[0] + a, q[1] + b, q[2] + c]).astype(int)) for a in (-.3, .3) for b in (-.3, .3) for c in (-.3, .3)}
        if not cells & occ:
            if t:
                print(f"camera moved {t:.2f} blocks forward (furniture at its old position)")
            return {**cam, "position": dict(zip("xyz", q))}, t > 0
    raise RuntimeError("no free camera position")


def day():
    occ = occupied(FURN)
    for out, scene in SAVED.items():
        cam, chunks, fov = saved(scene)
        cam, moved = unblock(cam, occ)
        shot(out, WFURN, cam, chunks, 32, fov)
        if moved:                     # the bare shot from the moved camera too, so the pair still matches
            shot(out.replace("_furnished", "_bare_moved"), WBARE, cam, chunks, 32, fov)
    cam = lane_camera()          # used by night(); a day render of this deep lane came out near black (grey 15)
    (HERE / "images" / "lane_camera_s14.json").write_text(json.dumps(cam, indent=1))


def night(spp=256):
    cams = {"forum": unblock(saved("gotic256_s14_street_0")[0], occupied(FURN))[0],
            "lane": json.loads((HERE / "images" / "lane_camera_s14.json").read_text())}
    for label, cam in cams.items():
        for tag, world in (("gotic256_s14", WBARE), ("gotic256_s14_furnished", WFURN)):
            shot(f"night_{tag}_{label}", world, cam, near_chunks(cam["position"]), spp, cam["fov"], extra=NIGHT)


def closeups(kinds=None, spp=96):
    """One instance of each prefab, from the open side, at about 6 blocks."""
    from gotic import plan
    from gotic_build import build
    from photos import look
    P = plan("gotic256", 14)
    st = P["state"]
    m = build(P, 14, furnish=True)
    F = m.furniture
    info = json.loads((FURN / "build.json").read_text())
    x0, z0 = info["box"]["x0"], info["box"]["z0"]
    occ = {k for k, (n, _) in m.blocks.items() if n not in ("air", "water")}
    out = HERE / "images" / "furniture_closeups"
    out.mkdir(exist_ok=True)
    size = {"plane": (9, 4.5, 3.5), "palm": (10, 5, 4), "fountain": (7, 3.5, 1), "terrace": (6, 2.5, 1.5),
            "lantern": (5, 1.2, 3), "fanal": (6, 2.5, 3), "paving": (4, 2.0, -0.5)}
    for kind in kinds or ("lantern", "fanal", "plane", "palm", "fountain", "terrace", "bench", "bin", "container",
                          "shopbin", "bollard", "planter"):
        dist, up, look_y = size.get(kind, (4.5, 1.8, 0.5))
        best = None
        for k, x, z in F.placed:
            if k != kind:
                continue
            y = F.hs[x, z] + 1
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1)):
                cx, cz = int(round(x + dx * dist / np.hypot(dx, dz))), int(round(z + dz * dist / np.hypot(dx, dz)))
                if not (0 <= cx < F.net.shape[0] and 0 <= cz < F.net.shape[1]) or not F.walk[cx, cz]:
                    continue
                pos = (cx + .5, F.hs[cx, cz] + 1 + up, cz + .5)
                tgt = (x + .5, y + look_y, z + .5)
                d = np.subtract(tgt, pos)
                ok = all(tuple(np.floor(np.add(pos, d * t)).astype(int)) not in occ for t in np.linspace(0, 0.85, 40))
                score = F.edge[x, z] + 0.1 * F.edge[cx, cz]
                if ok and (best is None or score > best[0]):
                    best = (score, pos, tgt)
        if best is None:
            print("no clear view of", kind)
            continue
        _, pos, tgt = best
        yaw, pitch = look(pos, tgt)
        cam = {"name": "camera 1", "position": {"x": x0 + pos[0], "y": pos[1], "z": z0 + pos[2]},
               "orientation": {"roll": 0.0, "pitch": pitch, "yaw": yaw}, "projectionMode": "PINHOLE", "fov": 60.0,
               "dof": "Infinity", "focalOffset": 2.0}
        png = render(f"furniture_{kind}", WFURN, (0, 0, 0), (1, 0, 0), near_chunks(cam["position"], 2), size=(480, 400),
                     spp=spp, extra={"camera": cam})
        shutil.copy(png, out / f"{kind}.png")
        print(out.relative_to(HERE) / f"{kind}.png")


def v2():
    """Forum day/night from the v1 forum camera, the drone square at night, and the paving-light
    cover test (bare / under carpet / under a slab) at night."""
    cam = json.loads((SCENES / "street_gotic256_s14_furnished_0_forum" / "street_gotic256_s14_furnished_0_forum.json").read_text())["camera"]
    cam, moved = unblock(cam, occupied(FURN))
    assert not moved, "the v1 forum camera is blocked in the new build"
    shot("street_gotic256_s14_furnished_0_forum", WFURN, cam, saved("gotic256_s14_street_0")[1], 32, cam["fov"])
    shot("night_gotic256_s14_furnished_forum", WFURN, cam, near_chunks(cam["position"]), 256, cam["fov"], extra=NIGHT)
    drone = saved("gotic256_s14_street_8")[0]
    shot("night_gotic256_s14_furnished_square", WFURN, drone, near_chunks(drone["position"]), 256, drone["fov"], extra=NIGHT)
    t = json.loads((HERE / "builds" / "paving_light_test" / "test.json").read_text())
    info = json.loads((BARE / "build.json").read_text())
    x0, z0 = info["box"]["x0"], info["box"]["z0"]
    (ax, az), (bx, bz) = t["cells"][0], t["cells"][-1]
    y = t["y"][0]
    pos, tgt = ((ax + bx) / 2 + x0 + .5, y + 3.5, az + z0 + 5.5), ((ax + bx) / 2 + x0 + .5, y + 1, az + z0 + .5)
    from photos import look
    yaw, pitch = look(pos, tgt)
    tc = {"name": "camera 1", "position": dict(zip("xyz", pos)), "orientation": {"roll": 0.0, "pitch": pitch, "yaw": yaw},
          "projectionMode": "PINHOLE", "fov": 60.0, "dof": "Infinity", "focalOffset": 2.0}
    shot("night_paving_light_test", HERE / "worlds" / "paving_light_test", tc, near_chunks(tc["position"], 2), 256, 60,
         size=(800, 500), extra=NIGHT)


PHOTOS = HERE.parent / "style_reference" / "barri_gotic" / "photos"
# (prefab, photo, crop box in the photo's pixels, credit, note)
CAT = [
    ("lantern", "Gothic_Quarter_Barcelona_-_panoramio.jpg", (900, 860, 1920, 1780), "panoramio user, CC BY-SA 3.0",
     "wall lantern on a bracket (lanes)"),
    ("fanal", "058_Fanal_florit_a_la_pla_a_de_Sant_Jaume_vora_el_carrer_del_Bisbe_Bar.jpg", (180, 300, 900, 1440),
     "Enric, CC BY-SA 4.0", "fanal, Pl. de Sant Jaume"),
    ("plane", "Pla_a_Sant_Felip_Neri.jpg", (1180, 0, 1600, 1010), "see sources.csv", "plane tree, Pl. Sant Felip Neri"),
    ("palm", "135_Pla_a_Reial_Barcelona_.jpg", (0, 0, 600, 1430), "Enric, CC BY-SA 4.0", "palm, Pl. Reial"),
    ("fountain", "Pla_a_Sant_Felip_Neri.jpg", (520, 420, 1300, 920), "see sources.csv", "fountain, Pl. Sant Felip Neri"),
    ("terrace", "050529_Barcelona_097.jpg", (1220, 440, 1920, 1000), "Sergi Larripa, CC BY-SA 3.0", "café terrace, Pl. del Pi"),
    ("paving", None, None, "", "no photo: flush paving lights are a\nMinecraft device to light squares\nwithout a field of posts"),
    ("bench", None, None, "", "no ordinary bench in the photo set"),
    ("bin", "050529_Barcelona_097.jpg", (900, 880, 1250, 1280), "Sergi Larripa, CC BY-SA 3.0", "litter bin, Pl. del Pi"),
    ("container", "Contenedores_BCN.jpg", (0, 700, 1600, 1300), "Canaan, CC BY-SA 4.0", "recycling containers (Barcelona, not Gòtic)"),
    ("shopbin", None, None, "", "no photo of shop bins in the set"),
    ("bollard", "050529_Barcelona_097.jpg", (700, 940, 900, 1240), "Sergi Larripa, CC BY-SA 3.0", "bollard, Pl. del Pi"),
    ("planter", "018_Estelada_a_la_pla_a_Reial_Barcelona_.jpg", None, "Enric, CC BY-SA 4.0", "plants (on balconies, Pl. Reial)"),
]


def catalogue():
    import csv
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from PIL import Image
    src = {r["file"].split("/")[-1]: r for r in csv.DictReader(open(PHOTOS.parent / "sources.csv", encoding="utf-8"))}
    fig, axs = plt.subplots(5, 6, figsize=(15, 15), layout="constrained")
    for i, (kind, photo, box, credit, note) in enumerate(CAT):
        a, b = axs[(i // 3), (i % 3) * 2], axs[(i // 3), (i % 3) * 2 + 1]
        if photo:
            im = Image.open(PHOTOS / photo)
            a.imshow(im.crop(box) if box else im)
            r = src.get(photo, {})
            credit = f"{r.get('author', '')[:28]}, {r.get('licence', '')}" if r else credit
            a.set_title(f"{note}\n{credit}", fontsize=7.5)
        else:
            a.text(0.5, 0.5, note, ha="center", va="center", fontsize=9, wrap=True)
            a.set_title("reference photo", fontsize=7.5)
        cl = HERE / "images" / "furniture_closeups" / f"{kind}.png"
        if cl.exists():
            b.imshow(Image.open(cl))
        b.set_title(f"prefab: {kind}\n(Chunky render of seed 14)", fontsize=7.5)
        for ax in (a, b):
            ax.set_xticks([]); ax.set_yticks([])
    for ax in axs.flat[2 * len(CAT):]:
        ax.axis("off")
    fig.suptitle("Barri Gòtic street furniture: reference photo (left, Wikimedia Commons) and Minecraft prefab (right)",
                 fontsize=12)
    out = HERE / "images" / "furniture_catalogue.png"
    fig.savefig(out, dpi=100)
    print(out.relative_to(HERE))


if __name__ == "__main__":
    {"day": day, "night": night, "v2": v2, "closeups": lambda: closeups(sys.argv[2:]), "catalogue": catalogue}[sys.argv[1]]()
