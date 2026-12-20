"""MSCAI-33: Roman buildings of the town inside the Roman wall at 2 blocks per metre (bpm > 1 only).

    gotic_build.build: plots on the blocks chosen by roman_blocks() are built by house() in place of building();
    old_town.build: forum() (porticoes round the forum) and temple() (the Temple of Augustus, whole) at bpm > 1.

House types (docs/roman_town.md; Pompeii and Ostia as the models for Barcino's houses, which survive only in plan):
- domus: one storey (5 m) turned inwards: blank street walls with a red dado, few small high windows, one doorway
  with a passage (fauces) to an atrium-peristyle courtyard: a portico of columns (chiselled base and capital) under an
  architrave, a garden and a pool (impluvium); low-pitched red tile roofs (rise 1 in 2) over the rooms round it.
  Plots with no room for a courtyard 3 m in from every wall are insulae.
- insula: 2 or 3 storeys of brick (ground floor 4 m, upper 3 m), the ground floor on the street a row of tabernae
  (shops) with wide round-arched openings, small upper windows with stone sills, a stone band at every floor, a low
  tile hip roof.
Every draw is a stable hash of the plot (house_detail.mixhash): the build's random stream is not touched.
"""

import numpy as np

from gotic import NEIGHBOURS
from house_detail import mixhash

STAIRS = {(1, 0): 0, (-1, 0): 1, (0, 1): 2, (0, -1): 3}     # tall side towards this direction; +4 upside down
DOOR = {(1, 0): 0, (0, 1): 1, (-1, 0): 2, (0, -1): 3}
TILE, TILE_STAIRS, TILE_SLAB = ("brick_block", 0), "brick_stairs", ("stone_slab", 4)
STONE, CARVED, STONE_STAIRS = ("sandstone", 2), ("sandstone", 1), "sandstone_stairs"
STUCCO, DADO, BRICK = ("stained_hardened_clay", 0), ("hardened_clay", 0), ("brick_block", 0)


def roman_blocks(st, share):
    """The blocks (st.block ids) inside the Roman wall built as Roman houses: `share` of them, by a stable hash."""
    ids = sorted(int(b) for b in np.unique(st.block[st.walled & (st.plots > 0)]) if b)
    return set(sorted(ids, key=lambda b: mixhash(b, 33))[:round(len(ids) * share)])


def local_dist(cellset, sources):
    """4-connected distance inside cellset from the source cells."""
    dist = {c: 0 for c in sources}
    frontier = list(sources)
    while frontier:
        nxt = []
        for x, z in frontier:
            for a, b in NEIGHBOURS:
                c = (x + a, z + b)
                if c in cellset and c not in dist:
                    dist[c] = dist[(x, z)] + 1
                    nxt.append(c)
        frontier = nxt
    return dist


def tile_roof(m, levels, y0, tile=TILE, stairs=TILE_STAIRS, slab=TILE_SLAB):
    """A low roof over the cells of `levels` {cell: half-block level}: rising one block in two cells, stairs (tall side
    up the slope) on even levels, slabs on odd ones, full blocks under them and on the ridge."""
    for (x, z), hh in levels.items():
        top = y0 + hh // 2
        for y in range(y0, top):
            m.set(x, y, z, *tile)
        up = [d for d in NEIGHBOURS if levels.get((x + d[0], z + d[1]), -1) > hh]
        if not up:
            m.set(x, top, z, *(tile if hh % 2 == 0 else slab))
        elif hh % 2:
            m.set(x, top, z, *slab)
        else:
            m.set(x, top, z, stairs, STAIRS[up[0]])


def column(m, x, z, y0, h, flare_base=False):
    """A column one block across (0.5 m at bpm 2) from y0, h high: a carved base, a shaft, a carved capital with
    upside-down stairs round it (and stairs round the base if flare_base)."""
    m.set(x, y0, z, *CARVED)
    for y in range(y0 + 1, y0 + h - 1):
        m.set(x, y, z, "sandstone", 0)
    m.set(x, y0 + h - 1, z, *CARVED)
    for d in NEIGHBOURS:
        a, b = x + d[0], z + d[1]
        if m.blocks.get((a, y0 + h - 1, b), ("air",))[0] == "air":
            m.set(a, y0 + h - 1, b, STONE_STAIRS, STAIRS[(-d[0], -d[1])] + 4)
        if flare_base and m.blocks.get((a, y0, b), ("air",))[0] == "air":
            m.set(a, y0, b, STONE_STAIRS, STAIRS[(-d[0], -d[1])])


def house(m, st, pid, cells, info, hs, log, S):
    """One Roman house on a plot; returns its floor level (as building()). Records the door, base and style."""
    from gotic_build import level
    q = S["bpm"]
    W, D = st.plots.shape
    net = st.street | st.square
    cellset = set(map(tuple, cells))
    faces = {}
    for x, z in cellset:
        for d in NEIGHBOURS:
            a, b = x + d[0], z + d[1]
            if (a, b) in cellset:
                continue
            inside = 0 <= a < W and 0 <= b < D
            kind = "party" if inside and (st.plots[a, b] or st.wall[a, b] or st.tower[a, b]) \
                else "street" if inside and net[a, b] else "back"
            faces.setdefault((x, z), []).append((d, kind))
    front = sorted((c, d) for c, fl in faces.items() for d, k in fl if k == "street")
    fh = [hs[c[0] + d[0], c[1] + d[1]] for c, d in front]
    base = int(np.median(fh))
    if min(abs(h - base) for h in fh) > 1:
        base = int(min(fh, key=lambda h: abs(h - base)))
    door = min(front, key=lambda cd: (abs(hs[cd[0][0] + cd[1][0], cd[0][1] + cd[1][1]] - base), cd))
    dist = local_dist(cellset, list(faces))
    wing = 3 * q                                               # rooms 3 m deep round the courtyard
    court = {c for c, k in dist.items() if k >= wing}
    kind = "domus" if len(court) >= (3 * q) ** 2 and len(cellset) <= 900 * q * q / 4 else "insula"
    for x, z in cellset:
        level(m, x, z, base, ("double_stone_slab", 0), True)
    (dx, dz), dd = door
    if kind == "domus":
        top = domus(m, cellset, faces, dist, court, base, q, door, pid)
    else:
        top = insula(m, st, cellset, faces, dist, base, q, door, pid, net, W, D)
    # the doorway: a pair of doors under a stone lintel, a passage straight in to the courtyard (domus) or 2 m in
    m.set(dx, base + 1, dz, "dark_oak_door", DOOR[dd])
    m.set(dx, base + 2, dz, "dark_oak_door", 8)
    for y in range(base + 3, base + 2 * q + 2):
        m.set(dx, y, dz, "planks", 5)
    m.set(dx, base + 2 * q + 2, dz, *STONE)
    side = (dd[1], dd[0])
    for s in (1, -1):
        c = (dx + side[0] * s, dz + side[1] * s)
        if c in faces:
            for y in range(base + 1, base + 2 * q + 3):
                m.set(c[0], y, c[1], *STONE)
    depth = wing + 1 if kind == "domus" else 2 * q
    for k in range(1, depth + 1):
        c = (dx - dd[0] * k, dz - dd[1] * k)
        if c in cellset and c not in court:
            for y in range(base + 1, base + 2 * q + 2):
                m.set(c[0], y, c[1], "air")
    log["doors"].append((pid, dx, dz, dd, base + 1, int(hs[dx + dd[0], dz + dd[1]])))
    log["style"][pid] = {"balcony": 0.0, "long1": False, "shop": kind == "insula", "shutters": False, "roof": "pitched",
                         "floors": 1 if kind == "domus" else top, "material": info["material"], "trim": "sandstone",
                         "roman": kind}
    log.setdefault("roman", {})[pid] = kind
    return base


def domus(m, cellset, faces, dist, court, base, q, door, pid):
    H = 5 * q                                                  # street walls 5 m
    Hc = int(3.5 * q)                                          # portico columns 3.5 m
    wing = 3 * q
    for (x, z) in faces:                                       # outer walls: red dado 1 m, stucco above
        for y in range(base + 1, base + H + 1):
            m.set(x, y, z, *(DADO if y <= base + q else STUCCO))
    inner = {c for c in cellset if c not in court and any((c[0] + a, c[1] + b) in court for a, b in NEIGHBOURS)}
    for (x, z) in inner:                                       # the rooms' courtyard wall, a door every 4 m
        for y in range(base + 1, base + H + 1):
            m.set(x, y, z, *STUCCO)
        if (x + z) % (4 * q) == 0:
            for y in range(base + 1, base + 2 * q + 2):
                m.set(x, y, z, "air")
    # small high windows in the street walls, one every 4 m, none near the door
    for (x, z), fl in faces.items():
        for d, k in fl:
            if k == "street" and (x + z) % (4 * q) == q and abs(x - door[0][0]) + abs(z - door[0][1]) > 2 * q:
                for y in (base + H - 3, base + H - 2):
                    m.set(x, y, z, "iron_bars", 0)
    # the courtyard: a portico 1 m deep round it, columns every 2 m on its inner edge with an architrave, a garden
    # and a pool in the middle
    dmax = max(dist[c] for c in court)
    for c in court:
        x, z = c
        k = dist[c]
        if k < wing + q:
            continue
        if k == wing + q:
            if (x + z) % (2 * q) == 0:
                column(m, x, z, base + 1, Hc)
            m.set(x, base + Hc + 1, z, *STONE)                 # architrave
        elif dmax >= wing + 3 * q and k >= dmax - (q - 1):
            m.set(x, base, z, "water", 0)                      # impluvium
        else:
            m.set(x, base, z, "grass", 0)
    levels = {c: min(dist[c], wing - 1 - dist[c]) for c in cellset if c not in court}
    tile_roof(m, levels, base + H + 1)
    portico = {c: (wing + q - dist[c]) for c in court if dist[c] < wing + q}
    tile_roof(m, portico, base + Hc + 2)
    return 1


def insula(m, st, cellset, faces, dist, base, q, door, pid, net, W, D):
    F = 2 + mixhash(pid, 41) % 2
    GF, ST = 4 * q, 3 * q
    top = base + GF + ST * (F - 1)
    floors = [base + GF + ST * k for k in range(F - 1)]
    for (x, z) in faces:
        for y in range(base + 1, top + 1):
            m.set(x, y, z, *(STONE if y in floors or y <= base + 1 else BRICK))
    for (x, z) in cellset:
        if (x, z) not in faces:
            for y in floors:
                m.set(x, y, z, "planks", 1)
    for (x, z), fl in faces.items():
        for d, k in fl:
            if k != "street":
                continue
            a, b = x + d[0], z + d[1]
            along = (x * abs(d[1]) + z * abs(d[0]))             # position along the run
            P = 5 * q // 2
            slot = along % P                                    # a taberna every 2.5 m: 2 m open, a 0.5 m pier
            if (x, z) != door[0] and slot not in (0,):
                for y in range(base + 1, base + 3 * q):
                    m.set(x, y, z, "air")
                if (x - d[0], z - d[1]) in cellset:
                    m.set(x - d[0], base + 1, z - d[1], "planks", 1)          # the counter
                ends = (slot == 1, slot == P - 1)
                if any(ends):
                    o = (d[1], d[0]) if ends[0] else (-d[1], -d[0])
                    o = o if (x + o[0], z + o[1]) in faces else (-o[0], -o[1])
                    m.set(x, base + 3 * q - 1, z, "brick_stairs", STAIRS[(-o[0], -o[1])] + 4)   # the arch's haunch
            if 0 <= a < W and 0 <= b < D and net[a, b] and m.blocks.get((a, top, b), ("air",))[0] == "air":
                m.set(a, top, b, "stone_slab", 9)                # eaves cornice
            for f, y in enumerate(floors):
                if along % (2 * q) == 0 and (x, z) != door[0]:
                    h = 3 if f < len(floors) - 1 else 2
                    for yy in range(y + 2, y + 2 + h):
                        m.set(x, yy, z, "glass_pane", 0)
                    if 0 <= a < W and 0 <= b < D and net[a, b] and m.blocks.get((a, y + 1, b), ("air",))[0] == "air":
                        m.set(a, y + 1, b, "stone_slab", 1)      # sill
    levels = {c: min(dist[c], 4 * q) for c in cellset}         # a low hip roof, at most 2 m high
    tile_roof(m, levels, top + 1)
    return F


def frame(sx, sz, d):
    """(u, v) -> (dx, dz) inside a sx x sz rectangle whose front (u = 0) faces d; returns (to, length, width)."""
    if d == (0, -1):
        return (lambda u, v: (v, u)), sz, sx
    if d == (0, 1):
        return (lambda u, v: (v, sz - 1 - u)), sz, sx
    if d == (-1, 0):
        return (lambda u, v: (u, v)), sx, sz
    return (lambda u, v: (sx - 1 - u, v)), sx, sz


def temple(m, st, hs, L, y):
    """The Temple of Augustus whole (bpm > 1): a podium 3 m high with steps the full width of the front, a peripteral
    colonnade (six columns on the front) 9 m high with bases and capitals, an architrave, frieze and cornice, a cella,
    a low tile roof with a pediment at both ends. y: the level of the ground round it (old_town.temple levels it)."""
    q = L["bpm"]
    x0, z0, sx, sz = L["rect"]
    d = tuple(L["front"])
    to, Lu, Wv = frame(sx, sz, d)

    def put(u, v, yy, name, data=0):
        a, b = to(u, v)
        m.set(x0 + a, yy, z0 + b, name, data)
    PH, CH = 3 * q, 9 * q
    yp = y + PH
    steps = PH
    v0, v1 = 1, Wv - 2                                         # podium across
    u0, u1 = 1 + steps, Lu - 2                                 # podium along (after the steps)
    for u in range(1, Lu - 1):
        for v in range(v0, v1 + 1):
            if u >= u0:
                for yy in range(y + 1, yp + 1):
                    put(u, v, yy, *STONE)
                edge = v in (v0, v1) or u in (u0, u1)
                if edge:
                    put(u, v, y + 1, *CARVED)                  # moulded base course
            else:                                              # steps: one block up per cell
                k = u - 1
                for yy in range(y + 1, y + 1 + k):
                    put(u, v, yy, *STONE)
                put(u, v, y + 1 + k, STONE_STAIRS, STAIRS[(-d[0], -d[1])])
    # columns 1 m across (2 x 2 blocks) round the top of the podium, about 3 m apart, six on the front
    cv = [int(round(v)) for v in np.linspace(v0 + 1, v1 - 2, 6)]
    cu = list(range(u0 + 1, u1 - 1, 3 * q))
    if cu[-1] != u1 - 2:
        cu.append(u1 - 2)
    spots = {(u, v) for u in (cu[0], cu[-1]) for v in cv} | {(u, v) for u in cu for v in (cv[0], cv[-1])}
    for u, v in spots:
        cells = [(u + a, v + b) for a in (0, 1) for b in (0, 1)]
        for (cu_, cv_) in cells:
            put(cu_, cv_, yp + 1, *CARVED)
            for yy in range(yp + 2, yp + CH - 1):
                put(cu_, cv_, yy, "sandstone", 0)
            put(cu_, cv_, yp + CH - 1, *CARVED)
        for (a, b), o in (((u - 1, v), (-1, 0)), ((u - 1, v + 1), (-1, 0)), ((u + 2, v), (1, 0)), ((u + 2, v + 1), (1, 0)),
                          ((u, v - 1), (0, -1)), ((u + 1, v - 1), (0, -1)), ((u, v + 2), (0, 1)), ((u + 1, v + 2), (0, 1))):
            wd = (int(np.sign(to(*o)[0] - to(0, 0)[0])), int(np.sign(to(*o)[1] - to(0, 0)[1])))
            put(a, b, yp + 1, STONE_STAIRS, STAIRS[(-wd[0], -wd[1])])              # base
            put(a, b, yp + CH - 1, STONE_STAIRS, STAIRS[(-wd[0], -wd[1])] + 4)     # capital
    # the cella: walls from two bays behind the front columns to the back columns, a tall doorway
    ca0, ca1, cb0, cb1 = cu[0] + 2 * 3 * q, cu[-1], cv[0] + 2, cv[-1] - 1
    for u in range(ca0, ca1 + 1):
        for v in range(cb0, cb1 + 1):
            if u in (ca0, ca1) or v in (cb0, cb1):
                door_ = u == ca0 and abs(v - (cb0 + cb1) / 2) <= q and True
                for yy in range(yp + 1, yp + CH):
                    if not (door_ and yy <= yp + 6 * q):
                        put(u, v, yy, *STONE)
    # entablature over the colonnade: architrave 1 m, frieze, cornice one block out
    ua, ub, va, vb = cu[0], cu[-1] + 1, cv[0], cv[-1] + 1
    ye = yp + CH
    for u in range(ua - 1, ub + 2):
        for v in range(va - 1, vb + 2):
            out = u in (ua - 1, ub + 1) or v in (va - 1, vb + 1)
            if out:
                o = (-1 if u == ua - 1 else 1 if u == ub + 1 else 0, -1 if v == va - 1 else 1 if v == vb + 1 else 0)
                if o[0] and o[1]:
                    put(u, v, ye + 2, "stone_slab", 9)
                    continue
                wd = to(*o)
                wd = (int(np.sign(wd[0] - to(0, 0)[0])), int(np.sign(wd[1] - to(0, 0)[1])))
                put(u, v, ye + 2, STONE_STAIRS, STAIRS[(-wd[0], -wd[1])] + 4)
            else:
                put(u, v, ye, *STONE)
                put(u, v, ye + 1, *STONE)
                put(u, v, ye + 2, "sandstone", 0)
    # roof: ridge along the length, a pediment of stone at both ends
    yr = ye + 3
    half = (vb - va) / 2
    for u in range(ua - 1, ub + 2):
        for v in range(va - 1, vb + 2):
            hh = int(min(v - (va - 1), (vb + 1) - v))
            end = u in (ua - 1, ub + 1)
            top = yr + hh // 2
            for yy in range(yr, top):
                put(u, v, yy, *(STONE if end else TILE))
            if hh // 2 >= half // 2 and not end:
                put(u, v, top, *TILE)
                continue
            o = (0, 1 if v < va + half else -1)
            wd = to(*o)
            wd = (int(np.sign(wd[0] - to(0, 0)[0])), int(np.sign(wd[1] - to(0, 0)[1])))
            if end:
                put(u, v, top, *(("stone_slab", 1) if hh % 2 else (STONE_STAIRS, STAIRS[wd])))
            else:
                put(u, v, top, *(TILE_SLAB if hh % 2 else (TILE_STAIRS, STAIRS[wd])))


def forum(m, st, hs, q, avoid=None):
    """Porticoes round the forum (bpm > 1): a covered walk 3 m deep along every side where houses face it, columns
    every 3 m on its inner edge (5 m high) under an architrave, a lean-to tile roof; open where streets come in."""
    from scipy.ndimage import distance_transform_edt
    from gotic_stats import label
    pre = getattr(st, "precinct", None)                       # MSCAI-36: a church precinct is not the forum
    lab = label(st.square if pre is None else st.square & ~pre)[0]
    if not lab[st.forum]:
        return 0
    fm = lab == lab[st.forum]
    din = np.rint(distance_transform_edt(fm)).astype(int)
    entry = distance_transform_edt(~st.street) <= 4 * q
    deep, H = 3 * q, 5 * q
    ring = fm & (din <= deep + 1) & ~entry & np.isfinite(hs)
    if avoid is not None and avoid.any():                     # keep the temple's and churches' fronts open
        ring &= distance_transform_edt(~avoid) > deep + 4 * q
    y = int(np.median(hs[fm & np.isfinite(hs)]))
    n = 0
    levels = {}
    for x, z in zip(*np.nonzero(ring)):
        x, z = int(x), int(z)
        k = din[x, z]
        if k == deep + 1:
            if (x + z) % (3 * q) == 0:
                column(m, x, z, y + 1, H)
                n += 1
            m.set(x, y + H + 1, z, *STONE)
            m.set(x, y + H + 2, z, "stone_slab", 9)
        else:
            levels[(x, z)] = deep + 1 - k
    tile_roof(m, levels, y + H + 2)
    return n
