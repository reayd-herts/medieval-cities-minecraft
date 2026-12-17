"""Chunky views of the eight v2 cities (LOG D81-D84): the four angle_photos.py views plus the plaza by day,
the plaza at night and the church from the street; contact sheets; before/after frames of the D81 fixes.

  ../../.venv/bin/python angle_photos_v2.py shoot MAP PROFILE [VIEW ...]   # world worlds/city_<map>_<profile>_s0_v2
  ../../.venv/bin/python angle_photos_v2.py fixes [NAME ...]               # before/after pairs
  ../../.venv/bin/python angle_photos_v2.py calib                          # Chunky sun azimuth convention
  ../../.venv/bin/python angle_photos_v2.py sheets

Cameras (local build coordinates are turned into world ones with the build box):
  aerial_sw, aerial_ne, oblique  the v1 cameras, read back from the saved angle_photos.py scenes, v1 sun (unchanged)
  street      street-level cameras on town street cells in the old core (Roman core, or within 60 of a market
              square; every 3rd cell, >= 35% plot cells within 8), 8 headings, 20 clear blocks, no water or park in the first 24 cells,
              nothing in the 8 cells round the camera at eye height,
              and the angle_photos wide-view test (if the old core has none: anywhere in town,
              every cell); for each, the low warm sun (altitude 0.5-0.75 rad,
              below the v1 0.85; azimuth within 0.8 rad of the camera's back) that lights the largest share of the
              ground and façade points in view (rays marched through the model); the 3 best cameras (30 blocks
              apart) are rendered and the brightest frame kept
  plaza_day   over one corner of the arcade roof (paving + 9, else 16, else 7) with 12 clear blocks, looking down
              the diagonal of the plaza; best low sun
  plaza_night inside one short end just in from the arcade (paving + 3.5), along the square (night_cams),
              furniture_photos.NIGHT (emitters only)
  church      from a street or square cell in front of the west front, paving + 2.7, looking at the rose window: the
              first of 24/20/28/16/12/32/10/8 cells out and 0/+-4/+-8/+-12 to the side with clear lines to the rose
              window and the doorway (else the rose window only), then the same from 2-4 cells out and 30-10 along
              the street (a narrow street in front), then the same raised to paving + 8 or + 14; sight lines
              tested over their full length; best low sun
Chunky: 8 threads, one render at a time (angle_photos.wait_for_chunky). Outputs: images/angles_v2/<city>_<view>.png,
<city>_sheet.png, all_cities_sheet.png, fix_*.png; existing files are never overwritten (delete to retry).
"""
import json
import math
import os
import shutil
import sys
import time
from pathlib import Path

import numpy as np

os.environ["CHUNKY_THREADS"] = "8"
from angle_photos import wait_for_chunky, wide  # noqa: E402
from furniture_photos import NIGHT  # noqa: E402
from photos import HERE, SCENES, look, render  # noqa: E402
from street_photos import DARK, clear, load  # noqa: E402

OUT = HERE / "images" / "angles_v2"
CITIES = [("gotic256", "barcelona"), ("lakes256", "naples"), ("gdmc24_05", "genoa"), ("gdmc24_08", "valencia"),
          ("gdmc24_04", "palma"), ("gdmc23_04", "marseille"), ("gdmc22v_04", "barcelona"), ("gdmc21v_a", "marseille")]
VIEWS = ("aerial_sw", "aerial_ne", "oblique", "street", "plaza_day", "plaza_night", "church")
SUN_ALT, SUN_TURN = 0.5, 0.3          # radians: about 29 degrees up, 17 degrees off the camera's back
SUN_ALTS, SUN_TURNS = (0.5, 0.65, 0.75), (0.0, 0.4, -0.4, 0.8, -0.8)   # best_sun(): all below the v1 sun (0.85)
TOWN, CORE_R = 0.35, 60               # street cameras: share of plot cells within 8 cells; market-core radius
SUN_SIGN, SUN_BACK = -1, 0.0          # azimuth behind the camera = SUN_SIGN * yaw + SUN_BACK (calib())
SPP = {"plaza_night": 96, "plaza_day": 48, "church": 48}


def low_sun(pos, target, alt=SUN_ALT, turn=SUN_TURN):
    """Scene fields for a low, warm sun behind the camera (azimuth convention checked with calib())."""
    yaw, _ = look(pos, target)
    return {"sun": {"altitude": alt, "azimuth": SUN_SIGN * yaw + SUN_BACK + turn, "intensity": 1.5,
                    "color": {"red": 1.0, "green": 0.84, "blue": 0.62}, "drawTexture": True}}


def best_sun(occ, top, pos, target, box):
    """The low warm sun (altitude SUN_ALTS, azimuth within SUN_TURNS of the camera's back) that lights the
    largest share of the points in view; returns (scene fields, share)."""
    wc = world_cam(box, pos, target, 70)
    best = None
    for alt in SUN_ALTS:
        for turn in SUN_TURNS:
            e = low_sun(wc[1], wc[2], alt, turn)
            sc = sunlit(occ, top, pos, target, e)
            if best is None or sc > best[1] + 1e-9:
                best = (e, sc)
    return best


def street_cams(st, occ, top, h, n=400, core_only=True):
    """Street-level cameras on street cells (every 3rd cell) in the old core (inside the Roman core, or within
    CORE_R of a market square), eye 1.7 above the paving, looking along one of 8 directions at a point 24
    blocks on and 3 up, with 20 clear blocks, no water in the first 24 cells of the view and the angle_photos
    wide-view test: (pos, target) in local coordinates."""
    out = []
    W, D = top.shape
    x0, z0, cw, cd = st.core
    core = np.zeros(top.shape, dtype=bool)
    if not core_only:
        core[:] = True
    elif st.walled.any():
        core[max(x0, 0):x0 + cw, max(z0, 0):z0 + cd] = True
    else:
        gx, gz = np.mgrid[:W, :D]
        core = np.hypot(gx - st.forum[0], gz - st.forum[1]) <= CORE_R
    for x, z in np.argwhere(st.street & (top >= 0) & core):
        if core_only and (x % 3 or z % 3):         # fall-back: every cell
            continue
        y = top[x, z] + 1.7
        box = st.plots[max(x - 8, 0):x + 9, max(z - 8, 0):z + 9] > 0
        if y - h[x, z] > 6 or box.mean() < TOWN:          # a town street, not a lane through the fields
            continue
        for a in range(8):
            dx, dz = math.cos(a * math.pi / 4), math.sin(a * math.pi / 4)
            p, t = (x + .5, y, z + .5), (x + .5 + 24 * dx, y + 3, z + .5 + 24 * dz)
            if not (0 <= t[0] < W and 0 <= t[2] < D):
                continue
            wet = any(st.L["water"][int(x + .5 + k * dx), int(z + .5 + k * dz)] or st.park[int(x + .5 + k * dx), int(z + .5 + k * dz)]
                      for k in range(24))               # no water and no park in the first 24 cells
            near_free = all((x + a, int(y) + k, z + c) not in occ for a in (-1, 0, 1) for c in (-1, 0, 1) for k in (0, 1))
            if not wet and near_free and clear(occ, p, t) and wide(occ, p, t):      # nothing at arm's length
                out.append((p, t))
    rng = np.random.default_rng(0)
    return [out[i] for i in rng.permutation(len(out))[:n]]


def sun_dir(extra):
    s = extra["sun"]
    a, b = s["azimuth"], s["altitude"]
    return np.array([math.cos(a) * math.cos(b), math.sin(b), math.sin(a) * math.cos(b)])


def sunlit(occ, top, pos, target, extra, n=24):
    """Share of the points in view (ground and façade, every 2 blocks along the view axis and 3 either side)
    from which a ray towards the sun leaves the model unblocked within 80 blocks."""
    s = sun_dir(extra)
    d = np.subtract(target, pos, dtype=float)
    d[1] = 0
    d /= np.linalg.norm(d)
    side = np.array([-d[2], 0, d[0]])
    pts = []
    for t in range(4, n, 2):
        for o in (-3, 0, 3):
            x, z = pos[0] + d[0] * t + side[0] * o, pos[2] + d[2] * t + side[2] * o
            if 0 <= x < top.shape[0] and 0 <= z < top.shape[1] and top[int(x), int(z)] >= 0:
                for up in (1.2, 5):
                    pts.append((x, top[int(x), int(z)] + up, z))
    if not pts:
        return 0.0
    lit = 0
    for p in pts:
        ok = True
        for k in np.arange(1, 80, 0.7):
            q = np.floor(np.add(p, s * k)).astype(int)
            if (q[0], q[1], q[2]) in occ:
                ok = False
                break
        lit += ok
    return lit / len(pts)


def v1_camera(city, view, v2=False):
    """The camera of the v1 frame images/angles/<city>_<view>.png (v2: of images/angles_v2/...), read back from
    its Chunky scene."""
    want = ((OUT if v2 else HERE / "images" / "angles") / f"{city}_{view}.png").read_bytes()
    for d in sorted(SCENES.glob(f"angles_{'v2_' if v2 else ''}{city}_{view}_*")):
        snaps = sorted((d / "snapshots").glob("*.png"))
        if snaps and snaps[-1].read_bytes() == want:
            return json.loads((d / f"{d.name}.json").read_text())["camera"]
    return None


def world_cam(box, pos, target, fov):
    p = (box["x0"] + pos[0], pos[1], box["z0"] + pos[2])
    t = (box["x0"] + target[0], target[1], box["z0"] + target[2])
    yaw, pitch = look(p, t)
    return {"name": "camera 1", "position": dict(zip("xyz", p)), "orientation": {"roll": 0.0, "pitch": pitch, "yaw": yaw},
            "projectionMode": "PINHOLE", "fov": fov, "dof": "Infinity", "focalOffset": 2.0}, p, t


def grey(png):
    from PIL import Image
    return float(np.asarray(Image.open(png).convert("L"), dtype=float).mean())


def frame(name, world, camera, chunks, spp, extra=None, out=None):
    """Render one frame (waiting for any other Chunky run) and copy it to out; returns (png, grey, seconds)."""
    wait_for_chunky()
    t = time.time()
    png = render(name, world, (0, 0, 0), (1, 0, 0), chunks, spp=spp, fov=camera["fov"],
                 extra={"camera": camera, **(extra or {})})
    g = grey(png)
    if out is not None:
        shutil.copy(png, out)
    print(f"{name}: grey {g:.0f}, {time.time() - t:.0f} s", flush=True)
    return png, g, time.time() - t


def plan_v2(name, prof):
    from city import plan, profile
    from landmarks import landmarks
    return landmarks(plan(name, 0, profile(prof)), 0, fix=True)


def plaza_cams(info, hs, occ):
    """Over one corner of the arcade roof (paving + 9, above its railing), looking down the diagonal at the
    far corner, so the arcade, palms, Gaudí lamps and fountain are all in view; the first corner with a
    clear line of 20 blocks."""
    x0, z0, sx, sz = info["plaza_rect"]
    y = float(np.nanmedian(hs[x0:x0 + sx, z0:z0 + sz]))
    out = []
    for up in (9, 16, 7):             # over the arcade roof, above the palm crowns, under them
        for ax, az in ((0, 0), (1, 1), (1, 0), (0, 1)):
            px, pz = (x0 + sx - 1.5, x0 + 1.5)[ax == 0], (z0 + sz - 1.5, z0 + 1.5)[az == 0]
            tx, tz = (x0 + 4, x0 + sx - 4)[ax == 0], (z0 + 4, z0 + sz - 4)[az == 0]
            p, t = (px, y + up, pz), (tx, y + 1, tz)
            if clear(occ, p, t, 12):
                out.append((p, t))
    return out


def night_cams(info, hs, occ):
    """Plaza at night: inside one short end, just in from the arcade (paving + 3.5), beside the long axis,
    looking along the square at the far arcade, so the arcade lanterns, Gaudí lamps and bed lanterns are in view;
    the first end with 12 clear blocks."""
    x0, z0, sx, sz = info["plaza_rect"]
    y = float(np.nanmedian(hs[x0:x0 + sx, z0:z0 + sz]))
    cx, cz = x0 + sx / 2, z0 + sz / 2
    out = []
    for s_ in (1, -1):
        for side in (2, -2, 1, -1):
            if sz >= sx:
                p, t = (cx + side, y + 3.5, cz - s_ * (sz / 2 - 3.5)), (cx, y + 3, cz + s_ * (sz / 2 - 2))
            else:
                p, t = (cx - s_ * (sx / 2 - 3.5), y + 3.5, cz + side), (cx + s_ * (sx / 2 - 2), y + 3, cz)
            if clear(occ, p, t, 12):
                out.append((p, t))
    return out


def church_cams(info, occ, top, hs, net):
    (fx, fz), d, p = info["sites"]["church"]["front"], info["sites"]["church"]["axis"], info["sites"]["church"]["tower_side"]
    y0 = info["church"]["floor_y"]
    look = (fx + d[0] * 2 + .5, y0 + 16, fz + d[1] * 2 + .5)      # where the camera points (the rose window)
    tgt = (fx - d[0] * .7 + .5, y0 + 16, fz - d[1] * .7 + .5)    # sight-line ends, just in front of the façade
    out, fallback, raised = [], [], []
    near = [(back, off) for back in (3, 2, 4) for a in range(30, 9, -2) for off in (a, -a)]   # along a narrow street, far first
    door = (fx - d[0] * .7 + .5, y0 + 2.5, fz - d[1] * .7 + .5)
    for up in (2.7, 8, 14):           # eye height; then raised over the street (first-floor and third-floor level)
        for back, off in [(b_, o) for b_ in (24, 20, 28, 16, 12, 32, 10, 8) for o in (0, 4, -4, 8, -8, 12, -12)] + near:
            x, z = fx - d[0] * back + p[0] * off, fz - d[1] * back + p[1] * off
            if not (0 <= x < top.shape[0] and 0 <= z < top.shape[1]) or not net[x, z]:
                continue
            pos = (x + .5, hs[x, z] + up, z + .5)
            if any((x, int(pos[1]) + k, z) in occ for k in (-1, 0, 1)) or not clear(occ, pos, tgt, math.dist(pos, tgt) - .5):
                continue
            ok_door = clear(occ, pos, door, math.dist(pos, door) - .5)   # a clear view of the doorway (no lamp post in it)
            (raised if up > 3 else out if ok_door else fallback).append((back >= 8, pos, look))
    # eye height: far views first (doorway clear, then rose window only), then the close views along a narrow
    # street; last, the raised views
    return [(p_, t_) for far in (True, False) for lst in (out, fallback) for f, p_, t_ in lst if f == far] + \
        [(p_, t_) for far in (True, False) for f, p_, t_ in raised if f == far]


def shoot(name, prof, views=VIEWS, spp=28):
    city = f"{name}_{prof}_s0"
    tag = f"city_{city}_v2"
    build, world = HERE / "builds" / tag, HERE / "worlds" / tag
    info, occ, top = load(build)
    hs = np.load(build / "hs.npy")
    box = info["box"]
    W, D = top.shape
    m = 8
    chunks = [[cx, cz] for cx in range(box["x0"] // 16 - m, (box["x0"] + W) // 16 + m + 1)
              for cz in range(box["z0"] // 16 - m, (box["z0"] + D) // 16 + m + 1)]
    OUT.mkdir(parents=True, exist_ok=True)
    log = []
    for view in views:
        out = OUT / f"{city}_{view}.png"
        if out.exists():
            continue
        if view in ("aerial_sw", "aerial_ne", "oblique"):
            c = v1_camera(city, view)
            _, g, s = frame(f"angles_v2_{city}_{view}", world, c, chunks, spp, out=out)
            log.append((view, "v1 camera", round(g), round(s)))
        elif view == "street":
            P = plan_v2(name, prof)
            st = P["state"]
            ranked = []
            cams = street_cams(st, occ, top, st.L["h"]) or street_cams(st, occ, top, st.L["h"], core_only=False)
            for p, t in cams:
                e, sc = best_sun(occ, top, p, t, box)
                ranked.append((sc, p, t, e))
            ranked.sort(key=lambda r: -r[0])
            jobs, picked = [], []
            for sc, p, t, e in ranked:          # the 3 best, at least 30 blocks apart
                if all(math.dist(p, q) >= 30 for q in picked):
                    picked.append(p)
                    jobs.append((round(sc, 2), world_cam(box, p, t, 70)[0], e))
                if len(jobs) == 3:
                    break
            got = []
            for k, (sc, c, e) in enumerate(jobs):
                pos = tuple(c["position"][a] for a in "xyz")
                png, g, s = frame(f"angles_v2_{city}_street_{k}", world, c, chunks, spp, e)
                log.append(("street", k, sc, round(g), round(s), pos, e["sun"]))
                if g >= DARK:
                    got.append((g, k, png))
            if got:
                g, k, png = max(got)
                shutil.copy(png, out)
                print(f"{city} street: kept camera {k}", flush=True)
        elif view in ("plaza_day", "plaza_night"):
            cams = night_cams(info, hs, occ) if view == "plaza_night" else plaza_cams(info, hs, occ)
            if not cams:
                print(f"{city} {view}: no clear plaza camera", flush=True)
                continue
            p, t = cams[0]
            c, wp, wt = world_cam(box, p, t, 70.0)
            extra = NIGHT if view == "plaza_night" else best_sun(occ, top, p, t, box)[0]
            _, g, s = frame(f"angles_v2_{city}_{view}", world, c, near(c), SPP[view], extra, out=out)
            log.append((view, round(g), round(s), wp))
        elif view == "church":
            net = np.load(build / "street.npy") | np.load(build / "square.npy")
            cams = church_cams(info, occ, top, hs, net)
            for k, (p, t) in enumerate(cams[:3]):
                c, wp, wt = world_cam(box, p, t, 75.0)
                png, g, s = frame(f"angles_v2_{city}_church_{k}", world, c, near(c), SPP[view],
                                  best_sun(occ, top, p, t, box)[0])
                log.append(("church", k, round(g), round(s), wp))
                if g >= DARK:
                    shutil.copy(png, out)
                    break
            else:
                print(f"{city} church: no usable frame ({len(cams)} clear cameras)", flush=True)
    f = OUT / f"{city}_log.json"
    old = json.loads(f.read_text()) if f.exists() else []
    f.write_text(json.dumps(old + log, default=float))


def near(c, r=6):
    cx, cz = int(c["position"]["x"]) // 16, int(c["position"]["z"]) // 16
    return [[a, b] for a in range(cx - r, cx + r + 1) for b in range(cz - r, cz + r + 1)]


def calib():
    """Chunky's sun azimuth: render the v1 street camera of gotic256 (a square, open to the sky) with the sun at
    azimuth yaw, yaw + pi, -yaw and -yaw + pi, small and fast. The brightest frame has the sun behind the camera."""
    city = "gotic256_barcelona_s0"
    world = HERE / "worlds" / f"city_{city}_v2"
    c = v1_camera(city, "street")
    yaw = c["orientation"]["yaw"]
    for k, az in enumerate((yaw, yaw + math.pi, -yaw, -yaw + math.pi)):
        wait_for_chunky()
        png = render(f"v2_calib_{k}", world, (0, 0, 0), (1, 0, 0), near(c, 4), size=(320, 200), spp=8, fov=c["fov"],
                     extra={"camera": c, "sun": {"altitude": SUN_ALT, "azimuth": az, "intensity": 1.5,
                                                  "color": {"red": 1, "green": 0.84, "blue": 0.62}, "drawTexture": True}})
        print(f"azimuth = {('yaw', 'yaw + pi', '-yaw', '-yaw + pi')[k]}: grey {grey(png):.1f}  ({png})")


def fixes(names=None):
    """Before/after frames of the D81 fixes. Plaza and portal: seed 14 (the v2 frames images/v2_plaza_{day,night}.png
    and v2_church_street.png are the 'before'), rebuilt with fix=True (builds/city_gotic256_barcelona_s14_v2, same
    plan as gotic.plan seed 14) and rendered from the same cameras, spp and sun. Sun: the v1 street cameras of
    gotic256 and lakes256 (Roman cores) on the v2 worlds, v1 sun (before) and the low warm sun (after)."""
    import photos_v2
    v = photos_v2.views()
    world = HERE / "worlds" / "city_gotic256_barcelona_s14_v2"
    jobs = [(f"fix_s14_{k[3:]}_after_v2", world, v[k][0], 256 if v[k][1] else 64, NIGHT if v[k][1] else None)
            for k in ("v2_plaza_day", "v2_plaza_night", "v2_church_street")]
    for city in ("gotic256_barcelona_s0", "lakes256_naples_s0"):
        c = v1_camera(city, "street")
        pos = tuple(c["position"][a] for a in "xyz")
        yaw = c["orientation"]["yaw"]
        tgt = (pos[0] - math.cos(yaw), pos[1], pos[2] + math.sin(yaw))
        w = HERE / "worlds" / f"city_{city}_v2"
        jobs += [(f"fix_sun_{city}_street_before_v2", w, c, 28, None),
                 (f"fix_sun_{city}_street_after_v2", w, c, 28, low_sun(pos, tgt))]
        c2 = v1_camera(city, "street", v2=True)          # the chosen v2 street camera with the v1 sun
        if c2:
            jobs.append((f"fix_sun_{city}_street_v2cam_v1sun_v2", w, c2, 28, None))
    OUT.mkdir(parents=True, exist_ok=True)
    for name, w, c, spp, extra in jobs:
        out = OUT / f"{name}.png"
        if (names and name not in names) or out.exists():
            continue
        frame(name, w, c, near(c), spp, extra, out=out)


def sheets():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    titles = {"aerial_sw": "aerial SW", "aerial_ne": "aerial NE", "oblique": "low oblique", "street": "street (low sun)",
              "plaza_day": "plaza by day", "plaza_night": "plaza at night", "church": "church from the street"}
    cities = [f"{a}_{b}_s0" for a, b in CITIES if any((OUT / f"{a}_{b}_s0_{v}.png").exists() for v in VIEWS)]
    for c in cities:
        fig, axes = plt.subplots(2, 4, figsize=(20, 7.2))
        for ax, v in zip(axes.ravel(), VIEWS + ("info",)):
            ax.axis("off")
            f = OUT / f"{c}_{v}.png"
            if f.exists():
                ax.imshow(plt.imread(f))
                ax.set_title(titles[v], fontsize=13, loc="left")
            elif v == "info":
                ax.text(0, 0.95, placements(c), fontsize=10.5, va="top", family="monospace", wrap=True)
        fig.suptitle(c.replace("_", " / ", 2) + " (v2)", fontsize=16, x=0.01, ha="left")
        fig.subplots_adjust(left=0, right=1, bottom=0, top=0.91, wspace=0.01, hspace=0.12)
        fig.savefig(OUT / f"{c}_sheet.png", dpi=80)
        plt.close(fig)
    fig, axes = plt.subplots(len(cities), len(VIEWS), figsize=(24, 2.45 * len(cities)))
    for row, c in zip(np.atleast_2d(axes), cities):
        for ax, v in zip(row, VIEWS):
            ax.axis("off")
            f = OUT / f"{c}_{v}.png"
            if f.exists():
                ax.imshow(plt.imread(f))
            if c == cities[0]:
                ax.set_title(titles[v], fontsize=12, pad=16)
        row[0].text(0, 1.02, c, fontsize=11, weight="bold", transform=row[0].transAxes, va="bottom")
    fig.subplots_adjust(left=0, right=1, bottom=0, top=0.95, wspace=0.01, hspace=0.18)
    fig.suptitle("Eight cities, v2 (plaza, church, parks, 1.20 lamps): four views plus plaza by day and night and church",
                 fontsize=15, y=0.995)
    fig.savefig(OUT / "all_cities_sheet.png", dpi=70)
    plt.close(fig)
    print(f"{len(cities)} city sheets and all_cities_sheet.png in {OUT.relative_to(HERE)}")
    rows = [("plaza by day, seed 14 (palms)", HERE / "images" / "v2_plaza_day.png", OUT / "fix_s14_plaza_day_after_v2.png"),
            ("plaza at night, seed 14 (palms, lamps)", HERE / "images" / "v2_plaza_night.png",
             OUT / "fix_s14_plaza_night_after_v2.png"),
            ("church portal, seed 14", HERE / "images" / "v2_church_street.png", OUT / "fix_s14_church_street_after_v2.png")]
    # the v1 street camera of lakes256 stands inside a v2 park prefab (a black frame), so only gotic256 shows it
    rows.append(("street, gotic256, v1 camera; v1 sun / low sun alone", OUT / "fix_sun_gotic256_barcelona_s0_street_before_v2.png",
                 OUT / "fix_sun_gotic256_barcelona_s0_street_after_v2.png"))
    for c in ("gotic256_barcelona_s0", "lakes256_naples_s0"):
        rows.append((f"street, {c.split('_')[0]}, chosen camera; v1 sun / chosen low warm sun",
                     OUT / f"fix_sun_{c}_street_v2cam_v1sun_v2.png", OUT / f"{c}_street.png"))
    rows = [r for r in rows if r[1].exists() and r[2].exists()]
    if rows:
        fig, axes = plt.subplots(len(rows), 2, figsize=(14, 4.5 * len(rows)))
        for (t, b, a), row in zip(rows, np.atleast_2d(axes)):
            for ax, f, w in zip(row, (b, a), ("before", "after")):
                ax.imshow(plt.imread(f))
                ax.axis("off")
                ax.set_title(f"{w}: {t}", fontsize=9, loc="left")
        fig.subplots_adjust(left=0, right=1, bottom=0, top=0.97, wspace=0.01, hspace=0.12)
        fig.suptitle("LOG D82 fixes: same camera before (left) and after (right)", fontsize=13, y=0.995)
        fig.savefig(OUT / "fixes_before_after_v2.png", dpi=70)
        plt.close(fig)
        print("fixes_before_after_v2.png")


def placements(city):
    I = json.loads((HERE / "builds" / f"city_{city}_v2" / "build.json").read_text())
    s = I["sites"]
    pl, ch = s["plaza"], s["church"]
    t = [f"plaza  {pl['rect'][2]}x{pl['rect'][3]} at {pl['rect'][:2]}",
         f"       {pl['forum_distance']} from the forum" + ("; rule relaxed:" if pl.get("tier") else "; rule as stated"),
         *([f"       {pl['relaxed']}"] if pl.get("tier") else []),
         f"church front {ch['front']}, faces a {ch['faces']}", f"       lanes {ch['lane']}, {ch['forum_distance']} from the forum"
         + ("; relaxed:" if ch.get("tier") else "; rule as stated"),
         *([f"       {ch['relaxed']}"] if ch.get("tier") else []),
         f"parks  {len(s['parks'])}",
         f"light  {I['light']['lit']}/{I['light']['walkable']} walkable cells >= {I['light']['target']}"]
    import textwrap
    return "\n".join(textwrap.fill(x, 46, subsequent_indent="       ") for x in t)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["shoot"]:
        shoot(a[1], a[2], tuple(a[3:]) or VIEWS)
    elif a[:1] == ["fixes"]:
        fixes(a[1:])
    elif a == ["calib"]:
        calib()
    elif a == ["sheets"]:
        sheets()
    else:
        sys.exit(__doc__)
