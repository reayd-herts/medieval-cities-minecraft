"""Landmarks (v2): a post-plan pass that adds a Plaça Reial-style square, a Catalan Gothic
church and pocket parks to a COPY of gotic.plan()'s state, plus the build code for the
arcade and the church. gotic.py is never edited.

  ../../.venv/bin/python landmarks.py gotic256 14 0 10       # the sites chosen for each seed (plan only)
  from landmarks import plan_v2; P = plan_v2("gotic256", 14)   # the v2 plan (gotic_build.py --v2 uses it)

Rules (relaxed and resized after the first runs; history in LOG D76):
  Plaza   One per city. An axis-aligned rectangle of PLAZA cells (23 x 33, including a 3-cell
          arcade ring), long side along x or z, lying inside one block with at least MARGIN
          block cells on every side, outside the walled core zone, terrain range <= PLAZA_SLOPE;
          of all positions that fit, the one whose centre is nearest the forum, provided at
          least two straight 3-wide passages from the side midpoints reach an existing street
          within PASSAGE_MAX cells. Courtyard cells within BAND of the square become new plots
          (5 floors, ochre, flat roofs, balconies on every upper window), so it is closed by
          façades all round, as Plaça Reial is. The arcade ring stays square (walkable) and is
          covered by a portico (build_arcade).
  Church  One per city. Catalan Gothic church (church_cells: single nave 17 wide inside the
          chapels, 4 bays of 6, side chapels between buttresses, polygonal apse, octagonal bell
          tower engaged on one side), with a 3-wide lane on both sides and behind (if no site
          fits, the same without the lanes, the church then abutting its neighbours; then both again
          with the front on any street or square instead of a large square). Its west
          front faces a square of >= CHURCH_SQUARE cells (the forum included) across at least 70%
          of the façade width; the footprint lies on block cells (plots or courtyards, no street,
          water or plaza band), the lanes on block or street cells off the Roman wall, terrain
          range <= CHURCH_SLOPE, and the street network stays one piece. Of the sites that fit,
          the one nearest the forum.
  Parks   Every block under PARK_BLOCK cells (touching the street network) and every non-forum square under PARK_SQUARE cells
          that does not touch the plaza or church site, nearest the forum first, at most PARKS_MAX.
          Blocks lose their plots and become square cells; the furniture stage (gotic_furniture.parks)
          plants them.
Relaxation (LOG D81; for towns where no site meets the rule; recorded in st.sites as tier/relaxed):
  Plaza   tier 0 the rule above; then the rectangle may span blocks and the lanes between them (lanes inside
          become square; the MARGIN ring is block or lane cells, >= 75% block cells), terrain range 6, 8, 10.
  Church  the four stated tiers; then the footprint may cover lanes (network kept in one piece) with lanes
          3/0 and terrain range 6, 8 (10 without lanes); then lanes and non-forum squares, range 6, 10.
fix=True (city_build.py --v2 only): st.portal (12 cells in front of the portal, 5 either side) is kept free
of furniture, the plaza gets the D81 palm and lamp layout, the arcade a lantern in every bay.
Plots cut by any of these keep the largest piece that still fronts a street (>= MIN_PLOT cells);
other pieces become courtyard.
"""

import copy
import sys

import numpy as np

from gotic import FLOORS, MATERIALS, MIN_PLOT, NEIGHBOURS, groups, plan
from gotic_stats import label
from layers import bfs

PLAZA, ARCADE, MARGIN, BAND = (23, 33), 3, 4, 9
PLAZA_SLOPE, PASSAGE_MAX = 6, 30
CHURCH_SQUARE, CHURCH_SLOPE, LANE = 250, 6, 3
PARK_BLOCK, PARK_SQUARE, PARKS_MAX = 500, 200, 6
# relaxation after the four stated tiers: (faces a square, lane, may cover 1 lanes / 2 lanes and non-forum
# squares, terrain range); LOG D81
CHURCH_TIERS = [(False, LANE, 1, CHURCH_SLOPE), (False, 0, 1, CHURCH_SLOPE), (False, LANE, 1, 8), (False, 0, 1, 8),
                (False, 0, 1, 10), (False, LANE, 2, CHURCH_SLOPE), (False, 0, 2, CHURCH_SLOPE), (False, LANE, 2, 10),
                (False, 0, 2, 10)]
PORTAL = (12, 5)                             # fix: no furniture within 12 cells in front of the portal, 5 either side
HALF, BAY, BAYS, APSE = 9, 6, 4, 8          # church: outer wall at |v| = HALF; nave u in [0, BAY*BAYS), apse after it
TOWER_C, TOWER_R = (19, 13), 4               # octagonal tower centre (u, v) and radius
H_WALL, H_FRONT, H_TOWER = 22, 27, 44        # above the church floor
NONE = np.zeros(0)


def plan_v2(name, seed):
    return landmarks(plan(name, seed), seed)


def landmarks(P, seed, fix=False):
    """fix=True (city_build.py --v2, LOG D82): portal kept clear, palms clear of the arcade, more plaza
    lamps. plan_v2 leaves it False, so the seed-14 v2 build is unchanged."""
    P = copy.deepcopy(P)
    st = P["state"]
    shape = st.plots.shape
    st.v2 = True
    st.v2_fix = fix
    st.portal = None
    st.plaza = np.zeros(shape, dtype=bool)
    st.arcade = np.zeros(shape, dtype=bool)
    st.church = np.zeros(shape, dtype=bool)
    st.park = np.zeros(shape, dtype=np.int32)
    st.plaza_rect = st.church_spec = None
    st.sites = {}
    rng = np.random.default_rng(20_000 + seed)
    plaza(st, rng)
    church(st)
    parks(st)
    fix_plots(st)
    return P


# ---------------------------------------------------------------- shared plan edits

def net(st):
    return st.street | st.square


def carve(st, mask, kind):
    """Turn cells into street or square: they leave every plot and courtyard."""
    getattr(st, kind)[mask] = True
    st.plots[mask] = 0
    st.courtyard[mask] = False


def fits(mask, sx, sz):
    """Top-left corners where an sx x sz rectangle lies wholly inside mask."""
    c = np.pad(mask.astype(np.int32).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    s = c[sx:, sz:] - c[:-sx, sz:] - c[sx:, :-sz] + c[:-sx, :-sz]
    return np.argwhere(s == sx * sz)


def new_plots(st, near, band, rng, info):
    """Courtyard cells within `band` of the cells `near` become plots: frontage seeds along
    the cells touching `near`, every 6-8 cells, and each cell goes to its nearest seed."""
    W, D = st.plots.shape
    d, _, _ = bfs(near, allowed=near | st.courtyard)
    region = st.courtyard & (d <= band)
    front = region & np.isfinite(d) & (d == 1)
    seeds = np.zeros(st.plots.shape, dtype=np.int32)
    taken = np.zeros(st.plots.shape, dtype=bool)
    nid = int(st.plots.max()) + 1
    for x, z in np.argwhere(front):
        if taken[x, z]:
            continue
        seeds[x, z] = nid
        r = int(rng.integers(3, 5))
        taken[max(x - r, 0):x + r + 1, max(z - r, 0):z + r + 1] = True
        nid += 1
    dd, nx, nz = bfs(seeds > 0, allowed=region)
    lab = np.where(region & np.isfinite(dd), seeds[np.clip(nx, 0, W - 1), np.clip(nz, 0, D - 1)], 0)
    for i, cells in groups(lab).items():
        if len(cells) < MIN_PLOT:
            continue
        st.plots[tuple(cells.T)] = i
        st.courtyard[tuple(cells.T)] = False
        st.placed.append({"type": "plot", "id": int(i), "fp": [0, 0, 0, 0], **info(rng)})


def fix_plots(st):
    """Every plot keeps its largest piece that fronts the street network (>= MIN_PLOT cells);
    other pieces become courtyard. Footprints in st.placed are recomputed; plots that vanish are dropped."""
    W, D = st.plots.shape
    n = net(st)
    touch = np.zeros_like(n)
    for dx, dz in NEIGHBOURS:
        touch |= np.roll(n, (dx, dz), (0, 1))
    keep = {}
    for i, cells in groups(st.plots).items():
        own = np.zeros((W, D), dtype=bool)
        own[tuple(cells.T)] = True
        lab, sizes, _ = label(own)
        best = None
        for k in np.argsort(sizes)[::-1]:
            piece = lab == k + 1
            if sizes[k] >= MIN_PLOT and (piece & touch).any():
                best = piece
                break
        drop = own if best is None else own & ~best
        st.plots[drop] = 0
        st.courtyard[drop & ~n & ~st.church] = True
        if best is not None:
            (x0, z0), (x1, z1) = np.argwhere(best).min(0), np.argwhere(best).max(0)
            keep[int(i)] = [int(x0), int(z0), int(x1 - x0 + 1), int(z1 - z0 + 1)]
    placed = []
    for p in st.placed:
        if p["type"] != "plot":
            placed.append(p)
        elif p["id"] in keep:
            placed.append({**p, "fp": keep[p["id"]]})
    st.placed = placed


# ---------------------------------------------------------------- plaza

def passages(st, r):
    """3-wide straight passages from the midpoints of the rectangle's sides out to an existing
    street; returns the list of passage masks that reach one."""
    x0, z0, sx, sz = r
    W, D = st.plots.shape
    n = net(st)
    blocked = st.L["water"] | st.wall | st.tower | st.walled
    out = []
    for (px, pz), (dx, dz) in (((x0 - 1, z0 + sz // 2), (-1, 0)), ((x0 + sx, z0 + sz // 2), (1, 0)),
                               ((x0 + sx // 2, z0 - 1), (0, -1)), ((x0 + sx // 2, z0 + sz), (0, 1))):
        m = np.zeros((W, D), dtype=bool)
        for k in range(PASSAGE_MAX):
            cx, cz = px + dx * k, pz + dz * k
            cells = [(cx + dz * j, cz + dx * j) for j in (-1, 0, 1)]
            if not all(0 <= a < W and 0 <= b < D for a, b in cells) or any(blocked[a, b] and not n[a, b] for a, b in cells):
                break
            if n[cx, cz]:
                out.append(m)
                break
            for a, b in cells:
                m[a, b] = not n[a, b]
    return out


PLAZA_TIERS = (                 # (absorb lanes, slope) tried in this order; tier 0 is the rule above (LOG D81)
    (False, PLAZA_SLOPE), (True, PLAZA_SLOPE), (True, 8), (True, 10))
RING_BLOCK = 0.75               # tiers 1+: share of block cells in the MARGIN ring round the rectangle


def plaza_candidates(st, lanes):
    """(distance to the forum, x, z, sx, sz) of every rectangle that fits. Tier 0: inside one block
    with MARGIN block cells round it. Tiers 1+: over block and lane cells (the lanes inside become
    square), with a MARGIN ring of block or lane cells of which at least RING_BLOCK are block cells,
    so the square is still mostly closed by façades."""
    fx, fz = st.forum
    cand = []
    if not lanes:
        for b, cells in groups(st.block).items():
            mask = (st.block == b) & ~st.walled & ~st.L["water"]
            for sx, sz in (PLAZA, PLAZA[::-1]):
                for x, z in fits(mask, sx + 2 * MARGIN, sz + 2 * MARGIN):
                    x, z = x + MARGIN, z + MARGIN
                    cand.append(((x + sx / 2 - fx) ** 2 + (z + sz / 2 - fz) ** 2, int(x), int(z), sx, sz))
        return cand
    mask = ((st.block > 0) | st.street) & ~st.walled & ~st.L["water"] & ~st.wall & ~st.tower & ~st.square
    blk = np.pad((st.block > 0).astype(np.int32).cumsum(0).cumsum(1), ((1, 0), (1, 0)))

    def nblock(x, z, a, b):
        return blk[x + a, z + b] - blk[x, z + b] - blk[x + a, z] + blk[x, z]
    for sx, sz in (PLAZA, PLAZA[::-1]):
        for x, z in fits(mask, sx + 2 * MARGIN, sz + 2 * MARGIN):
            ring = (sx + 2 * MARGIN) * (sz + 2 * MARGIN) - sx * sz
            inb = nblock(x, z, sx + 2 * MARGIN, sz + 2 * MARGIN) - nblock(x + MARGIN, z + MARGIN, sx, sz)
            if inb >= RING_BLOCK * ring:
                x, z = x + MARGIN, z + MARGIN
                cand.append(((x + sx / 2 - fx) ** 2 + (z + sz / 2 - fz) ** 2, int(x), int(z), sx, sz))
    return cand


def plaza(st, rng):
    W, D = st.plots.shape
    for tier, (lanes, slope) in enumerate(PLAZA_TIERS):
        cand = plaza_candidates(st, lanes)
        for _, x, z, sx, sz in sorted(cand):
            h = st.L["h"][x:x + sx, z:z + sz]
            if h.max() - h.min() > slope:
                continue
            ps = passages(st, (x, z, sx, sz))
            if len(ps) < 2:
                continue
            r = np.zeros((W, D), dtype=bool)
            r[x:x + sx, z:z + sz] = True
            carve(st, r, "square")
            for m in ps:
                carve(st, m, "street")
            st.plaza = r
            ring = r.copy()
            ring[x + ARCADE:x + sx - ARCADE, z + ARCADE:z + sz - ARCADE] = False
            st.arcade = ring
            st.plaza_rect = (x, z, sx, sz)
            mat = "clay_yellow"
            new_plots(st, r, BAND, rng, lambda g: {"floors": 5, "material": mat, "roof": "flat", "plaza": True})
            # plots already there that now face the square get the same uniform façade
            touch = np.zeros_like(r)
            for dx, dz in NEIGHBOURS:
                touch |= np.roll(r, (dx, dz), (0, 1))
            ids = set(np.unique(st.plots[touch & (st.plots > 0)]).tolist())
            for p in st.placed:
                if p["type"] == "plot" and p["id"] in ids:
                    p.update({"floors": 5, "material": mat, "roof": "flat", "plaza": True})
            st.sites["plaza"] = {"rect": [x, z, sx, sz], "passages": len(ps), "forum_distance": round(float(_ ** 0.5), 1),
                                 "candidates": len(cand)}
            if tier:
                st.sites["plaza"].update(tier=tier, relaxed=f"absorbs lanes (ring >= {RING_BLOCK:.0%} block cells), "
                                         f"terrain range <= {slope}", terrain_range=int(h.max() - h.min()))
            return
    st.sites["plaza"] = None
    print("landmarks: no plaza site fits", file=sys.stderr)


# ---------------------------------------------------------------- church

def church_cells():
    """{(u, v): part} of the church footprint, u = 0 at the west front, v across (tower on +v).
    Parts: 'nave' (inside the outer wall, incl. chapels), 'apse', 'buttress', 'tower'."""
    out = {}
    L = BAY * BAYS
    for u in range(L + APSE):
        lim = HALF if u < L else HALF - (u - L + 1)
        for v in range(-lim, lim + 1):
            out[(u, v)] = "nave" if u < L else "apse"
    for u in [0, 1] + [BAY * k for k in range(1, BAYS)] + [L - 1]:
        for v in (HALF + 1, HALF + 2, -HALF - 1, -HALF - 2):
            out[(u, v)] = "buttress"
    tu, tv = TOWER_C
    for a in range(-TOWER_R, TOWER_R + 1):
        for c in range(-TOWER_R, TOWER_R + 1):
            if abs(a) + abs(c) <= TOWER_R + 2:
                out[(tu + a, tv + c)] = "tower"
    return out


def site_cells(lane):
    cs = church_cells()
    us = [u for u, _ in cs]
    vs = [v for _, v in cs]
    return [(u, v) for u in range(0, max(us) + 1 + lane) for v in range(min(vs) - lane, max(vs) + 1 + lane)]


def pieces(mask):
    """Number of 4-connected pieces (as len(gotic_stats.label(mask)[1]), by scipy: MSCAI-29, speed only)."""
    from scipy.ndimage import label as nd_label
    return nd_label(mask)[1]


def church(st, limit=None):
    """limit (MSCAI-29, real scale): only the `limit` candidate fronts nearest the forum are tried in each tier
    (None: all, as before). The piece count of the network is computed once (it does not change until a site is
    taken)."""
    W, D = st.plots.shape
    n = net(st)
    lab, sizes, _ = label(st.square & ~st.plaza)
    fx, fz = st.forum
    forum = lab[st.forum]
    ok = np.isin(lab, [k + 1 for k in range(len(sizes)) if sizes[k] >= CHURCH_SQUARE])
    near_plaza = np.zeros_like(st.plaza)
    if st.plaza.any():
        dpl, _, _ = bfs(st.plaza)
        near_plaza = dpl <= BAND + 2
    cs = church_cells()
    foot = np.array(list(cs))
    front = np.array([(-1, v) for v in range(-HALF, HALF + 1)])
    cand = []
    for x, z in np.argwhere(ok | n):
        for d in NEIGHBOURS:
            cx, cz = x + d[0], z + d[1]
            if not (0 <= cx < W and 0 <= cz < D) or n[cx, cz] or st.block[cx, cz] == 0:
                continue
            for s in (1, -1):
                p = (d[1] * s, d[0] * s)
                cand.append((((cx - fx) ** 2 + (cz - fz) ** 2), int(cx), int(cz), d, p, bool(ok[x, z])))
    tried, sites = set(), {}
    tiers = [(sq, ln, 0, CHURCH_SLOPE) for sq in (True, False) for ln in (LANE, 0)] + CHURCH_TIERS
    cand = sorted(cand)[:limit]
    before = pieces(net(st))
    for (sq, lane, cross, slope), (_, cx, cz, d, p, on_square) in [(t, c) for t in tiers for c in cand]:
        if (sq and not on_square) or (sq, lane, cross, slope, cx, cz, d, p) in tried:
            continue
        tried.add((sq, lane, cross, slope, cx, cz, d, p))
        if lane not in sites:                   # MSCAI-29: computed once per lane width (speed only)
            sites[lane] = np.array(site_cells(lane))
        site = sites[lane]

        def world(uv):
            return cx + uv[:, 0] * d[0] + uv[:, 1] * p[0], cz + uv[:, 0] * d[1] + uv[:, 1] * p[1]
        sx, sz = world(site)
        if sx.min() < 0 or sz.min() < 0 or sx.max() >= W or sz.max() >= D:
            continue
        ux, uz = world(foot)
        lot = st.block[ux, uz] > 0
        if cross:
            lot = lot | (st.street[ux, uz] & ~st.walled[ux, uz])
        if cross == 2:
            lot = lot | (st.square[ux, uz] & (lab[ux, uz] != forum) & ~st.plaza[ux, uz])
        if not (lot & ~st.L["water"][ux, uz] & ~near_plaza[ux, uz]).all():
            continue
        if not (((st.block[sx, sz] > 0) | n[sx, sz]) & ~st.L["water"][sx, sz] & ~near_plaza[sx, sz]
                & ~st.wall[sx, sz] & ~st.tower[sx, sz] & ~st.plaza[sx, sz]).all():
            continue
        qx, qz = world(front)
        if np.mean(lab[qx, qz] == lab[cx - d[0], cz - d[1]] if sq else n[qx, qz]) < 0.7:
            continue
        h = st.L["h"][ux, uz]
        if h.max() - h.min() > slope:
            continue
        trial = copy.copy(st)
        trial.street = st.street.copy()
        lanes = np.zeros((W, D), dtype=bool)
        lanes[sx, sz] = True
        fm = np.zeros((W, D), dtype=bool)
        fm[ux, uz] = True
        lanes &= ~fm
        trial.street |= lanes
        trial.street &= ~fm                     # relaxed tiers: the lanes (squares) under the church are built over
        if pieces(trial.street | (st.square & ~fm)) != before:
            continue
        carve(st, lanes, "street")
        st.street &= ~fm
        st.square &= ~fm
        st.plots[fm] = 0
        st.courtyard[fm] = False
        st.church = fm
        st.church_spec = {"c": (cx, cz), "d": tuple(map(int, d)), "p": tuple(map(int, p))}
        st.sites["church"] = {"front": [cx, cz], "lane": lane, "faces": "square" if sq else "street", "axis": list(map(int, d)), "tower_side": list(map(int, p)),
                              "forum_distance": round(float(_ ** 0.5), 1), "terrain_range": int(h.max() - h.min())}
        if cross or slope != CHURCH_SLOPE:
            st.sites["church"].update(tier=tiers.index((sq, lane, cross, slope)), relaxed=(
                "footprint may cover lanes" + (" and non-forum squares" if cross == 2 else "") +
                f" (network kept in one piece), terrain range <= {slope}"), covers_lanes=int((fm & n).sum()))
        if getattr(st, "v2_fix", False):        # LOG D82: keep the portal clear of furniture
            st.portal = np.zeros((W, D), dtype=bool)
            for u in range(-PORTAL[0], 0):
                for v in range(-PORTAL[1], PORTAL[1] + 1):
                    a, b = cx + u * d[0] + v * p[0], cz + u * d[1] + v * p[1]
                    if 0 <= a < W and 0 <= b < D:
                        st.portal[a, b] = True
        return
    st.sites["church"] = None
    print("landmarks: no church site fits", file=sys.stderr)


# ---------------------------------------------------------------- parks

def parks(st):
    fx, fz = st.forum
    busy = st.plaza | st.church
    for _ in range(2):
        busy = busy | np.roll(busy, 1, 0) | np.roll(busy, -1, 0) | np.roll(busy, 1, 1) | np.roll(busy, -1, 1)
    n = net(st)
    touch = np.zeros_like(n)
    for dx, dz in NEIGHBOURS:
        touch |= np.roll(n, (dx, dz), (0, 1))
    cand = []
    for b, cells in groups(st.block).items():
        own = st.block == b
        if len(cells) < PARK_BLOCK and (own & touch).any() and not (own & (busy | st.L["water"])).any() \
                and (st.plots[own] > 0).any() | st.courtyard[own].any():
            cand.append(("block", own))
    lab, sizes, _ = label(st.square & ~st.plaza)
    for k in range(len(sizes)):
        own = lab == k + 1
        if sizes[k] < PARK_SQUARE and k + 1 != lab[st.forum] and not (own & busy).any():
            cand.append(("square", own))
    cand.sort(key=lambda c: ((np.argwhere(c[1]).mean(0) - (fx, fz)) ** 2).sum())
    st.sites["parks"] = []
    for i, (kind, own) in enumerate(cand[:PARKS_MAX]):
        if kind == "block":
            carve(st, own, "square")
        st.park[own] = i + 1
        c = np.argwhere(own).mean(0)
        st.sites["parks"].append({"from": kind, "cells": int(own.sum()), "centre": [round(float(c[0])), round(float(c[1]))]})


# ---------------------------------------------------------------- build: arcade and church

def build_arcade(m, st, hs, log):
    """Portico over the arcade ring: piers every 3 cells on the inner line, shallow arches,
    a stone roof at the first-floor line with a railing, lanterns hanging under it."""
    if st.plaza_rect is None:
        return
    x0, z0, sx, sz = st.plaza_rect
    S = {"+x": 0, "-x": 1, "+z": 2, "-z": 3}
    for x in range(x0, x0 + sx):
        for z in range(z0, z0 + sz):
            if not st.arcade[x, z]:
                continue
            y = int(hs[x, z])
            r = min(x - x0, x0 + sx - 1 - x, z - z0, z0 + sz - 1 - z)
            m.set(x, y + 5, z, "sandstone", 2)
            if r == ARCADE - 1:
                m.set(x, y + 6, z, "iron_bars", 0)
                along_x = min(z - z0, z0 + sz - 1 - z) == r            # on a side running along x
                corner = min(x - x0, x0 + sx - 1 - x) == r and min(z - z0, z0 + sz - 1 - z) == r
                t = (x - x0 - r) if along_x else (z - z0 - r)
                if corner or t % 3 == 0:
                    for k in range(1, 5):
                        m.set(x, y + k, z, "sandstone", 2)
                    log["arcade_piers"] += 1
                else:
                    toward = -1 if t % 3 == 1 else 1
                    key = ("-x" if toward < 0 else "+x") if along_x else ("-z" if toward < 0 else "+z")
                    m.set(x, y + 4, z, "sandstone_stairs", S[key] + 4)
            elif r == 1:
                along_x = min(z - z0, z0 + sz - 1 - z) == r
                t = (x - x0) if along_x else (z - z0)
                if t % 4 == 2 if not getattr(st, "v2_fix", False) else t % 3 == 0:   # D81: one in every bay
                    m.set(x, y + 4, z, "lantern", 1)
                    log["arcade_lanterns"] += 1


def build_church(m, st, hs, rng, log):
    """Catalan Gothic church after Santa Maria del Pi: flat west front with a rose window over a
    pointed portal, single wide nave, side chapels between buttresses, polygonal apse, octagonal
    bell tower with a belfry; stone throughout."""
    spec = st.church_spec
    if spec is None:
        return
    (cx, cz), d, p = spec["c"], spec["d"], spec["p"]
    STAIRS = {(1, 0): 0, (-1, 0): 1, (0, 1): 2, (0, -1): 3}
    DOOR = {(1, 0): 0, (0, 1): 1, (-1, 0): 2, (0, -1): 3}
    out = (-d[0], -d[1])

    def wx(u, v):
        return cx + u * d[0] + v * p[0], cz + u * d[1] + v * p[1]

    def put(u, v, y, name, data=0):
        x, z = wx(u, v)
        m.set(x, y0 + y, z, name, data)

    def stone():
        return ("stonebrick", int(rng.choice([0, 0, 0, 0, 0, 0, 2, 1])))

    fr = [wx(-1, v) for v in range(-HALF, HALF + 1)]
    y0 = int(np.median([hs[a, b] for a, b in fr if np.isfinite(hs[a, b])]))
    cs = church_cells()
    for (u, v), part in cs.items():                                    # level the site: stone foundations
        x, z = wx(u, v)
        g = int(st.L["h"][x, z])
        for y in range(min(g, y0 - 3), y0 + 1):
            m.set(x, y, z, "stonebrick", 0)
        m.column_air(x, z, y0 + 1, max(g, y0) + 1)
        m.surf[x, z] = y0
    body = {k for k, part in cs.items() if part in ("nave", "apse")}
    tu, tv = TOWER_C
    tower = {k for k, part in cs.items() if part == "tower"}
    tedge = {k for k in tower if any((k[0] + a, k[1] + c) not in tower for a, c in NEIGHBOURS)}
    edge = {k for k in body if any((k[0] + a, k[1] + c) not in body for a, c in NEIGHBOURS)}
    L = BAY * BAYS
    # walls, floor, interior
    for (u, v) in body:
        put(u, v, 0, "double_stone_slab", 0)
        top = H_FRONT if u == 0 else H_WALL
        if (u, v) in edge:
            for y in range(1, top + 1):
                put(u, v, y, *stone())
            put(u, v, top + 1, "stone_slab", 5)
        else:
            for y in range(1, H_WALL + 1):
                put(u, v, y, "air")
    # chapels: internal buttress walls at the bay lines, from the outer wall 4 cells in
    for k in range(1, BAYS + 1):
        for v in list(range(HALF - 4, HALF)) + list(range(-HALF + 1, -HALF + 5)):
            u = min(BAY * k, L - 1)
            for y in range(1, H_WALL - 3):
                put(u, v, y, *stone())
    # stone vault line and low roof: height grows by one every second cell in from the wall
    dist = {}
    frontier = list(edge)
    for k in edge:
        dist[k] = 0
    while frontier:
        nxt = []
        for (u, v) in frontier:
            for a, c in NEIGHBOURS:
                q = (u + a, v + c)
                if q in body and q not in dist:
                    dist[q] = dist[(u, v)] + 1
                    nxt.append(q)
        frontier = nxt
    for (u, v), k in dist.items():
        if (u, v) in edge:
            continue
        put(u, v, H_WALL, "stonebrick", 0)
        lvl = k // 2
        for y in range(H_WALL + 1, H_WALL + 1 + lvl):
            put(u, v, y, "stonebrick", 0)
        up = max(((a, c) for a, c in NEIGHBOURS if dist.get((u + a, v + c), -1) > k), default=None,
                 key=lambda e: dist[(u + e[0], v + e[1])])
        if k % 2 == 1 and up is not None:
            wd = (up[0] * d[0] + up[1] * p[0], up[0] * d[1] + up[1] * p[1])
            put(u, v, H_WALL + 1 + lvl, "brick_stairs", STAIRS[wd])
        else:
            put(u, v, H_WALL + 1 + lvl, "stone_slab", 4)          # brick slab
    # buttresses: stepped, to just under the cornice
    for (u, v), part in cs.items():
        if part != "buttress":
            continue
        far = abs(v) == HALF + 2
        top = (H_FRONT - 2 if u <= 1 else H_WALL - 2) - (4 if far else 0)
        for y in range(1, top + 1):
            put(u, v, y, "stonebrick", 0)
        sgn = 1 if v > 0 else -1
        wd = (-sgn * p[0], -sgn * p[1])
        put(u, v, top + 1, "stone_brick_stairs", STAIRS[wd])
    # lancet windows: one per bay on both long walls, one in the apse end
    for k in range(BAYS):
        uc = BAY * k + BAY // 2
        for v in (HALF, -HALF):
            for y in range(7, 18):
                for du in (-1, 0, 1):
                    if (y >= 16 and du) or (uc + du, v) in tower:
                        continue
                    put(uc + du, v, y, "stained_glass_pane", (11, 14, 11)[du + 1] if y < 15 else 4)
            for y in range(2, 5):                                            # small chapel window
                if (uc, v) not in tower:
                    put(uc, v, y, "glass_pane", 0)
    for v in (-1, 0, 1):
        for y in range(6, 16):
            if y < 14 or v == 0:
                put(L + APSE - 1, v, y, "stained_glass_pane", 14 if v else 4)
    # west front: pointed portal (recessed one cell), doors, tympanum, mouldings
    arch = {}
    for y in range(1, 11):
        w = 3 if y <= 7 else 10 - y
        for v in range(-w, w + 1):
            arch[(v, y)] = True
    for (v, y) in arch:
        put(0, v, y, "air")
        if y <= 2 and v in (-1, 1):
            put(1, v, y, "dark_oak_door", DOOR[out] + (8 if y == 2 else 0))
        elif y <= 2 and v == 0:
            put(1, v, y, "stonebrick", 3)
        else:
            put(1, v, y, "stonebrick", 3 if y >= 4 else 0)
    for (v, y) in arch:
        for a, c in ((1, 0), (-1, 0), (0, 1), (1, 1), (-1, 1)):
            q = (v + a, y + c)
            if q not in arch and abs(q[0]) <= 5:
                put(0, q[0], q[1], "stonebrick", 3)
    for v in range(-5, 6):                                                    # string course over the portal
        put(-1, v, 12, "stone_slab", 13)
    for v in (-5, 5):                                                         # jamb shafts
        for y in range(1, 12):
            put(-1, v, y, "cobblestone_wall", 0)
    # rose window: tracery ring, twelve spokes, a hub; stained glass between
    yc, R = 18, 5.2
    for v in range(-7, 8):
        for y in range(yc - 7, yc + 8):
            r = float(np.hypot(v, y - yc))
            if r > R + 1.0:
                continue
            if r > R:
                put(0, v, y, "stonebrick", 3)
                continue
            ang = (np.degrees(np.arctan2(y - yc, v)) + 360) % 30
            if r <= 1.0 or abs(r - 3.0) < 0.4 or (r > 3.4 and min(ang, 30 - ang) < 2.5):
                put(0, v, y, "stonebrick", 3)
            else:
                put(0, v, y, "stained_glass", 4 if r < 3 else (11 if int((np.degrees(np.arctan2(y - yc, v)) + 360) // 30) % 2 else 14))
    # bell tower: octagonal shaft, belfry with pointed openings, cornice and parapet
    for (u, v) in tower:
        put(u, v, 0, "double_stone_slab", 0)
        if (u, v) in tedge:
            for y in range(1, H_TOWER + 1):
                put(u, v, y, *stone())
            put(u, v, H_TOWER + 1, "stonebrick", 0 if (u + v) % 2 else 3)        # parapet with merlons
            if (u + v) % 2 == 0:
                put(u, v, H_TOWER + 2, "stone_slab", 5)
        else:
            for y in range(1, H_TOWER):
                put(u, v, y, "air")
            put(u, v, H_TOWER - 10, "stonebrick", 0)                           # belfry floor
            put(u, v, H_TOWER, "stonebrick", 0)                                # flat roof
    for (a, c) in ((1, 0), (-1, 0), (0, 1), (0, -1)):                          # belfry openings on four faces
        for j in (-1, 0, 1):
            for y in range(H_TOWER - 8, H_TOWER - 2):
                if y == H_TOWER - 3 and j:
                    continue
                put(tu + a * TOWER_R + c * j, tv + c * TOWER_R + a * j, y, "air")
        for y in range(8, H_TOWER - 12, 9):                                    # slit windows in the shaft
            put(tu + a * TOWER_R, tv + c * TOWER_R, y, "air")
            put(tu + a * TOWER_R, tv + c * TOWER_R, y + 1, "air")
    log["church"] = {"floor_y": y0, "blocks_footprint": len(cs)}


# ---------------------------------------------------------------- report

def main(name, seeds):
    for s in seeds:
        P = plan_v2(name, s)
        st = P["state"]
        print(f"seed {s}: plaza {st.sites['plaza']}; church {st.sites['church']}; "
              f"{len(st.sites['parks'])} parks {[(p['from'], p['cells']) for p in st.sites['parks']]}; "
              f"plots {sum(1 for p in st.placed if p['type'] == 'plot')}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], [int(s) for s in sys.argv[2:]])
