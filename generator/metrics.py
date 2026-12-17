"""P4 metrics for one plan (planning README section C2; city_plan.md P4).

    from metrics import measure
    row = measure(P)     # dict of numbers, ready for runlog.log_run

Not yet measured: orientation order phi and space-syntax integration
(planning README B11, B13); add when Option A results are in.
"""

import math

import numpy as np

from layers import TF, bfs
from village import footprint_cells

BUILDINGS = {"church", "inn", "smithy", "workshop", "house", "mill", "barn"}


def suitability(L):
    """The student's Unit 3 hand-weighted score (TerrainFeatures.scoreSuitability)."""
    bodies = TF.detectWaterBodies(L["water"])
    return TF.scoreSuitability(L["h"], L["water"], L["steep"], L["forest"], L["fertile"], bodies)


def hull_area(pts):
    """Convex-hull area (monotone chain, shoelace)."""
    pts = sorted(set(map(tuple, pts)))
    if len(pts) < 3:
        return 0.0

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    h = lower[:-1] + upper[:-1]
    return 0.5 * abs(sum(h[i][0] * h[i - 1][1] - h[i - 1][0] * h[i][1] for i in range(len(h))))


def clark_evans(cents):
    """R = mean nearest-neighbour distance / (0.5 / sqrt(n / A)); <1 clustered (Roberts, B2)."""
    c = np.array(cents, dtype=float)
    n = len(c)
    area = hull_area(c)
    if n < 3 or area == 0:
        return float("nan")
    d = np.sqrt(((c[:, None] - c[None]) ** 2).sum(-1))
    np.fill_diagonal(d, np.inf)
    return float(d.min(1).mean() / (0.5 / math.sqrt(n / area)))


def measure(P, L=None):
    st = P["state"]
    L = st.L
    blds = [p for p in st.placed if p["type"] in BUILDINGS]
    # terrain change: blocks cut + filled to level each footprint at its median
    moved = 0.0
    suit = []
    score = suitability(L)
    for p in blds + [p for p in st.placed if p["type"] == "field"]:
        fp = footprint_cells(*p["fp"])
        moved += float(np.abs(L["h"][fp] - np.median(L["h"][fp])).sum())
        suit.append(float(score[fp].mean()))
    # road graph statistics on road cells (4-neighbour degree), square excluded
    road = st.road
    streets = road.copy()
    for p in st.placed:
        if p["type"] == "square":
            streets[footprint_cells(*p["fp"])] = False
    pad = np.pad(streets, 1)
    deg = sum(np.roll(pad, s, a)[1:-1, 1:-1] for s in (1, -1) for a in (0, 1)) * streets
    ends, junctions = int((deg == 1).sum()), int((deg >= 3).sum())
    dead_end_share = ends / max(1, ends + junctions)
    # circuity: road steps between doors / straight-line distance
    doors = [p["door"] for p in st.placed if p["door"] is not None and road[p["door"]]]
    doors = list(dict.fromkeys(doors))
    ratios = []
    for i, a in enumerate(doors):
        src = np.zeros_like(road)
        src[a] = True
        d = bfs(src, allowed=road)[0]
        for b in doors[i + 1:]:
            e = math.hypot(a[0] - b[0], a[1] - b[1])
            if e >= 5 and np.isfinite(d[b]):
                ratios.append(d[b] / e)
    bands = [p["band_cost"] for p in blds if "band_cost" in p]
    return {
        "placed": len(blds) + sum(p["type"] == "field" for p in st.placed),
        "unplaced": len(st.unplaced),
        "road_cost": round(st.road_cost, 1),
        "road_cells": int(road.sum()),
        "bridge_cells": st.bridge_cells,
        "terrain_moved": round(moved, 1),
        "suitability": round(float(np.mean(suit)), 4),
        "circuity": round(float(np.mean(ratios)), 4) if ratios else float("nan"),
        "dead_end_share": round(dead_end_share, 4),
        "junctions": junctions,
        "clark_evans": round(clark_evans([(p["fp"][0] + p["fp"][2] / 2, p["fp"][1] + p["fp"][3] / 2) for p in blds]), 4),
        "mean_band_cost": round(float(np.mean(bands)), 2) if bands else float("nan"),
        "evaluations": st.evaluations,
        "dijkstra_pops": st.pops,
    }


if __name__ == "__main__":
    assert hull_area([(0, 0), (4, 0), (4, 3), (0, 3), (2, 1)]) == 12.0
    grid = [(x, z) for x in range(0, 50, 10) for z in range(0, 50, 10)]
    assert clark_evans(grid) > 1.5, "a regular grid is dispersed"
    assert clark_evans([(0, 0), (1, 0), (0, 1), (1, 1), (40, 40), (41, 40), (40, 41), (41, 41)]) < 1
    from village import plan
    print(measure(plan("river", 0)))
    print("metrics selftest ok")
