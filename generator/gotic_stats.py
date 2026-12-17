"""Gothic mode: statistics of the real Barri Gòtic (OpenStreetMap) and of a generated plan.

  ../../.venv/bin/python gotic_stats.py real                 # -> results/gotic_real.json
  ../../.venv/bin/python gotic_stats.py compare gotic256 0   # -> images/gotic_stats_s0.png
  ../../.venv/bin/python gotic_stats.py --selftest

The real numbers are the targets the generator is checked against (city_plan.md,
Mode B). OSM building outlines cover only about a quarter of the quarter, so
building coverage and street width are not compared (D34 notes).
"""

import json
import math
import sys
from collections import deque
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
OSM = HERE.parent / "style_reference" / "barri_gotic" / "maps" / "osm_data"
LAT0, LON0 = 41.383, 2.1765          # metres are measured from about Plaça de Sant Jaume
WINDOW = (-300, -300, 600)           # x0, y0, size (m) of the core window used for blocks
STREETS = ("pedestrian", "footway", "living_street", "residential", "service", "steps",
           "unclassified", "tertiary", "secondary", "cycleway")
BINS = 18                            # 10-degree direction bins over 0-180


def label(mask):
    """4-connected components of a boolean raster. Returns (labels, sizes, touches_edge),
    labels 1..n, sizes[i] and touches_edge[i] for label i+1."""
    W, D = mask.shape
    lab = np.zeros((W, D), dtype=np.int32)
    sizes, edge = [], []
    for i, j in zip(*np.nonzero(mask)):
        if lab[i, j]:
            continue
        n = len(sizes) + 1
        lab[i, j] = n
        q = deque([(i, j)])
        c, e = 0, False
        while q:
            a, b = q.popleft()
            c += 1
            e |= a in (0, W - 1) or b in (0, D - 1)
            for u, v in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                if 0 <= u < W and 0 <= v < D and mask[u, v] and not lab[u, v]:
                    lab[u, v] = n
                    q.append((u, v))
        sizes.append(c)
        edge.append(e)
    return lab, np.array(sizes, dtype=int), np.array(edge, dtype=bool)


def directions(segments):
    """Length-weighted direction histogram (BINS over 0-180 degrees) of [(a, b), ...] point pairs,
    rotated so the main peak is bin 0. Returns (hist, entropy_bits, angle_between_two_peaks)."""
    h = np.zeros(BINS)
    for a, b in segments:
        d = np.subtract(b, a)
        L = math.hypot(*d)
        if L > 0:
            h[int((math.degrees(math.atan2(d[1], d[0])) % 180) // (180 / BINS)) % BINS] += L
    p = h / h.sum()
    p = np.roll(p, -int(p.argmax()))
    ent = float(-(p[p > 0] * np.log2(p[p > 0])).sum())
    # second peak: largest bin at least 30 degrees from the first
    far = [k for k in range(BINS) if min(k, BINS - k) * 180 / BINS >= 30]
    k2 = max(far, key=lambda k: p[k])
    return p, ent, min(k2, BINS - k2) * 180 / BINS


def pct(v, q=(10, 25, 50, 75, 90)):
    return [round(float(x), 1) for x in np.percentile(v, q)] if len(v) else None


def _xy(geom):
    k = 111320 * math.cos(math.radians(LAT0))
    return np.array([((p["lon"] - LON0) * k, (p["lat"] - LAT0) * 110540) for p in geom])


def _area(P):
    x, y = P[:, 0], P[:, 1]
    return abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1))) / 2


def real():
    from matplotlib.path import Path as MP
    E = json.load(open(OSM / "gotic.json"))["elements"]
    bld = [e for e in E if e["type"] == "way" and "building" in e.get("tags", {})]
    floors = [int(float(e["tags"]["building:levels"])) for e in bld
              if e["tags"].get("building:levels", "").replace(".", "").isdigit()]
    dims = []
    for e in bld:
        P = _xy(e["geometry"])
        P = P - P.mean(0)
        if len(P) >= 4:
            _, _, V = np.linalg.svd(P, full_matrices=False)
            dims.append(sorted(np.ptp(P @ V.T, 0)))
    dims = np.array(dims)
    ways = [e for e in E if e["type"] == "way" and e.get("tags", {}).get("highway") in STREETS and "geometry" in e]
    lines = [e for e in ways if e["tags"].get("area") != "yes"]
    squares = [e for e in ways if e["tags"].get("area") == "yes" and e["tags"]["highway"] == "pedestrian"]
    segs = [(a, b) for e in lines for a, b in zip(_xy(e["geometry"])[:-1], _xy(e["geometry"])[1:])]
    hist, ent, between = directions(segs)
    widths = [float(e["tags"]["width"].split()[0].replace(",", ".")) for e in lines
              if e["tags"].get("width", "").split() and e["tags"]["width"].split()[0].replace(",", ".").replace(".", "").isdigit()]
    # city blocks: street centrelines widened to 3 m, squares filled, in a window round the core
    x0, y0, N = WINDOW
    st = np.zeros((N, N), dtype=bool)
    for a, b in segs:
        for s in np.linspace(0, 1, max(2, int(np.linalg.norm(b - a) * 2))):
            q = np.floor(a + (b - a) * s - [x0, y0]).astype(int)
            if 0 <= q[0] < N and 0 <= q[1] < N:
                st[max(q[0] - 1, 0):q[0] + 2, max(q[1] - 1, 0):q[1] + 2] = True
    X, Y = np.meshgrid(np.arange(N), np.arange(N), indexing="ij")
    pts = np.c_[X.ravel(), Y.ravel()]
    for e in squares:
        st |= MP(_xy(e["geometry"]) - [x0, y0]).contains_points(pts).reshape(N, N)
    _, sizes, edge = label(~st)
    blocks = sizes[~edge & (sizes >= 50)]
    return {
        "source": "OpenStreetMap (ODbL), relation 4127655 (el Gòtic), downloaded 19 Oct 2026",
        "floors": {"n": len(floors), "pct": pct(floors),
                   "share": {str(k): round(v / len(floors), 3) for k, v in sorted(zip(*np.unique(floors, return_counts=True)))}},
        "footprint_short": pct(dims[:, 0]), "footprint_long": pct(dims[:, 1]),
        "footprint_area": pct([_area(_xy(e["geometry"])) for e in bld]),
        "block_area": pct(blocks), "blocks_n": int(len(blocks)),
        "street_share": round(float(st.mean()), 3),
        "square_area": pct([_area(_xy(e["geometry"])) for e in squares]), "squares_n": len(squares),
        "width_tags": pct(widths), "width_tags_n": len(widths),
        "direction_hist": [round(float(v), 4) for v in hist], "direction_entropy": round(ent, 2),
        "direction_between_peaks": between,
    }


def ridge(d):
    """Cells whose distance is at least that of every 4-neighbour: the centre line."""
    p = np.pad(np.where(np.isfinite(d), d, 0), 1)
    c = p[1:-1, 1:-1]
    return (c >= p[2:, 1:-1]) & (c >= p[:-2, 1:-1]) & (c >= p[1:-1, 2:]) & (c >= p[1:-1, :-2])


def measure(P):
    """The real() statistics on a generated plan (gotic.plan). Blocks touching the map
    edge are left out, as blocks touching the real window's edge are."""
    st = P["state"]
    _, sizes, edge = label(st.block > 0)
    plots = [p for p in st.placed if p["type"] == "plot"]
    dims = []
    for i in np.unique(st.plots[st.plots > 0]):
        P_ = np.argwhere(st.plots == i).astype(float)
        P_ -= P_.mean(0)
        _, _, V = np.linalg.svd(P_, full_matrices=False)
        dims.append(sorted(np.ptp(P_ @ V.T, 0) + 1))
    dims = np.array(dims)
    floors = [p["floors"] for p in plots]
    hist, ent, between = directions(st.segs)
    land = ~st.L["water"]
    _, sq, _ = label(st.square)
    # street width: twice the BFS distance from a street cell to the nearest non-street cell, minus one
    from layers import bfs
    net = st.street & land
    d, _, _ = bfs(~net, allowed=net)
    return {
        "floors": {"n": len(floors), "pct": pct(floors),
                   "share": {str(k): round(v / len(floors), 3) for k, v in sorted(zip(*np.unique(floors, return_counts=True)))}},
        "footprint_short": pct(dims[:, 0]), "footprint_long": pct(dims[:, 1]),
        "footprint_area": pct(np.bincount(st.plots.ravel())[1:][np.bincount(st.plots.ravel())[1:] > 0]),
        "block_area": pct(sizes[~edge]), "blocks_n": int((~edge).sum()),
        "street_share": round(float((st.street | st.square)[land].mean()), 3),
        "square_area": pct(sq), "squares_n": len(sq),
        "street_width": pct(2 * d[net & ridge(d)] - 1),
        "courtyard_share": round(float(st.courtyard.sum() / max(1, (st.block > 0).sum())), 3),
        "direction_hist": [round(float(v), 4) for v in hist], "direction_entropy": round(ent, 2),
        "direction_between_peaks": between,
    }


def selftest():
    lab, sizes, edge = label(np.array([[1, 1, 0], [0, 0, 0], [1, 0, 1]], dtype=bool))
    assert sorted(sizes) == [1, 1, 2] and lab[0, 0] == lab[0, 1] and edge.all()
    grid = [((0, 0), (10, 0)), ((0, 0), (0, 10))] * 5
    p, ent, between = directions(grid)
    assert p[0] == 0.5 and between == 90 and abs(ent - 1) < 1e-9
    print("gotic_stats selftest ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    elif sys.argv[1:2] == ["real"]:
        R = real()
        (HERE / "results").mkdir(exist_ok=True)
        (HERE / "results" / "gotic_real.json").write_text(json.dumps(R, indent=1))
        print(json.dumps({k: v for k, v in R.items() if k != "direction_hist"}, indent=1))
    elif sys.argv[1:2] == ["measure"]:
        from gotic import plan
        M = measure(plan(sys.argv[2], int(sys.argv[3])))
        R = json.loads((HERE / "results" / "gotic_real.json").read_text())
        for k in ("block_area", "footprint_short", "footprint_long", "footprint_area", "square_area", "street_share",
                  "street_width", "courtyard_share", "direction_entropy", "direction_between_peaks"):
            print(f"{k:24} real {R.get(k)}\n{'':24} gen  {M.get(k)}")
        print("floors share real", R["floors"]["share"], "\n             gen ", M["floors"]["share"])
    else:
        sys.exit(__doc__)
