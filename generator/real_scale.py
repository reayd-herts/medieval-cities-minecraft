"""MSCAI-28: the parts of the build that change at real scale (1 block = 1 m), and the measures for them.

    import real_scale
    real_scale.roman_wall(m, st, hs, rng, S)     # gotic_build.build with build setting wall_style "real"
    real_scale.square_steps(m, st, hs)           # with flat_squares: steps where a square meets higher street
    real_scale.bridges(m, st, hs, S)             # with bridge_style "arch": stone arch bridges (city.plan's st.bridges)
    real_scale.measures(P, m)                    # the measures of docs/architecture.md section 16

Wall (M4). The top of the wall and of every tower base is the walk level: the ground plus wall_h, raised where
needed so neighbouring cells differ by at most one block (a continuous walk on sloping ground). On it: a
parapet with merlons on the outer face, a low parapet on the inner face, the walkway between. Gates are spanned
by the wall with the walk over them. Towers project beyond the wall; above the walk level each is a room
(walls one block thick, a door to the walkway on each side, arrow slits) with a crenellated flat top at
tower_h over the walk's ground. The two towers at every gate hold a stair from the street (a door on the gate
passage) up to the walk.
"""

import numpy as np

from gotic import NEIGHBOURS, groups, rect, touching
from gotic_build import gate_towers, wall_geometry
from gotic_stats import label

STAIRS = {(1, 0): 0, (-1, 0): 1, (0, 1): 2, (0, -1): 3}   # gotic_build.STAIRS by direction (tall side)
GATE_CLEAR = 6        # clear height of a gate passage
STONE = ("stonebrick", 0)


def bpm(st):
    """MSCAI-32: blocks per metre of the plan (city.plan's street settings), 1 when it has none. The wall and bridge
    details below (gate clearance, parapet and merlon sizes, tower-room walls, doors, slits, bridge spans, piers and
    arch clearance) are metres and are multiplied by it."""
    return getattr(getattr(st, "w", None), "bpm", 1)


def erode(mask, k):
    """mask less its outer k cells (4-neighbours)."""
    for _ in range(k):
        p = np.pad(mask, 1)
        mask = mask & p[2:, 1:-1] & p[:-2, 1:-1] & p[1:-1, 2:] & p[1:-1, :-2]
    return mask


def nbr_max(a, mask):
    p = np.pad(np.where(mask, a, -np.inf), 1, constant_values=-np.inf)
    return np.maximum.reduce([p[2:, 1:-1], p[:-2, 1:-1], p[1:-1, 2:], p[1:-1, :-2]])


def walk_level(st, hs, mask, wall_h):
    """Walk height per cell of `mask` (wall, towers and gate spans): ground (street height in a gate) plus wall_h,
    raised until no two neighbours differ by more than one."""
    g = np.where(np.isfinite(hs), hs, st.L["h"]).astype(float)
    T = np.where(mask, g + wall_h, -np.inf)
    for _ in range(4 * max(mask.shape)):
        new = np.where(mask, np.maximum(T, nbr_max(T, mask) - 1), -np.inf)
        if (new == T).all():
            break
        T = new
    return T


def wall_cells(st, settings):
    """(wall, towers, gate spans, inner): masks for the build. Towers: the plan's, the gate towers, round if set."""
    x0, z0, cw, cd = st.core
    shape = st.wall.shape
    WALL_T = wall_geometry(st)[0]
    inner = rect(shape, x0, z0, cw, cd)
    towers = st.tower.copy()
    if settings["gate_towers"]:
        towers |= gate_towers(st, inner)
    if settings["tower_round"]:
        band = rect(shape, x0 - WALL_T, z0 - WALL_T, cw + 2 * WALL_T, cd + 2 * WALL_T) & ~inner
        n = sum(np.roll(towers, k, a) for k in (1, -1) for a in (0, 1))
        towers &= ~((n == 2) & ~band)
    band = rect(shape, x0 - WALL_T, z0 - WALL_T, cw + 2 * WALL_T, cd + 2 * WALL_T) & ~inner
    gates = band & st.street & ~towers
    return st.wall & ~towers, towers, gates, inner


def roman_wall(m, st, hs, rng, S):
    wall, towers, gates, inner = wall_cells(st, S)
    L = st.L
    q = bpm(st)
    W, D = wall.shape
    solid = wall | towers | gates
    T = walk_level(st, hs, solid, S["wall_h"])
    outside = ~(solid | inner)
    p = np.pad(outside, 1)
    outer_face = solid & (p[2:, 1:-1] | p[:-2, 1:-1] | p[1:-1, 2:] | p[1:-1, :-2])
    p = np.pad(inner & ~solid, 1)
    inner_face = (wall | gates) & (p[2:, 1:-1] | p[:-2, 1:-1] | p[1:-1, 2:] | p[1:-1, :-2]) & ~outer_face
    if wall_geometry(st)[0] < 3:          # a wall 2 thick: the inner cell is the walk, with no inner parapet
        inner_face[:] = False
    log = m.log.setdefault("wall", {"towers": 0, "doors": 0, "stairs": 0, "gates": int(len(st.gates))})
    # wall and gate spans
    for x, z in zip(*np.nonzero(wall | gates)):
        t = int(T[x, z])
        lo = int(hs[x, z]) + GATE_CLEAR * q if gates[x, z] else int(L["h"][x, z]) + 1
        m.column_air(x, z, lo, t + 4 * q)
        for y in range(lo, t + 1):
            m.set(x, y, z, "stonebrick", int(rng.choice([0, 0, 0, 1, 2])))
        if outer_face[x, z]:                        # a parapet 1 m high, merlons 1 m wide and high
            for k in range(1, q + 1):
                m.set(x, t + k, z, *STONE)
            if ((x + z) // q) % 2:
                for k in range(q + 1, 2 * q + 1):
                    m.set(x, t + k, z, *STONE)
        elif inner_face[x, z]:
            for k in range(1, q + 1):
                m.set(x, t + k, z, "cobblestone_wall", 0)
    # towers: solid to the walk level, a room above it, a crenellated top
    rise = S["tower_h"] - S["wall_h"]
    walkway = (wall | gates) & ~outer_face & ~inner_face
    stair_towers = gate_tower_ids(st, towers, gates)
    for i, cells in groups(label(towers)[0]).items():
        comp = np.zeros((W, D), dtype=bool)
        comp[tuple(cells.T)] = True
        edge = comp & ~erode(comp, q)               # the room's walls: 1 m thick
        top = int(T[comp].max()) + rise
        hollow = i in stair_towers and comp.sum() >= 16 * q * q
        for x, z in cells:
            g, t = int(L["h"][x, z]), int(T[x, z])
            m.column_air(x, z, g + 1, top + 3)
            base_top = g if hollow and not edge[x, z] else t
            for y in range(g + 1, base_top + 1):
                m.set(x, y, z, "stonebrick", int(rng.choice([0, 0, 1, 2])))
            if hollow and not edge[x, z]:
                m.set(x, t, z, *STONE)          # the room's floor; the stair cells below are cut out by tower_stair
            if edge[x, z]:
                for y in range(t + 1, top + 1):
                    m.set(x, y, z, "stonebrick", 0)
                if ((x + z) // q) % 2:
                    for k in range(1, q + 1):
                        m.set(x, top + k, z, *STONE)
                for dx, dz in NEIGHBOURS:              # arrow slit, through the whole wall
                    if outside[np.clip(x + dx, 0, W - 1), np.clip(z + dz, 0, D - 1)] and (x + z) % (3 * q) == 0:
                        lo = t + 4 if q == 1 else t + 3 * q
                        for k in range(q):
                            u, v = x - dx * k, z - dz * k
                            if 0 <= u < W and 0 <= v < D and edge[u, v]:
                                for y in range(lo, lo + 2 * q):
                                    m.set(u, y, v, "air", 0)
                        break
            else:
                m.set(x, top, z, "stone_slab", 5 + 8)   # the flat top (upper slab), a room below it
        # doors: where an edge cell touches the walkway
        for x, z in zip(*np.nonzero(edge)):
            for dx, dz in NEIGHBOURS:
                a, b = x + dx, z + dz
                if 0 <= a < W and 0 <= b < D and walkway[a, b]:
                    u, v = x, z            # the door, and on in line through the tower (a 2-thick wall's walk runs
                    while 0 <= u < W and 0 <= v < D and comp[u, v]:   # along the tower's edge row)
                        if edge[u, v]:
                            for k in range(1, 2 * q + 1):          # a door 2 m high
                                m.set(u, int(T[u, v]) + k, v, "air", 0)
                        u, v = u - dx, v - dz
                    log["doors"] += 1
                    break
        if hollow:
            log["stairs"] += tower_stair(m, st, hs, comp, edge, T, gates, q)
        log["towers"] += 1
    # the lintel band of the gate passage is part of `gates`; the passage itself stays clear (column_air above)
    m.walk_level = T


def gate_tower_ids(st, towers, gates):
    """Labels of the towers that touch a gate passage (the stair towers)."""
    lab = label(towers)[0]
    p = np.pad(gates, 1)
    near = p[2:, 1:-1] | p[:-2, 1:-1] | p[1:-1, 2:] | p[1:-1, :-2]
    return set(np.unique(lab[near & towers]).tolist()) - {0}


def tower_stair(m, st, hs, comp, edge, T, gates, q=1):
    """A stair round the inside of a gate tower, from a door on the gate passage up to the room at walk level.
    Returns 1 if built."""
    W, D = comp.shape
    room = comp & ~edge
    cells = np.argwhere(room)
    if len(cells) < 4:
        return 0
    (x0, z0), (x1, z1) = cells.min(0), cells.max(0)
    ring = [(x, z0) for x in range(x0, x1 + 1)] + [(x1, z) for z in range(z0 + 1, z1 + 1)] + \
           [(x, z1) for x in range(x1 - 1, x0 - 1, -1)] + [(x0, z) for z in range(z1 - 1, z0, -1)]
    ring = [c for c in ring if room[c]]
    door = None
    for x, z in zip(*np.nonzero(edge)):
        for dx, dz in NEIGHBOURS:
            a, b = x + dx, z + dz
            if 0 <= a < W and 0 <= b < D and gates[a, b] and 0 <= x - dx * q < W and 0 <= z - dz * q < D \
                    and room[x - dx * q, z - dz * q]:
                door = (x, z, (x - dx * q, z - dz * q), int(hs[a, b]), (dx, dz))
                break
        if door:
            break
    if door is None:
        return 0
    x, z, first, y0, (dx, dz) = door
    for k in range(q):                     # the door through the wall, 2 m high
        for y in range(y0 + 1, y0 + 1 + 2 * q):
            m.set(x - dx * k, y, z - dz * k, "air", 0)
    k = ring.index(first) if first in ring else 0
    top = int(T[comp].max())
    y = y0
    for i in range(len(ring) * 4):
        if y >= top:
            break
        a, b = ring[(k + i) % len(ring)]
        na, nb = ring[(k + i + 1) % len(ring)]
        for yy in range(y + 1, min(y + 4, top + 1)):
            m.set(a, yy, b, "air", 0)
        m.set(a, y, b, "stone_brick_stairs", STAIRS.get((int(np.sign(na - a)), int(np.sign(nb - b))), 0))
        if i >= len(ring):           # a second turn: the step under it was the first turn's head room
            pass
        y += 1
    a, b = ring[(k + min(i, len(ring) - 1)) % len(ring)]
    m.set(a, top, b, "air", 0)       # the hole in the room floor at the stair head
    return 1


def square_steps(m, st, hs):
    """Where a flat square meets a street more than one block higher, a flight of stone-brick stairs climbs from
    the square's paving to the street inside the square's edge (one step per block of height, up to 8)."""
    W, D = hs.shape
    n = 0
    for x, z in zip(*np.nonzero(st.square & touching(st.street & ~st.square))):
        for dx, dz in NEIGHBOURS:
            a, b = x + dx, z + dz
            if not (0 <= a < W and 0 <= b < D) or not st.street[a, b] or st.square[a, b]:
                continue
            k = int(hs[a, b] - hs[x, z])
            if k < 2 or k > 8:
                continue
            for i in range(1, k):                 # the step i cells into the square is k - i high
                u, v = x - dx * (i - 1), z - dz * (i - 1)
                if not (0 <= u < W and 0 <= v < D) or not st.square[u, v]:
                    break
                y = int(hs[x, z])
                for yy in range(y + 1, y + k - i):
                    m.set(u, yy, v, "stonebrick", 0)
                m.set(u, y + k - i, v, "stone_brick_stairs", STAIRS[(dx, dz)])
            n += 1
    return n


SPAN = 9              # pier to pier along a bridge (m)
PIER = 2              # pier thickness along the bridge (m)
ARCH_CLEAR = 4        # least height of an arch's crown over the water (m)


def bridge_mask(st, b):
    from gotic import stamp
    return stamp(st.L["h"].shape, b["cells"], b["w"])


def deck(st, b):
    """(cells, deck level) of one bridge: level with the higher bank, and high enough for its arches."""
    mask = bridge_mask(st, b) & (st.street | st.square)
    L = st.L
    ends = [b["cells"][0], b["cells"][-1]]
    y = max([int(L["h"][e]) for e in ends] + [int(L["h_w"][mask & L["water"]].max()) + ARCH_CLEAR * bpm(st) + 1
                                              if (mask & L["water"]).any() else 0])
    return np.nonzero(mask), y


def bridges(m, st, hs):
    """Stone arch bridges on city.plan's straight bridges: piers PIER thick every SPAN cells standing in the
    water from the river bed, between them an arch (spandrel filled from the curve up to the deck), a parapet
    on each side (pave's low wall over the water beside the deck, carried on to the banks here)."""
    L = st.L
    W, D = hs.shape
    q = bpm(st)
    arches = piers = 0
    for b in getattr(st, "bridges", ()):
        cells = b["cells"]
        (_, _), y = deck(st, b)
        ax = (int(np.sign(cells[-1][0] - cells[0][0])), int(np.sign(cells[-1][1] - cells[0][1])))
        across = (abs(ax[1]), abs(ax[0]))
        half = (b["w"] - 1) // 2, b["w"] // 2
        wet = [i for i, c in enumerate(cells) if L["water"][c]]
        if not wet:
            continue
        i0, i1 = wet[0], wet[-1]
        n = i1 - i0 + 1
        k = max(1, round(n / (SPAN * q)))               # arches across the water
        edges = [i0 + round(j * n / k) for j in range(k + 1)]
        pier_at = set()
        for e in edges[1:-1]:
            pier_at |= set(range(e - PIER * q // 2, e + PIER * q - PIER * q // 2))
        water_top = int(L["h_w"][tuple(np.array([cells[i] for i in wet]).T)].max())
        for i, c in enumerate(cells):
            # the arch below this cell: distance to the nearest arch springing
            j = max(e for e in edges if e <= max(i, i0)) if i >= i0 else i0
            nxt = min([e for e in edges if e > j] + [i1 + 1])
            span = max(1, nxt - j)
            t = (i - j + 0.5) / span
            under = water_top + 1 + int(round((y - 2 - water_top - 1) * (4 * t * (1 - t)) ** 0.5)) \
                if i0 <= i <= i1 else None
            for o in range(-half[0], half[1] + 1):
                x, z = c[0] + across[0] * o, c[1] + across[1] * o
                if not (0 <= x < W and 0 <= z < D):
                    continue
                g = int(L["h"][x, z])
                if i in pier_at:
                    lo = g + 1
                elif under is not None and L["water"][x, z]:
                    lo = max(under, g + 1)
                else:
                    lo = g + 1
                for yy in range(lo, y):
                    m.set(x, yy, z, "stonebrick", 0)
            for o in (-half[0] - 1, half[1] + 1):        # parapets on both sides, the whole length
                x, z = c[0] + across[0] * o, c[1] + across[1] * o
                if 0 <= x < W and 0 <= z < D and not (st.street | st.square)[x, z] and not st.plots[x, z]:
                    g = int(L["h"][x, z])
                    lo = g + 1 if not L["water"][x, z] else (y if i not in pier_at else g + 1)
                    for yy in range(min(lo, y), y + q):
                        m.set(x, yy, z, "stonebrick", 0)
                    m.set(x, y + q, z, "cobblestone_wall", 0)      # parapet about 1 m over the deck
        arches += k
        piers += k - 1
    return {"n": len(getattr(st, "bridges", ())), "arches": arches, "piers": piers}


# ---------------------------------------------------------------------------------------------- measures


def stand_heights(m, mask, low):
    """For each cell of mask, the lowest y at or above low[x, z] on which a player can stand (a solid, non-thin
    block with two free blocks above it); NaN where none."""
    thin = ("air", "cobblestone_wall", "torch", "lantern", "chain", "glass_pane", "iron_bars", "fence")
    col = {}
    for (x, y, z), (n, _) in m.blocks.items():
        if mask[x, z]:
            col.setdefault((x, z), {})[y] = n
    out = np.full(mask.shape, np.nan)
    for (x, z), ys in col.items():
        for y in sorted(ys):
            if y < low[x, z] or ys[y] in thin:
                continue
            if ys.get(y + 1, "air") in ("air", "torch") and ys.get(y + 2, "air") in ("air", "torch"):
                out[x, z] = y
                break
    return out


def wall_measures(P, m, settings):
    """Walk continuity and tower count and spacing (M4). Walk cells: wall, gate and tower cells where a player can
    stand at least wall_h - 1 above the ground (on top of the wall). Continuity: the share of the wall and gate
    walk cells (towers join them but are not counted: their roofs are not the walk) in the largest
    group joined by steps of at most one block, and the number of sides of the wall that group reaches (4: it
    goes all round)."""
    st = P["state"]
    wall, towers, gates, inner = wall_cells(st, settings)
    zone = wall | towers | gates
    h = stand_heights(m, zone, st.L["h"] + settings["wall_h"] - 1)
    walk = zone & np.isfinite(h)
    W, D = walk.shape
    seen = np.zeros_like(walk)
    best = []
    for s in zip(*np.nonzero(walk)):
        if seen[s]:
            continue
        comp, stack = [], [s]
        seen[s] = True
        while stack:
            x, z = stack.pop()
            comp.append((x, z))
            for dx, dz in NEIGHBOURS:
                a, b = x + dx, z + dz
                if 0 <= a < W and 0 <= b < D and walk[a, b] and not seen[a, b] and abs(h[a, b] - h[x, z]) <= 1:
                    seen[a, b] = True
                    stack.append((a, b))
        comp = [c for c in comp if not towers[c]]
        if len(comp) > len(best):
            best = comp
    x0, z0, cw, cd = st.core
    sides = 0
    if best:
        c = np.array(best)
        sides = int((c[:, 0] < x0).any()) + int((c[:, 0] >= x0 + cw).any()) + int((c[:, 1] < z0).any()) \
            + int((c[:, 1] >= z0 + cd).any())
    n_t = len(label(towers)[1])
    perim = 2 * (cw + cd)
    n_walk = int((walk & ~towers).sum())
    return {"walk_cells": n_walk, "walk_largest_share": round(len(best) / max(1, n_walk), 3),
            "walk_sides": sides, "towers": n_t, "tower_spacing": round(perim / max(1, n_t), 1),
            "perimeter": int(perim), "walled_ha": round(float(st.walled.sum()) / 1e4, 2)}


def square_measures(P, hs):
    """Flatness (max height difference of the paving) and rectangularity (area / bounding-rectangle area) of every
    square of at least 100 cells (M3)."""
    st = P["state"]
    lab, sizes, _ = label(st.square)
    rows = []
    for i, cells in groups(lab).items():
        if len(cells) < 100:
            continue
        (a, b), (c, d) = cells.min(0), cells.max(0)
        v = hs[tuple(cells.T)]
        rows.append({"area": len(cells), "rect": round(len(cells) / ((c - a + 1) * (d - b + 1)), 3),
                     "flat": float(np.nanmax(v) - np.nanmin(v))})
    if not rows:
        return {"n": 0}
    A = np.array([[r["area"], r["rect"], r["flat"]] for r in rows])
    return {"n": len(rows), "area_median": float(np.median(A[:, 0])), "area_max": float(A[:, 0].max()),
            "rect_median": float(np.median(A[:, 1])), "rect_min": float(A[:, 1].min()),
            "flat_median": float(np.median(A[:, 2])), "flat_max": float(A[:, 2].max()),
            "flat_share": round(float((A[:, 2] == 0).mean()), 3)}


def bridge_measures(P, m):
    """Straightness (M5): a bridge is the street cells over one stretch of water (at least 3 cells); it is straight
    when its cells lie on one line along x or z (the narrower side of the rectangle round them at most 8, the widest
    street, a Roman main street, plus one) and fill at least half of that rectangle. Arch count from the build log."""
    st = P["state"]
    lab, sizes, _ = label(st.street & st.L["water"])
    rows = []
    for i, cells in groups(lab).items():
        if len(cells) < 3:
            continue
        (a, b), (c, d) = cells.min(0), cells.max(0)
        rows.append((len(cells) / ((c - a + 1) * (d - b + 1)), min(c - a, d - b) + 1))
    return {"n": len(rows), "straight_share": round(float(np.mean([f >= 0.5 and w <= 8 for f, w in rows])), 3)
            if rows else None, "fill_median": round(float(np.median([f for f, _ in rows])), 3) if rows else None,
            "arches": int(m.log.get("bridges", {}).get("arches", 0))}


def measures(P, m, settings):
    out = {"wall": wall_measures(P, m, settings), "squares": square_measures(P, m.hs), "bridges": bridge_measures(P, m)}
    aq = m.log.get("aqueduct") or {}
    out["aqueduct"] = {k: aq.get(k) for k in ("status", "length", "arcade_cells", "arcade_height_median",
                                               "arcade_height_max", "source") if k in aq}
    return out
