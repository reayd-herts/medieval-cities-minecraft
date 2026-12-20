"""MSCAI-29: landmarks of the real-scale city. Inside the Roman wall a cathedral facing a square, the Roman temple
podium with its columns beside the forum, and a palace round a courtyard; outside the wall one or two parish churches.

    P = old_town.place(P, seed)            # make_city, real scale: after the plan, before the aqueduct and the build
    old_town.build(m, st, hs, seed, log)   # gotic_build.build: after the houses and courtyards

Sites are chosen on the plan, nearest the forum first, and their plots are removed (the rest of a cut plot becomes
courtyard). Churches use the site rule and builder of landmarks.py (Catalan Gothic: nave with side chapels between
buttresses, polygonal apse, octagonal bell tower, pointed windows, rose window over a pointed portal); the
cathedral is the same design at its real size (Barcelona Cathedral is about 90 x 40 m with towers about 53 m:
here 69 x 27 inside the buttresses, walls 26, tower 52), the parish churches keep landmarks.py's Santa Maria del Pi
size. The temple follows the Temple of Augustus (docs/roman_town.md: a 3 m podium, columns about 9 m): a podium
of 15 x 33 m, a column every 3 m round it, the corner group of four still carrying its architrave (as the four
that survive on Carrer del Paradis), the others broken at different heights. The palace follows the Palau Reial
Major: three storeys round a courtyard with an arcade on one side and a square tower at one corner.
"""

import copy

import numpy as np

import landmarks as LM
from gotic import NEIGHBOURS
from gotic_stats import label

STAIRS = {(1, 0): 0, (-1, 0): 1, (0, 1): 2, (0, -1): 3}
DOOR = {(1, 0): 0, (0, 1): 1, (-1, 0): 2, (0, -1): 3}
CATHEDRAL = dict(HALF=13, BAY=8, BAYS=7, APSE=13, TOWER_C=(30, 18), TOWER_R=5, H_WALL=26, H_FRONT=32, H_TOWER=52)
SMALLER = dict(HALF=11, BAY=7, BAYS=6, APSE=10, TOWER_C=(26, 15), TOWER_R=4, H_WALL=24, H_FRONT=30, H_TOWER=48)
TEMPLE = (15, 33, 3, 9)
TEMPLE_SIZES = ((15, 33), (13, 25), (11, 19))   # the full podium, then smaller where no block holds it          # podium width, length, height; column height
PALACE = (30, 30, 7, 3, 5)       # width, depth, wing depth, storeys, storey height
PARISH = 2
# after landmarks.py's four stated tiers, inside the wall only one relaxed tier (the footprint may cover lanes, no lane
# round it, terrain range 8); outside none: every failed tier scans all candidates, so fewer tiers keep the build fast
INSIDE_TIERS = [(False, 0, 1, 8)]
CANDIDATES = 800       # candidate fronts per tier, nearest the forum (inside) or the wall (outside) first
BAND = 120             # parish churches stand within this distance of the Roman wall (the medieval suburbs)


class dims:
    """ponytail: landmarks.py's church constants set for one call and restored after (its v2 build keeps its
    hashes); a church spec argument through landmarks.py is the upgrade if more designs are needed."""

    def __init__(self, **kw):
        self.kw = kw

    def __enter__(self):
        self.old = {k: getattr(LM, k) for k in self.kw}
        for k, v in self.kw.items():
            setattr(LM, k, v)

    def __exit__(self, *a):
        for k, v in self.old.items():
            setattr(LM, k, v)


CHURCH_DIMS = ("HALF", "BAY", "APSE", "TOWER_C", "TOWER_R", "H_WALL", "H_FRONT", "H_TOWER")   # metres (BAYS: a count)


def church_dims(kw, bpm=1):
    """MSCAI-31: a church's dims (landmarks.py's constants under kw) times bpm; kw itself at bpm 1."""
    if bpm == 1:
        return kw
    out = dict(kw)
    for k in CHURCH_DIMS:
        v = kw.get(k, getattr(LM, k))
        out[k] = tuple(a * bpm for a in v) if isinstance(v, tuple) else v * bpm
    # MSCAI-32: the site search's limits are metres too: terrain range (the map's heights are doubled), lane width,
    # the square a church may face (an area), and the relaxed tiers' lanes and terrain ranges
    out.update(CHURCH_SLOPE=LM.CHURCH_SLOPE * bpm, LANE=LM.LANE * bpm, CHURCH_SQUARE=LM.CHURCH_SQUARE * bpm * bpm,
               CHURCH_TIERS=[(sq, ln * bpm, cr, sl * bpm) for sq, ln, cr, sl in kw.get("CHURCH_TIERS", LM.CHURCH_TIERS)])
    return out


def clear(st, mask):
    """Remove every plot the mask touches; the parts outside the mask become courtyard."""
    ids = np.unique(st.plots[mask])
    ids = ids[ids > 0]
    cut = np.isin(st.plots, ids)
    st.courtyard |= cut & ~mask
    st.plots[cut] = 0
    st.courtyard &= ~mask


def church_site(st, kw, inside, limit=CANDIDATES, bpm=1):
    """landmarks.church on the state, with block cells only on the chosen side of the Roman wall."""
    keep = st.block.copy()
    from scipy.ndimage import distance_transform_edt
    kw = church_dims(kw, bpm)
    near = distance_transform_edt(~st.walled) <= BAND * bpm     # parish churches: within BAND m of the Roman wall
    st.block = np.where((st.walled if inside else near & ~st.walled), st.block, 0)
    st.church = np.zeros_like(st.street)
    walled = st.walled
    if inside:          # the relaxed tiers may build over lanes inside the wall too (a 40 m insula holds no cathedral)
        # MSCAI-36: but not over the via sagularis (landmarks.church crosses only street cells outside st.walled)
        iv = getattr(st, "intervallum", None)
        st.walled = np.zeros_like(walled) if iv is None else iv.copy()
    try:
        with dims(**kw):
            LM.church(st, limit=limit)
    finally:
        st.block, st.walled = keep, walled
    if st.sites.get("church") is None:
        return None
    clear(st, st.church)
    return {"kind": "cathedral" if inside else "church", "dims": kw, "spec": dict(st.church_spec),
            "mask": st.church.copy(), "site": st.sites["church"]}


def rect_site(st, w, d, taken, inside, front_on, bpm=1):
    """An axis-aligned w x d rectangle (either way round) on block cells on one side of the wall, clear of `taken`,
    with at least 70% of one long side on `front_on`; nearest the forum. Returns (x0, z0, sx, sz, front dir)."""
    ok = (st.block > 0) & ~st.L["water"] & ~st.wall & ~st.tower & ~taken & (st.walled == inside)
    fx, fz = st.forum
    pos = [(float((x0 + sx / 2 - fx) ** 2 + (z0 + sz / 2 - fz) ** 2), int(x0), int(z0), sx, sz)
           for sx, sz in ((w, d), (d, w)) for x0, z0 in LM.fits(ok, sx, sz)]
    for _, x0, z0, sx, sz in sorted(pos):          # nearest the forum first: the first that fits is the site
        if True:
            h = st.L["h"][x0:x0 + sx, z0:z0 + sz]
            if h.max() - h.min() > 4 * bpm:
                continue
            for dirn, line in (((0, -1), (slice(x0, x0 + sx), z0 - 1)), ((0, 1), (slice(x0, x0 + sx), z0 + sz)),
                               ((-1, 0), (x0 - 1, slice(z0, z0 + sz))), ((1, 0), (x0 + sx, slice(z0, z0 + sz)))):
                if min(line[0].start if isinstance(line[0], slice) else line[0],
                       line[1].start if isinstance(line[1], slice) else line[1]) < 0:
                    continue
                try:
                    cells = front_on[line]
                except IndexError:
                    continue
                if cells.size < min(sx, sz) or cells.mean() < 0.7:
                    continue
                return x0, z0, sx, sz, dirn
    return None


def place(P, seed=0, bpm=1):
    """A copy of P with st.landmarks: the sites of the cathedral, temple, palace and parish churches.
    bpm (MSCAI-31): blocks per metre; every landmark size is in metres and is multiplied by it."""
    P = copy.copy(P)
    st = copy.copy(P["state"])
    for k in ("street", "square", "plots", "courtyard", "block"):
        setattr(st, k, getattr(st, k).copy())
    P["state"] = st
    st.sites, st.plaza, st.v2_fix = {}, np.zeros_like(st.street), False
    out = []
    for kw in (CATHEDRAL, SMALLER, {}):            # the cathedral, else a smaller one, else a church of the Pi's size
        c = church_site(st, {**kw, "CHURCH_TIERS": INSIDE_TIERS}, True, limit=CANDIDATES * bpm, bpm=bpm)
        if c:
            out.append(c)
            break
    taken = np.zeros_like(st.street)
    for o in out:
        taken |= o["mask"] | (precinct(st, o, bpm) if bpm > 1 else False)   # MSCAI-36: the temple and palace stand off it
    forum = label(st.square)[0]
    forum = forum == forum[st.forum]
    t = None
    for (w, d), front in ((s, f) for f in (forum, st.square, st.street | st.square) for s in [(a * bpm, b * bpm) for a, b in TEMPLE_SIZES]):
        t = t or rect_site(st, w, d, taken, True, front, bpm)      # beside the forum first, then any square or street
    if t:
        x0, z0, sx, sz, dirn = t
        mask = np.zeros_like(taken)
        mask[x0:x0 + sx, z0:z0 + sz] = True
        clear(st, mask)
        taken |= mask
        out.append({"kind": "temple", "rect": [x0, z0, sx, sz], "front": list(dirn), "mask": mask, "bpm": bpm})
    p = rect_site(st, PALACE[0] * bpm, PALACE[1] * bpm, taken, True, st.street | st.square, bpm)
    if p:
        x0, z0, sx, sz, dirn = p
        mask = np.zeros_like(taken)
        mask[x0:x0 + sx, z0:z0 + sz] = True
        clear(st, mask)
        taken |= mask
        out.append({"kind": "palace", "rect": [x0, z0, sx, sz], "front": list(dirn), "mask": mask, "bpm": bpm})
    for _ in range(PARISH):
        st.block = np.where(taken, 0, st.block)
        c = church_site(st, {"CHURCH_TIERS": []}, False, limit=4 * CANDIDATES * bpm, bpm=bpm)
        if c is None:
            break
        taken |= c["mask"] | (precinct(st, c, bpm) if bpm > 1 else False)
        out.append(c)
    st.landmarks = out
    st.church = taken
    return P


MARGIN = 10             # MSCAI-36 (bpm > 1): open ground round a church, m, on every side
PARVIS = 25             # the paved square in front of its west front, m deep


def precinct(st, L, bpm):
    """MSCAI-36: the open precinct of one church (a landmark of kind cathedral or church): every cell within MARGIN of
    it and a parvis PARVIS deep in front of it, as wide as the church and its margins, on its side of the Roman wall."""
    from scipy.ndimage import distance_transform_edt
    mk = L["mask"]
    pre = distance_transform_edt(~mk) <= MARGIN * bpm
    f = (-L["spec"]["d"][0], -L["spec"]["d"][1])                # which way the front faces
    xs, zs = np.nonzero(mk)
    m, k = MARGIN * bpm, PARVIS * bpm
    if f[0]:
        x0 = xs.min() - k if f[0] < 0 else xs.max() + 1
        box = (slice(max(x0, 0), max(x0 + k, 0)), slice(max(zs.min() - m, 0), zs.max() + 1 + m))
    else:
        z0 = zs.min() - k if f[1] < 0 else zs.max() + 1
        box = (slice(max(xs.min() - m, 0), xs.max() + 1 + m), slice(max(z0, 0), max(z0 + k, 0)))
    pre[box] = True
    return pre & (st.walled if L["kind"] == "cathedral" else ~st.walled) & ~st.L["water"] & ~st.wall & ~st.tower \
        & ~st.outside


def precincts(P, bpm):
    """MSCAI-36: the precincts of every church of st.landmarks, off the temple and the palace."""
    st = P["state"]
    out = np.zeros_like(st.street)
    other = np.zeros_like(st.street)
    for L in st.landmarks:
        if L["kind"] in ("cathedral", "church"):
            out |= precinct(st, L, bpm)
        else:
            other |= L["mask"]
    return out & ~other


def replay(P2, P0, P1, pre):
    """MSCAI-36: the landmarks of P1 (old_town.place on the plan P0) on P2, the same plan re-cut with the precincts
    and landmark sites reserved (streets and squares are P0's): the lanes the churches added and the streets they
    covered are carried over, and the precinct cells not on a street or a landmark become square (paved, level)."""
    s0, s1, st = P0["state"], P1["state"], P2["state"]
    for k in ("street", "square"):
        a, b = getattr(s0, k), getattr(s1, k)
        setattr(st, k, (getattr(st, k) | (b & ~a)) & ~(a & ~b))
    for k in ("sites", "plaza", "v2_fix", "landmarks", "church", "church_spec"):
        if hasattr(s1, k):
            setattr(st, k, getattr(s1, k))
    masks = np.logical_or.reduce([L["mask"] for L in st.landmarks]) if st.landmarks else np.zeros_like(pre)
    st.precinct = pre & ~masks & ~st.street & ~st.square   # existing squares (the forum) keep their own label
    # (st.church holds the precincts too: the aqueduct keeps off them)
    st.square |= st.precinct
    lab, sizes, _ = label(st.street | st.square)    # a precinct piece cut off from the network (by water, the wall
    keep = lab == int(sizes.argmax()) + 1            # or a landmark) is left as open ground, as plots() does
    st.precinct &= keep
    st.square &= keep | ~pre
    st.plots[masks | pre] = 0
    st.courtyard &= ~(masks | pre)
    return P2


def build(m, st, hs, seed, log, mix=None, bpm=1):
    """Build every landmark of st.landmarks; their boxes go to log["landmarks"] (for the rating sets).
    mix (MSCAI-32, bpm > 1): the old town's wall mix; the stone-brick walls of the cathedral, churches and palace
    are relaid with it stone by stone (the same warm ashlar as the houses; carved and chiselled blocks kept)."""
    rng = np.random.default_rng(29_000 + seed)
    log["landmarks"] = []
    for i, L in enumerate(st.landmarks):
        if L["kind"] in ("cathedral", "church"):
            st.church_spec = L["spec"]
            with dims(**L["dims"]):
                if bpm > 1:                           # MSCAI-33: detail drawn at bpm (cathedral.py)
                    import cathedral
                    cathedral.build(m, st, hs, bpm, aisles=L["kind"] == "cathedral")
                else:
                    LM.build_church(m, st, hs, rng, log)
        elif L["kind"] == "temple":
            temple(m, st, hs, L, rng)
        else:
            palace(m, st, hs, L, rng)
        xs, zs = np.nonzero(L["mask"])
        if mix and L["kind"] != "temple":
            from house_detail import course_stone
            for x, z in zip(xs.tolist(), zs.tolist()):
                g = int(st.L["h"][x, z])
                for y in range(g - 10, g + 140):
                    b = m.blocks.get((x, y, z))
                    if b is not None and b[0] == "stonebrick" and b[1] in (0, 1, 2):
                        m.blocks[(x, y, z)] = course_stone(y, mix, 5 + i)
        log["landmarks"].append({"kind": L["kind"], "box": [int(xs.min()), int(xs.max()) + 1, int(zs.min()),
                                                            int(zs.max()) + 1]})
        if bpm > 1:                                   # MSCAI-33: which way the front faces (viewer "go to")
            log["landmarks"][-1]["front"] = [-L["spec"]["d"][0], -L["spec"]["d"][1]] if "spec" in L else L["front"]
        m.cleared |= L["mask"]
    if bpm > 1:                                       # MSCAI-33: porticoes round the forum
        import roman
        pre = getattr(st, "precinct", None)           # MSCAI-36: open where a church precinct meets the forum
        log["forum_columns"] = roman.forum(m, st, hs, bpm, st.church if pre is None else
                                           pre | np.logical_or.reduce([L["mask"] for L in st.landmarks]))


def front_level(st, hs, x0, z0, sx, sz, d):
    xs = range(x0, x0 + sx) if d[0] == 0 else [x0 - 1 if d[0] < 0 else x0 + sx]
    zs = range(z0, z0 + sz) if d[1] == 0 else [z0 - 1 if d[1] < 0 else z0 + sz]
    v = [hs[a, b] for a in xs for b in zs if 0 <= a < hs.shape[0] and 0 <= b < hs.shape[1] and np.isfinite(hs[a, b])]
    return int(np.median(v)) if v else int(np.median(st.L["h"][x0:x0 + sx, z0:z0 + sz]))


def ground(m, st, x0, z0, sx, sz, y, top=("stonebrick", 0)):
    for x in range(x0, x0 + sx):
        for z in range(z0, z0 + sz):
            g = int(st.L["h"][x, z])
            for yy in range(min(g, y - 2), y):
                m.set(x, yy, z, "stonebrick", 0)
            m.set(x, y, z, *top)
            m.column_air(x, z, y + 1, max(g, y) + 1)
            m.surf[x, z] = y


def temple(m, st, hs, L, rng):
    """Podium with steps on the front, a column every 3 m round its edge; the corner group of four with its
    architrave stands to full height, the other columns are broken off."""
    x0, z0, sx, sz = L["rect"]
    d = tuple(L["front"])
    y = front_level(st, hs, x0, z0, sx, sz, d)
    if L.get("bpm", 1) > 1:                           # MSCAI-33: the whole temple, not the ruin (roman.temple)
        import roman
        ground(m, st, x0, z0, sx, sz, y, ("double_stone_slab", 0))
        return roman.temple(m, st, hs, L, y)
    ground(m, st, x0, z0, sx, sz, y, ("grass", 0))
    q = L.get("bpm", 1)
    PH, CH, E = TEMPLE[2] * q, TEMPLE[3] * q, 3 * q          # podium and column height, column spacing
    px0, pz0, psx, psz = x0 + 1, z0 + 1, sx - 2, sz - 2
    for x in range(px0, px0 + psx):
        for z in range(pz0, pz0 + psz):
            for yy in range(y + 1, y + PH + 1):
                m.set(x, yy, z, "sandstone", 2)
            m.set(x, y + PH + 1, z, "stone_slab", 1)                       # paving of the podium (sandstone slab)
    for k in range(1, PH + 1):                                               # steps up the front
        along = range(px0 + 2, px0 + psx - 2) if d[0] == 0 else range(pz0 + 2, pz0 + psz - 2)
        for a in along:
            if d[0] == 0:
                x, z = a, (pz0 - k if d[1] < 0 else pz0 + psz - 1 + k)
            else:
                x, z = (px0 - k if d[0] < 0 else px0 + psx - 1 + k), a
            if 0 <= x < st.L["h"].shape[0] and 0 <= z < st.L["h"].shape[1] and (x0 <= x < x0 + sx and z0 <= z < z0 + sz):
                m.set(x, y + PH + 1 - k, z, "sandstone_stairs", STAIRS[(-d[0], -d[1])])
    cols = [(x, z) for x in range(px0, px0 + psx, E) for z in range(pz0, pz0 + psz, E)
            if x in (px0, px0 + psx - 1 - (psx - 1) % E) or z in (pz0, pz0 + psz - 1 - (psz - 1) % E)]
    corner = sorted(cols, key=lambda c: (c[0] - px0) ** 2 + (c[1] - pz0) ** 2)[:4]
    for x, z in cols:
        full = (x, z) in corner
        h = CH if full else int(rng.integers(1, 5)) * q
        for yy in range(y + PH + 2, y + PH + 2 + h):
            m.set(x, yy, z, "sandstone", 2 if yy < y + PH + 1 + h or not full else 1)    # chiselled capital
        m.set(x, y + PH + 1, z, "stone_slab", 9)                                       # base under the shaft
    xs, zs = [c[0] for c in corner], [c[1] for c in corner]
    for x in range(min(xs), max(xs) + 1):                                    # architrave over the standing corner
        for z in range(min(zs), max(zs) + 1):
            if x in (min(xs), max(xs)) or z in (min(zs), max(zs)):
                m.set(x, y + PH + 2 + CH, z, "sandstone", 2)
                m.set(x, y + PH + 3 + CH, z, "stone_slab", 1)


def palace(m, st, hs, L, rng):
    """Three storeys round a courtyard: stone walls with small pointed windows, a round-arched gate on the front,
    an arcade along the courtyard side opposite the gate, a tower at the corner, flat roof with a parapet."""
    x0, z0, sx, sz = L["rect"]
    d = tuple(L["front"])
    q = L.get("bpm", 1)
    W_, D_, wing, n, sh = PALACE
    wing, sh, T = wing * q, sh * q, 6 * q                    # wing depth, storey height, tower side
    y = front_level(st, hs, x0, z0, sx, sz, d)
    ground(m, st, x0, z0, sx, sz, y, ("double_stone_slab", 0))
    top = y + n * sh
    inner = lambda x, z: x0 + wing <= x < x0 + sx - wing and z0 + wing <= z < z0 + sz - wing  # noqa: E731
    edge = lambda x, z: x in (x0, x0 + sx - 1) or z in (z0, z0 + sz - 1)  # noqa: E731
    iedge = lambda x, z: not inner(x, z) and any(inner(x + a, z + b) for a, b in NEIGHBOURS)  # noqa: E731
    for x in range(x0, x0 + sx):
        for z in range(z0, z0 + sz):
            if inner(x, z):
                continue
            if edge(x, z) or iedge(x, z):
                for yy in range(y + 1, top + 1):
                    m.set(x, yy, z, "stonebrick", int(rng.choice([0, 0, 0, 2])))
                if edge(x, z) and (x + z) % 2:
                    m.set(x, top + 1, z, "stonebrick", 0)                    # merlons
            for k in range(1, n):
                if not (edge(x, z) or iedge(x, z)):
                    m.set(x, y + k * sh, z, "planks", 1)
            if not (edge(x, z) or iedge(x, z)):
                m.set(x, top, z, "stonebrick", 0)
    # windows: small pointed lancets on the outside, every 4 cells, on every storey above the ground floor
    for x in range(x0, x0 + sx):
        for z in range(z0, z0 + sz):
            if not edge(x, z) or (x - x0 + z - z0) % (4 * q) not in range(2 * q, 3 * q):
                continue
            corner = x in (x0, x0 + sx - 1) and z in (z0, z0 + sz - 1)
            if corner:
                continue
            for k in range(1, n):
                b = y + k * sh
                for yy in range(b + 2, b + 2 + 2 * q):
                    m.set(x, yy, z, "glass_pane", 0)
                m.set(x, b + 1, z, "stone_slab", 5)                         # sill
    # the gate: a round arch three wide in the middle of the front wall, a passage through the wing
    cx, cz = x0 + sx // 2, z0 + sz // 2
    gate = [(cx + j, z0 if d == (0, -1) else z0 + sz - 1) for j in range(-q, q + 1)] if d[0] == 0 else \
        [(x0 if d == (-1, 0) else x0 + sx - 1, cz + j) for j in range(-q, q + 1)]
    for k in range(wing + 1):
        for gx, gz in gate:
            x, z = gx - d[0] * k, gz - d[1] * k
            for yy in range(y + 1, y + 4 * q + 1):
                m.set(x, yy, z, "air")
    for j, (gx, gz) in enumerate(gate):
        if j in (0, len(gate) - 1):
            away = (int(np.sign(gx - gate[q][0])), int(np.sign(gz - gate[q][1])))
            m.set(gx, y + 4 * q, gz, "stone_brick_stairs", STAIRS[away] + 4)
        else:
            m.set(gx, y + 4 * q + 1, gz, "stonebrick", 3)
    # arcade along the inner side opposite the gate: piers every 3, open bays to the courtyard
    back = [(x, z) for x in range(x0, x0 + sx) for z in range(z0, z0 + sz) if iedge(x, z)
            and ((d[0] == 0 and (z - cz) * d[1] < 0 and abs(z - cz) == sz // 2 - wing)
                 or (d[1] == 0 and (x - cx) * d[0] < 0 and abs(x - cx) == sx // 2 - wing))]
    for x, z in back:
        if (x + z) % (3 * q):
            for yy in range(y + 1, y + 3 * q + 1):
                m.set(x, yy, z, "air")
            m.set(x, y + 3 * q + 1, z, "stone_slab", 13)
    # the tower at the corner on the gate side's left: 6 x 6, two storeys above the roof, open arched belvedere
    tx = x0 if d != (-1, 0) else x0 + sx - T
    tz = z0 if d != (0, -1) else z0 + sz - T
    for x in range(tx, tx + T):
        for z in range(tz, tz + T):
            ring = x in (tx, tx + T - 1) or z in (tz, tz + T - 1)
            for yy in range(top + 1, top + 2 * sh + 1):
                if ring:
                    open_ = (x - tx + z - tz) % 2 == 1 and yy >= top + sh + 2 and yy <= top + sh + 3 and \
                        not (x in (tx, tx + T - 1) and z in (tz, tz + T - 1))
                    m.set(x, yy, z, *(("air", 0) if open_ else ("stonebrick", 0)))
            m.set(x, top + 2 * sh + 1, z, "stone_slab", 5)
