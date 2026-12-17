"""P2 and P3: plan a village on a map's layers (numpy only, no Minecraft).

    from village import plan
    P = plan("river", seed=0, method="astar")

P2 places the church with its square and well, fixes the centre c at the
church door, and routes an approach road to the map edge. P3 places the
rest of the programme by sample-and-score (planning README section C1).
Every method shares the same programme, budget and road routing; only the
road term R used to *choose* sites differs (method switch, see R_MODES).

Run:
  ../../.venv/bin/python village.py --selftest
  ../../.venv/bin/python village.py --figure        # images/plan_<map>.png
"""

import heapq
import sys
from pathlib import Path

import numpy as np

from layers import bfs, load

HERE = Path(__file__).resolve().parent

# Road cost: the Unit 3 findPath model (1 + 3|dy|, +25 on water), plus a
# step cap: a land step of more than MAX_STEP is impassable (D20).
HEIGHT_COST = 3
BRIDGE_COST = 25
MAX_STEP = 1
MAX_STEP_WATER = 2   # bank to water surface

K_EVAL = 200          # feasible candidates scored per building (the budget)
MAX_TRIES = 20_000    # samples drawn before giving up on a building
GAP = 2               # clear blocks between buildings
WEIGHTS = {"E": 1.0, "R": 1.0, "H": 0.5, "W": 0.5, "S": 0.5}
R_MODES = ("astar", "euclid")

SQUARE = 15
WELL = 3
CHURCH = (9, 15)
EDGE_MIN = 20   # church door at least this far from the map edge, so the house band fits (D22)


def eff_height(L):
    return np.where(L["water"], L["h_w"], L["h"])


def dijkstra(L, sources, blocked):
    """Multi-source Dijkstra with the road cost. Returns (dist, parent, pops):
    parent is a flat index (-1 at sources and unreached cells)."""
    W, D = L["h"].shape
    he = eff_height(L).ravel()
    water = L["water"].ravel()
    blocked = blocked.ravel()
    dist = np.full(W * D, np.inf)
    parent = np.full(W * D, -1)
    heap = []
    for i in np.flatnonzero(sources.ravel()):
        dist[i] = 0
        heap.append((0.0, int(i)))
    heapq.heapify(heap)
    pops = 0
    while heap:
        d, i = heapq.heappop(heap)
        if d > dist[i]:
            continue
        pops += 1
        x, z = divmod(i, D)
        for nx, nz in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
            if not (0 <= nx < W and 0 <= nz < D):
                continue
            j = nx * D + nz
            if blocked[j]:
                continue
            dy = abs(int(he[j]) - int(he[i]))
            if dy > (MAX_STEP_WATER if water[i] or water[j] else MAX_STEP):
                continue
            nd = d + 1 + HEIGHT_COST * dy + (BRIDGE_COST if water[j] else 0)
            if nd < dist[j]:
                dist[j] = nd
                parent[j] = i
                heapq.heappush(heap, (nd, j))
    return dist.reshape(W, D), parent, pops


def path_to_source(parent, D, cell):
    """Cells from `cell` back to the nearest source, inclusive."""
    i = cell[0] * D + cell[1]
    out = [cell]
    while parent[i] >= 0:
        i = parent[i]
        out.append(divmod(int(i), D))
    return out


def border(shape):
    b = np.zeros(shape, dtype=bool)
    b[0, :] = b[-1, :] = b[:, 0] = b[:, -1] = True
    return b


def footprint_cells(x0, z0, sx, sz):
    return slice(x0, x0 + sx), slice(z0, z0 + sz)


def doors(x0, z0, sx, sz):
    """Door cells just outside the middle of each short side (Conzen: long
    axis perpendicular to the street). Square footprints: all four sides."""
    out = []
    if sx <= sz:
        out += [(x0 + sx // 2, z0 - 1), (x0 + sx // 2, z0 + sz)]
    if sz <= sx:
        out += [(x0 - 1, z0 + sz // 2), (x0 + sx, z0 + sz // 2)]
    return out


def cut_fill(h, x0, z0, sx, sz):
    """Mean |h - median| over the footprint plus a 1-block margin."""
    fp = h[footprint_cells(x0, z0, sx, sz)]
    med = np.median(fp)
    m = h[max(0, x0 - 1):x0 + sx + 1, max(0, z0 - 1):z0 + sz + 1]
    return float(np.abs(m - med).mean())


def water_term(d):
    """1 - Emilien close-distance f_water (planning README B1): best 3..40
    blocks from water, worse closer, fading out by 80. No water -> 0 (constant)."""
    if not np.isfinite(d):
        return 0.0
    if d < 3:
        return 1 - d / 3
    return float(np.clip((d - 40) / 40, 0, 1))


def domination(h, cx, cz, r=16):
    """Emilien geographical domination at (cx, cz): sum of (h(x) - h(p)) / (1 + |x - p|^2)."""
    xs = slice(max(0, cx - r), min(h.shape[0], cx + r + 1))
    zs = slice(max(0, cz - r), min(h.shape[1], cz + r + 1))
    px, pz = np.mgrid[xs, zs]
    return float(((h[cx, cz] - h[xs, zs]) / (1 + (px - cx) ** 2 + (pz - cz) ** 2)).sum())


def normalise(rows, keys):
    """Min-max each term over the candidate set; a constant term becomes 0."""
    for k in keys:
        v = np.array([r[k] for r in rows], dtype=float)
        assert np.isfinite(v).all(), f"non-finite {k}"
        span = v.max() - v.min()
        for r, x in zip(rows, v):
            r["n" + k] = (x - v.min()) / span if span > 0 else 0.0


class State:
    def __init__(self, L):
        self.L = L
        shape = L["h"].shape
        self.building = np.zeros(shape, dtype=bool)   # footprints (block roads)
        self.road = np.zeros(shape, dtype=bool)
        self.placed = []
        self.road_cost = 0.0
        self.bridge_cells = 0
        self.pops = 0
        self.evaluations = 0

    def fits(self, x0, z0, sx, sz):
        W, D = self.building.shape
        if x0 < 1 or z0 < 1 or x0 + sx > W - 1 or z0 + sz > D - 1:
            return False
        fp = footprint_cells(x0, z0, sx, sz)
        if not self.L["buildable"][fp].all() or self.road[fp].any():
            return False
        g = (slice(max(0, x0 - GAP), x0 + sx + GAP), slice(max(0, z0 - GAP), z0 + sz + GAP))
        return not self.building[g].any()

    def add_road(self, cells):
        he = eff_height(self.L)
        for a, b in zip(cells, cells[1:]):
            if not self.road[b] or not self.road[a]:
                self.road_cost += 1 + HEIGHT_COST * abs(int(he[a]) - int(he[b])) + (BRIDGE_COST if self.L["water"][b] else 0)
        for c in cells:
            if self.L["water"][c] and not self.road[c]:
                self.bridge_cells += 1
            self.road[c] = True


_ACCESS = {}
ACCESS_SPACING = 16


def access_field(L):
    """Mean road cost from every cell to a grid of buildable sample cells,
    one every ACCESS_SPACING blocks: a terrain-aware 1-median, Christaller's
    most accessible point (planning README B3; D21). Unreachable samples
    count at twice the largest finite cost. Cached per map (seed-independent)."""
    key = id(L["h"])
    if key not in _ACCESS:
        W, D = L["h"].shape
        none = np.zeros((W, D), dtype=bool)
        r = ACCESS_SPACING // 2
        costs = []
        for x in range(r, W, ACCESS_SPACING):
            for z in range(r, D, ACCESS_SPACING):
                if L["buildable"][x, z]:
                    src = none.copy()
                    src[x, z] = True
                    costs.append(dijkstra(L, src, none)[0])
        costs = np.array(costs)
        cap = 2 * costs[np.isfinite(costs)].max()
        _ACCESS[key] = np.where(np.isfinite(costs), costs, cap).mean(axis=0)
    return _ACCESS[key]


def place_core(st, rng):
    """P2: church + square + well. Score = E + W(ford, flood, water) + domination
    + access (access_field)."""
    L = st.L
    W, D = L["h"].shape
    access = access_field(L)
    d_ford = bfs(L["ford"])[0] if L["ford"].any() else None

    rows = []
    tries = 0
    while len(rows) < K_EVAL and tries < MAX_TRIES:
        tries += 1
        sx, sz = CHURCH if rng.random() < 0.5 else CHURCH[::-1]
        x0, z0 = int(rng.integers(1, W - sx)), int(rng.integers(1, D - sz))
        if not st.fits(x0, z0, sx, sz):
            continue
        for door in doors(x0, z0, sx, sz):
            if min(door[0], door[1], W - 1 - door[0], D - 1 - door[1]) < EDGE_MIN:
                continue
            sq = square_at(door, x0, z0, sx, sz, (W, D))
            if sq is None or not L["buildable"][sq].all() or st.building[sq].any():
                continue
            fp = footprint_cells(x0, z0, sx, sz)
            rows.append({
                "fp": (x0, z0, sx, sz), "door": door, "square": sq,
                "E": cut_fill(L["h"], x0, z0, sx, sz) + cut_fill(L["h"], sq[0].start, sq[1].start, SQUARE, SQUARE),
                "W": water_term(L["d_water"][door]) + L["flood"][fp].mean()
                     + (min(1.0, d_ford[door] / 30) if d_ford is not None else 0.0),
                "dom": -domination(L["h"], x0 + sx // 2, z0 + sz // 2),
                "R": access[door],
            })
    st.evaluations += len(rows)
    if not rows:
        raise RuntimeError("no site for the church")
    normalise(rows, ("E", "W", "dom", "R"))
    best = min(rows, key=lambda r: WEIGHTS["E"] * r["nE"] + WEIGHTS["W"] * r["nW"] + 0.5 * r["ndom"] + WEIGHTS["R"] * r["nR"])

    x0, z0, sx, sz = best["fp"]
    st.building[footprint_cells(x0, z0, sx, sz)] = True
    st.placed.append({"type": "church", "fp": best["fp"], "door": best["door"]})
    sq = best["square"]
    st.road[sq] = True          # the square is the seed of the road network
    st.placed.append({"type": "square", "fp": (sq[0].start, sq[1].start, SQUARE, SQUARE), "door": best["door"]})
    cx, cz = sq[0].start + SQUARE // 2, sq[1].start + SQUARE // 2
    well = (slice(cx - WELL // 2, cx + WELL // 2 + 1), slice(cz - WELL // 2, cz + WELL // 2 + 1))
    st.building[well] = True
    st.road[well] = False
    st.placed.append({"type": "well", "fp": (well[0].start, well[1].start, WELL, WELL), "door": None})

    # Approach road: square to the cheapest map-edge cell.
    src = border((W, D)) & ~L["water"] & ~st.building
    dist, parent, pops = dijkstra(L, src, st.building)
    st.pops += pops
    sq_cells = list(zip(*np.nonzero(st.road)))
    start = min(sq_cells, key=lambda c: dist[c])
    if np.isfinite(dist[start]):
        st.add_road(path_to_source(parent, D, start))
    return best["door"]


def square_at(door, x0, z0, sx, sz, shape):
    """The SQUARE x SQUARE block in front of the door, door on its near edge."""
    r = SQUARE // 2
    dx, dz = door
    if dz == z0 - 1:
        s = (dx - r, dz - SQUARE + 1)
    elif dz == z0 + sz:
        s = (dx - r, dz)
    elif dx == x0 - 1:
        s = (dx - SQUARE + 1, dz - r)
    else:
        s = (dx, dz - r)
    if s[0] < 1 or s[1] < 1 or s[0] + SQUARE > shape[0] - 1 or s[1] + SQUARE > shape[1] - 1:
        return None
    sl = (slice(s[0], s[0] + SQUARE), slice(s[1], s[1] + SQUARE))
    return sl


# P3 programme, placed in this order. Fields come first, which reserves the
# outer ring before houses can take it (planning README C3; D23).
# (type, count, footprint options, band [d1, d2] in road cost from c)
PROGRAMME = [
    ("field", 3, [(9, 15)], (20, 60)),
    ("inn", 1, [(9, 11)], (0, 8)),
    ("smithy", 1, [(7, 9)], (3, 18)),
    ("workshop", 2, [(7, 9)], (3, 18)),
    ("house", 14, [(5, 7), (7, 9)], (5, 30)),
    ("mill", 1, [(7, 7)], (10, 30)),
    ("barn", 2, [(7, 9)], (20, 60)),
]
SOCIABLE = {"inn", "smithy", "workshop", "house"}


def programme(L):
    """The same list for every method on a map; no mill without a river."""
    return [(t, n, fps, band) for t, n, fps, band in PROGRAMME if t != "mill" or L["river"].any()]


def route_door(st, door):
    """Join a door to the network by the cheapest road; returns False if unreachable."""
    W, D = st.building.shape
    dist, parent, pops = dijkstra(st.L, st.road, st.building)
    st.pops += pops
    if not np.isfinite(dist[door]):
        return False
    st.add_road(path_to_source(parent, D, door))
    return True


def place_one(st, rng, btype, fps, band, dc, method):
    L = st.L
    W, D = L["h"].shape
    r_field, _, pops = dijkstra(L, st.road, st.building)
    st.pops += pops
    d_occ = bfs(st.building)[0]
    road_xz = np.argwhere(st.road)
    d_field = None
    if btype == "barn":
        fields = np.zeros((W, D), dtype=bool)
        for p in st.placed:
            if p["type"] == "field":
                fields[footprint_cells(*p["fp"])] = True
        d_field = bfs(fields)[0]
    rows = []
    tries = 0
    while len(rows) < K_EVAL and tries < MAX_TRIES:
        tries += 1
        sx, sz = fps[rng.integers(len(fps))]
        if rng.random() < 0.5:
            sx, sz = sz, sx
        x0, z0 = int(rng.integers(1, W - sx)), int(rng.integers(1, D - sz))
        if not st.fits(x0, z0, sx, sz):
            continue
        fp = footprint_cells(x0, z0, sx, sz)
        if btype == "mill" and L["d_water"][max(0, x0 - 1):x0 + sx + 1, max(0, z0 - 1):z0 + sz + 1].min() > 1:
            continue
        if btype == "barn" and d_field[fp].min() > 10:
            continue
        cand = doors(x0, z0, sx, sz) if btype != "field" else doors(x0, z0, sx, sx) + doors(x0, z0, sz, sz)
        cand = [d for d in set(cand) if 0 <= d[0] < W and 0 <= d[1] < D and not L["water"][d]
                and not st.building[d] and np.isfinite(r_field[d]) and np.isfinite(dc[d])]
        if not cand:
            continue
        door = min(cand, key=lambda d: r_field[d])
        if btype == "field":
            w = 1 - L["fertile"][fp].mean()
        else:
            w = water_term(L["d_water"][door]) + L["flood"][fp].mean()
        gap = d_occ[fp].min()
        d = dc[door]
        rows.append({
            "fp": (x0, z0, sx, sz), "door": door,
            "E": cut_fill(L["h"], x0, z0, sx, sz),
            "R": r_field[door] if method == "astar" else float(np.sqrt(((road_xz - door) ** 2).sum(1)).min()),
            "H": max(0.0, band[0] - d) + max(0.0, d - band[1]),
            "W": w,
            "S": float(np.clip((gap - 6) / 10, 0, 1)) if btype in SOCIABLE else 0.0,
            "G": float(np.hypot(door[0] - st.c[0], door[1] - st.c[1])),
        })
    st.evaluations += len(rows)
    if not rows:
        return None
    if method == "greedy":
        best = min(rows, key=lambda r: r["G"])  # nearest to the centre first, as in CityGenerator
    else:
        normalise(rows, ("E", "R", "H", "W", "S"))
        best = min(rows, key=lambda r: sum(WEIGHTS[k] * r["n" + k] for k in WEIGHTS))
    return best


def plan(name, seed=0, method="astar", L=None):
    assert method in R_MODES + ("greedy",)
    L = load(name) if L is None else L
    rng = np.random.default_rng(seed)
    st = State(L)
    st.c = place_core(st, rng)
    W, D = L["h"].shape
    src = np.zeros((W, D), dtype=bool)
    src[st.c] = True
    dc, _, pops = dijkstra(L, src, st.building)   # band distances from c, fixed after P2
    st.pops += pops
    st.unplaced = []
    for btype, n, fps, band in programme(L):
        for _ in range(n):
            best = place_one(st, rng, btype, fps, band, dc, method)
            if best is None:
                st.unplaced.append(btype)
                continue
            st.building[footprint_cells(*best["fp"])] = True
            if not route_door(st, best["door"]):   # cannot happen: door was reachable
                raise AssertionError("door lost its route")
            st.placed.append({"type": btype, "fp": best["fp"], "door": best["door"], "band_cost": float(dc[best["door"]])})
    return {"map": name, "seed": seed, "method": method, "c": st.c, "state": st}


def summary(P):
    st = P["state"]
    return {"map": P["map"], "seed": P["seed"], "method": P["method"],
            "placed": sum(p["type"] not in ("square", "well") for p in st.placed),
            "unplaced": len(st.unplaced), "road_cost": round(st.road_cost, 1),
            "road_cells": int(st.road.sum()), "bridge_cells": st.bridge_cells,
            "evaluations": st.evaluations, "dijkstra_pops": st.pops}


def check(P):
    """Invariants every plan must satisfy."""
    st, L = P["state"], P["state"].L
    area = np.zeros(L["h"].shape, dtype=int)
    for p in st.placed:
        if p["type"] == "square":
            continue
        fp = footprint_cells(*p["fp"])
        area[fp] += 1
        assert L["buildable"][fp].all() and not st.road[fp].any(), p
    assert area.max() == 1, "overlap"
    # one connected network containing every door
    seen, _, _ = bfs(st.road & (np.arange(st.road.size).reshape(st.road.shape) == st.road.argmax()), allowed=st.road)
    for p in st.placed:
        if p["door"] is not None:
            assert np.isfinite(seen[p["door"]]), f"{p['type']} door not on the network"


def plans_equal(a, b):
    sa, sb = a["state"], b["state"]
    return [p["fp"] for p in sa.placed] == [p["fp"] for p in sb.placed] and (sa.road == sb.road).all()


def selftest():
    L = load("river")
    a, b, c = plan("river", 1, L=L), plan("river", 1, L=L), plan("river", 2, L=L)
    for P in (a, c):
        check(P)
    assert plans_equal(a, b), "same seed must give the same plan"
    assert not plans_equal(a, c), "different seeds must give different plans"
    # bridging: the dry cell farthest (by road cost) from the network lies across
    # the river; routing to it must build a bridge
    st = c["state"]
    dist, _, _ = dijkstra(L, st.road, st.building)
    far = np.unravel_index(np.argmax(np.where(np.isfinite(dist) & ~L["water"], dist, -1)), dist.shape)
    before = st.bridge_cells
    assert route_door(st, far) and st.bridge_cells > before, "no bridge to the far bank"
    for m in ("greedy", "euclid"):
        check(plan("river", 1, method=m, L=L))
    print("village selftest ok:", summary(a))


TYPE_COLOURS = {"church": "purple", "square": "khaki", "well": "cyan", "field": "yellowgreen", "inn": "orange",
                "smithy": "black", "workshop": "brown", "house": "red", "mill": "blue", "barn": "saddlebrown"}


def figure(seed=0):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch, Rectangle

    fig, axes = plt.subplots(3, 3, figsize=(15, 15))
    for row, name in zip(axes, ("flat", "steep", "river")):
        L = load(name)
        for ax, method in zip(row, ("greedy", "euclid", "astar")):
            P = plan(name, seed, method, L=L)
            st = P["state"]
            ax.imshow(np.ma.masked_where(L["water"], L["h"]), cmap="Greys", alpha=0.6)
            ax.imshow(np.ma.masked_where(~L["water"], L["water"]), cmap="Blues", vmin=0, vmax=1.5)
            ax.imshow(np.ma.masked_where(~st.road, st.road), cmap="autumn_r", vmin=0, vmax=1)
            for p in st.placed:
                x0, z0, sx, sz = p["fp"]
                ax.add_patch(Rectangle((z0 - 0.5, x0 - 0.5), sz, sx, fc=TYPE_COLOURS[p["type"]],
                                       ec="k", lw=0.5, alpha=0.5 if p["type"] == "square" else 0.9))
            ax.plot(P["c"][1], P["c"][0], "w*", ms=10, mec="k")
            s = summary(P)
            ax.set_title(f"{name} / {method}: road {s['road_cost']:.0f}, bridges {s['bridge_cells']}, "
                         f"placed {s['placed']}, unplaced {s['unplaced']}", fontsize=9)
            ax.set_xticks([])
            ax.set_yticks([])
    fig.legend(handles=[Patch(color=c, label=t) for t, c in TYPE_COLOURS.items()], loc="lower center", ncol=10)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    (HERE / "images").mkdir(exist_ok=True)
    fig.savefig(HERE / "images" / f"plans_seed{seed}.png", dpi=70)
    print(f"images/plans_seed{seed}.png")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    if "--figure" in sys.argv:
        figure()
