"""MSCAI-33: the cathedral and parish churches drawn at bpm > 1 (landmarks.build_church draws its windows, portal and
rose at one block per metre; at 2 blocks per metre they came out at half size in a doubled shell).

Barcelona Cathedral (13_cathedral, 14_churches): Catalan Gothic, a tall nave under a steep roof, lower aisles and a ring
of still lower side chapels (the cathedral; a parish church has a single nave with chapels, as Santa Maria del Pi and
Santa Anna), buttresses rising over the chapel and aisle roofs to the nave wall at every bay line with pinnacles on
them, three tiers of tall pointed windows (chapels, aisles, clerestory; the clerestory two lights and a mullion), a
flat west front with a deep pointed portal of four archivolts, a rose window of sixteen spokes over it and two
pinnacled octagonal turrets with spires, a polygonal apse, an octagonal bell tower with a belfry of pointed openings
on eight faces (the cathedral has a second, smaller one on the other side). The footprint is landmarks.church_cells()
under the scaled dims (old_town.church_dims), so the site search is unchanged.

    build(m, st, hs, q, aisles)    # inside `with old_town.dims(**L["dims"])`, st.church_spec set (old_town.build)
"""

import numpy as np

import landmarks as LM
from gotic import NEIGHBOURS

STAIRS = {(1, 0): 0, (-1, 0): 1, (0, 1): 2, (0, -1): 3}
DOOR = {(1, 0): 0, (0, 1): 1, (-1, 0): 2, (0, -1): 3}
WALL, CARVED, MOULD = ("stonebrick", 0), ("stonebrick", 3), "stone_brick_stairs"
GLASS = (11, 14, 11, 4, 11)


def octagon(r, cut=None):
    """Cells (a, c) of a regular octagon of apothem r (corners cut at |a| + |c| <= cut, default r * 1.414)."""
    cut = round(1.414 * r) if cut is None else cut
    return {(a, c) for a in range(-r, r + 1) for c in range(-r, r + 1) if abs(a) + abs(c) <= cut}


def build(m, st, hs, q, aisles=True):
    spec = st.church_spec
    (cx, cz), d, p = spec["c"], spec["d"], spec["p"]
    HALF, BAY, BAYS, APSE = LM.HALF, LM.BAY, LM.BAYS, LM.APSE
    H_WALL, H_FRONT, H_TOWER = LM.H_WALL, LM.H_FRONT, LM.H_TOWER
    tu, tv = LM.TOWER_C
    L = BAY * BAYS
    CH = max(2 * q, HALF // 4)                         # chapel depth
    NV = round(HALF * 0.42) if aisles else HALF - CH   # nave half-width (inside the clerestory walls)
    HA, HC = round(H_WALL * 0.72), round(H_WALL * 0.45)

    def wx(u, v):
        return cx + u * d[0] + v * p[0], cz + u * d[1] + v * p[1]

    def wdir(du, dv):
        return du * d[0] + dv * p[0], du * d[1] + dv * p[1]

    def put(u, v, y, name, data=0):
        x, z = wx(u, v)
        m.set(x, y0 + y, z, name, data)

    def get(u, v, y):
        x, z = wx(u, v)
        return m.blocks.get((x, y0 + y, z), ("air", 0))

    cs = LM.church_cells()
    fr = [wx(-1, v) for v in range(-HALF, HALF + 1)]
    y0 = int(np.median([hs[a, b] for a, b in fr if np.isfinite(hs[a, b])]))
    for (u, v) in cs:                                  # level the site on stone foundations
        x, z = wx(u, v)
        g = int(st.L["h"][x, z])
        for y in range(min(g, y0 - 3), y0 + 1):
            m.set(x, y, z, "stonebrick", 0)
        m.column_air(x, z, y0 + 1, max(g, y0) + 1)
        m.surf[x, z] = y0
    body = {k for k, part in cs.items() if part in ("nave", "apse")}

    def lim(u):
        return HALF if u < L else HALF - (u - L + 1)

    def zone(u, v):
        if abs(v) <= NV and abs(v) <= lim(u) - CH:
            return "high"
        if aisles and abs(v) <= lim(u) - CH:
            return "aisle"
        return "chapel"
    top = {"high": H_WALL, "aisle": HA, "chapel": HC}
    T = {k: (H_FRONT if k[0] <= 1 else top[zone(*k)]) for k in body}
    # walls: the outer wall to each cell's height, and where a lower zone meets a higher one a wall from the lower
    # roof up (the aisle and clerestory walls), piers under it at the bay lines; flat terraces on the aisles and
    # chapels behind a parapet
    for (u, v) in body:
        put(u, v, 0, "double_stone_slab", 0)
        t = T[(u, v)]
        nb = [(u + a, v + c) for a, c in NEIGHBOURS]
        outer = any(k not in body for k in nb)
        lower = [T[k] for k in nb if k in body and T[k] < t]
        if outer:
            lo = 1
        elif lower:
            lo = 1 if u % BAY in (0, 1) else min(lower) - 2 * q
        else:
            lo = t + 1
        for y in range(1, t + 1):
            put(u, v, y, *(WALL if y >= lo else ("air", 0)))
        if t < H_WALL or u <= 1:                       # terrace and parapet
            put(u, v, t, *WALL)
            if outer or lower:
                put(u, v, t + 1, "stone_slab", 5)
    # steep roof over the nave and apse (45 degrees), open to the front gable
    high = {k for k in body if zone(*k) == "high" and k[0] >= 2}
    ext = high | {(u, v) for u in range(-HALF, 2) for v in range(-NV, NV + 1)}
    dist = {k: 0 for k in high if any((k[0] + a, k[1] + c) not in ext for a, c in NEIGHBOURS)}
    fr_ = list(dist)
    while fr_:
        nxt = []
        for (u, v) in fr_:
            for a, c in NEIGHBOURS:
                k = (u + a, v + c)
                if k in high and k not in dist:
                    dist[k] = dist[(u, v)] + 1
                    nxt.append(k)
        fr_ = nxt
    for (u, v), k in dist.items():
        up = max(((a, c) for a, c in NEIGHBOURS if dist.get((u + a, v + c), -1) > k), default=None,
                 key=lambda e: dist[(u + e[0], v + e[1])])
        put(u, v, H_WALL + 1 + k, *((MOULD, STAIRS[wdir(*up)]) if up else ("stonebrick", 3)))
    for u in (0, 1):                                   # the front gable behind the screen, if the ridge passes it
        for v in range(-NV, NV + 1):
            for y in range(H_FRONT + 1, H_WALL + 2 + NV - abs(v)):
                put(u, v, y, *WALL)

    def window(u, v, ylo, yhi, w, along=(1, 0), mullion=False):
        """A pointed window w wide centred on (u, v) along `along`, from ylo to yhi, only in wall blocks."""
        hw = w // 2
        for k in range(-hw, hw + 1):
            uu, vv = u + along[0] * k, v + along[1] * k
            for y in range(ylo, yhi - 2 * abs(k) + 1):
                if get(uu, vv, y)[0] != "stonebrick":
                    continue
                if mullion and k == 0 and y < yhi - 2 * hw:
                    put(uu, vv, y, *CARVED)
                else:
                    put(uu, vv, y, "stained_glass_pane", GLASS[(k + hw + y // 6) % len(GLASS)])
            if get(uu, vv, ylo - 1)[0] == "stonebrick":
                put(uu, vv, ylo - 1, *CARVED)          # sill
    # three tiers of windows on both sides, one per bay
    for k in range(BAYS):
        uc = BAY * k + BAY // 2
        if uc <= 3:
            continue
        for s in (1, -1):
            window(uc, s * HALF, 3 * q, HC - 3 * q, 3)
            if aisles:
                window(uc, s * (HALF - CH + 1), HC + 3, HA - 2 * q, 3)
            window(uc, s * NV, (HA if aisles else HC) + 3, H_WALL - 2 * q, 5, mullion=True)
    for (u, v) in body:                                # apse: tall lancets on the polygon, one every 4 cells
        if u >= L and (u - L) % 4 == 2 and any((u + a, v + c) not in body for a, c in NEIGHBOURS):
            for y in range(3 * q, T[(u, v)] - 3 * q):
                if get(u, v, y)[0] == "stonebrick":
                    put(u, v, y, "stained_glass_pane", GLASS[(y // 6) % len(GLASS)])
    # buttresses at the bay lines: a fin over the chapel and aisle roofs rising to the nave wall, a pinnacle on it
    for (u, v), part in cs.items():
        if part == "buttress":
            for y in range(1, HC + 1):
                put(u, v, y, *WALL)
    for k in range(1, BAYS):
        ub = BAY * k
        for s in (1, -1):
            for v in range(NV + 1, HALF + 3):
                hf = round(HC + (H_WALL - 3 * q - HC) * (HALF + 2 - v) / (HALF + 2 - NV - 1))
                for uu in (ub, ub + 1):
                    if (uu, s * v) not in cs:
                        continue
                    base = T.get((uu, s * v), 0)
                    for y in range(base + 1, hf + 1):
                        put(uu, s * v, y, *WALL)
                    put(uu, s * v, hf + 1, MOULD, STAIRS[wdir(0, -s)])
            pinnacle(put, ub, s * (HALF + 1), HC + 1, 5 * q)
    # west front: a deep pointed portal with four archivolts, a rose window, turrets with spires, pinnacles
    for u in range(0, 4):
        for v in range(-(4 * q + 3), 4 * q + 4):
            if (u, v) in body:
                for y in range(1, H_FRONT // 2):
                    put(u, v, y, *WALL)
    hs_ = 5 * q

    def arch(w):
        return {v: hs_ + int(np.sqrt(max((2 * w) ** 2 - (w + abs(v)) ** 2, 0))) for v in range(-w, w + 1)}
    for r in range(4):
        w = 2 * q + 1 + (3 - r)
        a = arch(w)
        for v in range(-w - 1, w + 2):
            ytop = a.get(v, hs_ - 1)
            for y in range(1, ytop + 2):
                inside = abs(v) <= w and y <= ytop
                if r < 3 and inside:
                    put(r, v, y, "air")
                elif r == 3 and inside:
                    if y <= 4 * q + 2:
                        door = abs(v) <= 1 and y <= 2
                        put(r, v, y, *(("dark_oak_door", DOOR[(-d[0], -d[1])] + (8 if y == 2 else 0)) if door
                                       else ("planks", 5)))
                    else:
                        put(r, v, y, *CARVED)          # tympanum
                elif not inside and (abs(v) == w + 1 or y == ytop + 1):
                    put(r, v, y, *CARVED)              # the archivolt
    yc, R = round(H_FRONT * 0.62), max(5, round(NV * 0.75))
    for v in range(-R - 2, R + 3):
        for y in range(yc - R - 2, yc + R + 3):
            rr = float(np.hypot(v, y - yc))
            if rr > R + 1.5:
                continue
            if rr > R:
                put(0, v, y, *CARVED)
                continue
            ang = (np.degrees(np.arctan2(y - yc, v)) + 360) % 22.5
            spoke = rr > R * 0.45 and min(ang, 22.5 - ang) < 40 / max(rr, 1)
            if rr <= 1.5 or abs(rr - R * 0.45) < 0.6 or spoke:
                put(0, v, y, *CARVED)
            else:
                put(0, v, y, "stained_glass", 4 if rr < R * 0.45 else (11 if (v + y) % 2 else 14))
            put(1, v, y, "air")
    for v in range(-HALF, HALF + 1):                   # cornice and pinnacles along the front's top
        if (0, v) not in body:
            continue
        put(-1, v, H_FRONT, MOULD, STAIRS[wdir(1, 0)] + 4)
        if v % (3 * q) == 0:
            pinnacle(put, 0, v, H_FRONT + 1, 2 * q)
    for s in (1, -1):                                  # octagonal turrets with spires either side of the nave
        turret(put, 2 * q - 1, s * (NV + 2 * q + 1), q, H_FRONT + 8 * q)
    # bell towers: the main one on the tower side, a smaller one on the other
    tower(put, tu, tv, LM.TOWER_R, H_TOWER, q, LM.TOWER_R + 2)      # the footprint's octagon (church_cells)
    if aisles:
        r2 = max(3, round(LM.TOWER_R * 0.6))
        tower(put, tu, -(HALF - r2), r2, round(H_TOWER * 0.85), q)


def pinnacle(put, u, v, y, h):
    """A pinnacle: a carved shaft, a wall-post tip and a finial."""
    for k in range(h - 2):
        put(u, v, y + k, *CARVED)
    put(u, v, y + h - 2, "cobblestone_wall", 0)
    put(u, v, y + h - 1, "lightning_rod", 0)


def turret(put, u, v, q, h):
    """An octagonal turret from the floor to h with slit windows, then a spire narrowing to a finial."""
    r = 2 * q - 1
    cells = octagon(r)
    for a, c in cells:
        ring = any((a + e, c + f) not in cells for e, f in NEIGHBOURS)
        for y in range(1, h + 1):
            slit = ring and (a == 0 or c == 0) and y % (8 * q) in range(2 * q, 4 * q) and y > 8 * q
            put(u + a, v + c, y, *(("air", 0) if slit else WALL if ring else ("air", 0)))
        put(u + a, v + c, h + 1, *CARVED)
    y = h + 2
    for rr in range(r, -1, -1):                        # the spire, one ring every two blocks
        for a, c in octagon(rr):
            put(u + a, v + c, y, *CARVED)
            put(u + a, v + c, y + 1, *CARVED)
        y += 2
    put(u, v, y, "cobblestone_wall", 0)
    put(u, v, y + 1, "lightning_rod", 0)


def tower(put, tu, tv, R, H, q, cut=None):
    """An octagonal bell tower: a shaft with a carved band every 5 m, a belfry with tall pointed openings on its
    eight faces, a cornice, a parapet and a pinnacle at each corner."""
    cells = octagon(R, cut)
    ring = {k for k in cells if any((k[0] + a, k[1] + c) not in cells for a, c in NEIGHBOURS)}
    for a, c in cells:
        put(tu + a, tv + c, 0, "double_stone_slab", 0)
        for y in range(1, H + 1):
            if (a, c) in ring:
                put(tu + a, tv + c, y, *(CARVED if y % (10 * q) == 0 else WALL))
            else:
                put(tu + a, tv + c, y, "air")
        put(tu + a, tv + c, H - 14 * q, "stonebrick", 0)   # belfry floor
        put(tu + a, tv + c, H, "stonebrick", 0)
    k = round((cut or 1.414 * R) / 2)
    faces = [((R, 0), (0, 1)), ((-R, 0), (0, 1)), ((0, R), (1, 0)), ((0, -R), (1, 0)),
             ((k, k), (1, -1)), ((-k, -k), (1, -1)), ((k, -k), (1, 1)), ((-k, k), (1, 1))]
    w = 1 if R >= 6 else 0
    for (a, c), (e, f) in faces:
        for j in range(-w, w + 1):
            for y in range(H - 12 * q, H - 2 * q - 2 * abs(j) + 1):
                for da, dc in ((0, 0), (-np.sign(a), 0), (0, -np.sign(c))):
                    x_, z_ = a + j * e + int(da), c + j * f + int(dc)
                    if (x_, z_) in ring and (da == 0 and dc == 0 or (a + j * e, c + j * f) not in ring):
                        put(tu + x_, tv + z_, y, "air")
    for a, c in ring:                                  # parapet with merlons
        put(tu + a, tv + c, H + 1, "stonebrick", 0)
        if (a + c) % 2 == 0:
            put(tu + a, tv + c, H + 2, "stone_slab", 5)
    for a, c in [(a, c) for a, c in ring if abs(a) + abs(c) == round(cut or 1.414 * R) and R in (abs(a), abs(c))]:
        pinnacle(put, tu + a, tv + c, H + 2, 3 * q)
