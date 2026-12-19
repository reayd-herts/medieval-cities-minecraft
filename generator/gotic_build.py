"""Gothic mode, G3-G4: turn a gotic.plan into blocks (Barri Gòtic façades).

  ../../.venv/bin/python gotic_build.py gotic256 0            # whole district -> builds/gotic256_s0/
  ../../.venv/bin/python gotic_build.py gotic256 0 --block    # one test block (G3) -> builds/gotic256_s0_block/
  ../../.venv/bin/python gotic_build.py gotic256 14 --furnish  # with street furniture (gotic_furniture.py)
                                                              # -> builds/gotic256_s14_furnished/
  ../../.venv/bin/python gotic_build.py gotic256 14 --v2       # landmarks.py plan, 1.20 lights, plaza, church, parks
                                                              # -> builds/gotic256_s14_v2/ (write_world_v2.py)
  ../../.venv/bin/python gotic_build.py --selftest

Buildings are shells: façades, a floor every 4 blocks and a roof. A façade is a
few modules repeated with seeded variation (D42): a bay every 3 blocks (a
window, or a French window with a balcony), shutters, a band at every floor
line, a cornice and a parapet. Plots are levelled one by one to the street in
front of them, with no margin, because plots touch (city_plan.md, Mode B).

Block names are Minecraft 1.12.2 with legacy data values. The orientation
values below were read through Amulet's translator (LOG.md, 19 Oct).
"""

import json
import sys
import warnings
from pathlib import Path

import numpy as np

from build import Model, save
from gotic import NEIGHBOURS, TOWER, WALL_T, groups, plan, rect
from layers import bfs
from style import DEFAULT_BUILD, build_settings

HERE = Path(__file__).resolve().parent

# heights, shares and spacings are settings (style.DEFAULT_BUILD; build(..., settings=...))

# legacy data -> modern state, checked with PyMCTranslate (1.12.2)
STAIRS = {"+x": 0, "-x": 1, "+z": 2, "-z": 3}     # facing = tall side; +4 upside down
DOOR = {"+x": 0, "+z": 1, "-x": 2, "-z": 3}       # facing; the upper half is data 8
TRAP_OPEN = {"-z": 4, "+z": 5, "-x": 6, "+x": 7}  # open trapdoor facing this way
TORCH = {"+x": 1, "-x": 2, "+z": 3, "-z": 4}      # wall torch pointing this way
DIR = {(1, 0): "+x", (-1, 0): "-x", (0, 1): "+z", (0, -1): "-z"}

WALLS = {"sandstone": ("sandstone", 2), "clay_white": ("stained_hardened_clay", 0),
         "clay_yellow": ("stained_hardened_clay", 4), "clay_orange": ("stained_hardened_clay", 1),
         "clay_grey": ("stained_hardened_clay", 8)}
TRIMS = [  # base and band block, cornice stairs, upper-half slab data (stone_slab)
    (("sandstone", 0), "sandstone_stairs", 9),
    (("stonebrick", 0), "stone_brick_stairs", 13),
]
PALETTE = {
    "air", "stone", "dirt", "grass", "planks", "hardened_clay", "stained_hardened_clay", "sandstone", "stonebrick",
    "sandstone_stairs", "stone_brick_stairs", "stone_slab", "double_stone_slab", "glass_pane", "dark_oak_door",
    "iron_bars", "trapdoor", "torch", "brick_block", "brick_stairs", "cobblestone_wall",
    # street furniture (gotic_furniture.py)
    "glowstone", "sea_lantern", "nether_brick_fence", "fence", "log", "leaves", "dark_oak_stairs", "wool", "water", "cauldron", "carpet",
    # v2 (landmarks.py, gotic_furniture v2 prefabs; Java 1.20 world via write_world_v2.py)
    "lantern", "chain", "polished_blackstone_wall", "lightning_rod", "red_flower", "yellow_flower", "stained_glass",
    "stained_glass_pane",
    # MSCAI-32: the old town's mixed ashlar at 2 blocks per metre (Java 1.19+ blocks; write_world_v2.MODERN)
    "mud_bricks", "packed_mud", "tuff",
}


def street_heights(st, flats=(), settings=None):
    """Street surface height: terrain on land, one above the water on bridges, smoothed by
    the median of the street cells within `street_smooth` (2: removes one-cell bumps and dips),
    each mask in `flats` (v2: the plaza, each park) set to its own median, then raised where
    needed so no step between street cells exceeds `street_step` (1)."""
    s = settings or DEFAULT_BUILD
    r = s["street_smooth"]
    from numpy.lib.stride_tricks import sliding_window_view
    L = st.L
    net = st.street | st.square
    raw = np.where(net, np.where(L["water"], L["h_w"] + 1, L["h"]), np.nan).astype(float)
    win = sliding_window_view(np.pad(raw, r, constant_values=np.nan), (2 * r + 1, 2 * r + 1))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)          # all-NaN windows away from streets
        hs = np.where(L["water"], raw, np.round(np.nanmedian(win, axis=(2, 3))))
    for f in flats:
        hs[f] = np.round(np.median(hs[f]))
    fixed = np.zeros(net.shape, dtype=bool)
    if s.get("flat_squares"):            # MSCAI-28: each square at one height (its median); streets ramp to it
        from gotic_stats import label
        for cells in groups(label(st.square)[0]).values():
            c = tuple(cells.T)
            hs[c] = np.round(np.median(hs[c]))
            fixed[c] = True
    if s.get("bridge_style") == "arch":  # MSCAI-28: each straight bridge's deck at one level; streets ramp to it
        import real_scale
        for b in getattr(st, "bridges", ()):
            c, y = real_scale.deck(st, b)
            hs[c] = y
            fixed[c] = True
    hs[~net] = -np.inf
    for _ in range(64):
        p = np.pad(hs, 1, constant_values=-np.inf)
        lift = np.maximum.reduce([p[2:, 1:-1], p[:-2, 1:-1], p[1:-1, 2:], p[1:-1, :-2]]) - s["street_step"]
        new = np.where(net & ~fixed, np.maximum(hs, lift), hs)
        if (new == hs).all():
            break
        hs = new
    return np.where(net, hs, np.nan)


def pave(m, st, hs, area, settings=None):
    """Stone paving (smooth stone; squares in a stone-brick grid), bridges with a low wall."""
    L = st.L
    W, D = hs.shape
    for x, z in zip(*np.nonzero(area & (st.street | st.square))):
        y = int(hs[x, z])
        for yy in range(int(L["h"][x, z]) + 1, y):
            if not L["water"][x, z]:
                m.set(x, yy, z, "stone")      # raised street: a stone embankment, not exposed dirt
        if st.square[x, z] and (x % 4 == 0 or z % 4 == 0):
            m.set(x, y, z, "stonebrick")
        else:
            m.set(x, y, z, "double_stone_slab", 8)
        m.column_air(x, z, y + 1, max(y, int(L["h"][x, z])) + (settings or DEFAULT_BUILD)["street_clear"])
        m.surf[x, z] = y
        if L["water"][x, z]:
            for dx, dz in NEIGHBOURS:
                a, b = x + dx, z + dz
                if 0 <= a < W and 0 <= b < D and L["water"][a, b] and not (st.street | st.square)[a, b]:
                    m.set(a, y, b, "stonebrick")
                    m.set(a, y + 1, b, "cobblestone_wall")


def street_stairs(m, st, hs, area, log):
    """Stone-brick stairs, tall side uphill, in place of the paving of a street cell that is one above exactly one
    lower neighbour and above none of the others (MSCAI-22). Not on water or door fronts. The stair stays at the
    paving height, so the feet and head cells above it are unchanged and walkability is kept."""
    W, D = hs.shape
    net = (st.street | st.square) & ~st.L["water"]
    fronts = {(x + d[0], z + d[1]) for _, x, z, d, _, _ in log["doors"]}
    n = 0
    for x, z in zip(*np.nonzero(net & area)):
        y = hs[x, z]
        lower = [d for d in NEIGHBOURS if 0 <= x - d[0] < W and 0 <= z - d[1] < D
                 and np.isfinite(hs[x - d[0], z - d[1]]) and hs[x - d[0], z - d[1]] < y]
        if len(lower) != 1 or (x, z) in fronts or hs[x - lower[0][0], z - lower[0][1]] != y - 1 \
                or not net[x - lower[0][0], z - lower[0][1]]:
            continue
        if m.blocks.get((x, int(y), z), ("",))[0] in ("double_stone_slab", "stonebrick"):
            m.set(x, int(y), z, "stone_brick_stairs", STAIRS[DIR[lower[0]]])
            n += 1
    return n


def earthworks(m, st):
    """Earth moved by the build (MSCAI-22): `cut`, terrain blocks removed (ground height above the new surface,
    summed over columns); `fill`, dirt placed; `plinth`, stone or trim placed under the floor of plots above the
    old ground (foundations and plinth walls, counted apart because it is masonry, not earth)."""
    h = m.L["h"].astype(int)
    cut = int(np.maximum(h - m.surf, 0).sum())
    fill = sum(nd[0] == "dirt" for nd in m.blocks.values())
    plots = st.plots > 0
    plinth = sum(1 for (x, y, z), nd in m.blocks.items()
                 if plots[x, z] and h[x, z] < y < m.surf[x, z] and nd[0] not in ("air", "dirt"))
    return {"cut": cut, "fill": fill, "earth": cut + fill, "plinth": plinth}


def level(m, x, z, y, top, fill=True):
    """Set the ground of one column to y (cut above, fill below with dirt unless `fill` is False) with `top` on it."""
    h = int(m.L["h"][x, z])
    for yy in range(h + 1, y if fill else h + 1):
        m.set(x, yy, z, "dirt")
    m.set(x, y, z, *top)
    m.column_air(x, z, y + 1, max(h, y) + 1)
    m.surf[x, z] = y


def terraces(cells, h, k, door, lowest=None):
    """Offsets of a plot's floor levels for `k` terraces (MSCAI-22): the cells are split into k bands of equal
    size along the slope of a plane fitted to the ground, and each band's offset is the difference between its
    median ground and that of the band holding the door, so the door's band stays at the street level. A band
    is offset no lower than the highest `lowest[cell]` of its cells. Empty for k = 1 or level ground."""
    lowest = lowest or {}
    if k == 1:
        return {}
    c = np.asarray(cells, dtype=float)
    g = h[tuple(np.asarray(cells).T)].astype(float)
    slope = np.linalg.lstsq(np.c_[c - c.mean(0), np.ones(len(c))], g, rcond=None)[0][:2]
    if not np.abs(slope).max() > 1e-9:
        return {}
    band = np.empty(len(c), dtype=int)
    for i, part in enumerate(np.array_split(np.argsort(c @ slope, kind="stable"), k)):
        band[part] = i
    med = [np.median(g[band == i]) for i in range(k)]
    keys = list(map(tuple, np.asarray(cells).tolist()))
    ref = med[band[keys.index(tuple(door))]]
    o = [max([int(round(med[i] - ref))] + [lowest[key] for key, b in zip(keys, band) if b == i and key in lowest])
         for i in range(k)]
    return {key: o[b] for key, b in zip(keys, band)}


def runs(cells, d):
    """Split the wall cells facing d into straight runs, ordered along the wall."""
    along = 1 if d[0] else 0
    cs = sorted(cells, key=lambda c: (c[1 - along], c[along]))
    out, cur = [], [cs[0]]
    for c in cs[1:]:
        p = cur[-1]
        if c[1 - along] == p[1 - along] and c[along] == p[along] + 1:
            cur.append(c)
        else:
            out.append(cur)
            cur = [c]
    return out + [cur]


def bays(n, every=3):
    """Window positions in a run of n cells: one every `every`, centred, piers at both ends.
    Runs of 1-2 cells (the steps of a diagonal street front) get one window each."""
    if n < 3:
        return [n // 2]
    k = (n - 2 + every) // every
    start = (n - (every * (k - 1) + 1)) // 2
    return [start + every * i for i in range(k)]


def ahead(st, x, z, d, need=3):
    """True if at least `need` street cells (not water) lie ahead of (x, z) in direction d."""
    W, D = st.street.shape
    net = st.street | st.square
    for i in range(need):
        a, b = x + d[0] * i, z + d[1] * i
        if not (0 <= a < W and 0 <= b < D) or not net[a, b] or st.L["water"][a, b]:
            return False
    return True


def building(m, st, pid, cells, info, hs, rng, log, settings=None):
    """One plot: levelled ground, walls, floors, façades, roof. Records doors and
    balconies in `log` for the self-test."""
    S = settings or DEFAULT_BUILD
    GF, STOREY, LAMP_EVERY = S["ground_floor"], S["storey"], S["lamp_every"]
    W, D = st.plots.shape
    net = st.street | st.square
    cellset = set(map(tuple, cells))
    faces = {}
    for x, z in cells:
        for d in NEIGHBOURS:
            a, b = x + d[0], z + d[1]
            if (a, b) in cellset:
                continue
            inside = 0 <= a < W and 0 <= b < D
            kind = "party" if inside and (st.plots[a, b] or st.wall[a, b] or st.tower[a, b]) \
                else "street" if inside and net[a, b] else "back"
            faces.setdefault((x, z), []).append((d, kind))
    front = [(c, d) for c, fl in faces.items() for d, k in fl if k == "street"]

    def opening(x, z, d, ys, blocks):
        """Fill a window or door opening one block back from the façade (a reveal), leaving the
        façade cell open; flush where the cell behind is another wall (narrow corners)."""
        inner = (x - d[0], z - d[1])
        recess = inner in cellset and inner not in faces
        for y, blk in zip(ys, blocks):
            blk = trim if blk[0] == "trim" else blk
            if recess:
                m.set(x, y, z, "air")
                m.set(inner[0], y, inner[1], *blk)
            else:
                m.set(x, y, z, *blk)
    def recessed(x, z, d):
        inner = (x - d[0], z - d[1])
        return inner in cellset and inner not in faces
    fh = [hs[c[0] + d[0], c[1] + d[1]] for c, d in front]
    base = int(np.median(fh))
    flat_fronts = getattr(st, "v2", False) or S.get("flat_squares") or S.get("bridge_style") == "arch"
    if flat_fronts and min(abs(h - base) for h in fh) > 1:
        base = int(min(fh, key=lambda h: abs(h - base)))     # v2: flattened plaza/park fronts can leave the median between levels
    F = info["floors"]
    xr = np.random.default_rng([int(pid), 29])      # MSCAI-29 draws: never the build's stream (hashes)
    if S.get("floors_range") and S.get("bpm", 1) > 1:     # MSCAI-33: drawn in the range (old town 2-3 storeys)
        F = int(xr.integers(S["floors_range"][0], S["floors_range"][1] + 1))
    elif S.get("floors_range"):
        F = int(min(max(F, S["floors_range"][0]), S["floors_range"][1]))
    floors = [base] + [base + GF + STOREY * k for k in range(F - 1)]
    yr = base + GF + STOREY * (F - 1)
    wall = WALLS[info["material"]]
    trim, cornice, tslab = TRIMS[int(rng.integers(len(TRIMS)))]
    if S.get("materials"):
        wall = tuple(S["materials"][int(xr.integers(len(S["materials"])))])
    if S.get("trim"):
        trim, cornice, tslab = tuple(S["trim"][:2]), S["trim"][2], S["trim"][3]
    edge = S.get("roof_edge", "cornice")
    if edge == "varied":
        edge = ("cornice", "eaves", "plain")[int(xr.integers(3))]
    roof_kind = info["roof"] if S.get("pitched") is None else ("pitched" if xr.random() < S["pitched"] else "flat")
    # the draw order is fixed (the default build's hash depends on it): any-balconies, share, long, shop, shutters
    style = {"balcony": float(rng.uniform(*S["balcony_share"])) if rng.random() < S["balcony_chance"] else 0.0,
             "long1": rng.random() < S["long_balcony"], "shop": rng.random() < S["shop"],
             "shutters": rng.random() < S["shutters"]}
    if info.get("plaza"):             # v2: the plaza's uniform façades (balconies on every upper window, shops, shutters)
        trim, cornice, tslab = TRIMS[0]
        style = {"balcony": 1.0, "long1": False, "shop": True, "shutters": True}
    log["style"][pid] = {**style, "roof": roof_kind, "floors": F, "material": info["material"], "trim": trim[0]}
    if S.get("materials"):
        log["style"][pid]["wall"] = list(wall)

    # the door: the street-facing cell whose street is closest to the ground floor, a bay if possible
    bykey = {}
    for c, fl in faces.items():
        for d, kind in fl:
            if kind != "party":
                bykey.setdefault((d, kind), []).append(c)
    bay_cells = {(run[i], d) for (d, kind), cs in bykey.items() if kind == "street"
                 for run in runs(cs, d) for i in bays(len(run), S["bay"])}
    door = min(front, key=lambda cd: (abs(hs[cd[0][0] + cd[1][0], cd[0][1] + cd[1][1]] - base), cd not in bay_cells, cd))
    # terraces: each cell's levels are offset by its band's (0 in the door's band, and everywhere for one level)
    # a band with a street front steps down at most to 1 below that street, which keeps its balconies and their
    # brackets out of the walking space; it is never forced above the plot's level
    lowest = {}
    for c, d in front:
        lowest[c] = max(lowest.get(c, -10**6), min(0, int(hs[c[0] + d[0], c[1] + d[1]]) - 1 - base))
    off = terraces(cells, m.L["h"], S["plot_levels"], door[0], lowest)

    def at(x, z):
        """Ground floor, floor lines and roof line of the cell (x, z)."""
        o = off.get((x, z), 0)
        return base + o, [f + o for f in floors], yr + o

    house_stage, m.stage = m.stage, "earthworks"       # the build viewer shows the levelling first
    for x, z in cells:
        level(m, x, z, at(x, z)[0], ("stone", 0), S["foundation"] == "cut_fill")
    m.stage = house_stage
    for x, z in cells:
        b, fls, top = at(x, z)
        for y in fls[1:]:
            m.set(x, y, z, "planks", 1)
        m.set(x, top, z, "hardened_clay")
    for (x, z), fl in faces.items():
        b, fls, top = at(x, z)
        # carry the wall down in stone to the lowest ground next to it, so no fill shows under the façade
        low = min([int(m.L["h"][x, z])] + [int(hs[x + d[0], z + d[1]]) for d, k in fl if k == "street"])
        for y in range(low + 1, b):
            m.set(x, y, z, *trim)
        for y in range(b + 1, top):
            m.set(x, y, z, *(trim if y <= b + GF or y in fls else wall))
    for x, z in cells:                # terraces: wall up the step from a lower band's roof line to this cell's
        for dx, dz in NEIGHBOURS:
            o = off.get((x + dx, z + dz))
            if o is not None and o < off[(x, z)]:
                for y in range(yr + o + 1, yr + off[(x, z)]):
                    m.set(x, y, z, *wall)
    if S.get("bpm", 1) > 1:           # MSCAI-31: half-metre detail on the street fronts (house_detail.py)
        from types import SimpleNamespace
        import house_detail
        house_detail.facade(SimpleNamespace(m=m, st=st, pid=pid, cellset=cellset, faces=faces, bykey=bykey, at=at,
                                            door=door, base=base, S=S, wall=wall, trim=trim, cornice=cornice,
                                            tslab=tslab, style=style, edge=edge, log=log, xr=xr, net=net, W=W, D=D,
                                            hs=hs))
        roof(m, st, cells, faces, yr, wall, roof_kind, rng, S["roof_steps"], off)
        if roof_kind == "flat":       # a parapet 1 m high
            for (x, z), fl in faces.items():
                m.set(x, at(x, z)[2] + 2, z, *wall)
        if S.get("wall_mix"):         # MSCAI-32: mixed ashlar in place of the one wall block
            house_detail.retexture(m, [(x, z, at(x, z)[0] - 8, at(x, z)[2] + 4, set(at(x, z)[1][1:])) for x, z in faces],
                                   wall, trim, S["wall_mix"], int(pid))
        return base
    (x, z), d = door
    opening(x, z, d, range(base + 1, base + 4), [("dark_oak_door", DOOR[DIR[d]]), ("dark_oak_door", 8), ("glass_pane", 0)])
    log["doors"].append((pid, x, z, d, base + 1, int(hs[x + d[0], z + d[1]])))

    for (d, kind), cs in bykey.items():
        n = DIR[d]
        for run in runs(cs, d):
            pos = set(bays(len(run), S["bay"]))
            long1 = kind == "street" and style["long1"] and len(floors) > 2
            for i, (x, z) in enumerate(run):
                ox, oz = x + d[0], z + d[1]
                b, fls, yt = at(x, z)
                if kind == "back":
                    if i in pos:
                        for y in fls[1:]:
                            m.set(x, y + 1, z, "glass_pane")
                            m.set(x, y + 2, z, "glass_pane")
                    continue
                if 0 <= ox < W and 0 <= oz < D and not st.L["water"][ox, oz]:
                    if edge == "cornice":
                        m.set(ox, yt, oz, cornice, STAIRS[DIR[(-d[0], -d[1])]] + 4)
                    elif edge == "eaves":
                        m.set(ox, yt, oz, "stone_slab", 12)                    # brick slab, top half
                    if i % LAMP_EVERY == LAMP_EVERY // 2 and i not in pos:
                        m.set(ox, b + GF - 1, oz, "torch", TORCH[n])
                if i in pos and (x, z, d) != (*door[0], door[1]):
                    if style["shop"]:
                        opening(x, z, d, range(b + 1, b + 4), [("glass_pane", 0)] * 3)
                    else:
                        opening(x, z, d, range(b + 1, b + 4), [("trim", 0), ("iron_bars", 0), ("iron_bars", 0)])
                    if S.get("frames") and recessed(x, z, d):
                        m.set(x, b + 3, z, "stone_slab", tslab | 8)            # lintel
                for y in fls[1:]:
                    first, top = y == fls[1], y == fls[-1]
                    if long1 and first:
                        span = [i]                                  # the long balcony is built cell by cell
                    elif i in pos and not top and rng.random() < style["balcony"]:
                        span = [j for j in (i - 1, i, i + 1) if 0 <= j < len(run)]   # a little wider than the window
                    else:
                        span = []
                    spots = [(run[j][0] + d[0], run[j][1] + d[1]) for j in span]
                    # also refuse a cell that sits in front of an earlier balcony facing another way (street corners)
                    balcony = bool(spots) and all(ahead(st, a, b, d) and (a + d[0], y, b + d[1]) not in log["balcony_cells"]
                                                  and (a, y, b) not in log["balcony_fronts"] for a, b in spots)
                    if balcony:
                        for k, (a, b) in zip(span, spots):
                            m.set(a, y, b, "stone_slab", tslab)
                            m.set(a, y + 1, b, "iron_bars")
                            log["balconies"].append((pid, a, b, d, y))
                            log["balcony_cells"].add((a, y, b))
                            log["balcony_fronts"].add((a + d[0], y, b + d[1]))
                            # brackets: under both ends of a short balcony, every third cell of a long one
                            # never over a street torch (it sits at the bracket's height under the first floor)
                            if ((len(span) > 1 and k in (span[0], span[-1])) or (len(span) == 1 and k % 3 == 1)) \
                                    and m.blocks.get((a, y - 1, b), ("",))[0] != "torch":
                                m.set(a, y - 1, b, cornice, STAIRS[DIR[(-d[0], -d[1])]] + 4)
                    if i not in pos:
                        continue
                    if not balcony and S.get("window_skip", 0) > 0 and xr.random() < S["window_skip"]:
                        continue                                    # irregular façade: this window left out
                    frame = S.get("frames") and recessed(x, z, d)
                    if balcony:
                        opening(x, z, d, (y + 1, y + 2, y + 3), [("dark_oak_door", DOOR[n]), ("dark_oak_door", 8), ("glass_pane", 0)])
                        if frame:
                            m.set(x, y + 3, z, "stone_slab", tslab | 8)
                    else:
                        small = S.get("window") == "small"
                        if small:
                            opening(x, z, d, (y + 2, y + 3), [("glass_pane", 0), ("glass_pane", 0)])
                        else:
                            opening(x, z, d, (y + 1, y + 2, y + 3), [("iron_bars", 0), ("glass_pane", 0), ("glass_pane", 0)])
                        if frame:
                            m.set(x, y + (2 if small else 1), z, "stone_slab", tslab & 7)   # sill
                            m.set(x, y + 3, z, "stone_slab", tslab | 8)                     # lintel
                        if 0 <= ox < W and 0 <= oz < D and net[ox, oz] and (ox, y, oz) not in log["balcony_cells"]:
                            m.set(ox, y, oz, "stone_slab", tslab)          # sill
                        if style["shutters"]:
                            for j in (i - 1, i + 1):
                                if 0 <= j < len(run):
                                    sx, sz = run[j][0] + d[0], run[j][1] + d[1]
                                    if 0 <= sx < W and 0 <= sz < D and net[sx, sz] and (sx, y + 1, sz) not in log["balcony_cells"]:
                                        m.set(sx, y + 2, sz, "trapdoor", TRAP_OPEN[n])
                                        m.set(sx, y + 3, sz, "trapdoor", TRAP_OPEN[n])

    if S.get("door_arch", "none") != "none":
        arch_door(m, door, bykey, recessed, cellset.__contains__, base, S, trim, log, pid)
    if S.get("string_course"):        # a slab band at every upper floor line, where nothing else stands
        for (x, z), d in front:
            ox, oz = x + d[0], z + d[1]
            if not (0 <= ox < W and 0 <= oz < D) or not net[ox, oz] or st.L["water"][ox, oz]:
                continue
            for y in at(x, z)[1][1:]:
                if m.blocks.get((ox, y, oz), ("air",))[0] == "air":
                    m.set(ox, y, oz, "stone_slab", tslab | 8)
    # stone strips at both ends of every street-facing run (corners and the line to the neighbour)
    for (d, kind), cs in bykey.items():
        if kind != "street":
            continue
        for run in runs(cs, d):
            pos = set(bays(len(run), S["bay"]))
            for j in {0, len(run) - 1} - pos:
                x, z = run[j]
                b, _, yt = at(x, z)
                for y in range(b + GF + 1, yt):
                    m.set(x, y, z, *trim)

    roof(m, st, cells, faces, yr, wall, roof_kind, rng, S["roof_steps"], off)
    return base


def arch_door(m, door, bykey, recessed, inside, base, S, trim, log, pid):
    """MSCAI-29: the door becomes a 3-wide arched doorway, recessed one block: the two cells beside it open at
    base+1..2 with stone jambs set back, upside-down stairs (tall side away from the door) springing the arch at
    base+3, a chiselled keystone over it; "pointed" opens the middle one block higher (ground floor of 6 or more).
    Only where the door is recessed and both neighbours in the same straight run have a plot cell behind them."""
    (x, z), d = door
    run = next((r for r in runs(bykey[(d, "street")], d) if (x, z) in r), None)
    if run is None:
        return
    j = run.index((x, z))
    if not (0 < j < len(run) - 1) or not recessed(x, z, d) \
            or not all(inside((c[0] - d[0], c[1] - d[1])) for c in (run[j - 1], run[j + 1])):
        return
    pointed = S["door_arch"] == "pointed" and S["ground_floor"] >= 6
    for c in (run[j - 1], run[j + 1]):
        away = (c[0] - x, c[1] - z)
        for y in (base + 1, base + 2):
            m.set(c[0], y, c[1], "air")
            m.set(c[0] - d[0], y, c[1] - d[1], *trim)
        m.set(c[0], base + 3, c[1], "stone_brick_stairs", STAIRS[DIR[away]] + 4)
    top = base + 3
    if pointed:
        m.set(x, base + 4, z, "air")
        m.set(x - d[0], base + 4, z - d[1], "glass_pane", 0)
        top = base + 4
    m.set(x, top + 1, z, "stonebrick", 3)
    log.setdefault("arches", []).append((pid, x, z, d, "pointed" if pointed else "round"))


def roof(m, st, cells, faces, yr0, wall, kind, rng, steps=2, off=None):
    """Flat roof terrace (parapet, stair hut, chimney) or a low hipped roof of brick stairs. `off`: terrace
    offsets of the roof line by cell (gotic_build.terraces)."""
    off = off or {}
    shape = st.plots.shape
    perim = np.zeros(shape, dtype=bool)
    perim[tuple(np.array(list(faces)).T)] = True
    own = np.zeros(shape, dtype=bool)
    own[tuple(cells.T)] = True
    d, nx, nz = bfs(perim, allowed=own)
    if kind == "flat":
        for (x, z), fl in faces.items():
            street = any(k == "street" for _, k in fl)
            yr = yr0 + off.get((x, z), 0)
            m.set(x, yr + 1, z, *(("iron_bars", 0) if street and (x + z) % 2 else wall))
        inner = [tuple(c) for c in cells if d[c[0], c[1]] >= 2]
        if inner:
            cx, cz = inner[int(rng.integers(len(inner)))]
            yr = yr0 + off.get((cx, cz), 0)
            for x in range(cx - 1, cx + 2):
                for z in range(cz - 1, cz + 2):
                    for y in range(yr + 1, yr + 4):
                        m.set(x, y, z, *wall)
                    m.set(x, yr + 4, z, "stone_slab", 0)
            m.set(cx, yr + 1, cz, "air")
            m.set(cx, yr + 2, cz, "air")
            m.set(cx + 1, yr + 1, cz, "dark_oak_door", DOOR["+x"])
            m.set(cx + 1, yr + 2, cz, "dark_oak_door", 8)
        ones = [tuple(c) for c in cells if d[c[0], c[1]] == 1]
        if ones and rng.random() < 0.6:
            x, z = ones[int(rng.integers(len(ones)))]
            yr = yr0 + off.get((x, z), 0)
            for y in range(yr + 1, yr + 4):
                m.set(x, y, z, "brick_block")
        return
    for x, z in cells:
        yr = yr0 + off.get((x, z), 0)
        k = int(min(d[x, z], steps))
        for y in range(yr + 1, yr + 1 + k):
            m.set(x, y, z, "brick_block")
        if k == steps:
            m.set(x, yr + 1 + k, z, "brick_block")
            continue
        v = (x - nx[x, z], z - nz[x, z])
        up = (int(np.sign(v[0])), 0) if abs(v[0]) >= abs(v[1]) else (0, int(np.sign(v[1])))
        if up == (0, 0):
            up = (1, 0)
        m.set(x, yr + 1 + k, z, "brick_stairs", STAIRS[DIR[up]])


def wall_geometry(st):
    """(wall thickness, tower width, tower depth): city.plan's settings (st.w, MSCAI-28), else gotic's constants."""
    w = getattr(st, "w", None)
    if w is None or not hasattr(w, "wall_t"):
        return WALL_T, TOWER, WALL_T + 2
    return w.wall_t, w.tower_w, w.wall_t + w.tower_out


def roman_wall(m, st, hs, rng, settings=None):
    """Stone wall `wall_h` high with crenellations, towers `tower_h` high, a lintel over each gate.
    Optional (docs/roman_town.md; all off by default, which gives the block model as before):
    `gate_towers` adds a tower each side of every gate, `tower_round` cuts the outer corners of the
    towers (D-shaped, as most of Barcino's), `wall_walk` keeps the merlons to the outer edge so the
    top of the wall and towers is a walk behind a parapet."""
    S = {**DEFAULT_BUILD, **(settings or {})}
    WALL_H, TOWER_H = S["wall_h"], S["tower_h"]
    WALL_T = wall_geometry(st)[0]
    L = st.L
    x0, z0, cw, cd = st.core
    shape = st.wall.shape
    inner = rect(shape, x0, z0, cw, cd)
    towers = st.tower
    if S["gate_towers"]:
        towers = towers | gate_towers(st, inner)
    if S["tower_round"]:
        band = rect(shape, x0 - WALL_T, z0 - WALL_T, cw + 2 * WALL_T, cd + 2 * WALL_T) & ~inner
        n = sum(np.roll(towers, k, a) for k in (1, -1) for a in (0, 1))
        towers = towers & ~((n == 2) & ~band)        # outer corners: two neighbours in the tower, off the wall
    solid = st.wall | towers
    if S["wall_walk"]:
        near = np.zeros(shape, dtype=bool)
        for k in (1, -1):
            for a in (0, 1):
                near |= np.roll(~(solid | inner), k, a)
        parapet = solid & near
    else:
        parapet = solid
    for mask, top in ((st.wall & ~towers, WALL_H), (towers, TOWER_H)):
        for x, z in zip(*np.nonzero(mask)):
            g = int(L["h"][x, z])
            m.column_air(x, z, g + 1, g + top + 2)
            for y in range(g + 1, g + top + 1):
                m.set(x, y, z, "stonebrick", int(rng.choice([0, 0, 0, 1, 2])))
            if (x + z) % 2 and parapet[x, z]:
                m.set(x, g + top + 1, z, "stonebrick", 0)
    ring = rect(shape, x0 - WALL_T, z0 - WALL_T, cw + 2 * WALL_T, cd + 2 * WALL_T) & ~inner
    for x, z in zip(*np.nonzero(ring & st.street)):
        y = int(hs[x, z])
        for yy in range(y + 6, int(L["h"][x, z]) + WALL_H + 1):
            m.set(x, yy, z, "stonebrick", 0)


def gate_towers(st, inner):
    """A TOWER-wide tower each side of every gate, in the tower zone beside the gate street (Barcino's gates
    were flanked by towers), clear of the street and the core."""
    out = np.zeros(st.wall.shape, dtype=bool)
    W, D = out.shape
    _, TW, T = wall_geometry(st)
    for (gx, gz), (dx, dz) in st.gates:
        px, pz = abs(dz), abs(dx)
        for side in (-1, 1):
            for off in range(2, 3 + TW):
                for k in range(T):
                    x, z = gx + side * off * px + dx - k * dx, gz + side * off * pz + dz - k * dz
                    if 0 <= x < W and 0 <= z < D:
                        out[x, z] = True
    return out & st.walled & ~st.street & ~inner


def test_block(st):
    """G3: a core block with 4-8 plots and the most street frontage."""
    best, score = None, -1
    core = rect(st.plots.shape, *st.core)
    for b, cells in groups(st.block).items():
        ids = np.unique(st.plots[tuple(cells.T)])
        ids = ids[ids > 0]
        if 4 <= len(ids) <= 8 and core[tuple(cells.T)].all():
            s = int((st.plots[tuple(cells.T)] > 0).sum())
            if s > score:
                best, score = b, s
    return best


def build(P, seed=0, block=None, furnish=False, settings=None, wall=None, aqueduct=None, styles=None):
    """P from gotic.plan, or from landmarks.plan_v2 (then the arcade, church and v2 furniture are built).
    `settings`: building and terrain settings over style.DEFAULT_BUILD (style.build_settings).
    `wall`: None (no medieval wall, the default) or a dict over outer_wall.DEFAULTS ({} for the defaults).
    `styles`: None (every house from `settings`) or {"old_town": settings, "later_town": settings} (style.style_builds,
    MSCAI-29): houses on plots in the Roman zone use old_town, the others later_town."""
    S = build_settings({"build": settings})        # unknown keys are an error
    st = P["state"]
    v2 = getattr(st, "v2", False)
    m = Model(st.L)
    rng = np.random.default_rng(seed)
    hs = street_heights(st, [st.plaza] + [st.park == i for i in range(1, int(st.park.max()) + 1)] if v2 else (), S)
    area = np.ones(st.plots.shape, dtype=bool)
    if block is not None:
        own = st.block == block
        area = rect(own.shape, *(np.argwhere(own).min(0) - 6), *(np.ptp(np.argwhere(own), 0) + 13))
    m.stage = "streets"
    pave(m, st, hs, area, S)
    if S["flat_squares"]:
        import real_scale
        real_scale.square_steps(m, st, hs)
    if S["bridge_style"] == "arch" and block is None:
        import real_scale
        m.stage = "bridges"
        log_b = real_scale.bridges(m, st, hs)
    log = {"doors": [], "balconies": [], "balcony_cells": set(), "balcony_fronts": set(), "base": {}, "style": {}}
    if S["bridge_style"] == "arch" and block is None:
        log["bridges"] = log_b
    info = {p["id"]: p for p in st.placed if p["type"] == "plot"}
    core = getattr(st, "walled", None)                  # the Roman zone: city.plan's walled mask, else the core
    core = rect(st.plots.shape, *st.core) if core is None else core
    old = (styles or {}).get("old_town") or {}
    romans = set()
    if old.get("roman_share") and old["bpm"] > 1 and getattr(st, "walled", None) is not None:
        import roman                                  # MSCAI-33: Roman houses on part of the Roman town's blocks
        romans = roman.roman_blocks(st, old["roman_share"])
    for pid, cells in groups(st.plots).items():
        if block is not None and st.block[tuple(cells[0])] != block:
            continue
        inside = bool(core[tuple(cells[0])])
        m.stage = "roman houses" if inside else "medieval houses"
        SP = S if not styles else styles["old_town" if inside else "later_town"]
        if styles:
            log.setdefault("house_style", {})[pid] = "old_town" if inside else "later_town"
        if inside and int(st.block[tuple(cells[0])]) in romans:
            m.stage = "roman houses"
            log["house_style"][pid] = "roman"
            log["base"][pid] = roman.house(m, st, pid, cells, info[pid], hs, log, SP)
            continue
        log["base"][pid] = building(m, st, pid, cells, info[pid], hs, rng, log, SP)
    m.stage = "street stairs and courtyards"
    if S["street_stairs"]:
        log["stairs"] = street_stairs(m, st, hs, area, log)
    for b, cells in groups(st.block * (st.courtyard & area)).items():   # courtyards: grass at the block's median ground
        y = int(np.median([log["base"].get(int(i), np.nan) for i in np.unique(st.plots[st.block == b]) if i]
                          or [np.median(st.L["h"][tuple(cells.T)])]))
        for x, z in cells:
            level(m, x, z, y, ("grass", 0))
    if getattr(st, "landmarks", None) and block is None:     # MSCAI-29 (old_town.place): before the wall and furniture
        import old_town
        m.stage = "arcade and church"
        old_town.build(m, st, hs, seed, log, mix=(styles or {}).get("old_town", {}).get("wall_mix")
                       if S["bpm"] > 1 else None, bpm=S["bpm"])
    m.stage = "roman wall"
    m.log = log
    if block is None and S["wall_style"] == "real":
        import real_scale
        real_scale.roman_wall(m, st, hs, rng, S)
    elif block is None:
        roman_wall(m, st, hs, rng, S)
    if v2:                            # before the furniture, so its walk map sees piers and church walls
        import landmarks
        log.update(arcade_piers=0, arcade_lanterns=0)
        m.stage = "arcade and church"
        landmarks.build_arcade(m, st, hs, log)
        landmarks.build_church(m, st, hs, np.random.default_rng(30_000 + seed), log)
        m.cleared |= st.church
    m.cleared |= area & ~st.L["water"] & ((st.plots > 0) | st.courtyard | st.street | st.square)
    m.log = log
    m.hs = hs
    if wall is not None and block is None:   # before the furniture, so it sees the wall and the gates
        import outer_wall
        m.stage = "outer wall"
        outer_wall.apply(m, P, hs, wall, seed)
    if aqueduct is not None and block is None:   # after the outer wall (the route passes through it), before the furniture
        import aqueduct as aq
        m.stage = "aqueduct"
        aq.apply(m, P, hs, aqueduct, seed)
    if furnish:                       # build stage only, after everything else, with its own RNG
        from gotic_furniture import furnish as add_furniture
        m.stage = "furniture"
        m.furniture = add_furniture(m, st, hs, area, seed)
    if S.get("paving_mix") and S["bpm"] > 1 and getattr(st, "walled", None) is not None:
        repave(m, st, hs, S["paving_mix"], S["bpm"])
    return m


def repave(m, st, hs, mix, q):
    """MSCAI-32: the smooth-stone paving inside the Roman wall relaid with the mix, in flagstones 1 m across (q x q
    blocks, every other row offset by half a stone). Last, so street stairs, paving lights and squares' stone-brick
    grids (not smooth stone) are kept."""
    from house_detail import mixhash, pick
    for x, z in zip(*np.nonzero(st.walled & (st.street | st.square) & np.isfinite(hs))):
        y = int(hs[x, z])
        if m.blocks.get((x, y, z)) == ("double_stone_slab", 8):
            row = z // q
            m.blocks[(int(x), y, int(z))] = pick(mix, mixhash((x + (row % 2) * (q // 2)) // q, row, 11))   # order kept


def check_palette(m):
    bad = sorted({n for n, _ in m.blocks.values()} - PALETTE)
    assert not bad, f"blocks outside the Gothic palette: {bad}"


def check(m, st):
    check_palette(m)
    for pid, ox, oz, d, y in m.log["balconies"]:
        assert ahead(st, ox, oz, d), f"balcony of plot {pid} over a street narrower than 3"
        assert (ox + d[0], y, oz + d[1]) not in m.log["balcony_cells"], f"balcony of plot {pid} faces another"
    doors = {pid for pid, x, z, d, y, s in m.log["doors"] if abs((y - 1) - s) <= 1}
    built = set(m.log["base"])
    assert doors == built, f"plots without a door at street level: {sorted(built - doors)[:10]}"


def selftest():
    P = plan("gotic256", 0)
    st = P["state"]
    b = test_block(st)
    m = build(P, 0, block=b)
    check(m, st)
    print(f"gotic_build selftest ok: block {b}, {len(m.log['base'])} plots, {len(m.log['balconies'])} balconies, "
          f"{len(m.blocks)} blocks")


def door_reach(m, st, hs, walk=None):
    """(doors whose front cell is on the largest connected 2-wide walker area, all doors,
    number of 2-wide walker areas that hold a door)."""
    from gotic_furniture import walkable, walker_doors
    net = st.street | st.square
    walk = walkable(m, net, hs) if walk is None else walk
    fronts = {(x + d[0], z + d[1]) for _, x, z, d, _, _ in m.log["doors"]}
    g = sorted(walker_doors(walk, fronts), key=len)
    return (len(g[-1]) if g else 0), len(fronts), len(g)


def main(name, seed, block_mode, furnish=False, v2=False):
    if v2:
        from landmarks import plan_v2
        P, furnish = plan_v2(name, seed), True
    else:
        P = plan(name, seed)
    st = P["state"]
    b = test_block(st) if block_mode else None
    m = build(P, seed, block=b, furnish=furnish)
    check(m, st)
    tag = f"{name}_s{seed}" + ("_block" if block_mode else "") + ("_v2" if v2 else "_furnished" if furnish else "")
    assert not v2 or not (HERE / "builds" / tag).exists(), f"builds/{tag} exists; not overwritten"
    out = save(m, P, tag)
    np.save(out / "plots.npy", np.where(st.block == b, st.plots, 0) if block_mode else st.plots)
    info = json.loads((out / "build.json").read_text())
    info["test_block"] = b
    info["styles"] = m.log["style"]
    info["doors"] = [[int(p), int(x), int(z), list(map(int, d)), int(y), int(s)] for p, x, z, d, y, s in m.log["doors"]]
    info["forum"] = list(map(int, st.forum))
    info["forum_y"] = int(m.hs[st.forum])
    if furnish:
        from gotic_furniture import check as check_furniture, counts
        F = m.furniture
        print(f"furniture: {counts(F)}, {F.filled} lamps from the fill pass, removed to light a cell: {F.removed}, "
              f"{check_furniture(m, st, F)} doors reached by a 2-wide path")
        info["furniture"] = counts(F)
        info["furniture_fill"] = F.filled
    if v2:
        from gotic_furniture import feet_light, walkable, TARGET
        net = st.street | st.square
        f = feet_light(m, st, m.hs, net)
        walk = walkable(m, net, m.hs)
        P0 = plan(name, seed)
        m0 = build(P0, seed)
        r0 = door_reach(m0, P0["state"], m0.hs)
        r1 = door_reach(m, st, m.hs, m.furniture.walk0)
        r2 = door_reach(m, st, m.hs, m.furniture.walk)
        info.update(v2=True, sites=st.sites, arcade={k: m.log[k] for k in ("arcade_piers", "arcade_lanterns")},
                    church=m.log.get("church"), door_reach={"v1_bare": r0, "v2_bare": r1, "v2_furnished": r2},
                    light={"target": TARGET, "walkable": int(walk.sum()), "lit": int((f[walk] >= TARGET).sum()),
                           "min": float(np.nanmin(f[walk])), "median": float(np.nanmedian(f[walk]))},
                    plaza_rect=st.plaza_rect, park_cells=int((st.park > 0).sum()))
        np.save(out / "park.npy", st.park)
        np.save(out / "hs.npy", m.hs)
        np.save(out / "plaza.npy", st.plaza)
        np.save(out / "church.npy", st.church)
        print(f"doors on the largest 2-wide walker area (reached, all, areas holding doors): v1 bare {r0}, "
              f"v2 bare {r1}, v2 furnished {r2}")
        print(f"light: {info['light']}")
        print(f"sites: {st.sites}")
    (out / "build.json").write_text(json.dumps(info, indent=1, default=int))
    print(f"{out.relative_to(HERE)}: {len(m.blocks)} blocks, {len(m.log['base'])} plots, "
          f"{len(m.log['balconies'])} balconies, {len(m.log['doors'])} doors")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    elif len(sys.argv) >= 3:
        main(sys.argv[1], int(sys.argv[2]), "--block" in sys.argv, "--furnish" in sys.argv, "--v2" in sys.argv)
    else:
        sys.exit(__doc__)
