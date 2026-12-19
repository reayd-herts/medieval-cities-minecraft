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
    for key, cap in (("roman_street", "a Roman street at eye level: insulae with tabernae, domus walls"),
                     ("old_street", "a medieval street of the old town at eye level"),
                     ("later_street", "a street of the later town outside the Roman wall at eye level")):
        if key in p:
            c = list(p[key])
            c[1] -= yo
            c[4] -= yo
            fx, fz = p["forum"]
            if key == "later_street" and (c[0] - fx) ** 2 + (c[2] - fz) ** 2 < (c[3] - fx) ** 2 + (c[5] - fz) ** 2:
                c = c[3:] + c[:3]           # stand at the end away from the Roman wall, looking towards it
            box = [min(c[0], c[3]), max(c[0], c[3]), min(c[2], c[5]), max(c[2], c[5])]
            out.append((key, cap, {"win": window(box, W, D, 60), "cam": [round(v, 1) for v in c]}))
    # a gate from the road outside, looking in through the arch (gate cells lie just outside the wall, dirs point
    # out): 18 m out, 3 m up, aimed through the arch; the gate whose road outside is flattest
    q = e.get("bpm", 1)
    best = None
    for (gx, gz), (dx, dz) in zip(p["gates"], p["gate_dirs"]):
        out_at = [(gx + dx * i, gz + dz * i) for i in range(0, 18 * q + 1, 2)]
        if not all(0 <= x < W and 0 <= z < D for x, z in out_at):
            continue
        g = h(gx, gz)
        rough = sum(abs(h(x, z) - g) for x, z in out_at)
        far = out_at[-1]
        cam = [far[0], max(g, h(*far)) + 3 * q, far[1], gx - dx * 25 * q, g + 3 * q, gz - dz * 25 * q]
        if best is None or rough < best[0]:
            best = (rough, cam)
    if best:
        cam = best[1]
        box = [min(cam[0], cam[3]), max(cam[0], cam[3]), min(cam[2], cam[5]), max(cam[2], cam[5])]
        out.append(("gate", "a gate of the Roman wall from the road outside, looking in through the arch",
                    {"win": window(box, W, D, 60), "cam": [round(v) for v in cam]}))
    return out


def shoot(name, params, out):
    q = "&".join([f"data={name}", "t=1", "play=0"] + [f"{k}={','.join(map(str, v)) if isinstance(v, list) else v}"
                                                       for k, v in params.items()])
    subprocess.run([str(CHROME), "--headless", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                    "--virtual-time-budget=120000", "--hide-scrollbars", "--window-size=1600,1000",
                    f"--screenshot={out}", f"{URL}?{q}"], capture_output=True, timeout=600)
    return q


def main(city, mp):
    e = next(x for x in json.loads((export_viewer.OUT / "index.json").read_text())
             if x["city"] == city and x["map"] == mp and x.get("label"))
    name = f"{city}_{mp}_s0"
    meta, a = export_viewer.load(export_viewer.OUT / f"{name}.json")
    SHOTS.mkdir(parents=True, exist_ok=True)
    lst = SHOTS / "shots.json"
    shots = [s for s in (json.loads(lst.read_text()) if lst.exists() else []) if not s["file"].startswith(name[:-3])]
    for f in SHOTS.glob(f"{city}_{mp}_*.png"):          # views of an earlier version of this build
        f.unlink()
    for key, cap, params in views(e, meta, a):
        f = f"{city}_{mp}_{key}.png"
        q = shoot(name, params, SHOTS / f)
        shots.append({"file": f, "caption": f"{city.title()}, {mp} (2x): {cap}", "city": city, "map": mp,
                      "url": f"tools/viewer/index.html?{q}"})
        print(f, flush=True)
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
