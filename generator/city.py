"""City mode: gotic.plan driven by a profile (profiles/<city>.json), robust to terrain.

    from city import plan, profile
    P = plan("hills256", seed=0, prof=profile("naples"))

Differences from gotic.py (frozen; this is a profile-driven copy, every RNG call in the same order):
  - the constants that describe a town (CORE, FORUM, BLOCK_T, DEPTH, FRONTAGE, FLOORS, MATERIALS,
    PITCHED, SQUARE_AREA, DROP) come from the profile;
  - the walled core is tried at full size first, exactly as gotic.place_core; only if no site exists it is
    shrunk in steps of 10% down to profile["core_min"] (default 50%) before failing; the forum shrinks with it;
  - growth_radius (optional, blocks; default none): the town grows only within this distance of the core
    centre, made irregular by growth_soft (0-1, share of the radius; seeded noise) and kept GROWTH_EDGE
    blocks from the map edge; outside it the land stays natural and only the gate lanes run on to the
    edge, so an outer wall (outer_wall.py) can close round the town. With no radius the plan is unchanged;
  - roman: false gives an organic core: a market square (FORUM) on the flattest central site, with a
    street stub on each side from which the gate lanes leave; no wall, towers or grid.
With profiles/barcelona.json and a full-size core the plan equals gotic.plan (selftest: seeds 0, 10, 14).

  ../../.venv/bin/python city.py --selftest
  ../../.venv/bin/python city.py --figure MAP PROFILE SEED     # images/city_<map>_<profile>_s<seed>.png
"""

import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from gotic import (GATE_W, GRID_W, JITTER, MAIN_W, MIN_BLOCK, MIN_PLOT, NEIGHBOURS, RING_W, SELF, SLIVER,
                   SQUARE_EVERY, SQUARE_SPACING, TOWER, TOWER_EVERY, WALL_T, CUT_TRIES, LANE_W,
                   cut, groups, rect, road, stamp, touching)
from gotic_stats import label
from layers import bfs, load
from village import border, dijkstra, path_to_source

HERE = Path(__file__).resolve().parent
STEPS = (1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2)   # down to the profile's core_min (compact 0.5, real 0.2)
GROWTH_EDGE = 12            # with a growth radius, the town keeps this many blocks from the map edge
# MSCAI-36 (bpm > 1): open space along the Roman wall, in metres. Inside, the intervallum: a paved ring street
# (the via sagularis) along the inner face; outside, the pomerium: no blocks or plots within POMERIUM of the towers'
# outer face (the ring lane, then open ground). Reserved before blocks and plots are cut.
INTERVALLUM = 9
POMERIUM = 16
# MSCAI-25: street widths and block size (pack "streets", make_city only). The defaults are gotic's constants,
# so plan(..., streets=None) is the plan as before, byte for byte (page 5 and the frozen experiment use that).
STREETS = {"lane_w": LANE_W, "main_w": MAIN_W, "grid_w": GRID_W, "gate_w": GATE_W, "ring_w": RING_W,
           "link_w": 2,           # gotic.connect's road width
           "block_scale": 1.0,    # multiplies the profile's block_t: blocks are cut while larger
           # MSCAI-28: Roman wall geometry and the real-scale plan options (pack "real_scale" "streets"); the
           # defaults are gotic's constants and the plan as before
           "wall_t": WALL_T,      # Roman wall thickness
           "tower_w": TOWER,      # tower width along the wall
           "tower_out": 2,        # tower projection beyond the wall's outer face (tower depth = wall_t + tower_out)
           "tower_every": TOWER_EVERY,   # tower spacing along the wall (start to start)
           "insula": None,        # None: grid lines at the core's quarters (gotic); a number: one line every insula
           "square_rect": False,  # True: each square one rectangle, area drawn from the profile's square_quantiles
           "straight_bridges": False,   # True: every water crossing a straight bridge along one axis (road_real)
           # MSCAI-32: blocks per metre (citypack.per_metre sets it); gotic's cell constants used by the plan (JITTER,
           # SQUARE_SPACING, the gate-lane offsets, BRIDGE_MIN_W, the square margins) times bpm, its areas (MIN_PLOT,
           # SLIVER, MIN_BLOCK) times bpm squared; 1 is the plan as before
           "bpm": 1}


def street_settings(s=None):
    """STREETS updated by a pack's "streets" dict; unknown keys are an error."""
    bad = set(s or {}) - set(STREETS)
    if bad:
        raise KeyError(f"unknown street settings: {sorted(bad)}")
    w = SimpleNamespace(**{**STREETS, **(s or {})})
    w.lane_w = tuple(w.lane_w)
    return w


def profile(name):
    p = json.loads((HERE / "profiles" / f"{name}.json").read_text())
    p["floors"] = {int(k): v for k, v in p["floors"].items()}   # JSON keys are strings; order kept
    return SimpleNamespace(**p)


def sites(L, rng, size, margin, edge=None, need=0.98, water=None):
    """gotic.place_core for any rectangle size and margin: list of candidates scored on relief and
    distance to the map centre (rng used only when there is at least one candidate). `edge` (default
    `margin`) is the least distance from the rectangle to the map edge. `need`: least buildable share of the
    rectangle with its margin (gotic 0.98; a profile's site_buildable, MSCAI-28: no 360 x 300 site in the
    surveyed GDMC worlds is 98% buildable, the best about 95%). `water`: if given, the most water share inside the
    rectangle itself (a profile's site_water), so a relaxed `need` does not put a river through the town."""
    W, D = L["h"].shape
    m = margin
    e = m if edge is None else edge
    rows = []
    for cw, cd in (size, size[::-1]):
        for x0 in range(e, W - cw - e + 1, 4):
            for z0 in range(e, D - cd - e + 1, 4):
                if L["buildable"][x0 - m:x0 + cw + m, z0 - m:z0 + cd + m].mean() < need:
                    continue
                if water is not None and L["water"][x0:x0 + cw, z0:z0 + cd].mean() > water:
                    continue
                rows.append((float(L["h"][x0:x0 + cw, z0:z0 + cd].std()),
                             math.hypot(x0 + cw / 2 - W / 2, z0 + cd / 2 - D / 2), x0, z0, cw, cd))
    if not rows:
        return None
    a = np.array([r[:2] for r in rows])
    score = a[:, 0] / max(a[:, 0].max(), 1e-9) + a[:, 1] / max(a[:, 1].max(), 1e-9) + 0.2 * rng.random(len(rows))
    return rows[int(score.argmin())][2:]


def place_core(L, rng, p, ring_w=RING_W, gate_w=GATE_W, w=None):
    """Full size first (as gotic), then shrink. Returns (site, scale) or raises. With a growth radius the
    core is first kept GROWTH_EDGE further from the map edge (room for the outer wall); if no size fits
    that way, the usual margin is tried."""
    base = tuple(p.core) if p.roman else tuple(p.forum)
    t = WALL_T + 2 if w is None else w.wall_t + w.tower_out
    m = t + ring_w + 1 if p.roman else gate_w + 4
    need = getattr(p, "site_buildable", 0.98)
    lo = getattr(p, "core_min", 0.5)
    edges = (None,) if getattr(p, "growth_radius", None) is None else (m + GROWTH_EDGE, None)
    for edge in edges:
        for s in STEPS:
            if s < lo - 1e-9:
                break
            size = tuple(int(round(v * s / 2)) * 2 for v in base) if s < 1 else base
            site = sites(L, rng, size, m, edge, need, getattr(p, "site_water", None))
            if site is not None:
                return site, s
    raise RuntimeError("no site for the " + ("Roman core" if p.roman else "market square") + f" even at {lo:.0%}")


def outside(shape, centre, p, seed):
    """Cells beyond the growth limit: farther than growth_radius * (1 + growth_soft * noise(angle)) from
    the centre, or within GROWTH_EDGE of the map edge. All False when the profile has no growth_radius.
    The noise is a sum of four low harmonics with random phases (own rng, so the plan's draws are unchanged)."""
    r = getattr(p, "growth_radius", None)
    if r is None:
        return np.zeros(shape, dtype=bool)
    rng = np.random.default_rng(50_000 + seed)
    x, z = np.meshgrid(np.arange(shape[0]), np.arange(shape[1]), indexing="ij")
    th = np.arctan2(z - centre[1], x - centre[0])
    k = np.arange(2, 6)
    amp, ph = rng.normal(0, 1, k.size) / k, rng.uniform(0, 2 * math.pi, k.size)
    wob = sum(a * np.cos(n * th + f) for a, n, f in zip(amp, k, ph))
    wob /= max(np.abs(wob).max(), 1e-9)
    out = np.hypot(x - centre[0], z - centre[1]) > r * (1 + getattr(p, "growth_soft", 0.0) * wob)
    e = GROWTH_EDGE
    out[:e] = out[-e:] = True
    out[:, :e] = out[:, -e:] = True
    return out


def roman_core(st, rng, p, forum):
    """gotic.roman_core with DROP and the (possibly scaled) forum from the profile."""
    x0, z0, cw, cd = st.core
    shape = st.street.shape
    w = st.w
    MAIN_W, GRID_W, GATE_W, RING_W = w.main_w, w.grid_w, w.gate_w, w.ring_w
    WALL_T, TW = w.wall_t, w.tower_w
    j = lambda: int(rng.integers(-JITTER * w.bpm, JITTER * w.bpm + 1))
    cx, cz = x0 + cw // 2 + j(), z0 + cd // 2 + j()
    st.forum = (cx, cz)
    if w.insula is None:
        gx = sorted([x0 + cw // 4 + j(), x0 + 3 * cw // 4 + j()])
        gz = sorted([z0 + cd // 4 + j(), z0 + 3 * cd // 4 + j()])
    else:       # MSCAI-28: a line every insula from the cardo and decumanus outwards, none beside them or the wall
        def lines(c, a, b):
            out = []
            for sgn in (-1, 1):
                k = 1
                while a + w.insula // 2 < c + sgn * k * w.insula < b - w.insula // 2:
                    out.append(c + sgn * k * w.insula + j())
                    k += 1
            return sorted(out)
        gx, gz = lines(cx, x0, x0 + cw), lines(cz, z0, z0 + cd)
    st.street |= rect(shape, cx - MAIN_W // 2, z0 - WALL_T, MAIN_W, cd + 2 * WALL_T)
    st.street |= rect(shape, x0 - WALL_T, cz - MAIN_W // 2, cw + 2 * WALL_T, MAIN_W)
    st.segs += [((cx, z0), (cx, z0 + cd)), ((x0, cz), (x0 + cw, cz))]
    for x in gx:
        cuts = [z0] + sorted(gz + [cz]) + [z0 + cd]
        for a, b in zip(cuts, cuts[1:]):
            if rng.random() >= p.drop:
                st.street |= rect(shape, x - GRID_W // 2, a, GRID_W, b - a)
                st.segs.append(((x, a), (x, b)))
    for z in gz:
        cuts = [x0] + sorted(gx + [cx]) + [x0 + cw]
        for a, b in zip(cuts, cuts[1:]):
            if rng.random() >= p.drop:
                st.street |= rect(shape, a, z - GRID_W // 2, b - a, GRID_W)
                st.segs.append(((a, z), (b, z)))
    st.square |= rect(shape, cx - forum[0] // 2, cz - forum[1] // 2, *forum)
    st.intervallum = np.zeros(shape, dtype=bool)
    if w.bpm > 1:           # MSCAI-36: the via sagularis round the inside of the wall (joined by cardo and decumanus)
        v = INTERVALLUM * w.bpm
        st.intervallum = rect(shape, x0, z0, cw, cd) & ~rect(shape, x0 + v, z0 + v, cw - 2 * v, cd - 2 * v)
        st.street |= st.intervallum
    lab, _, _ = label(st.street | st.square)
    st.street &= lab == lab[cx, cz]
    st.segs = [sg for sg in st.segs if st.street[(sg[0][0] + sg[1][0]) // 2, (sg[0][1] + sg[1][1]) // 2]]
    inner = rect(shape, x0, z0, cw, cd)
    st.wall = rect(shape, x0 - WALL_T, z0 - WALL_T, cw + 2 * WALL_T, cd + 2 * WALL_T) & ~inner
    st.wall &= ~st.street
    st.gates = [((cx, z0 - WALL_T - 1), (0, -1)), ((cx, z0 + cd + WALL_T), (0, 1)),
                ((x0 - WALL_T - 1, cz), (-1, 0)), ((x0 + cw + WALL_T, cz), (1, 0))]
    t = WALL_T + w.tower_out        # tower depth: through the wall and projecting beyond it (gotic: 4 x 4)
    E = w.tower_every
    ring = [(x, z0 - t, TW, t) for x in range(x0 - t, x0 + cw + t - TW + 1, E)] + \
           [(x, z0 + cd, TW, t) for x in range(x0 - t, x0 + cw + t - TW + 1, E)] + \
           [(x0 - t, z, t, TW) for z in range(z0 - t, z0 + cd + t - TW + 1, E)] + \
           [(x0 + cw, z, t, TW) for z in range(z0 - t, z0 + cd + t - TW + 1, E)]
    st.tower = np.zeros(shape, dtype=bool)
    for x, z, a, b in ring:
        if all(abs(x + a / 2 - g[0][0]) + abs(z + b / 2 - g[0][1]) > 2 * TW + 2 for g in st.gates):
            st.tower |= rect(shape, x, z, a, b)
    st.tower &= ~inner
    st.wall &= ~st.tower
    st.walled = rect(shape, x0 - t, z0 - t, cw + 2 * t, cd + 2 * t)
    r = t + RING_W
    lane = rect(shape, x0 - r, z0 - r, cw + 2 * r, cd + 2 * r) & ~st.walled
    st.street |= lane & ~st.L["water"]
    if w.bpm > 1:           # MSCAI-36: the pomerium beyond the ring lane stays open ground (no blocks, plots, squares)
        o = t + POMERIUM * w.bpm
        st.outside = st.outside | (rect(shape, x0 - o, z0 - o, cw + 2 * o, cd + 2 * o) & ~st.walled & ~st.street)
    for g, _ in st.gates:
        st.street |= stamp(shape, [g], GATE_W) & ~st.wall & ~st.tower


def market_core(st):
    """Organic core: the market square itself, a street stub on each side reaching past the point
    where gotic.gate_lanes starts its routes. No wall, towers or grid."""
    x0, z0, cw, cd = st.core
    shape = st.street.shape
    st.forum = (x0 + cw // 2, z0 + cd // 2)
    cx, cz = st.forum
    st.square |= rect(shape, x0, z0, cw, cd)
    GATE_W = st.w.gate_w
    n = st.w.wall_t + st.w.ring_w + 3
    h = GATE_W // 2
    st.street |= rect(shape, cx - h, z0 - n, GATE_W, n) | rect(shape, cx - h, z0 + cd, GATE_W, n)
    st.street |= rect(shape, x0 - n, cz - h, n, GATE_W) | rect(shape, x0 + cw, cz - h, n, GATE_W)
    st.street &= ~st.L["water"]
    st.gates = [((cx, z0 - 1), (0, -1)), ((cx, z0 + cd), (0, 1)), ((x0 - 1, cz), (-1, 0)), ((x0 + cw, cz), (1, 0))]
    st.wall = np.zeros(shape, dtype=bool)
    st.tower = np.zeros(shape, dtype=bool)
    st.walled = np.zeros(shape, dtype=bool)


def road_w(L, path, w, default):
    """gotic.road, which bridges water with the path alone (one cell, joined only corner to corner where the
    path turns). Wider than gotic's `default`, the bridge is 3 wide so walkers and a car can cross it and a
    market stall at the bridge head cannot cut the crossing."""
    if w == default:
        return road(L, path, w)
    return road(L, path, w) | (stamp(L["h"].shape, path, 3) & L["water"])


BRIDGE_MIN_W = 4       # straight bridges are at least this wide


def land_path(L, a, b, pad=24):
    """Shortest 4-connected path from a to b over land (no water), within their bounding box plus pad; None if none."""
    from collections import deque
    W, D = L["h"].shape
    x0, x1 = max(min(a[0], b[0]) - pad, 0), min(max(a[0], b[0]) + pad, W - 1)
    z0, z1 = max(min(a[1], b[1]) - pad, 0), min(max(a[1], b[1]) + pad, D - 1)
    par = {a: None}
    q = deque([a])
    while q:
        c = q.popleft()
        if c == b:
            out = []
            while c is not None:
                out.append(c)
                c = par[c]
            return out[::-1]
        for dx, dz in NEIGHBOURS:
            n = (c[0] + dx, c[1] + dz)
            if x0 <= n[0] <= x1 and z0 <= n[1] <= z1 and n not in par and not L["water"][n]:
                par[n] = c
                q.append(n)
    return None


def straighten(L, path, pad=24):
    """MSCAI-28: each water crossing of a routed path replaced by a straight run along one axis from the last land
    cell before the water to the first land cell beyond it on that axis, then a land path to where the route went
    on. Returns (path, spans), spans the straight runs (bank cell to bank cell). A crossing that cannot be
    straightened (no land within three times its length on the axis, or no land path back) is kept."""
    W, D = L["h"].shape
    water = L["water"]
    out, spans, i = [], [], 0
    path = [tuple(map(int, c)) for c in path]
    while i < len(path):
        c = path[i]
        if not water[c] or i == 0:
            out.append(c)
            i += 1
            continue
        j = i
        while j < len(path) and water[path[j]]:
            j += 1
        if j == len(path):
            out += path[i:]
            break
        a, b = path[i - 1], path[j]
        dx, dz = b[0] - a[0], b[1] - a[1]
        run, ok = None, False
        for d in sorted({(int(np.sign(dx)), 0), (0, int(np.sign(dz)))} - {(0, 0)},
                        key=lambda d: -abs(dx * d[0] + dz * d[1])):   # the main direction first, the shorter run wins
            r, k = [a], 1
            while k <= 3 * (j - i) + 10:
                n = (a[0] + d[0] * k, a[1] + d[1] * k)
                if not (0 <= n[0] < W and 0 <= n[1] < D):
                    break
                r.append(n)
                if not water[n]:
                    if k > 1 and (run is None or len(r) < len(run)):     # k == 1: this way does not cross
                        run, ok = r, True
                    break
                k += 1
        back = land_path(L, run[-1], b, pad) if ok else None
        if back is None:
            out += path[i:j]
            i = j
            continue
        out += run[1:] + back[1:]
        spans.append(run)
        i = j + 1
    return out, spans


def road_real(st, path, w):
    """A routed path widened to w, its water crossings straight bridges (straighten) at least BRIDGE_MIN_W wide;
    each bridge recorded in st.bridges (cells, axis, the two bank cells)."""
    L = st.L
    shape = L["h"].shape
    path, spans = straighten(L, path, 24 * st.w.bpm)
    out = stamp(shape, path, w) & ~L["water"]
    bridged = {c for run in spans for c in run}
    wet = [c for c in path if L["water"][c] and c not in bridged]
    if wet:                                            # a crossing that could not be straightened, as road_w
        out |= stamp(shape, wet, 3) & L["water"]
    for run in spans:
        bw = max(w, BRIDGE_MIN_W * st.w.bpm)
        mask = stamp(shape, run, bw)
        out |= mask
        st.bridges.append({"cells": run, "axis": (run[1][0] - run[0][0], run[1][1] - run[0][1]), "w": bw})
    return out


def gate_lanes(st, rng):
    """gotic.gate_lanes with the street settings' gate_w and ring_w (same RNG calls)."""
    L = st.L
    W, D = L["h"].shape
    blocked = st.walled.copy()
    for (gx, gz), (dx, dz) in st.gates:
        k = st.w.wall_t + st.w.ring_w + 1
        start = (gx + dx * k, gz + dz * k)
        if not (0 <= start[0] < W and 0 <= start[1] < D):
            continue
        src = np.zeros((W, D), dtype=bool)
        q = st.w.bpm
        mid = int(np.clip((gz if dx else gx) + rng.integers(-40 * q, 40 * q + 1), 0, (D if dx else W) - 1))
        lo, hi = max(mid - 12 * q, 0), mid + 12 * q + 1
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
        r = road_real(st, path + [(gx, gz)], st.w.gate_w) if st.w.straight_bridges else \
            road_w(L, path + [(gx, gz)], st.w.gate_w, GATE_W)
        st.street |= r & ~st.wall & ~st.tower
        st.segs += [(path[i], path[min(i + 8, len(path) - 1)]) for i in range(0, len(path) - 1, 8)]


def connect(st):
    """gotic.connect with the street settings' link_w."""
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
            r = road_real(st, path, st.w.link_w) if st.w.straight_bridges else road_w(L, path, st.w.link_w, 2)
            st.street |= r & ~st.wall & ~st.tower
            st.segs.append((path[0], path[-1]))
    if st.w.bpm > 1:        # MSCAI-36: a piece no link reaches (florence m1024_11, at the map's edge) and the ground
        lab, sizes, _ = label(st.street | st.square)            # round it are left as open ground, no houses
        cut = (lab > 0) & (lab != int(sizes.argmax()) + 1)
        if cut.any():
            st.street &= ~cut
            st.square &= ~cut
            flab, _, _ = label(~st.street & ~st.square & ~L["water"] & ~st.walled)
            near = np.setdiff1d(flab[touching(cut)], [0])
            st.outside = (st.outside if getattr(st, "outside", None) is not None else cut) | cut | np.isin(flab, near)
            st.segs = [sg for sg in st.segs if st.street[(sg[0][0] + sg[1][0]) // 2, (sg[0][1] + sg[1][1]) // 2]]


def subdivide(st, rng, p):
    """gotic.subdivide with BLOCK_T from the profile (times block_scale) and the lane width from the settings."""
    shape = st.street.shape
    free = ~st.street & ~st.square & ~st.L["water"] & ~st.walled & ~st.outside
    lab, _, _ = label(free)
    queue = list(groups(lab).values())
    while queue:
        cells = queue.pop()
        if len(cells) <= rng.uniform(*p.block_t) * st.w.block_scale:
            continue
        x0, z0 = cells.min(0)
        x1, z1 = cells.max(0) + 1
        comp = np.zeros(shape, dtype=bool)
        comp[tuple(cells.T)] = True
        for _ in range(CUT_TRIES * (4 if st.w.square_rect else 1)):   # real scale: larger maps, longer blocks
            pts = cut(cells, comp, rng)
            if pts is not None:
                break
        else:
            continue
        lane = stamp(shape, pts, int(rng.integers(st.w.lane_w[0], st.w.lane_w[1] + 1))) & comp
        st.street |= lane
        st.segs.append((pts[0], pts[-1]))
        sub, _, _ = label((comp & ~lane)[x0:x1, z0:z1])
        queue += [g + (x0, z0) for g in groups(sub).values()]


def squares(st, rng, n_blocks, p):
    """gotic.squares with SQUARE_AREA from the profile."""
    shape = st.street.shape
    s = st.street
    q = st.w.bpm
    arms = sum(np.roll(s, (dx * 4 * q, dz * 4 * q), (0, 1)).astype(int) for dx, dz in NEIGHBOURS)
    e = st.w.wall_t + st.w.tower_out + st.w.ring_w + 6 * q
    x0, z0, cw, cd = st.core
    near_wall = rect(shape, x0 - e, z0 - e, cw + 2 * e, cd + 2 * e)
    cand = np.argwhere(s & (arms >= 3) & ~st.L["water"] & ~border(shape) & ~near_wall & ~st.outside)
    chosen = [st.forum]
    if st.w.square_rect:
        return rect_squares(st, rng, n_blocks, p, cand)
    for c in rng.permutation(cand):
        if len(chosen) > n_blocks // SQUARE_EVERY:
            break
        if min(abs(c[0] - a) + abs(c[1] - b) for a, b in chosen) < SQUARE_SPACING * q:
            continue
        chosen.append(tuple(c))
        area = rng.uniform(*p.square_area)
        for k in range(int(rng.integers(2, 4))):
            side = math.sqrt(area / (k + 1))
            sx = int(side * rng.uniform(0.7, 1.4))
            sz = max(4, int(area / (k + 1) / max(sx, 1)))
            ox, oz = rng.integers(-4, 5, size=2)
            st.square |= rect(shape, c[0] - sx // 2 + ox, c[1] - sz // 2 + oz, sx, sz) & ~st.L["water"] & ~st.walled & ~st.outside
    lab, _, _ = label(st.square)
    st.square &= np.isin(lab, np.unique(lab[touching(st.street) & st.square]))


QUANTILES = (0.05, 0.25, 0.5, 0.75, 0.95)   # the measured quantiles in results/city_real.json
SEEK = 400                                  # junctions tried for one square before it is dropped


def square_area(rng, q):
    """MSCAI-28: an area drawn from the measured square-area quantiles q (5, 25, 50, 75, 95%), log-linear between them."""
    return float(np.exp(np.interp(rng.uniform(QUANTILES[0], QUANTILES[-1]), QUANTILES, np.log(q))))


def rect_squares(st, rng, n_blocks, p, cand):
    """MSCAI-28 (square_rect): each square is one rectangle (aspect 1 to 1.6) centred on a junction, its area drawn
    from the profile's measured square_quantiles; squares keep SQUARE_SPACING clear of each other and the forum.
    The area is drawn first and the junctions are then tried in turn (up to SEEK) until the whole rectangle fits on
    dry land outside the Roman wall, so large squares are not lost more often than small ones."""
    shape = st.street.shape
    x0, z0, cw, cd = st.core
    bad = st.L["water"] | st.walled | st.outside
    chosen = [(*st.forum, cw // 2, cd // 2)]          # centre and half sizes; the forum counts as a square
    st.square_rects = []
    cand = rng.permutation(cand)
    i = 0
    while len(chosen) <= n_blocks // SQUARE_EVERY and i < len(cand):
        area = square_area(rng, p.square_quantiles)
        a = rng.uniform(1.0, 1.6)
        sx = max(6 * st.w.bpm, int(round(math.sqrt(area * a))))
        sz = max(6 * st.w.bpm, int(round(area / sx)))
        if rng.random() < 0.5:
            sx, sz = sz, sx
        for k in range(i, min(i + SEEK, len(cand))):
            c = cand[k]
            u0, v0 = int(c[0]) - sx // 2, int(c[1]) - sz // 2
            if u0 < 0 or v0 < 0 or u0 + sx > shape[0] or v0 + sz > shape[1] or bad[u0:u0 + sx, v0:v0 + sz].any():
                continue
            sp = SQUARE_SPACING * st.w.bpm
            if any(abs(c[0] - u) < hu + sx // 2 + sp and abs(c[1] - v) < hv + sz // 2 + sp
                   for u, v, hu, hv in chosen):
                continue
            chosen.append((int(c[0]), int(c[1]), sx // 2, sz // 2))
            st.square[u0:u0 + sx, v0:v0 + sz] = True
            st.square_rects.append([u0, v0, sx, sz])
            i = k + 1
            break
        else:
            i += SEEK
    lab, _, _ = label(st.square)
    st.square &= np.isin(lab, np.unique(lab[touching(st.street) & st.square]))


def plots(st, rng, p):
    """gotic.plots with DEPTH and FRONTAGE from the profile."""
    shape = st.street.shape
    inner = rect(shape, *st.core)
    free = ~st.street & ~st.square & ~st.L["water"] & (~st.walled | inner) & ~st.wall & ~st.tower & ~st.outside
    if getattr(st, "reserved", None) is not None:      # MSCAI-36: church precincts, landmarks, the aqueduct's strip
        free &= ~st.reserved
    a2 = st.w.bpm ** 2
    blab, bsizes, _ = label(free)
    reach = np.unique(blab[touching(st.street | st.square) & free])
    sliver = np.isin(blab, np.intersect1d(1 + np.flatnonzero(bsizes < SLIVER * a2), reach))
    small = np.isin(blab, np.intersect1d(1 + np.flatnonzero((bsizes >= SLIVER * a2) & (bsizes < MIN_BLOCK * a2)), reach))
    st.street |= sliver
    if st.w.square_rect:        # MSCAI-28: small leftovers are paved with the street, so every square is a planned one
        st.street |= small
    else:
        st.square |= small
    free &= ~sliver & ~small
    if st.w.square_rect:        # MSCAI-28: a paved leftover cut off from the network (by water) is left unpaved
        lab, sizes, _ = label(st.street | st.square)
        st.street &= (lab == int(sizes.argmax()) + 1) | (st.L["water"] if st.w.bpm == 1 else False)
        if st.w.bpm > 1:        # MSCAI-32: a bridge cut off from the network (by the Roman wall: m1024_08) goes too
            st.bridges = [b for b in st.bridges if any(st.street[tuple(c)] for c in b["cells"])]
    blab, _, _ = label(free)
    st.block = blab
    front = free & touching(st.street | st.square)
    dist, _, _ = bfs(front, allowed=free)
    depth = rng.integers(p.depth[0], p.depth[1] + 1, size=blab.max() + 1)
    band = free & (dist < depth[blab])
    seed_id = np.zeros(shape, dtype=np.int32)
    taken = np.zeros(shape, dtype=bool)
    for x, z in rng.permutation(np.argwhere(front)):
        if taken[x, z]:
            continue
        seed_id[x, z] = seed_id.max() + 1
        r = int(rng.integers(p.frontage[0], p.frontage[1] + 1))
        box = (slice(max(x - r, 0), x + r + 1), slice(max(z - r, 0), z + r + 1))
        taken[box] |= blab[box] == blab[x, z]
    d, nx, nz = bfs(seed_id > 0, allowed=band)
    lab = np.where(np.isfinite(d), seed_id[np.clip(nx, 0, None), np.clip(nz, 0, None)], 0)
    sizes = np.bincount(lab.ravel())
    lab[(sizes < MIN_PLOT * a2)[lab]] = 0
    st.plots = lab
    st.courtyard = free & (lab == 0)


def heights(st, rng, p):
    """gotic.heights with FLOORS from the profile."""
    lab = st.plots
    ids = np.unique(lab[lab > 0])
    keys, pr = list(p.floors), np.array(list(p.floors.values()))
    f = np.zeros(lab.max() + 1)
    f[ids] = rng.choice(keys, size=len(ids), p=pr / pr.sum())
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


def plan(name, seed=0, prof=None, L=None, streets=None, reserved=None):
    """streets: a pack's "streets" dict over STREETS (make_city); None gives the plan as before.
    reserved (MSCAI-36): cells no plot may take (read by plots() only, so streets and squares are the same plan's)."""
    p = prof if prof is not None else profile("barcelona")
    L = L if L is not None else load(name)
    rng = np.random.default_rng(seed)
    shape = L["h"].shape
    st = SimpleNamespace(L=L, street=np.zeros(shape, dtype=bool), square=np.zeros(shape, dtype=bool), segs=[])
    st.w = street_settings(streets)
    st.bridges = []
    st.reserved = reserved
    st.core, scale = place_core(L, rng, p, st.w.ring_w, st.w.gate_w, st.w)
    forum = tuple(p.forum) if scale == 1 else tuple(max(6, int(round(v * scale))) for v in p.forum)
    st.outside = outside(shape, (st.core[0] + st.core[2] / 2, st.core[1] + st.core[3] / 2), p, seed)
    if p.roman:
        roman_core(st, rng, p, forum)
    else:
        forum = st.core[2:]
        market_core(st)
    gate_lanes(st, rng)
    subdivide(st, rng, p)
    connect(st)
    n_blocks = len(groups(label(~st.street & ~st.square & ~L["water"] & ~st.walled)[0]))
    squares(st, rng, n_blocks, p)
    plots(st, rng, p)
    floors = heights(st, rng, p)
    st.placed = [{"type": "square", "fp": [st.forum[0] - forum[0] // 2, st.forum[1] - forum[1] // 2, *forum]}]
    for i, cells in groups(st.plots).items():
        (x0, z0), (x1, z1) = cells.min(0), cells.max(0)
        st.placed.append({"type": "plot", "id": i, "fp": [int(x0), int(z0), int(x1 - x0 + 1), int(z1 - z0 + 1)],
                          "floors": int(floors[i]), "material": p.materials[int(rng.integers(len(p.materials)))],
                          "roof": "pitched" if rng.random() < p.pitched else "flat"})
    core = "none (market square)" if not p.roman else ("full" if scale == 1 else f"shrunk to {scale:.0%}")
    return {"map": name, "seed": seed, "method": f"city_{p.name}", "state": st, "profile": p.name,
            "core_used": core, "core_scale": scale}


def check(P, p):
    """gotic.check with the profile's block limit, plus a forum on the street network."""
    st = P["state"]
    _, sizes, _ = label(st.street | st.square)
    assert len(sizes) == 1, f"street network in {len(sizes)} pieces: {sorted(sizes)[-5:]}"
    near_street = touching(st.street | st.square)
    for i, cells in groups(st.plots).items():
        assert near_street[tuple(cells.T)].any(), f"plot {i} has no street frontage"
    out = np.bincount(st.block[~rect(st.street.shape, *st.core)].ravel())[1:]
    limit = p.block_t[1] * getattr(getattr(st, "w", None), "block_scale", 1.0)
    assert out.size == 0 or out.max() <= limit, f"block of {out.max()} cells outside the core"
    assert not (st.plots > 0)[st.street | st.square | st.L["water"] | st.wall | st.tower].any()
    assert (st.street | st.square)[st.forum], "forum not on the street network"
    if getattr(st, "outside", None) is not None:
        assert not ((st.plots > 0) | st.square)[st.outside].any(), "plot or square beyond the growth limit"
    if getattr(st, "reserved", None) is not None:
        assert not (st.plots > 0)[st.reserved].any(), "plot on a reserved cell"


def same(a, b):
    sa, sb = a["state"], b["state"]
    for k in ("street", "square", "wall", "tower", "walled", "plots", "block", "courtyard"):
        assert np.array_equal(getattr(sa, k), getattr(sb, k)), k
    assert sa.segs == sb.segs and sa.placed == sb.placed and tuple(sa.core) == tuple(sb.core) \
        and tuple(sa.forum) == tuple(sb.forum) and sa.gates == sb.gates


def selftest():
    import gotic
    L = load("gotic256")
    for s in (0, 10, 14):
        a, b = gotic.plan("gotic256", s, L), plan("gotic256", s, profile("barcelona"), L)
        assert b["core_used"] == "full"
        same(a, b)
        check(b, profile("barcelona"))
        print(f"seed {s}: city.plan(barcelona) == gotic.plan")
    # shrink: a map with no room for the full core still gets one
    L2 = load("west256")
    P = plan("west256", 0, profile("barcelona"), L2)
    assert P["core_scale"] < 1, P["core_used"]
    check(P, profile("barcelona"))
    print("city selftest ok; west256:", P["core_used"])


def image(st):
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
    return img


def figure(P, out, M=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    st = P["state"]
    fig, ax = plt.subplots(figsize=(8, 8.4))
    ax.imshow(image(st).transpose(1, 0, 2), origin="lower", interpolation="nearest")
    t = f"{P['map']}, profile {P['profile']}, seed {P['seed']}; core {P['core_used']}"
    if M:
        b = f"{M['block_area'][2]:.0f}" if M["block_area"] else "n/a (no closed block)"
        t += f"\nblock median {b}, plots {M['floors']['n']}, street share {M['street_share']}, " \
             f"entropy {M['direction_entropy']}"
    ax.set_title(t, fontsize=10)
    ax.set_xlabel("x (blocks)")
    ax.set_ylabel("z (blocks)")
    fig.tight_layout()
    fig.savefig(out, dpi=90)
    plt.close(fig)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["--selftest"]:
        selftest()
    elif a[:1] == ["--figure"] and len(a) == 4:
        P = plan(a[1], int(a[3]), profile(a[2]))
        out = HERE / "images" / f"city_{a[1]}_{a[2]}_s{a[3]}.png"
        figure(P, out)
        print(out.relative_to(HERE), P["core_used"])
    else:
        sys.exit(__doc__)
