"""MSCAI-33: textured screenshots of a 2x build in headless Chromium, for the student to look at.

    python3 tools/shots.py barcelona m1024_06       # needs the export, the local texture atlas and a server on :8000

Views come from the build's index entry (data/index.json "poi"): the whole city, the cathedral from the front (portal
and rose) and from the side, the temple, the forum's porticoes, the parish churches, a domus courtyard from above, a
Roman street and a medieval street of the old town at eye level (1.75 m), and a gate from outside showing the old town
inside the wall against the later town outside. Each view draws only a window of the map (&win=). The pictures, a
shots.json list (read by gallery.html) and an index.html go to tools/viewer/textures/shots/, which is git-ignored: the
textures are Mojang's and are never committed. Open http://localhost:8000/tools/viewer/textures/shots/index.html.
"""

import html
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import export_viewer  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "tools" / "viewer" / "textures" / "shots"
CHROME = (Path.home() / ".cache/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-linux64"
          / "chrome-headless-shell")
URL = "http://localhost:8000/tools/viewer/index.html"


def window(box, W, D, m=70):
    x0, x1, z0, z1 = box
    m = max(m, x1 - x0, z1 - z0)
    a, b = max(0, int(x0 - m)), max(0, int(z0 - m))
    return [a, b, min(W, int(x1 + m)) - a, min(D, int(z1 + m)) - b]


def streets(meta, a, q):
    """From the export's stages: street paving (Roman and medieval streets) per column, its height, and which street
    columns are open (no block but street furniture from just over the paving to 4 m up), and the top block height."""
    W, D = meta["W"], meta["D"]
    starts = [s["start"] for s in meta["stages"]]
    stage = np.searchsorted(starts, np.arange(meta["n"]), "right") - 1
    x, z, y = a["x"].astype(int), a["z"].astype(int), a["y"].astype(int)
    pave = np.full((W, D), -1)
    sel = (stage == 1) | (stage == 4)
    np.maximum.at(pave, (x[sel], z[sel]), y[sel])
    top = np.full((W, D), -1)
    np.maximum.at(top, (x, z), y)
    py = pave[x, z]
    hit = (py >= 0) & (y > py) & (y <= py + 4 * q) & (stage != 11)
    blocked = np.zeros((W, D), dtype=bool)
    blocked[x[hit], z[hit]] = True
    return pave, (pave >= 0) & ~blocked, top, stage


def later_street(meta, a, p, q, S):
    """MSCAI-34: an eye-level camera along a straight open street of the later town (medieval street paving), at least
    25 to 125 m outside the Roman wall, with house fronts on both sides; [x, y, z, tx, ty, tz]
    or None. (The build's own eye_views pick could run along the outside of the wall.)"""
    pave, open_, top, stage = S
    W, D = pave.shape
    x0, z0, cw, cd = p["core"]
    run, m, r = 40 * q, 25 * q, 125 * q
    best = None
    for x in range(max(0, x0 - r), min(W, x0 + cw + r), 3):
        for z in range(max(0, z0 - r), min(D, z0 + cd + r), 3):
            if not open_[x, z] or (x0 - m < x < x0 + cw + m and z0 - m < z < z0 + cd + m):
                continue
            for dx, dz in ((1, 0), (0, 1), (-1, 0), (0, -1)):
                ex, ez = x + dx * run, z + dz * run
                if not (0 <= ex < W and 0 <= ez < D) or (x0 - m < ex < x0 + cw + m and z0 - m < ez < z0 + cd + m):
                    continue
                line = [(x + dx * i, z + dz * i) for i in range(0, run + 1, 2)]
                if not all(open_[c] for c in line):
                    continue
                score = 0
                for cx, cz in line:                    # house fronts on both sides within 8 m
                    sides = 0
                    for sgn in (1, -1):
                        for k in range(1, 8 * q):
                            sx, sz = cx + sgn * dz * k, cz + sgn * dx * k
                            if not (0 <= sx < W and 0 <= sz < D):
                                break
                            if pave[sx, sz] < 0:
                                sides += top[sx, sz] >= pave[cx, cz] + 8 * q
                                break
                    score += sides == 2
                if score > len(line) // 2 and (best is None or score > best[0]):
                    best = (score, x, z, ex, ez)
    if not best:
        return None
    _, x, z, ex, ez = best
    y = round(float(pave[x, z]) + 1 + 1.75 * q, 1)
    return [int(x), y, int(z), int(ex), y, int(ez)]


def views(e, meta, a):
    W, D, yo = meta["W"], meta["D"], meta.get("y_offset", 0)

    def h(x, z):
        return int(a["h"][min(W - 1, max(0, int(x))) * D + min(D - 1, max(0, int(z)))])
    p, out = e["poi"], []
    out.append(("city", "the whole city", {}))
    nc = 0
    for L in p["landmarks"]:
        k = L["kind"]
        if k == "church":
            nc += 1
            out.append((f"church{nc}", f"parish church {nc}", {"go": f"church{nc}"}))
            continue
        out.append((k, {"cathedral": "the cathedral from the front: portal, rose window, turrets", "temple":
                        "the Temple of Augustus", "palace": "the palace"}.get(k, k), {"go": k}))
        if k == "cathedral":                     # and from the side: buttresses, windows, towers
            x0, x1, z0, z1 = L["box"]
            f = L.get("front", [0, -1])
            side = (-f[1], f[0])
            cx, cz, s = (x0 + x1) / 2, (z0 + z1) / 2, max(x1 - x0, z1 - z0)
            g = h(cx, cz)
            R = 0.8 * s + 30
            cam = [cx + side[0] * R + f[0] * 0.25 * R, g + 0.35 * R, cz + side[1] * R + f[1] * 0.25 * R,
                   cx, g + 25, cz]
            out.append(("cathedral_side", "the cathedral from the side: aisles, buttresses, clerestory, bell towers",
                        {"win": window(L["box"], W, D), "cam": [round(v) for v in cam]}))
    out.append(("forum", "the forum and its porticoes", {"go": "forum"}))
    if "domus" in p:
        x0, x1, z0, z1 = p["domus"]
        cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
        g = h(cx, cz)
        out.append(("domus", "a domus: rooms round an atrium with columns, red tile roofs, blank street walls",
                    {"win": window(p["domus"], W, D, 50),
                     "cam": [round(cx - 14), g + 70, round(cz - 20), round(cx), g + 2, round(cz)]}))
    q = e.get("bpm", 1)
    S = streets(meta, a, q)
    ls = later_street(meta, a, p, q, S)
    if ls:
        p = dict(p, later_street=[ls[0], ls[1] + yo, ls[2], ls[3], ls[4] + yo, ls[5]])   # world heights, as eye_views
    for key, cap in (("roman_street", "a Roman street at eye level: insulae with tabernae, domus walls"),
                     ("old_street", "a medieval street of the old town at eye level"),
                     ("later_street", "a street of the later town outside the Roman wall at eye level")):
        if key in p:
            c = list(p[key])
            c[1] -= yo
            c[4] -= yo
            box = [min(c[0], c[3]), max(c[0], c[3]), min(c[2], c[5]), max(c[2], c[5])]
            out.append((key, cap, {"win": window(box, W, D, 60), "cam": [round(v, 1) for v in c]}))
    # a gate from the road outside, looking in through the arch (gate cells lie just outside the wall, dirs point
    # out): up to 18 m out on open road (no house or arch over it), eye height 2 m; the gate with the longest open road
    pave, open_ = S[0], S[1]
    best = None
    for (gx, gz), (dx, dz) in zip(p["gates"], p["gate_dirs"]):
        d = 3 * q
        while d < 18 * q and 0 <= gx + dx * (d + 1) < W and 0 <= gz + dz * (d + 1) < D and open_[gx + dx * (d + 1),
                                                                                                gz + dz * (d + 1)]:
            d += 1
        if d < 8 * q:
            continue
        cx, cz = gx + dx * d, gz + dz * d
        g = pave[gx + dx * 3 * q, gz + dz * 3 * q] + 1
        cam = [int(v) for v in (cx, pave[cx, cz] + 1 + 2 * q, cz, gx - dx * 25 * q, g + 2 * q, gz - dz * 25 * q)]
        if best is None or d > best[0]:
            best = (d, cam)
    if best:
        cam = best[1]
        box = [min(cam[0], cam[3]), max(cam[0], cam[3]), min(cam[2], cam[5]), max(cam[2], cam[5])]
        out.append(("gate", "a gate of the Roman wall from the road outside, looking in through the arch",
                    {"win": window(box, W, D, 60), "cam": [round(v) for v in cam]}))
    aq = e.get("aqueduct_info") or {}
    if aq.get("view"):                           # MSCAI-36: the arcade square on, from the ground
        c = list(aq["view"])
        c[1] -= yo
        c[4] -= yo
        x0, x1, z0, z1 = aq["view_box"]                # the run and its clear strip only: the camera stands outside
        m = 3 * q                                      # the arcade is 2.5 m either side of its line; houses 6 m off
        win = [max(0, x0 - m), max(0, z0 - m), min(W, x1 + m) - max(0, x0 - m), min(D, z1 + m) - max(0, z0 - m)]
        out.append(("aqueduct", "the aqueduct's arcade from the ground, square on", {"win": win, "cam": c}))
    # MSCAI-36: the open strip along the Roman wall, west side between the gates. Inside: eye level along the via
    # sagularis (the first paved column from the wall). Outside: 28 m out from the wall's inner face (on the open
    # strip, about 20 m beyond the wall), 3 m up, looking back along the wall, so the wall, the strip and the first
    # houses beyond it are in view
    x0, z0, cw, cd = p["core"]
    za, zb = z0 + cd // 8, z0 + 3 * cd // 8
    x = next((x for x in range(x0, x0 + 30 * q) if pave[x, za] >= 0), None)
    if x is not None:
        x += 2 * q
        y = int(pave[x, za]) + 1 + int(1.75 * q)
        out.append(("wall_inside", "the street along the inside of the Roman wall (via sagularis), eye level",
                    {"win": window([x, x + 1, za, zb], W, D, 60), "cam": [x, y, za, x, y, zb]}))
    top = S[2]                      # along the open strip outside the wall, 5 m up, 8 m out from the towers' foot,
    best = None                     # looking along the wall: the wall on one side, the strip, the first houses on the
    for side in range(4):           # other; the side with the clearest line of sight
        def at(u, v, side=side):    # u: cells out from the inner face, v: share along the side
            if side == 0:
                return int(x0 - u), int(z0 + v * cd)
            if side == 1:
                return int(x0 + cw + u), int(z0 + v * cd)
            if side == 2:
                return int(x0 + v * cw), int(z0 - u)
            return int(x0 + v * cw), int(z0 + cd + u)
        c0 = at(0, 0.15)
        if not (0 <= c0[0] < W and 0 <= c0[1] < D):
            continue
        u = next((u for u in range(q, 30 * q) if 0 <= at(u, 0.15)[0] < W and 0 <= at(u, 0.15)[1] < D
                  and top[at(u, 0.15)] <= h(*at(u, 0.15)) + q), None)       # first column clear of wall and towers
        if u is None:
            continue
        cam_xz, tgt_xz = at(u + 8 * q, 0.15), at(u + 3 * q, 0.45)
        if not all(0 <= c < n for c, n in zip(cam_xz + tgt_xz, (W, D, W, D))):
            continue
        y = max(int(top[cam_xz]), h(*cam_xz)) + 1 + 5 * q
        line = [at(u + (8 - 5 * k / 20) * q, 0.15 + 0.3 * k / 20) for k in range(1, 20)]
        block = sum(int(top[c]) >= y for c in line)
        if best is None or block < best[0]:
            best = (block, [cam_xz[0], y, cam_xz[1], tgt_xz[0], h(*tgt_xz) + 3 * q, tgt_xz[1]])
    if best:
        cam = best[1]
        box = [min(cam[0], cam[3]), max(cam[0], cam[3]), min(cam[2], cam[5]), max(cam[2], cam[5])]
        out.append(("wall_outside", "along the open strip outside the Roman wall, 5 m up: the wall, the strip, the "
                    "first houses", {"win": window(box, W, D, 60), "cam": cam}))
    return out


def shoot(name, params, out):
    q = "&".join([f"data={name}", "t=1", "play=0"] + [f"{k}={','.join(map(str, v)) if isinstance(v, list) else v}"
                                                       for k, v in params.items()])
    try:
        subprocess.run([str(CHROME), "--headless", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                        "--virtual-time-budget=120000", "--hide-scrollbars", "--window-size=1600,1000",
                        f"--screenshot={out}", f"{URL}?{q}"], capture_output=True, timeout=900)
    except subprocess.TimeoutExpired:            # a slow software-WebGL render: leave this view out, go on
        print("timed out:", out, flush=True)
        return None
    return q


def main(city, mp):
    e = next(x for x in json.loads((export_viewer.OUT / "index.json").read_text())
             if x["city"] == city and x["map"] == mp and x.get("label"))
    name = f"{city}_{mp}_s0"
    meta, a = export_viewer.load(export_viewer.OUT / f"{name}.json")
    SHOTS.mkdir(parents=True, exist_ok=True)
    lst = SHOTS / "shots.json"
    mine = []
    for f in SHOTS.glob(f"{city}_{mp}_*.png"):          # views of an earlier version of this build
        f.unlink()
    for key, cap, params in views(e, meta, a):
        f = f"{city}_{mp}_{key}.png"
        q = shoot(name, params, SHOTS / f)
        if q is None:
            continue
        mine.append({"file": f, "caption": f"{city.title()}, {mp} (2x): {cap}", "city": city, "map": mp,
                      "url": f"tools/viewer/index.html?{q}"})
        print(f, flush=True)
    # read the list again at the end: another run (another build) may have written it meanwhile
    shots = [s for s in (json.loads(lst.read_text()) if lst.exists() else []) if not s["file"].startswith(name[:-3])]
    shots += mine
    lst.write_text(json.dumps(shots, indent=1))
    write_index(shots)


def write_index(shots):
    """index.html: the shots grouped by city, then map (Split last: held out), with a contents line."""
    def key(s):
        c, m = s.get("city") or s["file"].split("_")[0], s.get("map") or "_".join(s["file"].split("_")[1:3])
        return ({"barcelona": 0, "florence": 1, "split": 2}.get(c, 3), c, m)
    shots = sorted(shots, key=key)
    groups = {}
    for s in shots:
        _, c, m = key(s)
        groups.setdefault(c, {}).setdefault(m, []).append(s)
    figs = "<p>" + " &middot; ".join(f'<a href="#{c}">{c.title()}</a>' for c in groups) + "</p>\n"
    for c, maps in groups.items():
        figs += f'<h2 id="{c}">{c.title()}{" (held out)" if c == "split" else ""}</h2>\n<p>' + " &middot; ".join(
            f'<a href="#{c}_{m}">{m}</a>' for m in maps) + "</p>\n"
        for m, ss in maps.items():
            figs += f'<h3 id="{c}_{m}">{c.title()}, {m}</h3>\n' + "".join(
                f'<figure><a href="{s["file"]}"><img src="{s["file"]}" loading="lazy"></a><figcaption>'
                f'{html.escape(s["caption"])}<br><small><a href="/{html.escape(s["url"])}">open in 3D</a></small>'
                "</figcaption></figure>\n" for s in ss)
    (SHOTS / "index.html").write_text(
        '<!DOCTYPE html><html><head><meta charset="utf-8"><title>Cities at 2 blocks per metre</title>\n<style>'
        "body{font-family:sans-serif;margin:1.5em;max-width:1500px}figure{display:inline-block;width:720px;"
        "margin:0 1em 1.5em 0;vertical-align:top}img{width:720px}small{color:#666}</style></head><body>\n"
        "<h1>Cities at 2 blocks per metre (MSCAI-33)</h1>\n<p>Headless Chromium, software WebGL, the Minecraft "
        "textures (local atlas, never committed). Street views at eye level (1.75 m). Each view draws "
        "only a window of the map; 'open in 3D' opens the same view in the viewer (this checkout, port 8000).</p>\n"
        + figs
        + "</body></html>\n")


if __name__ == "__main__":
    main(*sys.argv[1:3])
    print(SHOTS / "index.html")
