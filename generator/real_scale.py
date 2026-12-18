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
from gotic_stats import label

STAIRS = {(1, 0): 0, (-1, 0): 1, (0, 1): 2, (0, -1): 3}   # gotic_build.STAIRS by direction (tall side)
GATE_CLEAR = 6        # clear height of a gate passage
STONE = ("stonebrick", 0)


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
    from gotic_build import gate_towers, wall_geometry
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
    W, D = wall.shape
    solid = wall | towers | gates
    T = walk_level(st, hs, solid, S["wall_h"])
    outside = ~(solid | inner)
    p = np.pad(outside, 1)
    outer_face = solid & (p[2:, 1:-1] | p[:-2, 1:-1] | p[1:-1, 2:] | p[1:-1, :-2])
    p = np.pad(inner & ~solid, 1)
    inner_face = (wall | gates) & (p[2:, 1:-1] | p[:-2, 1:-1] | p[1:-1, 2:] | p[1:-1, :-2]) & ~outer_face
    log = m.log.setdefault("wall", {"towers": 0, "doors": 0, "stairs": 0, "gates": int(len(st.gates))})
    # wall and gate spans
    for x, z in zip(*np.nonzero(wall | gates)):
        t = int(T[x, z])
        lo = int(hs[x, z]) + GATE_CLEAR if gates[x, z] else int(L["h"][x, z]) + 1
        m.column_air(x, z, lo, t + 4)
        for y in range(lo, t + 1):
            m.set(x, y, z, "stonebrick", int(rng.choice([0, 0, 0, 1, 2])))
        if outer_face[x, z]:
            m.set(x, t + 1, z, *STONE)
            if (x + z) % 2:
                m.set(x, t + 2, z, *STONE)
        elif inner_face[x, z]:
            m.set(x, t + 1, z, "cobblestone_wall", 0)
    # towers: solid to the walk level, a room above it, a crenellated top
    rise = S["tower_h"] - S["wall_h"]
    walkway = (wall | gates) & ~outer_face & ~inner_face
    stair_towers = gate_tower_ids(st, towers, gates)
    for i, cells in groups(label(towers)[0]).items():
        comp = np.zeros((W, D), dtype=bool)
        comp[tuple(cells.T)] = True
        p = np.pad(comp, 1)
        edge = comp & ~(p[2:, 1:-1] & p[:-2, 1:-1] & p[1:-1, 2:] & p[1:-1, :-2])
        top = int(T[comp].max()) + rise
        hollow = i in stair_towers and comp.sum() >= 16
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
                if (x + z) % 2:
                    m.set(x, top + 1, z, *STONE)
                if outside[np.clip(x + 1, 0, W - 1), z] or outside[max(x - 1, 0), z] or \
                        outside[x, np.clip(z + 1, 0, D - 1)] or outside[x, max(z - 1, 0)]:
                    if (x + z) % 3 == 0:
                        m.set(x, t + 4, z, "air", 0)     # arrow slit
                        m.set(x, t + 5, z, "air", 0)
            else:
                m.set(x, top, z, "stone_slab", 5 + 8)   # the flat top (upper slab), a room below it
        # doors: where an edge cell touches the walkway
        for x, z in zip(*np.nonzero(edge)):
            for dx, dz in NEIGHBOURS:
                a, b = x + dx, z + dz
                if 0 <= a < W and 0 <= b < D and walkway[a, b]:
                    t = int(T[x, z])
                    m.set(x, t + 1, z, "air", 0)
                    m.set(x, t + 2, z, "air", 0)
                    log["doors"] += 1
                    break
        if hollow:
            log["stairs"] += tower_stair(m, st, hs, comp, edge, T, gates)
        log["towers"] += 1
    # the lintel band of the gate passage is part of `gates`; the passage itself stays clear (column_air above)
    m.walk_level = T


def gate_tower_ids(st, towers, gates):
    """Labels of the towers that touch a gate passage (the stair towers)."""
    lab = label(towers)[0]
    p = np.pad(gates, 1)
    near = p[2:, 1:-1] | p[:-2, 1:-1] | p[1:-1, 2:] | p[1:-1, :-2]
    return set(np.unique(lab[near & towers]).tolist()) - {0}


def tower_stair(m, st, hs, comp, edge, T, gates):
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
            if 0 <= a < W and 0 <= b < D and gates[a, b] and room[x - dx, z - dz]:
                door = (x, z, (x - dx, z - dz), int(hs[a, b]))
                break
        if door:
            break
    if door is None:
        return 0
    x, z, first, y0 = door
    m.set(x, y0 + 1, z, "air", 0)
    m.set(x, y0 + 2, z, "air", 0)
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
    """Straightness (M5): a bridge is the street cells over one stretch of water; it is straight when its cells
    fill the rectangle round them (one span axis, no corners: fill >= 0.9). Arch count from the build log."""
    st = P["state"]
    lab, sizes, _ = label(st.street & st.L["water"])
    rows = []
    for i, cells in groups(lab).items():
        if len(cells) < 3:
            continue
        (a, b), (c, d) = cells.min(0), cells.max(0)
        rows.append(len(cells) / ((c - a + 1) * (d - b + 1)))
    return {"n": len(rows), "straight_share": round(float(np.mean([r >= 0.9 for r in rows])), 3) if rows else None,
            "fill_median": round(float(np.median(rows)), 3) if rows else None,
            "arches": int(m.log.get("bridges", {}).get("arches", 0))}


def measures(P, m, settings):
    out = {"wall": wall_measures(P, m, settings), "squares": square_measures(P, m.hs), "bridges": bridge_measures(P, m)}
    aq = m.log.get("aqueduct") or {}
    out["aqueduct"] = {k: aq.get(k) for k in ("status", "length", "arcade_cells", "arcade_height_median",
                                               "arcade_height_max", "source") if k in aq}
    return out
