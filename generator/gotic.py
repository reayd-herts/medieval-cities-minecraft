"""Gothic mode, G1-G2: plan a Barri Gòtic-like district on a map's layers (numpy only).

    from gotic import plan
    P = plan("gotic256", seed=0)

A walled Roman core (cardo and decumanus crossing at a forum) holds a street
grid that is partly built over, as in medieval Barcelona. Lanes leave the
gates over the terrain; the land outside is cut recursively into blocks of
the real quarter's size (gotic_stats real). Every block is then filled with
plots: strips along the street frontage with a courtyard behind.
Targets and decisions: city_plan.md (Mode B), LOG.md D34-D39.

  ../../.venv/bin/python gotic.py --selftest
  ../../.venv/bin/python gotic.py --figure [SEED]     # images/gotic_plan_s<SEED>.png
"""

import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from gotic_stats import directions, label
from layers import bfs, load
from village import border, dijkstra, path_to_source

HERE = Path(__file__).resolve().parent

CORE = (96, 80)            # scaled-down Barcino (real: about 400 x 300 m); streets and buildings stay true scale (D36)
MAIN_W, GRID_W, GATE_W = 5, 3, 3
JITTER = 3                 # grid lines shifted up to this many blocks
DROP = 0.5                 # share of secondary grid segments built over (medieval encroachment)
WALL_T, TOWER, TOWER_EVERY, RING_W = 2, 4, 15, 3
FORUM = (24, 18)           # main square at the cardo-decumanus crossing (Plaça de Sant Jaume)
BLOCK_T = (2500, 6000)     # a block is cut while its area exceeds T ~ U(BLOCK_T); real median 1,730
CUT_ANGLE = 35             # degrees off the perpendicular of the block's long axis
LANE_W = (2, 3)
MIN_LANE = 6
CUT_TRIES = 8
MIN_BLOCK = 150            # smaller leftovers become small squares
SLIVER = 30                # leftovers below this are paved as street
SQUARE_AREA = (150, 700)   # real median 518
SQUARE_EVERY = 4           # one square per this many blocks
SQUARE_SPACING = 30
DEPTH = (16, 24)           # building band behind the frontage; deeper cells are courtyards (real long side 14-27)
FRONTAGE = (5, 8)          # seed exclusion radius along the frontage; spacing comes out at about 1.5x
MIN_PLOT = 20
FLOORS = {4: 0.038, 5: 0.2, 6: 0.376, 7: 0.237, 8: 0.042}   # real shares (gotic_real.json), 4-8 kept
MATERIALS = ("sandstone", "clay_white", "clay_yellow", "clay_orange", "clay_grey")
SELF = 0.7                 # weight of a plot's own floor count when smoothed towards its neighbours
PITCHED = 0.2              # share of low pitched roofs; the rest are flat terraces (D38)
NEIGHBOURS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def groups(lab):
    """{label: (N, 2) cell array} for every label > 0, in one sort."""
    flat = lab.ravel()
    order = np.argsort(flat, kind="stable")
    ids, starts = np.unique(flat[order], return_index=True)
    cells = np.stack(np.unravel_index(order, lab.shape), 1)
    ends = list(starts[1:]) + [len(order)]
    return {int(i): cells[s:e] for i, s, e in zip(ids, starts, ends) if i > 0}


def touching(mask):
    """Cells 4-adjacent to mask (not including mask itself)."""
    out = np.zeros_like(mask)
    out[1:] |= mask[:-1]
    out[:-1] |= mask[1:]
    out[:, 1:] |= mask[:, :-1]
    out[:, :-1] |= mask[:, 1:]
    return out & ~mask


def stamp(shape, cells, w):
    """Boolean raster with a w x w square on every cell."""
    out = np.zeros(shape, dtype=bool)
    lo, hi = (w - 1) // 2, w // 2
    for x, z in cells:
        out[max(x - lo, 0):x + hi + 1, max(z - lo, 0):z + hi + 1] = True
    return out


def road(L, path, w):
    """A routed path widened to w on land; on water only the path itself (one-cell bridge)."""
    out = stamp(L["h"].shape, path, w) & ~L["water"]
    out[tuple(np.array(path).T)] = True
    return out


def rect(shape, x0, z0, sx, sz):
    out = np.zeros(shape, dtype=bool)
    out[max(x0, 0):max(x0 + sx, 0), max(z0, 0):max(z0 + sz, 0)] = True
    return out


def place_core(L, rng):
    """Core rectangle on buildable land with room for wall, towers and ring lane.
    ponytail: scored on relief and distance to the map centre, not on village.access_field
    (256 Dijkstra runs at this map size); switch if cores land in poor spots."""
    W, D = L["h"].shape
    m = WALL_T + 2 + RING_W + 1
    rows = []
    for cw, cd in (CORE, CORE[::-1]):
        for x0 in range(m, W - cw - m + 1, 4):
            for z0 in range(m, D - cd - m + 1, 4):
                if L["buildable"][x0 - m:x0 + cw + m, z0 - m:z0 + cd + m].mean() < 0.98:
                    continue
                rows.append((float(L["h"][x0:x0 + cw, z0:z0 + cd].std()),
                             math.hypot(x0 + cw / 2 - W / 2, z0 + cd / 2 - D / 2), x0, z0, cw, cd))
    if not rows:
        raise RuntimeError("no site for the Roman core")
    a = np.array([r[:2] for r in rows])
    score = a[:, 0] / a[:, 0].max() + a[:, 1] / a[:, 1].max() + 0.2 * rng.random(len(rows))
    return rows[int(score.argmin())][2:]


def roman_core(st, rng):
    """Cardo, decumanus, forum, a partly built-over grid, wall with gates and towers, ring lane."""
    x0, z0, cw, cd = st.core
    shape = st.street.shape
    j = lambda: int(rng.integers(-JITTER, JITTER + 1))
    cx, cz = x0 + cw // 2 + j(), z0 + cd // 2 + j()
    st.forum = (cx, cz)
    gx = sorted([x0 + cw // 4 + j(), x0 + 3 * cw // 4 + j()])
    gz = sorted([z0 + cd // 4 + j(), z0 + 3 * cd // 4 + j()])
    # cardo (along z) and decumanus (along x), through the gates
    st.street |= rect(shape, cx - MAIN_W // 2, z0 - WALL_T, MAIN_W, cd + 2 * WALL_T)
    st.street |= rect(shape, x0 - WALL_T, cz - MAIN_W // 2, cw + 2 * WALL_T, MAIN_W)
    st.segs += [((cx, z0), (cx, z0 + cd)), ((x0, cz), (x0 + cw, cz))]
    # secondary grid, split at every crossing; each piece may be built over
    for x in gx:
        cuts = [z0] + sorted(gz + [cz]) + [z0 + cd]
        for a, b in zip(cuts, cuts[1:]):
            if rng.random() >= DROP:
                st.street |= rect(shape, x - GRID_W // 2, a, GRID_W, b - a)
                st.segs.append(((x, a), (x, b)))
    for z in gz:
        cuts = [x0] + sorted(gx + [cx]) + [x0 + cw]
        for a, b in zip(cuts, cuts[1:]):
            if rng.random() >= DROP:
                st.street |= rect(shape, a, z - GRID_W // 2, b - a, GRID_W)
                st.segs.append(((a, z), (b, z)))
    st.square |= rect(shape, cx - FORUM[0] // 2, cz - FORUM[1] // 2, *FORUM)
    # grid pieces cut off by built-over segments are built over too
    lab, _, _ = label(st.street | st.square)
    st.street &= lab == lab[cx, cz]
    st.segs = [sg for sg in st.segs if st.street[(sg[0][0] + sg[1][0]) // 2, (sg[0][1] + sg[1][1]) // 2]]
    # wall ring, gates where the cardo and decumanus cross it
    inner = rect(shape, x0, z0, cw, cd)
    st.wall = rect(shape, x0 - WALL_T, z0 - WALL_T, cw + 2 * WALL_T, cd + 2 * WALL_T) & ~inner
    st.wall &= ~st.street
    st.gates = [((cx, z0 - WALL_T - 1), (0, -1)), ((cx, z0 + cd + WALL_T), (0, 1)),
                ((x0 - WALL_T - 1, cz), (-1, 0)), ((x0 + cw + WALL_T, cz), (1, 0))]
    # towers on the outer face every TOWER_EVERY blocks, none near a gate
    t = WALL_T + 2
    ring = [(x, z0 - t) for x in range(x0 - t, x0 + cw + t - TOWER + 1, TOWER_EVERY)] + \
           [(x, z0 + cd + t - TOWER) for x in range(x0 - t, x0 + cw + t - TOWER + 1, TOWER_EVERY)] + \
           [(x0 - t, z) for z in range(z0 - t, z0 + cd + t - TOWER + 1, TOWER_EVERY)] + \
           [(x0 + cw + t - TOWER, z) for z in range(z0 - t, z0 + cd + t - TOWER + 1, TOWER_EVERY)]
    st.tower = np.zeros(shape, dtype=bool)
    for x, z in ring:
        if all(abs(x + TOWER / 2 - g[0][0]) + abs(z + TOWER / 2 - g[0][1]) > 2 * TOWER + 2 for g in st.gates):
            st.tower |= rect(shape, x, z, TOWER, TOWER)
    st.tower &= ~inner
    st.wall &= ~st.tower
    st.walled = rect(shape, x0 - t, z0 - t, cw + 2 * t, cd + 2 * t)   # core + wall + tower zone
    # ring lane just outside the towers
    r = t + RING_W
    lane = rect(shape, x0 - r, z0 - r, cw + 2 * r, cd + 2 * r) & ~st.walled
    st.street |= lane & ~st.L["water"]
    for g, _ in st.gates:   # carry the main streets through the tower zone
        st.street |= stamp(shape, [g], GATE_W) & ~st.wall & ~st.tower


def gate_lanes(st, rng):
    """From each gate to a jittered stretch of the map edge on that side, routed by
    village.dijkstra (terrain-aware, bridges where needed)."""
    L = st.L
    W, D = L["h"].shape
    blocked = st.walled.copy()
    for (gx, gz), (dx, dz) in st.gates:
        start = (gx + dx * (WALL_T + RING_W + 1), gz + dz * (WALL_T + RING_W + 1))
        if not (0 <= start[0] < W and 0 <= start[1] < D):
            continue
        src = np.zeros((W, D), dtype=bool)
        mid = int(np.clip((gz if dx else gx) + rng.integers(-40, 41), 0, (D if dx else W) - 1))
        lo, hi = max(mid - 12, 0), mid + 13
        if dx:
            src[W - 1 if dx > 0 else 0, lo:hi] = True
        else:
            src[lo:hi, D - 1 if dz > 0 else 0] = True
        src &= ~L["water"]
        if not src.any():
            continue
        dist, parent, _ = dijkstra(L, src, blocked)
        if not np.isfinite(dist[start]):
            continue
        path = path_to_source(parent, D, start)
        st.street |= road(L, path + [(gx, gz)], GATE_W) & ~st.wall & ~st.tower
        st.segs += [(path[i], path[min(i + 8, len(path) - 1)]) for i in range(0, len(path) - 1, 8)]


def cut(cells, comp, rng):
    """One lane across a block, at right angles to its long axis (+- CUT_ANGLE),
    with a small wobble; stops where the block ends. Returns lane cells or None."""
    c = cells.mean(0)
    P = (cells - c).astype(float)
    _, _, V = np.linalg.svd(P, full_matrices=False)
    u = V[0]
    a = math.radians(rng.uniform(-CUT_ANGLE, CUT_ANGLE))
    d = np.array([-u[1] * math.cos(a) - u[0] * math.sin(a), u[0] * math.cos(a) - u[1] * math.sin(a)])
    n = np.array([-d[1], d[0]])
    start = c + u * rng.uniform(-0.15, 0.15) * np.ptp(P @ u)
    start = cells[np.abs(cells - start).sum(1).argmin()].astype(float)   # concave blocks: centroid may lie outside
    pts = []
    for sgn in (1, -1):
        lat, p, side = 0.0, start.copy(), []
        while True:
            q = tuple(np.floor(p + n * lat + 0.5).astype(int))
            if not (0 <= q[0] < comp.shape[0] and 0 <= q[1] < comp.shape[1]) or not comp[q]:
                break
            side.append(q)
            p += sgn * d * 0.5
            lat = float(np.clip(lat + rng.normal(0, 0.12), -2, 2))
        pts = side[::-1] + pts if sgn == -1 else side
    pts = list(dict.fromkeys(pts))
    if len(pts) < MIN_LANE:
        return None
    return pts


def subdivide(st, rng):
    """Cut every block outside the walls until it is no larger than T ~ U(BLOCK_T)."""
    shape = st.street.shape
    free = ~st.street & ~st.square & ~st.L["water"] & ~st.walled
    lab, _, _ = label(free)
    queue = list(groups(lab).values())
    while queue:
        cells = queue.pop()
        if len(cells) <= rng.uniform(*BLOCK_T):
            continue
        x0, z0 = cells.min(0)
        x1, z1 = cells.max(0) + 1
        comp = np.zeros(shape, dtype=bool)
        comp[tuple(cells.T)] = True
        for _ in range(CUT_TRIES):
            pts = cut(cells, comp, rng)
            if pts is not None:
                break
        else:
            continue
        lane = stamp(shape, pts, int(rng.integers(LANE_W[0], LANE_W[1] + 1))) & comp
        st.street |= lane
        st.segs.append((pts[0], pts[-1]))
        sub, _, _ = label((comp & ~lane)[x0:x1, z0:z1])
        queue += [g + (x0, z0) for g in groups(sub).values()]


def connect(st):
    """Join every street piece to the largest one by the cheapest terrain route."""
    L = st.L
    W, D = st.street.shape
    lab, sizes, _ = label(st.street | st.square)
    if len(sizes) <= 1:
        return
    main = lab == int(sizes.argmax()) + 1
    dist, parent, _ = dijkstra(L, main, st.walled & ~st.street)
    for i, cells in groups(lab).items():
        if i == int(sizes.argmax()) + 1:
            continue
        best = min(map(tuple, cells), key=lambda c: dist[c])
        if np.isfinite(dist[best]):
            path = path_to_source(parent, D, best)
            st.street |= road(L, path, 2) & ~st.wall & ~st.tower
            st.segs.append((path[0], path[-1]))


def squares(st, rng, n_blocks):
    """Small irregular squares at junctions, one per SQUARE_EVERY blocks."""
    shape = st.street.shape
    s = st.street
    arms = sum(np.roll(s, (dx * 4, dz * 4), (0, 1)).astype(int) for dx, dz in NEIGHBOURS)
    e = WALL_T + 2 + RING_W + 6
    x0, z0, cw, cd = st.core
    near_wall = rect(shape, x0 - e, z0 - e, cw + 2 * e, cd + 2 * e)
    cand = np.argwhere(s & (arms >= 3) & ~st.L["water"] & ~border(shape) & ~near_wall)
    chosen = [st.forum]
    for c in rng.permutation(cand):
        if len(chosen) > n_blocks // SQUARE_EVERY:
            break
        if min(abs(c[0] - a) + abs(c[1] - b) for a, b in chosen) < SQUARE_SPACING:
            continue
        chosen.append(tuple(c))
        area = rng.uniform(*SQUARE_AREA)
        for k in range(int(rng.integers(2, 4))):
            side = math.sqrt(area / (k + 1))
            sx = int(side * rng.uniform(0.7, 1.4))
            sz = max(4, int(area / (k + 1) / max(sx, 1)))
            ox, oz = rng.integers(-4, 5, size=2)
            st.square |= rect(shape, c[0] - sx // 2 + ox, c[1] - sz // 2 + oz, sx, sz) & ~st.L["water"] & ~st.walled
    lab, _, _ = label(st.square)   # drop square pieces split off from the streets (by water)
    st.square &= np.isin(lab, np.unique(lab[touching(st.street) & st.square]))


def plots(st, rng):
    """Blocks -> building band (depth DEPTH behind the frontage) -> plots by nearest
    frontage seed (layers.bfs); the rest of each block is courtyard."""
    shape = st.street.shape
    inner = rect(shape, *st.core)
    free = ~st.street & ~st.square & ~st.L["water"] & (~st.walled | inner) & ~st.wall & ~st.tower
    blab, bsizes, _ = label(free)
    reach = np.unique(blab[touching(st.street | st.square) & free])   # leftovers cut off from the streets stay gardens
    sliver = np.isin(blab, np.intersect1d(1 + np.flatnonzero(bsizes < SLIVER), reach))
    small = np.isin(blab, np.intersect1d(1 + np.flatnonzero((bsizes >= SLIVER) & (bsizes < MIN_BLOCK)), reach))
    st.street |= sliver
    st.square |= small
    free &= ~sliver & ~small
    blab, _, _ = label(free)
    st.block = blab
    front = free & touching(st.street | st.square)
    dist, _, _ = bfs(front, allowed=free)
    depth = rng.integers(DEPTH[0], DEPTH[1] + 1, size=blab.max() + 1)
    band = free & (dist < depth[blab])
    seed_id = np.zeros(shape, dtype=np.int32)
    taken = np.zeros(shape, dtype=bool)
    for x, z in rng.permutation(np.argwhere(front)):
        if taken[x, z]:
            continue
        seed_id[x, z] = seed_id.max() + 1
        r = int(rng.integers(FRONTAGE[0], FRONTAGE[1] + 1))
        box = (slice(max(x - r, 0), x + r + 1), slice(max(z - r, 0), z + r + 1))
        taken[box] |= blab[box] == blab[x, z]
    d, nx, nz = bfs(seed_id > 0, allowed=band)
    lab = np.where(np.isfinite(d), seed_id[np.clip(nx, 0, None), np.clip(nz, 0, None)], 0)
    sizes = np.bincount(lab.ravel())
    lab[(sizes < MIN_PLOT)[lab]] = 0
    st.plots = lab
    st.courtyard = free & (lab == 0)


def heights(st, rng):
    """Floors from the real distribution, smoothed once towards adjacent plots so a
    street reads as one height (+-1 floor)."""
    lab = st.plots
    ids = np.unique(lab[lab > 0])
    keys, p = list(FLOORS), np.array(list(FLOORS.values()))
    f = np.zeros(lab.max() + 1)
    f[ids] = rng.choice(keys, size=len(ids), p=p / p.sum())
    pairs = set()
    for a, b in ((lab[:-1], lab[1:]), (lab[:, :-1], lab[:, 1:])):
        m = (a != b) & (a > 0) & (b > 0)
        pairs |= set(zip(a[m].tolist(), b[m].tolist()))
    nbr = {i: [] for i in ids.tolist()}
    for a, b in pairs:
        nbr[a].append(b)
        nbr[b].append(a)
    f = np.array([f[i] if i not in nbr or not nbr[i] else SELF * f[i] + (1 - SELF) * np.mean(f[nbr[i]])
                  for i in range(len(f))])
    return np.clip(np.rint(f), min(keys), max(keys)).astype(int)


def plan(name, seed=0, L=None):
    L = L if L is not None else load(name)
    rng = np.random.default_rng(seed)
    shape = L["h"].shape
    st = SimpleNamespace(L=L, street=np.zeros(shape, dtype=bool), square=np.zeros(shape, dtype=bool), segs=[])
    st.core = place_core(L, rng)
    roman_core(st, rng)
    gate_lanes(st, rng)
    subdivide(st, rng)
    connect(st)
    n_blocks = len(groups(label(~st.street & ~st.square & ~L["water"] & ~st.walled)[0]))
    squares(st, rng, n_blocks)
    plots(st, rng)
    floors = heights(st, rng)
    st.placed = [{"type": "square", "fp": [st.forum[0] - FORUM[0] // 2, st.forum[1] - FORUM[1] // 2, *FORUM]}]
    for i, cells in groups(st.plots).items():
        (x0, z0), (x1, z1) = cells.min(0), cells.max(0)
        st.placed.append({"type": "plot", "id": i, "fp": [int(x0), int(z0), int(x1 - x0 + 1), int(z1 - z0 + 1)],
                          "floors": int(floors[i]), "material": MATERIALS[int(rng.integers(len(MATERIALS)))],
                          "roof": "pitched" if rng.random() < PITCHED else "flat"})
    return {"map": name, "seed": seed, "method": "gotic", "state": st}


def summary(P):
    st = P["state"]
    blocks = np.bincount(st.block.ravel())[1:]
    pl = [p for p in st.placed if p["type"] == "plot"]
    return {"core": list(map(int, st.core)), "blocks": int((blocks > 0).sum()),
            "block_area_median": float(np.median(blocks[blocks > 0])), "plots": len(pl),
            "floors_median": float(np.median([p["floors"] for p in pl])),
            "street_share": round(float((st.street | st.square)[~st.L["water"]].mean()), 3),
            "bridge_cells": int((st.street & st.L["water"]).sum()),
            "squares": int(len(label(st.square)[1]))}


def check(P):
    """Plan invariants (G1-G2 self-test)."""
    st = P["state"]
    _, sizes, _ = label(st.street | st.square)
    assert len(sizes) == 1, f"street network in {len(sizes)} pieces: {sorted(sizes)[-5:]}"
    near_street = touching(st.street | st.square)
    for i, cells in groups(st.plots).items():
        assert near_street[tuple(cells.T)].any(), f"plot {i} has no street frontage"
    out = np.bincount(st.block[~rect(st.street.shape, *st.core)].ravel())[1:]
    assert out.max() <= BLOCK_T[1], f"block of {out.max()} cells outside the core"
    assert not (st.plots > 0)[st.street | st.square | st.L["water"] | st.wall | st.tower].any()


def selftest():
    L = load("gotic256")
    a, b = plan("gotic256", 0, L), plan("gotic256", 0, L)
    check(a)
    assert (a["state"].plots == b["state"].plots).all() and a["state"].placed == b["state"].placed, "not deterministic"
    print("gotic selftest ok", summary(a))


def figure(seed=0):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    P = plan("gotic256", seed)
    st = P["state"]
    W, D = st.street.shape
    img = np.ones((W, D, 3)) * (0.78, 0.86, 0.70)
    rng = np.random.default_rng(1)
    pal = rng.uniform(0.45, 0.85, size=(st.plots.max() + 1, 3)) * (1.0, 0.8, 0.6)
    img[st.plots > 0] = pal[st.plots[st.plots > 0]]
    img[st.courtyard] = (0.62, 0.74, 0.52)
    img[st.street] = (0.97, 0.95, 0.88)
    img[st.square] = (0.93, 0.85, 0.60)
    img[st.L["water"]] = (0.35, 0.55, 0.85)
    img[st.street & st.L["water"]] = (0.55, 0.40, 0.25)
    img[st.wall] = (0.30, 0.30, 0.30)
    img[st.tower] = (0.10, 0.10, 0.10)
    real = json.loads((HERE / "results" / "gotic_real.json").read_text())
    gen, ent, between = directions(st.segs)
    fig, ax = plt.subplots(1, 2, figsize=(16, 8), gridspec_kw={"width_ratios": [2, 1]})
    ax[0].imshow(img.transpose(1, 0, 2), origin="lower", interpolation="nearest")
    ax[0].set_title(f"gotic256 seed {seed}: plots (ochre), courtyards (green), streets, squares, wall and towers")
    k = np.arange(len(gen)) * 180 / len(gen)
    ax[1].bar(k - 2, real["direction_hist"], width=4, label=f"real (entropy {real['direction_entropy']} bits, "
              f"peaks {real['direction_between_peaks']:.0f} deg apart)")
    ax[1].bar(k + 2, gen, width=4, label=f"generated (entropy {ent:.2f} bits, peaks {between:.0f} deg apart)")
    ax[1].set_xlabel("street direction relative to the main direction (degrees)")
    ax[1].set_ylabel("share of street length")
    ax[1].legend(fontsize=8)
    fig.tight_layout()
    out = HERE / "images" / f"gotic_plan_s{seed}.png"
    fig.savefig(out, dpi=100)
    print(out.relative_to(HERE), summary(P))


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    elif sys.argv[1:2] == ["--figure"]:
        figure(int(sys.argv[2]) if len(sys.argv) > 2 else 0)
    else:
        sys.exit(__doc__)
