"""MSCAI-24: the medieval outer wall round the grown city (numpy only).

    import outer_wall
    masks = outer_wall.plan_wall(P, settings)            # P from gotic.plan or city.plan
    outer_wall.build_wall(m, P, hs, masks, settings, rng)
    outer_wall.apply(m, P, hs, settings=None, seed=0)    # both, at the end of gotic_build.build

  python3 generator/outer_wall.py --figure MAP SEED [PROFILE] [RADIUS]   # -> generator/images/outer_wall_<MAP>_s<SEED>.png
  python3 generator/outer_wall.py --survey [RADIUS]    # Barcelona, seed 0, every map -> results/outer_wall_growth.csv

With RADIUS the city is planned with growth_radius = RADIUS and growth_soft = SOFT (city.py), so it
stops short of the map edge and the wall can close; the survey's default radius is GROWTH.

1. Outline. The town (plots, squares, the Roman wall zone) is padded by `distance`
   blocks, closed (so the river and narrow gaps do not cut into it) and its holes are
   filled. Streets are left out of the outline on purpose: a lane running out into
   the country would otherwise pull the outline along with it and never cross it, so
   there would be no gates. The outline is the inner boundary of the padded region,
   traced in order (Moore-neighbour tracing).
2. Route. Waypoints every WAYPOINT cells along the outline, joined by A* over a cost
   map: cheap on the outline, cheaper on ridges and beside water, dear on steep ground
   and in water, very dear inside the town; plots, squares and the Roman wall cannot be
   entered. The result is one ordered, 4-connected, one-cell-wide line.
3. Map edge. Where the padded town reaches the map edge the outline is cut there; the
   wall then runs from edge to edge in arcs ("open at edge").
4. Gates where the wall line crosses a street (the street stays passable); towers every
   `tower_spacing` cells and at sharp corners, kept clear of the gates.
"""

import heapq
import sys
from pathlib import Path

import numpy as np

from gotic import touching
from gotic_stats import label
from layers import bfs

HERE = Path(__file__).resolve().parent

DEFAULTS = {
    "height": 9,            # wall height above the ground (Narrative, Likeness)
    "tower_height": 13,     # tower height (Narrative, Likeness)
    "tower_spacing": 24,    # cells of wall between towers (Narrative, Likeness)
    "distance": 4,          # clear blocks between the houses and the wall (Likeness, Adaptability)
    "follow_water": True,   # prefer riverbanks and lake shores for the line (Adaptability, Narrative)
    "keep_roman": True,     # keep the Roman wall inside the town (Narrative)
}
WAYPOINT = 20               # outline cells between A* waypoints
CORRIDOR = 12               # A* searches only within this many cells of the outline
SMOOTH = 6                  # closing radius: gaps narrower than 2 x SMOOTH are bridged
CORNER = 60                 # degrees of turn over CORNER_K cells that counts as a sharp corner
CORNER_K = 4
TOWER_GAP = 8               # least wall cells between two towers
GATE_CLEAR = 4              # least wall cells between a tower and a gate
GROWTH, SOFT = 95, 0.15     # growth radius and softness for the survey (chosen in MSCAI-24 on seed 0)
TOWER_W = 3
GATE_H = 3
STEPS = ((1, 0), (-1, 0), (0, 1), (0, -1))
RING8 = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))   # Moore order


def grow(mask, r, edge=False):
    """Chebyshev dilation by r (8-neighbour steps); `edge` is the value assumed off the map."""
    out = mask.copy()
    for _ in range(r):
        p = np.pad(out, 1, constant_values=edge)
        out = out | p[2:, 1:-1] | p[:-2, 1:-1] | p[1:-1, 2:] | p[1:-1, :-2] \
            | p[2:, 2:] | p[:-2, :-2] | p[2:, :-2] | p[:-2, 2:]
    return out


def shrink(mask, r):
    """Chebyshev erosion by r; the map edge counts as inside, so the town is not eaten from it."""
    return ~grow(~mask, r, edge=False)


def town(st):
    return (st.plots > 0) | st.square | getattr(st, "walled", np.zeros_like(st.square))


def region(st, distance):
    """Padded, closed, hole-filled town: the largest piece."""
    R = shrink(grow(grow(town(st), distance + 1), SMOOTH), SMOOTH)   # boundary distance + 1 out; closed
    lab, _, edge = label(~R)
    if edge.size:
        R |= (lab > 0) & ~edge[lab - 1]                # holes: outside pieces not touching the map edge
    lab, sizes, _ = label(R)
    return lab == 1 + int(sizes.argmax()), len(sizes) - 1


def trace(R):
    """Outer boundary of the one-piece region R, in order (Moore-neighbour tracing)."""
    W, D = R.shape
    inside = lambda x, z: 0 <= x < W and 0 <= z < D and R[x, z]
    start = tuple(int(v) for v in np.argwhere(R)[0])   # smallest x: its -x neighbour is outside
    cur, back = start, 4
    out, seen = [start], set()
    while (cur, back) not in seen:
        seen.add((cur, back))
        for k in range(1, 9):
            d = (back + k) % 8
            n = (cur[0] + RING8[d][0], cur[1] + RING8[d][1])
            if inside(*n):
                break
        else:
            return out                                 # a single cell
        b = RING8[(d - 1) % 8]
        prev = (cur[0] + b[0] - n[0], cur[1] + b[1] - n[1])
        cur, back = n, RING8.index(prev)
        if cur != out[-1]:
            out.append(cur)
    while len(out) > 1 and out[-1] == out[0]:
        out.pop()
    return out


def arcs(outline, shape):
    """Split the outline where it runs along the map edge. Returns (arcs, closed)."""
    W, D = shape
    on_edge = [x in (0, W - 1) or z in (0, D - 1) for x, z in outline]
    if not any(on_edge):
        return [outline], True
    i0 = on_edge.index(True)                            # rotate so the list starts on the edge
    cells, flags = outline[i0:] + outline[:i0], on_edge[i0:] + on_edge[:i0]
    out, cur = [], []
    for c, e in zip(cells, flags):
        if e:
            if len(cur) >= 3:
                out.append(cur)
            cur = []
        else:
            cur.append(c)
    if len(cur) >= 3:
        out.append(cur)
    return out, False


def cost_map(st, R, outline, settings):
    """Step cost into each cell (>= 0.5 everywhere it is finite) and the A* corridor."""
    L = st.L
    shape = R.shape
    line = np.zeros(shape, dtype=bool)
    line[tuple(np.array(outline).T)] = True
    off, _, _ = bfs(line)
    c = 1.0 + 1.0 * off                                 # stay on the outline
    h = L["h"].astype(float)
    pad = np.pad(h, 4, mode="edge")
    local = sum(pad[4 + dx:4 + dx + shape[0], 4 + dz:4 + dz + shape[1]]
                for dx in range(-4, 5) for dz in range(-4, 5)) / 81
    c -= 0.3 * np.clip((h - local) / 4, 0, 1)            # ridges: higher than the ground round them
    if settings["follow_water"]:
        c -= 0.2 * (~L["water"] & (L["d_water"] <= 2))   # riverbanks and shores, also inside the padding
    c += 8.0 * (L["slope"] >= 3)                         # steep ground
    c += 20.0 * L["water"]                               # the wall may cross water, at a price
    c += 4.0 * st.street                                 # cross lanes, do not run along them
    bank = ~L["water"] & (L["d_water"] <= 2) if settings["follow_water"] else np.zeros(shape, dtype=bool)
    c += 20.0 * (R & ~line & ~bank)                      # inside the padded town, except on its banks
    c[(st.plots > 0) | st.square | getattr(st, "wall", False) | getattr(st, "tower", False)] = np.inf
    corridor = off <= CORRIDOR
    return c, corridor


def astar(cost, allowed, a, b, used=frozenset()):
    """A* over the 4-connected grid; cost[cell] is paid on entering it. The heuristic is
    Manhattan distance times the least finite cost, so it never overestimates. `used`
    cells (earlier wall) cannot be entered, except the goal. Returns the path or None."""
    W, D = cost.shape
    lo = float(cost[np.isfinite(cost)].min())
    h = lambda c: lo * (abs(c[0] - b[0]) + abs(c[1] - b[1]))
    g, parent = {a: 0.0}, {a: None}
    heap = [(h(a), 0.0, a)]
    while heap:
        _, gc, c = heapq.heappop(heap)
        if c == b:
            path = []
            while c is not None:
                path.append(c)
                c = parent[c]
            return path[::-1]
        if gc > g[c]:
            continue
        for dx, dz in STEPS:
            n = (c[0] + dx, c[1] + dz)
            if not (0 <= n[0] < W and 0 <= n[1] < D) or not allowed[n] or (n in used and n != b):
                continue
            ng = gc + cost[n]
            if ng < g.get(n, np.inf):
                g[n], parent[n] = ng, c
                heapq.heappush(heap, (ng + h(n), ng, n))
    return None


def route(cells, closed, cost, corridor, used):
    """Join waypoints along one arc by A*. Returns (path, failed segments)."""
    idx = list(range(0, len(cells), WAYPOINT))
    if not closed and idx[-1] != len(cells) - 1:
        idx.append(len(cells) - 1)
    pts = [cells[i] for i in idx]
    if closed:
        pts.append(pts[0])
    path, failed = [pts[0]], 0
    allowed = corridor & np.isfinite(cost)
    for b in pts[1:]:
        if b in used and b != pts[0]:
            continue
        seg = astar(cost, allowed, path[-1], b, used | set(path))
        if seg is None:
            seg = astar(cost, np.isfinite(cost), path[-1], b, used | set(path))
        if seg is None:
            failed += 1
            continue
        path += seg[1:]
    if closed and len(path) > 1 and path[-1] == path[0]:
        path.pop()
    return path, failed


def to_edge(path, cost, used):
    """Carry each end of an open arc one step onto the map edge, where that cell can take a wall."""
    W, D = cost.shape
    for end in (0, -1):
        x, z = path[end]
        for dx, dz in STEPS:
            n = (x + dx, z + dz)
            if (n[0] in (0, W - 1) or n[1] in (0, D - 1)) and 0 <= n[0] < W and 0 <= n[1] < D \
                    and np.isfinite(cost[n]) and n not in used and n not in path:
                path = [n] + path if end == 0 else path + [n]
                break
    return path


def towers(path, closed, gate_idx, spacing):
    """Indices along the path: every `spacing` cells and at sharp corners, clear of gates."""
    n = len(path)
    if n < 2 * CORNER_K + 1:
        return []
    p = np.array(path, dtype=float)
    want = set(range(0 if closed else CORNER_K, n, spacing))
    for i in range(n):
        if not closed and not (CORNER_K <= i < n - CORNER_K):
            continue
        u, v = p[i] - p[(i - CORNER_K) % n], p[(i + CORNER_K) % n] - p[i]
        cos = (u @ v) / (np.linalg.norm(u) * np.linalg.norm(v) + 1e-9)
        if cos < np.cos(np.radians(CORNER)):
            want.add(i)
    out = []
    gap = lambda i, j: min(abs(i - j), n - abs(i - j)) if closed else abs(i - j)
    for i in sorted(want):
        if all(gap(i, g) >= GATE_CLEAR for g in gate_idx) and all(gap(i, t) >= TOWER_GAP for t in out):
            out.append(i)
    return out


def plan_wall(P, settings=None):
    """Wall, tower and gate masks for a plan, the ordered wall lines and a summary."""
    s = {**DEFAULTS, **(settings or {})}
    st = P["state"]
    shape = st.plots.shape
    R, others = region(st, s["distance"])
    outline = trace(R)
    pieces, closed = arcs(outline, shape)
    cost, corridor = cost_map(st, R, outline, s)
    lines, used, failed = [], set(), 0
    for cells in pieces:
        path, f = route(cells, closed, cost, corridor, used)
        failed += f
        if not closed:
            path = to_edge(path, cost, used)
        used |= set(path)
        lines.append(path)
    wall, tower, gate = (np.zeros(shape, dtype=bool) for _ in range(3))
    blocked = (st.plots > 0) | st.street | st.square | getattr(st, "walled", False) | st.L["water"]
    n_towers = 0
    for path in lines:
        for c in path:
            (gate if st.street[c] else wall)[c] = True
        gi = [i for i, c in enumerate(path) if st.street[c]]
        for i in towers(path, closed, gi, s["tower_spacing"]):
            x, z = path[i]
            r = TOWER_W // 2
            foot = np.zeros(shape, dtype=bool)
            foot[max(x - r, 0):x + r + 1, max(z - r, 0):z + r + 1] = True
            tower |= foot & ~blocked & ~gate
            tower[x, z] = True
            n_towers += 1
    wall &= ~tower
    summary = {"closed": closed, "open_at_edge": not closed, "arcs": len(lines),
               "length": int(sum(len(p) for p in lines)), "gate_cells": int(gate.sum()),
               "gates": int(label(gate)[1].size), "towers": n_towers, "failed_segments": failed,
               "town_pieces_outside": others, "settings": s}
    return {"wall": wall, "tower": tower, "gate": gate, "lines": lines, "summary": summary}


def build_wall(m, P, hs, masks, settings=None, rng=None):
    """Write the wall into the block model m: stone brick on the ground of each column,
    crenellated; towers higher; at each gate a 3-high opening over the street with a lintel."""
    s = {**DEFAULTS, **(settings or {})}
    rng = rng if rng is not None else np.random.default_rng(0)
    st = P["state"]
    L = st.L
    if not s["keep_roman"]:
        remove_roman(m, st, hs)
    stone = lambda: int(rng.choice([0, 0, 0, 1, 2]))     # plain, mossy, cracked stone brick
    for path in masks["lines"]:
        for i, (x, z) in enumerate(path):
            tower = masks["tower"][x, z]
            top = s["tower_height"] if tower else s["height"]
            if masks["gate"][x, z]:
                y = int(hs[x, z]) if np.isfinite(hs[x, z]) else int(m.surf[x, z])
                m.column_air(x, z, y + 1, y + GATE_H)
                y0, g = y + GATE_H + 1, y
            else:
                if L["water"][x, z]:                     # from the bed; height counted from the water surface
                    y0, g = int(L["h"][x, z]) + 1, int(L["h_w"][x, z])
                else:
                    g = int(m.surf[x, z])
                    y0 = g + 1
                m.column_air(x, z, y0, g + top + 1)
            for y in range(y0, g + top + 1):
                m.set(x, y, z, "stonebrick", stone())
            if i % 2 == 0:
                m.set(x, g + top + 1, z, "stonebrick", 0)   # merlon
    on_line = masks["wall"] | masks["gate"]
    for x, z in zip(*np.nonzero(masks["tower"] & ~on_line)):   # rest of each tower footprint
        g = int(m.surf[x, z])
        m.column_air(x, z, g + 1, g + s["tower_height"] + 1)
        for y in range(g + 1, g + s["tower_height"] + 1):
            m.set(x, y, z, "stonebrick", stone())
        if (x + z) % 2:
            m.set(x, g + s["tower_height"] + 1, z, "stonebrick", 0)


def remove_roman(m, st, hs):
    """Undo gotic_build.roman_wall: its wall and tower columns and the stone over its gates."""
    x0, z0, cw, cd = st.core
    W, D = st.wall.shape
    ring = np.zeros((W, D), dtype=bool)
    ring[max(x0 - 2, 0):x0 + cw + 2, max(z0 - 2, 0):z0 + cd + 2] = True
    ring[x0:x0 + cw, z0:z0 + cd] = False
    roman, gates = st.wall | st.tower, ring & st.street
    for (x, y, z) in list(m.blocks):
        if roman[x, z] and y > st.L["h"][x, z]:
            m.set(x, y, z, "air")
        elif gates[x, z] and np.isfinite(hs[x, z]) and y >= hs[x, z] + 6:
            m.set(x, y, z, "air")


def apply(m, P, hs, settings=None, seed=0):
    """Plan and build the outer wall into m; the summary goes in m.log["outer_wall"]."""
    masks = plan_wall(P, settings)
    build_wall(m, P, hs, masks, settings, np.random.default_rng(40_000 + seed))
    if isinstance(getattr(m, "log", None), dict):
        m.log["outer_wall"] = masks["summary"]
    return masks


def figure(P, masks, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from city import image
    img = image(P["state"])
    img[masks["wall"]] = (0.55, 0.10, 0.10)
    img[masks["tower"]] = (0.05, 0.05, 0.05)
    img[masks["gate"]] = (1.0, 0.80, 0.0)
    sm = masks["summary"]
    fig, ax = plt.subplots(figsize=(6, 6.3))
    ax.imshow(img.transpose(1, 0, 2), origin="lower", interpolation="nearest")
    ax.set_title(f"{P['map']}, seed {P['seed']}: outer wall {sm['length']} cells in {sm['arcs']} "
                 f"{'ring' if sm['closed'] else 'arcs (open at edge)'}\n{sm['gates']} gates, "
                 f"{sm['towers']} towers (wall red, towers black, gates yellow)", fontsize=9)
    ax.set_xlabel("x (blocks)")
    ax.set_ylabel("z (blocks)")
    fig.tight_layout()
    fig.savefig(out, dpi=80)
    plt.close(fig)


def plan_city(name, seed, prof=None, growth=None):
    if name == "gotic256" and prof is None and growth is None:
        import gotic
        return gotic.plan(name, seed)
    import city
    p = city.profile(prof or "barcelona")
    if growth is not None:
        p.growth_radius, p.growth_soft = growth, SOFT
    return city.plan(name, seed, p)


def survey_one(job):
    name, growth = job
    row = {"map": name, "seed": 0, "profile": "barcelona", "growth_radius": growth, "growth_soft": SOFT}
    try:
        P = plan_city(name, 0, "barcelona", growth)
        sm = plan_wall(P)["summary"]
        row.update(core=P["core_used"], status="ok", **{k: sm[k] for k in
                   ("closed", "arcs", "gates", "towers", "length", "failed_segments")})
    except RuntimeError as e:                          # no site for the core
        row.update(status=f"no plan: {e}")
    print(row, flush=True)
    return row


def survey(growth=GROWTH):
    """Plan Barcelona (seed 0) with the growth limit on every map city_runs.py uses, plan the wall,
    write one row per map to results/outer_wall_growth.csv."""
    import csv
    from multiprocessing import Pool

    from city_runs import MAPS
    with Pool(8) as pool:
        rows = pool.map(survey_one, [(m, growth) for m in MAPS], chunksize=1)
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(HERE / "results" / "outer_wall_growth.csv", "w", newline="") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows(rows)
    ok = [r for r in rows if r["status"] == "ok"]
    print(f"planned {len(ok)}/{len(rows)}; closed {sum(r['closed'] for r in ok)}; "
          f"closed with >= 3 gates {sum(r['closed'] and r['gates'] >= 3 for r in ok)}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["--survey"] and len(a) <= 2:
        survey(float(a[1]) if len(a) == 2 else GROWTH)
    elif a[:1] == ["--figure"] and len(a) in (3, 4, 5):
        P = plan_city(a[1], int(a[2]), a[3] if len(a) >= 4 else None, float(a[4]) if len(a) == 5 else None)
        masks = plan_wall(P)
        (HERE / "images").mkdir(exist_ok=True)
        out = HERE / "images" / f"outer_wall_{a[1]}_s{a[2]}.png"
        figure(P, masks, out)
        print(out.relative_to(HERE), {k: v for k, v in masks["summary"].items() if k != "settings"})
    else:
        sys.exit(__doc__)
