"""MSCAI-20: a Roman aqueduct from high ground outside the town to a castellum (distribution tank) at
the town edge, then a buried conduit to a fountain in a square (numpy only).

    import aqueduct
    route = aqueduct.plan(P, settings, hs, surf, busy)        # P from gotic.plan or city.plan
    aqueduct.build(m, P, route, settings)
    aqueduct.apply(m, P, hs, settings=None, seed=0)           # both, in gotic_build.build after the outer wall

  python3 generator/aqueduct.py --figure MAP SEED [RADIUS]    # -> docs/img/aqueduct_<MAP>.png
  python3 generator/aqueduct.py --survey [RADIUS]             # Barcelona, seed 0, every map -> results/aqueduct_survey.csv
  python3 generator/aqueduct.py --survey-roman                # make_city plans, "town" city vs roman -> results/aqueduct_roman_survey.csv
  python3 generator/aqueduct.py --figure-roman CITY MAP        # make_city plan, the pack's aqueduct -> docs/img/aqueduct_roman_<MAP>.png
  python3 generator/aqueduct.py --survey-distance [30,45,60,80] # "roman" source_distance sweep, Barcelona and Florence -> results/aqueduct_roman_distance.csv

1. Source. Any dry cell at least `source_distance` cells from the town (plots, squares, the Roman
   wall zone) and EDGE cells from the map edge. The channel starts RAISE blocks above its ground.
   Every such cell seeds the search, with a start cost of HEIGHT_W per block below the highest one,
   so the search takes the highest source that can still reach the town.
2. Route. A* over states (x, z, channel height y, cells since the last fall k). Each step moves one
   cell (4-connected); the channel stays level or falls one block, and may fall again only after
   `gradient` cells, so it never rises and falls at most 1 block per `gradient` cells. Step cost:
   1, plus ARCH per block of arch above 2, TUNNEL per block of cutting or tunnel, WALL to cut
   through a wall, WATER over water, STREET on or beside a street. An elevated channel may stand over
   at most SPAN street cells in a row (one arch across a street, piers off it), so it never runs
   along a street. Plots (and the cell beside them, where the trough's side wall
   would stand), towers and a church cannot be entered; the channel must stay within `max_height`
   above and DEPTH below the ground; over water it is at least 2 above. On and beside streets the
   channel is either high enough for a clear arch (underside >= street + 1 + STREET_CLEAR) or buried
   under the paving. The heuristic is the larger of the 4-connected distance to the nearest
   castellum cell (BFS) and the steps the channel needs to fall to `max_height` above the highest
   castellum cell, times the least step cost 1, so it never overestimates.
3. Goal. A castellum cell: the centre of a 3 x 3 patch of open ground (off streets, squares, plots,
   water and walls) within CASTELLUM cells of the town, reached with the water at least one block
   above the ground. From there a buried conduit (no blocks) follows the shortest 4-connected path
   (BFS) under streets and open ground, never under plots or water, to a fountain cell: a square cell
   with a 5 x 5 square round it, as the Romans piped water from the castellum into the town.
4. Build. Water in a 1-wide trough (stone-brick floor and side walls); below it a solid wall where
   the channel is 1-2 above the ground, piers every `arch_spacing` cells with an arch between them
   (upside-down stone-brick stairs beside each pier) where it is 3 or more above, a covered channel
   where it is at or below the ground. Streets get no piers. At the end a castellum: a 3 x 3 stone-brick
   tank house round the last cell with a slab roof. At the end of the conduit a fountain: a spout
   with the water on top, a 3 x 3 pool and a stone-brick rim.
"""

import heapq
import sys
import time
from pathlib import Path

import numpy as np

from layers import bfs

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

DEFAULTS = {
    "enabled": True,          # build an aqueduct at all (Narrative)
    "gradient": 4,            # cells per block of fall at the steepest; Roman aqueducts fell gently (Likeness)
    "max_height": 20,         # highest the channel may stand above the ground, i.e. the tallest arch (Likeness, Adaptability)
    "arch_spacing": 4,        # cells from pier to pier (Likeness, Aesthetics)
    "source_distance": 30,    # least cells from the town to the source (Narrative, Adaptability)
    "town": "city",           # "city": the town is the whole built area; "roman": the Roman wall zone, the
                              # medieval plots on the route are cleared (prepare; the make_city packs) (Narrative)
    # MSCAI-28 (real scale; the defaults give the aqueduct as before)
    "weight": 1.5,            # A* heuristic weight (WEIGHT); larger is faster on 512 maps, the route less short
    "profile": "astar",       # "grand": the channel re-levelled on the same route as a straight fall from the source
                              # to the castellum, never below the ground + 1 (grand_profile) (Likeness, Narrative)
    "reservoir": False,       # a stone reservoir (spring house) at the source (Narrative)
    # MSCAI-32: blocks per metre (citypack.per_metre sets it). The cell constants below (CASTELLUM, GATE_NEAR, RAISE,
    # EDGE, STREET_CLEAR, RES, the castellum, fountain and pier sizes) are in metres and are multiplied by it
    "bpm": 1,
}
PLOT = 3.0                    # "roman": step cost on or beside a medieval plot (the plot is cleared)
GATE_NEAR = 12                # "roman": castellum within this many cells of a Roman gate if any route reaches one
SPAN = 2                      # most street cells in a row under an elevated channel: one short arch across a lane
CASTELLUM = 8                 # castellum (distribution tank) at most this many cells from the town
RAISE = 3                     # the channel starts this many blocks above the source's ground
EDGE = 4                      # source at least this far from the map edge
DEPTH = 8                     # deepest cutting or tunnel below the ground
STREET_CLEAR = 4              # clear blocks above a street under an arch
OVER_STREET = STREET_CLEAR + 3   # channel height above a street: floor y-1, crown y-2, clear y-3 .. hs+1
HEIGHT_W = 2.0                # start cost per block of source below the highest candidate
ARCH, TUNNEL, WALL, WATER, STREET = 0.1, 0.6, 15.0, 2.0, 0.5
WEIGHT = 1.5                  # heuristic weight (weighted A*): route cost at most WEIGHT x the least; 1 is plain A* (too slow on 256 maps)
MAX_EXPAND = 3_000_000        # give up after this many A* expansions
STAIRS = {(1, 0): 0, (-1, 0): 1, (0, 1): 2, (0, -1): 3}   # gotic_build.STAIRS by direction (tall side); +4 upside down
STEPS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def grow4(mask):
    p = np.pad(mask, 1)
    return mask | p[2:, 1:-1] | p[:-2, 1:-1] | p[1:-1, 2:] | p[1:-1, :-2]


def grow8(mask, r):
    out = mask.copy()
    for _ in range(r):
        p = np.pad(out, 1)
        out = out | p[2:, 1:-1] | p[:-2, 1:-1] | p[1:-1, 2:] | p[1:-1, :-2] | p[2:, 2:] | p[:-2, :-2] | p[2:, :-2] | p[:-2, 2:]
    return out


def ground(st, hs=None, surf=None):
    """Ground under the channel: paved street height, else the water surface, else the (built) ground."""
    L = st.L
    g = (L["h"] if surf is None else surf).astype(float)
    g = np.where(L["water"], L["h_w"], g)
    if hs is not None:
        g = np.where(np.isfinite(hs), hs, g)
    return g.astype(int)


def goals(st, busy, q=1):
    """Fountain cells: square cells with a 5 x 5 square (not street) round them, clear of walls and at least
    2 cells from any plot, so walkers keep a 2-wide way past the basin to every door on the square."""
    W, D = st.square.shape
    r = 2 * q
    sq = st.square & ~st.street & ~busy & ~grow8(st.plots > 0, r)   # the forum is crossed by the main streets
    ok = np.zeros_like(sq)
    p = np.pad(sq, r)
    ok[:] = np.logical_and.reduce([p[r + dx:r + dx + W, r + dz:r + dz + D] for dx in range(-r, r + 1)
                                   for dz in range(-r, r + 1)])
    return ok


def castellums(st, free, town, q=1):
    """Castellum cells: the centre of a 3 x 3 patch of open ground (off streets, plots, squares, water and walls)
    within CASTELLUM cells of the town (plots, squares, the Roman wall zone), at its edge."""
    W, D = free.shape
    p = np.pad(free, q)
    ok = np.logical_and.reduce([p[q + dx:q + dx + W, q + dz:q + dz + D] for dx in range(-q, q + 1)
                                for dz in range(-q, q + 1)])
    near, _, _ = bfs(town)
    return ok & (near <= CASTELLUM * q)


def conduit(dist, x, z):
    """Buried conduit from the castellum down the BFS distance field to the nearest fountain cell."""
    W, D = dist.shape
    out = [(x, z)]
    while dist[x, z] > 0:
        x, z = min(((x + dx, z + dz) for dx, dz in STEPS if 0 <= x + dx < W and 0 <= z + dz < D),
                   key=lambda c: dist[c])
        out.append((x, z))
    return out


def street_run(path, g, street):
    """Longest run of consecutive route cells on `street` with the channel above the ground (on arches)."""
    best = run = 0
    for x, z, y in path:
        run = run + 1 if street[x, z] and y > g[x, z] else 0
        best = max(best, run)
    return best


def search(g, block, soft, street, water, goal, starts, s, lane=None, need=None, extra=None):
    """A* over (x, z, y, k, r); r counts consecutive cells on `lane` (the streets themselves) with the channel above
    the ground, at most SPAN, so it crosses a street on one arch and never runs along it. `need`: the least
    water level at each goal cell (default one above its ground). `extra`: added step cost per cell. `starts`: list of (start cost, x, z, y). Returns (path of (x, z, y), cost, expansions)."""
    W, D = g.shape
    G, top, Wt = s["gradient"], s["max_height"], s.get("weight", WEIGHT)
    dist, _, _ = bfs(goal, ~block)
    lane = street if lane is None else lane
    need = (g + 1 if need is None else need).tolist()
    extra = np.zeros(g.shape) if extra is None else extra
    gl, bl, sl, stl, wl, gol, hl, ll, el = (a.tolist() for a in (g, block, soft, street, water, goal, dist, lane, extra))
    ceiling = int(g[goal].max()) + top                     # the channel must be at or below this at the fountain
    fall = lambda y: 0 if y <= ceiling else (y - ceiling - 1) * G + 1
    best, parent, heap = {}, {}, []
    for c0, x, z, y in starts:
        if hl[x][z] == np.inf:
            continue
        st0 = (x, z, y, G - 1, 0)
        if c0 < best.get(st0, np.inf):
            best[st0], parent[st0] = c0, None
            heap.append((c0 + Wt * max(hl[x][z], fall(y)), -c0, st0))
    heapq.heapify(heap)
    n = 0
    while heap:
        _, c, cur = heapq.heappop(heap)
        c = -c
        if c > best[cur]:
            continue
        x, z, y, k, r = cur
        if gol[x][z] and y >= need[x][z]:
            path = []
            while cur is not None:
                path.append(cur[:3])
                cur = parent[cur]
            return path[::-1], c, n
        n += 1
        if n > MAX_EXPAND:
            break
        moves = ((y, min(k + 1, G - 1)),) + (((y - 1, 0),) if k == G - 1 else ())
        for dx, dz in STEPS:
            nx, nz = x + dx, z + dz
            if not (0 <= nx < W and 0 <= nz < D) or bl[nx][nz]:
                continue
            h = hl[nx][nz]
            if h == np.inf:
                continue
            for ny, nk in moves:
                a = ny - gl[nx][nz]
                if a > top or a < -DEPTH or (wl[nx][nz] and a < 2) or (stl[nx][nz] and -1 < a < OVER_STREET):
                    continue
                nr = r + 1 if ll[nx][nz] and a > 0 else 0
                if nr > SPAN:
                    continue
                step = 1.0 + (ARCH * (a - 2) if a > 2 else 0.0) + (TUNNEL * (1 - a) if a <= 0 else 0.0) \
                    + (WALL if sl[nx][nz] else 0.0) + (WATER if wl[nx][nz] else 0.0) + (STREET if stl[nx][nz] else 0.0) + el[nx][nz]
                nc = c + step
                ns = (nx, nz, ny, nk, nr)
                if nc < best.get(ns, np.inf):
                    best[ns], parent[ns] = nc, cur
                    heapq.heappush(heap, (nc + Wt * max(h, fall(ny)), -nc, ns))   # ties: deepest first
    return None, None, n


def plan(P, settings=None, hs=None, surf=None, busy=None):
    """Source, route and fountain for a plan. `busy`: (soft, hard) masks of walls that may be cut
    through and of towers or buildings that may not. Returns a dict with the route as (x, z, y) cells
    and a summary; route is None when there is no source or no route. With "town": "roman" (and a
    Roman wall zone) the town is the Roman wall zone: the route may not enter it, medieval plots cost
    PLOT a cell, the castellum lies outside the wall near a gate if it can, and `clear` lists the
    medieval plots on or beside the route and the castellum (prepare removes them before the build)."""
    s = {**DEFAULTS, **(settings or {})}
    q = s["bpm"]
    st = P["state"]
    L = st.L
    W, D = st.square.shape
    no = np.zeros((W, D), dtype=bool)
    walled = getattr(st, "walled", no)
    roman = s["town"] == "roman" and walled.any()
    soft = (getattr(st, "wall", no) | (no if busy is None else busy[0])).copy()
    hard = getattr(st, "tower", no) | getattr(st, "church", no) | (no if busy is None else busy[1])
    soft &= ~hard
    g = ground(st, hs, surf)
    plots = st.plots > 0
    own = plots & walled if roman else plots              # plots the route may not touch (Roman houses)
    block = grow8(own, 1) | hard | (walled if roman else no)
    extra = PLOT * (grow8(plots & ~own, 1) & ~block) if roman else None
    street = grow4(st.street) & ~own                       # "roman": cleared frontage cells keep the street-side rule
    fountain = goals(st, soft | hard, q)
    summary = {"status": "", "settings": s}
    out = {"route": None, "summary": summary, "ground": g, "goal": fountain, "conduit": None, "clear": []}
    if not s["enabled"]:
        summary["status"] = "disabled"
        return out
    if not fountain.any():
        summary["status"] = "no square with room for a fountain"
        return out
    town = walled if roman else plots | st.square | walled
    pipe, px, pz = bfs(fountain, ~own & ~hard & ~L["water"])   # buried conduit: under streets and open ground
    # ("roman": also under medieval plots, as the medieval city was built over the Roman conduits)
    need = np.maximum(g, g[px, pz]) + 1                    # water above the castellum's ground and the fountain's
    goal = castellums(st, ~block & ~grow4(st.street) & ~st.square & ~L["water"] & ~soft, town, q) & np.isfinite(pipe)
    out["goal"] = goal
    if not goal.any():
        summary["status"] = "no site for a castellum"
        return out
    far, _, _ = bfs(town)
    x, z = np.meshgrid(np.arange(W), np.arange(D), indexing="ij")
    edge = np.minimum.reduce([x, z, W - 1 - x, D - 1 - z])
    lo = int(g[goal].min()) + 1
    cand = (far >= s["source_distance"]) & (edge >= EDGE * q) & ~L["water"] & ~block & ~street & ~soft \
        & (g + RAISE * q >= lo)
    if not cand.any():
        summary["status"] = "no high ground far enough from the town"
        return out
    hmax = int(g[cand].max())
    starts = [(HEIGHT_W * (hmax - g[c]), int(c[0]), int(c[1]), int(g[c]) + RAISE * q) for c in map(tuple, np.argwhere(cand))]
    goals_, near_gate = [goal], no
    if roman:                                              # near a Roman gate first, then anywhere by the wall
        gate = no.copy()
        for (gx, gz), _ in st.gates:
            if 0 <= gx < W and 0 <= gz < D:
                gate[gx, gz] = True
        near_gate = goal & (bfs(gate)[0] <= GATE_NEAR * q)
        goals_ = [near_gate, goal] if near_gate.any() else [goal]
        near_gate = near_gate if near_gate.any() else no
    t, n = time.time(), 0
    for gl_ in goals_:
        if s["profile"] == "grand":
            path, cost, k = route2d(g, block, soft, street, L["water"], gl_, starts, extra)
            if path is not None:
                if q > 1:                          # MSCAI-36: staircases into straight runs, so arches can stand
                    on = np.zeros_like(block)
                    on[tuple(np.array([c[:2] for c in path]).T)] = True
                    path = straighten(path, block | (street & ~on))     # cross streets where the route did
                path = grand_profile(path, g, grow4(st.street), need, s)
        else:
            path, cost, k = search(g, block, soft, street, L["water"], gl_, starts, s, st.street & ~plots, need, extra)
        n += k
        if path is not None:
            break
    summary.update(expansions=n, seconds=round(time.time() - t, 1), candidates=len(starts))
    if path is None:
        summary["status"] = "no route" + (" (search limit)" if k > MAX_EXPAND else "")
        return out
    a = np.array([y - g[x, z] for x, z, y in path])
    ys = [y for _, _, y in path]
    out["conduit"] = conduit(pipe, *path[-1][:2])
    if roman:
        foot = no.copy()
        for x_, z_, _ in path:
            foot[x_, z_] = True
        cx, cz = path[-1][:2]
        foot[max(cx - q, 0):cx + q + 1, max(cz - q, 0):cz + q + 1] = True
        if s["reservoir"]:
            sx, sz = path[0][:2]
            foot[max(sx - RES * q, 0):sx + RES * q + 1, max(sz - RES * q, 0):sz + RES * q + 1] = True
        out["foot"] = grow8(foot, 1)
        ids = np.unique(st.plots[out["foot"] & plots])
        out["clear"] = [int(i) for i in ids]
    summary.update(status="ok", length=len(path), cost=round(cost, 1), source=path[0][:2], source_ground=int(g[path[0][:2]]),
                   castellum=path[-1][:2], fountain=out["conduit"][-1], conduit_length=len(out["conduit"]) - 1,
                   head=int(path[-1][2] - g[out["conduit"][-1]]), street_run=street_run(path, g, st.street),
                   side_run=street_run(path, g, street), drop=ys[0] - ys[-1], max_above=int(a.max()), arch_cells=int((a >= 3).sum()),
                   wall_cells=int(((a >= 1) & (a < 3)).sum()), covered_cells=int((a <= 0).sum()),
                   street_cells=int(sum(bool(st.street[c[:2]]) for c in path)),
                   wall_crossings=int(sum(bool(soft[c[:2]]) for c in path)), plots_removed=len(out["clear"]),
                   near_gate=bool(near_gate[path[-1][:2]]),
                   arcade_height_median=float(np.median(a[a >= 3])) if (a >= 3).any() else 0.0,
                   arcade_cells=int((a >= 3).sum()))
    out["route"] = path
    return out


RES = 3                       # "reservoir": half-width of the source reservoir (7 x 7 with its walls)
LANE2D = 6.0                  # "grand": step cost on or beside a street (cross streets, do not run along them)


def route2d(g, block, soft, street, water, goal, starts, extra=None):
    """MSCAI-28 ("grand"): Dijkstra over cells only (no channel height), from the source candidates (their start
    cost) to the nearest goal cell. Step cost 1, plus WATER, WALL, LANE2D on or beside a street, `extra`. Returns
    (path of (x, z, y0) with the source's channel height, cost, expansions); heights come from grand_profile."""
    W, D = g.shape
    cost = 1 + WATER * water + WALL * soft + LANE2D * street + (0 if extra is None else extra)
    best = np.full((W, D), np.inf)
    par = {}
    heap = []
    y0 = {}
    for c0, x, z, y in starts:
        if c0 < best[x, z]:
            best[x, z] = c0
            y0[x, z] = y
            heapq.heappush(heap, (c0, x, z))
    n = 0
    while heap:
        c, x, z = heapq.heappop(heap)
        if c > best[x, z]:
            continue
        n += 1
        if goal[x, z]:
            out = [(x, z)]
            while out[-1] in par:
                out.append(par[out[-1]])
            out = out[::-1]
            return [(a, b, y0.get(out[0], int(g[out[0]]) + RAISE)) for a, b in out], float(c), n
        for dx, dz in STEPS:
            a, b = x + dx, z + dz
            if 0 <= a < W and 0 <= b < D and not block[a, b]:
                nc = c + cost[a, b]
                if nc < best[a, b]:
                    best[a, b] = nc
                    par[a, b] = (x, z)
                    heapq.heappush(heap, (nc, a, b))
    return None, np.inf, n


def ell(a, b, xfirst):
    """The cells of an L from a to b (exclusive of a): along x then z, or z then x."""
    (x0, z0), (x1, z1) = a, b
    sx, sz = (1 if x1 >= x0 else -1), (1 if z1 >= z0 else -1)
    xs = [(x, z0 if xfirst else z1) for x in range(x0 + sx, x1 + sx, sx)] if x1 != x0 else []
    zs = [(x1 if xfirst else x0, z) for z in range(z0 + sz, z1 + sz, sz)] if z1 != z0 else []
    return xs + zs if xfirst else zs + xs


def straighten(path, block, most=60):
    """MSCAI-36: a 4-connected route with staircase stretches (a diagonal on the grid) re-drawn as long straight runs:
    from each cell the farthest later cell (at most `most` cells on) that an L of unblocked cells reaches, greedily.
    Keeps the first cell's channel height (grand_profile sets the rest)."""
    pts = [(x, z) for x, z, _ in path]
    out, i = [pts[0]], 0
    while i < len(pts) - 1:
        best, cells = i + 1, [pts[i + 1]]
        for j in range(min(len(pts) - 1, i + most), i + 1, -1):
            for xf in (True, False):
                c = ell(pts[i], pts[j], xf)
                if not any(block[p] for p in c):
                    best, cells = j, c
                    break
            if best == j:
                break
        out += cells
        i = best
    seen, res = set(), []
    for c in out:                                     # an L may cross the route already drawn: cut the loop
        if c in seen:
            k = res.index(c)
            for d in res[k + 1:]:
                seen.discard(d)
            res = res[:k + 1]
            continue
        seen.add(c)
        res.append(c)
    return [(x, z, path[0][2]) for x, z in res]


def grand_profile(path, g, near_street, need, s):
    """MSCAI-28: channel heights on a route: a straight fall from the source (path[0]'s height) to the castellum,
    never above max_height over the ground, never rising, never below ground + 1 (or the castellum's need), and
    where it crosses or passes a street at least OVER_STREET above it, so the arch clears the street (the channel
    upstream is lifted to keep it from rising)."""
    n = len(path)
    over = STREET_CLEAR * s.get("bpm", 1) + 3
    gg = np.array([g[x, z] for x, z, _ in path], dtype=float)
    y0 = path[0][2]
    y1 = max(gg[-1] + 1, need[path[-1][:2]])
    line = y0 - (y0 - y1) * np.arange(n) / max(1, n - 1)
    y = np.minimum.accumulate(np.minimum(line, gg + s["max_height"]))
    floor = gg + 1
    floor[-1] = max(floor[-1], need[path[-1][:2]])
    ns = np.array([near_street[x, z] for x, z, _ in path])
    y = np.maximum(y, np.maximum.accumulate(floor[::-1])[::-1])
    for i in np.flatnonzero(ns):                       # clear arches over streets: lift everything upstream
        if 0 < y[i] - gg[i] < over:
            y[:i + 1] = np.maximum(y[:i + 1], gg[i] + over)
    y = np.round(y).astype(int)
    return [(x, z, int(v)) for (x, z, _), v in zip(path, y)]


def prepare(P, settings=None, hs=None, busy=None):
    """For "town": "roman", before the build (make_city): plan the aqueduct as if it came first and return a
    copy of P whose state has the medieval plots on or beside the route set to 0 (open ground), with the plan
    in P["aqueduct_plan"] for apply. ponytail: the outer wall (off in every pack) is not planned round it."""
    pl = plan(P, settings, hs, None, busy)
    Q = dict(P, aqueduct_plan=pl)
    if "foot" in pl:
        from types import SimpleNamespace
        Q["state"] = SimpleNamespace(**vars(P["state"]))
        Q["state"].plots = np.where(np.isin(P["state"].plots, pl["clear"]), 0, P["state"].plots)
        Q["state"].courtyard = P["state"].courtyard & ~pl["foot"]   # not levelled by the build: terrain, as planned
    return Q


def build(m, P, pl, settings=None, rng=None):
    """Write the aqueduct and its fountain into the block model m. Returns the cells written."""
    s = {**DEFAULTS, **(settings or {})}
    q = s["bpm"]
    rng = rng if rng is not None else np.random.default_rng(0)
    st = P["state"]
    L = st.L
    path, g = pl["route"], pl["ground"]
    W, D = g.shape
    on = {(x, z) for x, z, _ in path}
    near = grow4(st.street)
    written = set()

    def put(x, y, z, name, data=0):
        m.set(x, y, z, name, data)
        written.add((int(x), int(y), int(z)))

    stone = lambda: int(rng.choice([0, 0, 0, 1, 2]))       # plain, mossy, cracked
    base = lambda x, z: int(L["h"][x, z]) + 1 if L["water"][x, z] else int(g[x, z]) + 1

    fx, fz = pl["conduit"][-1]                             # fountain fed by the buried conduit: pool, rim and a spout
    gf = int(g[fx, fz])
    r = 2 * q
    for dx in range(-r, r + 1):
        for dz in range(-r, r + 1):
            put(fx + dx, gf + 1, fz + dz, "stonebrick" if max(abs(dx), abs(dz)) == r or (dx, dz) == (0, 0) else "water")
    for k in range(2, 2 + q):
        put(fx, gf + k, fz, "stonebrick", 0)
    put(fx, gf + 2 + q, fz, "water")

    cx, cz, cy = path[-1]                                  # castellum: a 3 x 3 stone tank house round the last cell
    for dx in range(-q, q + 1):
        for dz in range(-q, q + 1):
            x, z = cx + dx, cz + dz
            if (dx, dz) != (0, 0) and (x, z) not in on:
                for yy in range(base(x, z), cy + 1 + q):
                    put(x, yy, z, "stonebrick", stone())
            put(x, cy + 1 + q, z, "stone_slab")

    if s["reservoir"]:                                     # MSCAI-28: the source, a walled reservoir on its high ground
        sx, sz, sy = path[0]
        for dx in range(-RES * q, RES * q + 1):
            for dz in range(-RES * q, RES * q + 1):
                x, z = sx + dx, sz + dz
                if not (0 <= x < W and 0 <= z < D) or (x, z) in on:
                    continue
                rim = max(abs(dx), abs(dz)) == RES * q
                for yy in range(base(x, z), sy + (2 if rim else 0)):
                    put(x, yy, z, "stonebrick", stone())
                if rim:
                    put(x, sy + 2, z, "stone_slab", 0)
                else:
                    put(x, sy, z, "water")
                    m.column_air(x, z, sy + 1, sy + 3)
    if q > 1:                                              # MSCAI-36: the arcade at bpm > 1
        pl["summary"]["arcade"] = build_arcade(m, P, pl, s, put, stone, near)
        return written
    piers, since = set(), s["arch_spacing"]
    for i, (x, z, y) in enumerate(path):
        a = y - int(g[x, z])
        if a >= 3 * q and not near[x, z] and (since >= s["arch_spacing"] or i in (0, len(path) - 1) or 0 < since < q):
            piers.add(i)                                   # a pier 1 m thick: q cells along the route
            since = 0 if since >= s["arch_spacing"] or i in (0, len(path) - 1) else since
        since += 1
    piers.add(len(path) - 1)                               # the fountain's pillar
    for i, (x, z, y) in enumerate(path):
        a = y - int(g[x, z])
        put(x, y - 1, z, "stonebrick", stone())
        put(x, y, z, "water")
        for dx, dz in STEPS:                               # side walls, not over a street lower than the arch
            nx, nz = x + dx, z + dz
            if 0 <= nx < W and 0 <= nz < D and (nx, nz) not in on and st.plots[nx, nz] == 0 \
                    and (not near[nx, nz] or y - g[nx, nz] <= -1 or y - 1 - g[nx, nz] > STREET_CLEAR * q):
                put(nx, y - 1, nz, "stonebrick", stone())
                put(nx, y, nz, "stonebrick", stone())
        if a <= 0:
            put(x, y + 1, z, "stonebrick", 0)              # covered channel
        elif a < 3 * q or i in piers:
            for yy in range(base(x, z), y - 1):
                put(x, yy, z, "stonebrick", stone())
        else:
            put(x, y - 2, z, "stonebrick", 0)              # arch crown
            for j in (i - 1, i + 1):
                if j in piers and not near[x, z] and a >= 3 * q + 1:
                    d = (path[j][0] - x, path[j][1] - z)
                    if d in STAIRS:
                        put(x, y - 3, z, "stone_brick_stairs", STAIRS[d] + 4)
                    break
    return written


# MSCAI-36 (bpm > 1): the arcade in metres, after Segovia and the Pont du Gard: piers every PIER_EVERY along each
# straight run of the route (and at every bend and end), PIER thick, round arches between them; the structure
# HALF_W either side of the line (3.5 m across), the lower tier one more metre across with piers 1 m thicker; two
# tiers where the channel stands more than TWO_TIER above the ground, the upper tier UPPER high; a clear STRIP
# either side of the raised line (no plots) so the arches are seen from the streets.
PIER_EVERY, PIER, HALF_W, TWO_TIER, UPPER, STRIP = 5.5, 1.5, 1.5, 15, 6.5, 6


def legs(path):
    """Direction (dx, dz) of each cell of a 4-connected path and the index of the straight run it is on."""
    n = len(path)
    d = [(path[min(i + 1, n - 1)][0] - path[max(min(i + 1, n - 1) - 1, 0)][0],
          path[min(i + 1, n - 1)][1] - path[max(min(i + 1, n - 1) - 1, 0)][1]) for i in range(n)]
    leg = np.cumsum([0] + [int(d[i] != d[i - 1]) for i in range(1, n)])
    return d, leg


def runs_of(flags):
    """(start, length) of each run of True in a list."""
    out, a = [], None
    for i, f in enumerate(list(flags) + [False]):
        if f and a is None:
            a = i
        elif not f and a is not None:
            out.append((a, i - a))
            a = None
    return out


def arcade_layout(path, g, near, s):
    """MSCAI-36: piers and arch openings along the route (bpm > 1). Per cell: "upper"/"lower" opening (start, length)
    or None for a pier, and whether the cell has two tiers. Openings lie between piers on one straight run; a run is
    opened only where its crown stands at least 1 m above the ground. Returns {"cells": [...], "summary": {...}}."""
    q = s["bpm"]
    n = len(path)
    P_, T = int(round(PIER_EVERY * q)), int(round(PIER * q))
    a = np.array([y - g[x, z] for x, z, y in path])
    two = a > TWO_TIER * q
    d, leg = legs(path)
    raised = a >= 1
    upper, lower = [None] * n, [None] * n
    piers = []
    for lg in np.unique(leg):
        idx = np.flatnonzero(leg == lg)
        i0, m = int(idx[0]), len(idx)
        pu = [(k % P_) < T or k >= m - T for k in range(m)]
        pl_ = [((k + q // 2) % P_) < T + q or k >= m - T - q // 2 for k in range(m)]   # lower piers 1 m thicker
        piers += [i0 + k for k in range(m) if (k % P_) == 0]
        for pat, out, tier in ((pu, upper, "upper"), (pl_, lower, "lower")):
            for b, ln in runs_of([not f for f in pat]):
                cells = [i0 + k for k in range(b, b + ln)]
                if not all(raised[c] for c in cells) or (tier == "lower" and not any(two[c] for c in cells)):
                    continue
                for c in cells:
                    out[c] = (i0 + b, ln)
    yv = np.array([y for _, _, y in path])
    arches = {"upper": set(), "lower": set()}
    for tier, out in (("upper", upper), ("lower", lower)):
        for c in range(n):
            if out[c] is None:
                continue
            b, ln = out[c]
            if tier == "upper" and two[c]:
                top = yv[c] - 3
                floor = yv[c] - int(UPPER * q)
            elif tier == "upper":
                top, floor = yv[c] - 3, g[path[c][0], path[c][1]]
            else:
                top, floor = yv[c] - int(UPPER * q) - 2, g[path[c][0], path[c][1]]
            if c == b + ln // 2 and top - floor >= 2 * q:
                arches[tier].add(b)
    sp = np.diff(sorted(piers))
    summary = {"arches": len(arches["upper"]) + len(arches["lower"]), "arches_upper": len(arches["upper"]),
               "arches_lower": len(arches["lower"]),
               "pier_spacing_m": float(np.median(sp[sp <= P_]) / q) if (sp <= P_).any() else 0.0,
               "two_tier_cells": int((two & raised).sum())}
    return {"cells": list(zip(upper, lower, two.tolist())), "dirs": d, "summary": summary}


def strip(pl, q):
    """MSCAI-36: cells within STRIP m of the raised arcade's outer face (reserved from plots before they are cut)."""
    from scipy.ndimage import distance_transform_edt
    g = pl["ground"]
    raised = np.zeros(g.shape, dtype=bool)
    for x, z, y in pl["route"] or ():
        raised[x, z] |= y - g[x, z] >= 1
    if not raised.any():
        return raised
    return distance_transform_edt(~raised) <= (STRIP + HALF_W + 1) * q


def build_arcade(m, P, pl, s, put, stone, near):
    """MSCAI-36 (bpm > 1): the raised channel as an arcade (arcade_layout) 3.5 m across: piers and round arches of
    stone, a ring of smooth-stone voussoirs over each arch with upside-down stairs where the curve steps, the specus
    on top (water 1.5 m wide between walls, covered with slabs); below it a second, wider tier where the channel
    stands over TWO_TIER m. A street under the arcade gets a flat-topped opening up to the deck. Cells at or below
    the ground stay a covered conduit (as before). Returns arcade_layout's summary."""
    q = s["bpm"]
    st = P["state"]
    L = st.L
    path, g = pl["route"], pl["ground"]
    W, D = g.shape
    n = len(path)
    lay = arcade_layout(path, g, near, s)
    k1 = int(HALF_W * q)                      # upper tier: 2 k1 + 1 cells across
    k2 = k1 + q // 2 + 1                      # lower tier
    w = q // 2                                # the water: 2 w + 1 cells across
    busy = st.wall | st.tower | getattr(st, "church", np.zeros_like(st.wall)) | (st.plots > 0)
    base = lambda x, z: int(L["h"][x, z]) + 1 if L["water"][x, z] else int(g[x, z]) + 1  # noqa: E731

    def top(op, i, crown):
        """Highest open level (float) of opening op = (start, length) at path index i under a crown at `crown`."""
        b, ln = op
        r = ln / 2
        u = abs((i - b) + 0.5 - r) + 0.5             # the column's outer edge: a round curve, not a flat top
        return crown - r + np.sqrt(max(r * r - u * u, 0.0))

    def ok(c):
        return 0 <= c[0] < W and 0 <= c[1] < D and not busy[c]

    for i, (x, z, y) in enumerate(path):
        if y - g[x, z] <= 0:
            put(x, y - 1, z, "stonebrick", stone())
            put(x, y, z, "water")
            put(x, y + 1, z, "stonebrick", 0)          # covered conduit
            continue
        up, lo, two = lay["cells"][i]
        dx, dz = lay["dirs"][i]
        px, pz = -dz, dx
        corner = 0 < i < n - 1 and lay["dirs"][i - 1] != lay["dirs"][i]
        yd = y - int(UPPER * q)                          # top of the lower tier's deck (two tiers)
        cu, cl = y - 3, yd - 2                           # crowns: highest open level of each tier
        spans = []                                       # (lowest, highest float, opening, crown)
        if not corner and up is not None:
            spans.append(("u", up, cu))
        if not corner and two and lo is not None:
            spans.append(("l", lo, cl))
        for j in range(-k2, k2 + 1):
            wide = abs(j) > k1
            if wide and not two:
                continue
            hi = yd - 1 if wide else y - 1
            cols = [(x + px * j + dx * h, z + pz * j + dz * h) for h in (range(-k2, k2 + 1) if corner else (0,))]
            for c in filter(ok, cols):
                b0 = base(*c)
                open_ = []
                for t_, op, crown in spans:
                    if t_ == "u" and wide:
                        continue
                    lo_ = yd + 1 if (t_ == "u" and two) else b0
                    open_.append((lo_, top(op, i, crown), op, crown))
                if near[c]:                              # a street under the arcade: open up to the deck
                    open_ = [(b0, (cl if (two and wide) else cu), None, None)]
                for yy in range(b0, hi + 1):
                    if not any(a <= yy <= t for a, t, _, _ in open_):
                        put(c[0], yy, c[1], "stonebrick", stone())
                for a, t, op, crown in open_:            # voussoirs, one metre deep, and the haunch stairs
                    if op is None or t < a:
                        continue
                    tt = int(np.floor(t))
                    for yy in range(tt + 1, min(tt + q, hi) + 1):
                        put(c[0], yy, c[1], "double_stone_slab", 0)
                    b, ln = op
                    inward = 1 if (i - b) + 0.5 < ln / 2 else -1
                    if 0 <= i + inward - b < ln and np.floor(top(op, i + inward, crown)) > tt and tt + 1 <= hi:
                        tall = (-dx * inward, -dz * inward)           # tall side toward the pier
                        put(c[0], tt + 1, c[1], "stone_brick_stairs", STAIRS[tall] + 4)
                if two and abs(j) == k2 and not corner:              # a string course along the lower tier's top
                    put(c[0], yd, c[1], "stone_slab", 0)
    for i, (x, z, y) in enumerate(path):                         # the specus last: water, walls, cover slabs
        if y - g[x, z] <= 0:
            continue
        dx, dz = lay["dirs"][i]
        px, pz = -dz, dx
        for j in range(-k1, k1 + 1):
            c = (x + px * j, z + pz * j)
            if not ok(c):
                continue
            if abs(j) <= w:
                put(c[0], y - 1, c[1], "stonebrick", stone())
                put(c[0], y, c[1], "water")
                m.column_air(c[0], c[1], y + 1, y + 1)
                put(c[0], y + 2, c[1], "stone_slab", 0)
            elif abs(j) == w + 1:
                if (c[0], y, c[1]) not in m.blocks or m.blocks[(c[0], y, c[1])][0] != "water":
                    put(c[0], y, c[1], "stonebrick", stone())
                    put(c[0], y + 1, c[1], "stonebrick", stone())
                put(c[0], y + 2, c[1], "stone_slab", 0)
            else:
                put(c[0], y, c[1], "stone_slab", 0)
    pl["summary"].update(view(path, g, lay, q, W, D))
    return lay["summary"]


def view(path, g, lay, q, W, D):
    """MSCAI-36: a camera for the screenshots: square to the middle of the straight run with the most arches, 1.75 m
    over the ground, far enough back (1.2 times the arcade's height, at least 30 m) to see it whole; the box of the
    run (drawn with a margin as the window, so houses beyond the strip do not hide it). {} when no run has arches."""
    _, leg = legs(path)
    count = {}
    for i, (up, _, _) in enumerate(lay["cells"]):
        if up is not None and i == up[0]:
            count[leg[i]] = count.get(leg[i], 0) + 1
    if not count:
        return {}
    best = max(count, key=count.get)
    idx = np.flatnonzero(leg == best)
    i = int(idx[len(idx) // 2])
    x, z, y = path[i]
    dx, dz = lay["dirs"][i]
    h = y - int(g[x, z])
    R = max(30 * q, int(1.2 * h))
    for sgn in (1, -1):
        cx, cz = int(np.clip(x - dz * R * sgn, 0, W - 1)), int(np.clip(z + dx * R * sgn, 0, D - 1))
        if abs(cx - x) + abs(cz - z) >= R // 2:
            break
    xs, zs = [path[k][0] for k in idx], [path[k][1] for k in idx]
    return {"view": [cx, int(g[cx, cz]) + 1 + int(1.75 * q), cz, int(x), int(g[x, z]) + h // 2, int(z)],
            "view_box": [min(xs), max(xs) + 1, min(zs), max(zs) + 1]}


def outer_wall_busy(m, P):
    """Walls (soft) and towers (hard) of the outer wall, when the build has one (re-planned from its settings)."""
    log = getattr(m, "log", None)
    if not isinstance(log, dict) or "outer_wall" not in log:
        return None
    import outer_wall as ow
    masks = ow.plan_wall(P, log["outer_wall"]["settings"])
    return masks["wall"] | masks["gate"], masks["tower"]


def apply(m, P, hs, settings=None, seed=0):
    """Plan and build the aqueduct into m; never raises for want of a site. The summary goes in m.log["aqueduct"]."""
    pl = P.get("aqueduct_plan") or plan(P, settings, hs, m.surf, outer_wall_busy(m, P))
    if pl["route"] is not None:
        pl["written"] = build(m, P, pl, settings, np.random.default_rng(50_000 + seed))
    if isinstance(getattr(m, "log", None), dict):
        m.log["aqueduct"] = pl["summary"]
        m.log["aqueduct_cells"] = pl.get("written", [])
    return pl


def plan_city(name, seed, radius=None):
    """Plan as the survey does: Barcelona profile with growth radius (city.plan), or gotic.plan for gotic256
    without one; streets at gotic_build.street_heights; outer wall from outer_wall.plan_wall when radius is set."""
    import outer_wall as ow
    from gotic_build import street_heights
    P = ow.plan_city(name, seed, "barcelona" if radius is not None else None, radius)
    st = P["state"]
    hs = street_heights(st)
    walls = ow.plan_wall(P) if radius is not None else None
    busy = (walls["wall"] | walls["gate"], walls["tower"]) if walls else None
    return P, hs, walls, busy


def figure(P, pl, walls, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from city import image
    st = P["state"]
    img = image(st)
    if walls is not None:
        img[walls["wall"]] = (0.55, 0.10, 0.10)
        img[walls["tower"]] = (0.05, 0.05, 0.05)
        img[walls["gate"]] = (1.0, 0.80, 0.0)
    sm, g = pl["summary"], pl["ground"]
    fig, (ax, ex) = plt.subplots(1, 2, figsize=(11, 5.4), gridspec_kw={"width_ratios": [1, 1.25]})
    ax.imshow(img.transpose(1, 0, 2), origin="lower", interpolation="nearest")
    ax.set_xlabel("x (blocks)")
    ax.set_ylabel("z (blocks)")
    if pl["route"] is None:
        ax.set_title(f"{P['map']}, seed {P['seed']}: no aqueduct ({sm['status']})", fontsize=9)
        ex.axis("off")
    else:
        r = np.array(pl["route"])
        a = r[:, 2] - g[r[:, 0], r[:, 1]]
        sc = ax.scatter(r[:, 0], r[:, 1], c=a, cmap="viridis", s=4, marker="s", linewidths=0)
        c = np.array(pl["conduit"])
        ax.plot(c[:, 0], c[:, 1], ":", color=(0.2, 0.4, 0.85), lw=1.2)
        ax.plot(*r[0, :2], "^", color="k", ms=7)
        ax.plot(*r[-1, :2], "s", mfc="none", mec="k", ms=8)
        ax.plot(*c[-1], "o", mfc="none", mec="k", ms=8)
        fig.colorbar(sc, ax=ax, fraction=0.046, pad=0.02, label="channel above ground (blocks)")
        ax.set_title(f"{P['map']}, seed {P['seed']}: aqueduct {sm['length']} cells from source (triangle)\n"
                     f"to castellum (square), {sm['arch_cells']} on arches; buried conduit {sm['conduit_length']} cells "
                     f"(dotted) to fountain (circle)", fontsize=9)
        d = np.arange(len(r))
        ex.fill_between(d, g[r[:, 0], r[:, 1]] - 3, g[r[:, 0], r[:, 1]], color=(0.6, 0.5, 0.35), label="ground")
        ex.plot(d, r[:, 2], color=(0.2, 0.4, 0.85), lw=1.5, label="channel (water level)")
        st_ = st.street[r[:, 0], r[:, 1]]
        ex.plot(d[st_], g[r[st_, 0], r[st_, 1]], "|", color="k", ms=6, label="street crossed")
        ex.set_xlabel("distance along the route (cells)")
        ex.set_ylabel("height (blocks)")
        ex.set_title(f"Side elevation: falls {sm['drop']} blocks, at most {sm['max_above']} above the ground", fontsize=9)
        ex.legend(fontsize=8, loc="upper right")
    fig.tight_layout()
    fig.savefig(out, dpi=72)
    plt.close(fig)


def survey_one(job):
    name, radius = job
    row = {"map": name, "seed": 0, "profile": "barcelona", "growth_radius": radius}
    try:
        P, hs, _, busy = plan_city(name, 0, radius)
    except RuntimeError as e:                              # no site for the core
        row.update(status=f"no plan: {e}", aqueduct=False)
        print(row, flush=True)
        return row
    sm = plan(P, None, hs, None, busy)["summary"]
    row.update(aqueduct=sm["status"] == "ok", **{k: v for k, v in sm.items() if k != "settings"})
    print(row, flush=True)
    return row


def survey(radius=95):
    """Barcelona, seed 0, growth radius 95 on every map city_runs.py uses -> results/aqueduct_survey.csv."""
    import csv
    from multiprocessing import Pool

    from city_runs import MAPS
    with Pool(8) as pool:
        rows = pool.map(survey_one, [(m, radius) for m in MAPS], chunksize=1)
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(HERE / "results" / "aqueduct_survey.csv", "w", newline="") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows(rows)
    planned = [r for r in rows if not str(r["status"]).startswith("no plan")]
    print(f"planned {len(planned)}/{len(rows)}; aqueduct {sum(r['aqueduct'] for r in rows)}")


def plan_make(city, name, seed=0, scale="compact"):
    """Plan as make_city does (pack layout and street settings, no growth limit, streets at the pack's build settings).
    The surveys and figures here were made before MSCAI-28 and stay at the compact scale."""
    import citypack
    from gotic_build import street_heights
    from make_city import plan_for
    from style import build_settings
    P = plan_for(city, name, seed, scale)
    return P, street_heights(P["state"], (), build_settings({"build": citypack.load(city, scale=scale).get("build")}))


def survey_roman_one(job):
    city, name = job
    rows = []
    try:
        P, hs = plan_make(city, name)
    except RuntimeError as e:
        return [{"city": city, "map": name, "town": t, "status": f"no plan: {e}", "aqueduct": False} for t in ("city", "roman")]
    for t in ("city", "roman"):
        sm = plan(P, {"town": t}, hs)["summary"]
        rows.append({"city": city, "map": name, "seed": 0, "town": t, "aqueduct": sm["status"] == "ok",
                     **{k: v for k, v in sm.items() if k != "settings"}})
        print(rows[-1], flush=True)
    return rows


def survey_roman():
    """Barcelona and Florence packs, seed 0, make_city plans on gotic256, hills256 and the GDMC maps; the aqueduct
    with "town": "city" (before) and "roman" (after), plan only -> results/aqueduct_roman_survey.csv."""
    import csv
    from multiprocessing import Pool

    from city_runs import MAPS
    maps = ["gotic256", "hills256"] + [m for m in MAPS if m.startswith("gdmc")]
    with Pool(8) as pool:
        rows = [r for rs in pool.map(survey_roman_one, [(c, m) for c in ("barcelona", "florence") for m in maps],
                                     chunksize=1) for r in rs]
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(HERE / "results" / "aqueduct_roman_survey.csv", "w", newline="") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows(rows)


def survey_distance_one(job):
    city, name, dists = job
    try:
        P, hs = plan_make(city, name)
    except RuntimeError as e:
        return [{"city": city, "map": name, "source_distance": d, "status": f"no plan: {e}", "aqueduct": False}
                for d in dists]
    rows = []
    for d in dists:
        sm = plan(P, {"town": "roman", "source_distance": d}, hs)["summary"]
        ok = sm["status"] == "ok"
        rows.append({"city": city, "map": name, "seed": 0, "source_distance": d, "status": sm["status"], "aqueduct": ok,
                     "length": sm.get("length", 0), "elevated": sm.get("arch_cells", 0) + sm.get("wall_cells", 0),
                     "arch_cells": sm.get("arch_cells", 0), "max_above": sm.get("max_above", 0),
                     "plots_removed": sm.get("plots_removed", 0)})
        print(rows[-1], flush=True)
    return rows


def survey_distance(dists=(30, 45, 60, 80), cities=("barcelona", "florence")):
    """MSCAI-25: "town": "roman" at several source distances, the development packs (Split is not used to choose) (make_city plans, street settings
    included), seed 0, gotic256, hills256 and the GDMC maps -> results/aqueduct_roman_distance.csv."""
    import csv
    from multiprocessing import Pool

    from city_runs import MAPS
    maps = ["gotic256", "hills256"] + [m for m in MAPS if m.startswith("gdmc")]
    with Pool(8) as pool:
        rows = [r for rs in pool.map(survey_distance_one, [(c, m, dists) for c in cities for m in maps], chunksize=1) for r in rs]
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(HERE / "results" / "aqueduct_roman_distance.csv", "w", newline="") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["--survey-roman"] and len(a) == 1:
        survey_roman()
    elif a[:1] == ["--survey-distance"] and len(a) <= 2:      # [D1,D2,...], Barcelona and Florence -> results/aqueduct_roman_distance.csv
        survey_distance(tuple(int(v) for v in a[1].split(",")) if len(a) == 2 else (30, 45, 60, 80))
    elif a[:1] == ["--figure-roman"] and len(a) == 3:          # CITY MAP -> docs/img/aqueduct_roman_<MAP>.png
        import citypack
        P, hs = plan_make(a[1], a[2])
        Q = prepare(P, {"town": "roman", **(citypack.load(a[1]).get("aqueduct") or {})}, hs)   # the pack's settings
        Q["profile"] = a[1]
        out = ROOT / "docs" / "img" / f"aqueduct_roman_{a[2]}.png"
        figure(Q, Q["aqueduct_plan"], None, out)
        print(out.relative_to(ROOT), {k: v for k, v in Q["aqueduct_plan"]["summary"].items() if k != "settings"})
    elif a[:1] == ["--survey"] and len(a) <= 2:
        survey(float(a[1]) if len(a) == 2 else 95)
    elif a[:1] == ["--figure"] and len(a) in (3, 4):
        P, hs, walls, busy = plan_city(a[1], int(a[2]), float(a[3]) if len(a) == 4 else None)
        pl = plan(P, None, hs, None, busy)
        out = ROOT / "docs" / "img" / f"aqueduct_{a[1]}.png"
        figure(P, pl, walls, out)
        print(out.relative_to(ROOT), {k: v for k, v in pl["summary"].items() if k != "settings"})
    else:
        sys.exit(__doc__)
