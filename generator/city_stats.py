"""City mode: the seven gotic_stats statistics for any old town in OpenStreetMap, and profile derivation.

  ../../.venv/bin/python city_stats.py fetch girona          # Overpass -> style_reference/med_towns/<city>/osm.json
  ../../.venv/bin/python city_stats.py real girona           # -> results/city_real.json (all cities in TOWNS)
  ../../.venv/bin/python city_stats.py profiles              # -> profiles/<city>.json (derived, not fitted)
  ../../.venv/bin/python city_stats.py --selftest            # real() on Barcelona == results/gotic_real.json

real() is gotic_stats.real with the file, origin and window as arguments; measure() is reused unchanged.
Profiles are derived from Barcelona's constants by one stated rule (DERIVE below, LOG.md D72), never fitted.
OSM data (c) OpenStreetMap contributors, ODbL 1.0.
"""

import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np

from gotic_stats import STREETS, directions, label, pct, _area

HERE = Path(__file__).resolve().parent
REF = HERE.parent / "style_reference"
OVERPASS = os.environ.get("OVERPASS", "https://overpass-api.de/api/interpreter")
UA = {"User-Agent": "msc-ai-coursework/1.0 (student project)"}

# centre (lat, lon) and block window side (m). Window: 600 m as Barcelona, smaller where the old
# quarter is narrower than that (Girona Barri Vell, Le Panier) or the port lies within 300 m (Genoa).
TOWNS = {
    "barcelona": {"name": "Barcelona, Barri Gotic", "centre": (41.383, 2.1765), "window": 600,
                  "osm": REF / "barri_gotic" / "maps" / "osm_data" / "gotic.json", "roman": True},
    "girona": {"name": "Girona, Barri Vell", "centre": (41.9860, 2.8250), "window": 400, "roman": True},
    "valencia": {"name": "Valencia, Ciutat Vella (la Seu)", "centre": (39.4755, -0.3760), "window": 600, "roman": True},
    "marseille": {"name": "Marseille, Le Panier", "centre": (43.2988, 5.3685), "window": 400, "roman": False},
    "genoa": {"name": "Genoa, centro storico", "centre": (44.4083, 8.9320), "window": 500, "roman": True},
    "naples": {"name": "Naples, centro storico (decumani)", "centre": (40.8513, 14.2577), "window": 600, "roman": True},
    "palma": {"name": "Palma, old town (Cort, Calatrava)", "centre": (39.5700, 2.6510), "window": 600, "roman": False},
    # development city 2 (Florentia's grid; forum = Piazza della Repubblica)
    "florence": {"name": "Florence, centro storico", "centre": (43.7714, 11.2542), "window": 600, "roman": True},
    # held-out test city (MSCAI-16; final test only). Centre: the Peristyle of Diocletian's Palace.
    # 400 m by the rule above: the old town (palace and medieval west quarter) is narrower than 600 m
    # and the harbour (Riva) lies within 300 m to the south.
    "split": {"name": "Split, Diocletian's Palace and old town", "centre": (43.5083, 16.4402), "window": 400,
              "roman": True},
}
THIN = {"girona": "only 31 building outlines and 6 level tags in the window: too thin to derive a profile"}
SEVEN = {
    "block_area_median": lambda M: M["block_area"][2] if M["block_area"] else None,   # None: no closed block
    "footprint_short_median": lambda M: M["footprint_short"][2],
    "footprint_long_median": lambda M: M["footprint_long"][2],
    "floors_median": lambda M: M["floors"]["pct"][2] if M["floors"]["pct"] else None,
    "square_area_median": lambda M: M["square_area"][2] if M["square_area"] else None,
    "street_share": lambda M: M["street_share"],
    "direction_entropy": lambda M: M["direction_entropy"],
}


def osm_path(city):
    return TOWNS[city].get("osm", REF / "med_towns" / city / "osm.json")


def fetch(city):
    """Buildings and highways in the window plus 50 m (small: one Overpass call)."""
    T = TOWNS[city]
    lat, lon = T["centre"]
    r = T["window"] / 2 + 50
    s, n = lat - r / 110540, lat + r / 110540
    w, e = lon - r / (111320 * math.cos(math.radians(lat))), lon + r / (111320 * math.cos(math.radians(lat)))
    bb = f"{s:.5f},{w:.5f},{n:.5f},{e:.5f}"
    q = f"[out:json][timeout:120];(way({bb})[highway];way({bb})[building];);out geom;"
    b = urllib.request.urlopen(urllib.request.Request(OVERPASS,
                               urllib.parse.urlencode({"data": q}).encode(), UA), timeout=300).read()
    out = osm_path(city)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(b)
    (out.parent / "query.txt").write_text(f"{q}\n{OVERPASS}, "
                                          f"downloaded {time.strftime('%d %b %Y')}\n"
                                          "(c) OpenStreetMap contributors, ODbL 1.0\n")
    print(city, len(b), "bytes")


def real(path, lat0, lon0, window, source=""):
    """gotic_stats.real with path, origin and window (side, centred on the origin) as arguments."""
    from matplotlib.path import Path as MP
    k = 111320 * math.cos(math.radians(lat0))
    xy = lambda geom: np.array([((p["lon"] - lon0) * k, (p["lat"] - lat0) * 110540) for p in geom])
    E = json.load(open(path))["elements"]
    bld = [e for e in E if e["type"] == "way" and "building" in e.get("tags", {})]
    floors = [int(float(e["tags"]["building:levels"])) for e in bld
              if e["tags"].get("building:levels", "").replace(".", "").isdigit()]
    dims = []
    for e in bld:
        P = xy(e["geometry"])
        P = P - P.mean(0)
        if len(P) >= 4:
            _, _, V = np.linalg.svd(P, full_matrices=False)
            dims.append(sorted(np.ptp(P @ V.T, 0)))
    dims = np.array(dims)
    ways = [e for e in E if e["type"] == "way" and e.get("tags", {}).get("highway") in STREETS and "geometry" in e]
    lines = [e for e in ways if e["tags"].get("area") != "yes"]
    squares = [e for e in ways if e["tags"].get("area") == "yes" and e["tags"]["highway"] == "pedestrian"]
    segs = [(a, b) for e in lines for a, b in zip(xy(e["geometry"])[:-1], xy(e["geometry"])[1:])]
    hist, ent, between = directions(segs)
    N = window
    x0 = y0 = -N // 2
    st = np.zeros((N, N), dtype=bool)
    for a, b in segs:
        for s in np.linspace(0, 1, max(2, int(np.linalg.norm(b - a) * 2))):
            q = np.floor(a + (b - a) * s - [x0, y0]).astype(int)
            if 0 <= q[0] < N and 0 <= q[1] < N:
                st[max(q[0] - 1, 0):q[0] + 2, max(q[1] - 1, 0):q[1] + 2] = True
    X, Y = np.meshgrid(np.arange(N), np.arange(N), indexing="ij")
    pts = np.c_[X.ravel(), Y.ravel()]
    for e in squares:
        st |= MP(xy(e["geometry"]) - [x0, y0]).contains_points(pts).reshape(N, N)
    _, sizes, edge = label(~st)
    blocks = sizes[~edge & (sizes >= 50)]
    roofs = [e["tags"]["roof:shape"] for e in bld if "roof:shape" in e["tags"]]
    return {
        "source": source,
        "floors": {"n": len(floors), "pct": pct(floors),
                   "share": {str(k): round(v / len(floors), 3) for k, v in sorted(zip(*np.unique(floors, return_counts=True)))}},
        "footprint_short": pct(dims[:, 0]), "footprint_long": pct(dims[:, 1]),
        "footprint_area": pct([_area(xy(e["geometry"])) for e in bld]),
        "block_area": pct(blocks), "blocks_n": int(len(blocks)),
        "street_share": round(float(st.mean()), 3),
        "square_area": pct([_area(xy(e["geometry"])) for e in squares]), "squares_n": len(squares),
        "direction_hist": [round(float(v), 4) for v in hist], "direction_entropy": round(ent, 2),
        "direction_between_peaks": between,
        "buildings_n": len(bld), "roof_shape": {r: roofs.count(r) for r in sorted(set(roofs))},
    }


def real_city(city):
    T = TOWNS[city]
    return real(osm_path(city), *T["centre"], T["window"],
                f"OpenStreetMap (ODbL), {T['name']}, {osm_path(city).relative_to(HERE.parent)}")


# --- profile derivation ------------------------------------------------------------------------
# Rule (stated before any city run, LOG.md D72): each size parameter is Barcelona's value times the
# ratio of the city's real median to Barcelona's real median for the matching statistic:
#   block_t     <- block area,        depth <- footprint long side,   frontage <- footprint short side,
#   square_area <- square area (only if the city has >= 5 tagged squares, else Barcelona's).
# floors: the city's real shares over the contiguous run of levels round the modal level whose shares
# are all >= 3% (this rule gives Barcelona's own 4-8); Barcelona's if fewer than 50 buildings are tagged.
# roman: from the town's history (TOWNS). Materials and roof share: STYLE (descriptive, not measured).
STYLE = {   # material list (repeats weight the uniform draw), share of pitched roofs; see city_README.md
    "girona": (("sandstone", "sandstone", "clay_yellow", "clay_orange", "clay_white"), 0.7),
    "valencia": (("sandstone", "clay_white", "clay_yellow", "clay_orange", "clay_grey"), 0.3),
    "marseille": (("clay_yellow", "clay_orange", "clay_orange", "clay_white", "sandstone"), 0.8),
    "genoa": (("clay_yellow", "clay_orange", "clay_white", "clay_grey", "clay_orange"), 0.8),
    "palma": (("sandstone", "sandstone", "clay_yellow", "clay_white", "clay_orange"), 0.2),
    "naples": (("clay_grey", "clay_yellow", "clay_white", "clay_orange", "sandstone"), 0.1),
    # Florence: pietra forte and ochre or cream plaster, terracotta pitched roofs (from the mood-board photos)
    "florence": (("sandstone", "clay_yellow", "clay_yellow", "clay_orange", "clay_white"), 0.9),
    # Split: pale grey-cream limestone ashlar, some cream or yellow rendered fronts, terracotta pitched roofs
    # with a few flat roof terraces (photos 08_streets, 09_facades, 22_lighting; final test only)
    "split": (("sandstone", "sandstone", "clay_grey", "clay_white", "clay_yellow"), 0.8),
}


def floor_run(share, min_share=0.03):
    s = {int(k): v for k, v in share.items()}
    mode = max(s, key=s.get)
    lo = hi = mode
    while s.get(lo - 1, 0) >= min_share:
        lo -= 1
    while s.get(hi + 1, 0) >= min_share:
        hi += 1
    return {str(k): s[k] for k in range(lo, hi + 1)}


def derive(city, R, B, base):
    """Profile for `city` from its real stats R, Barcelona's real stats B and Barcelona's profile `base`."""
    ratio = lambda key: R[key][2] / B[key][2]
    sc = lambda pair, r, lo=1: [max(lo, int(round(v * r))) for v in pair]
    p = dict(base)
    p.update(name=city, title=TOWNS[city]["name"], roman=TOWNS[city]["roman"])
    p["block_t"] = sc(base["block_t"], ratio("block_area"), 200)
    p["depth"] = sc(base["depth"], ratio("footprint_long"), 6)
    p["frontage"] = sc(base["frontage"], ratio("footprint_short"), 3)
    if R["squares_n"] >= 5:
        p["square_area"] = sc(base["square_area"], ratio("square_area"), 40)
    if R["floors"]["n"] >= 50:
        p["floors"] = floor_run(R["floors"]["share"])
    p["materials"], p["pitched"] = list(STYLE[city][0]), STYLE[city][1]
    p["derived"] = "Barcelona constants x ratio of real medians (city_stats.derive, LOG.md D72); not fitted"
    p["targets"] = {k: f(R) for k, f in SEVEN.items()}
    p["targets_n"] = {"buildings": R["buildings_n"], "floors": R["floors"]["n"], "blocks": R["blocks_n"],
                      "squares": R["squares_n"]}
    return p


def selftest():
    T = TOWNS["barcelona"]
    R = real_city("barcelona")
    G = json.loads((HERE / "results" / "gotic_real.json").read_text())
    for k in G:
        if k not in ("source", "width_tags", "width_tags_n"):
            assert R[k] == G[k], (k, R[k], G[k])
    assert floor_run(G["floors"]["share"]) == {str(k): G["floors"]["share"][str(k)] for k in range(4, 9)}
    print("city_stats selftest ok: real() on Barcelona equals results/gotic_real.json", T["window"])


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["--selftest"]:
        selftest()
    elif a[:1] == ["fetch"]:
        for c in a[1:]:
            fetch(c)
            time.sleep(5)
    elif a[:1] == ["real"]:
        out = {c: real_city(c) for c in TOWNS}
        (HERE / "results" / "city_real.json").write_text(json.dumps(out, indent=1))
        for c, R in out.items():
            print(c, {k: f(R) for k, f in SEVEN.items()}, "n floors", R["floors"]["n"], "squares", R["squares_n"])
    elif a == ["profiles"]:
        R = json.loads((HERE / "results" / "city_real.json").read_text())
        base = json.loads((HERE / "profiles" / "barcelona.json").read_text())
        for c in TOWNS:
            if c != "barcelona" and c not in THIN:
                (HERE / "profiles" / f"{c}.json").write_text(json.dumps(derive(c, R[c], R["barcelona"], base), indent=1))
                print("profiles/" + c + ".json")
    else:
        sys.exit(__doc__)
