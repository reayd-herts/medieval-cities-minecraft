"""MSCAI-31: the street façade of a house at 2 blocks per metre, one block = 0.5 m of detail.

gotic_build.building calls facade(H) in place of its 1 block = 1 m façade loop when the build setting "bpm" is 2
or more (citypack.per_metre doubles storey, bay and ground floor). The shell (levelled plot, walls, floors, roof)
is building()'s; this draws on the street fronts:

- windows 2 (old town "small") or 3 blocks wide, 3 to 5 high, set back one block (a 0.5 m reveal), glazed with
  panes (iron bars on old-town ground floors), a stone frame (jambs and lintel in the trim block), a sill and a
  hood moulding of slabs, a round arch of upside-down stairs over old-town windows;
- balconies 1 (old town) or 2 (later town) blocks deep on slabs, iron railings, upside-down stair brackets;
  windows without one get a railing in the reveal (a Juliet balcony) in the later town;
- shutters (open trapdoors) either side of the window where the house has them;
- a string course of upside-down stairs at every upper floor line and a cornice of three courses at the roof line
  ("eaves": two slab courses, "plain": one);
- ground floor: old town rusticated (courses of two blocks, stone brick and polished andesite, alternating), an
  arched doorway 4 wide and barred windows; later town shop fronts 3 wide with a stall riser and a striped awning,
  a square-headed doorway 3 wide. The door itself is a pair of 1-block doors under panelled leaves and a fanlight.

Every draw is from the house's own stream (xr) and the build's stream is not touched, so bpm 1 builds are as before.
"""

from gotic_build import DOOR, DIR, STAIRS, TORCH, TRAP_OPEN, ahead, bays, runs

AWNING = (("wool", 14), ("wool", 0))      # red and white stripes


def facade(H):
    """H: building()'s locals (SimpleNamespace): m, st, pid, cellset, faces, bykey, at, door, base, S, wall, trim,
    cornice, tslab, style, edge, log, xr, net, W, D."""
    m, S, d0 = H.m, H.S, H.door[1]
    old = S.get("window") == "small"
    k = S["bpm"]
    GF = S["ground_floor"]
    W, D = H.W, H.D

    def street(a, b):
        return 0 <= a < W and 0 <= b < D and H.net[a, b] and not H.st.L["water"][a, b]

    def recessed(x, z, d):
        inner = (x - d[0], z - d[1])
        return inner in H.cellset and inner not in H.faces

    def put(x, y, z, d, outer, inner):
        """An opening cell: `outer` in the façade plane, `inner` one block back (flush where there is no room)."""
        if recessed(x, z, d):
            m.set(x, y, z, *outer)
            m.set(x - d[0], y, z - d[1], *inner)
        else:
            m.set(x, y, z, *inner)

    def out(x, y, z, d, blk, n=1):
        """A block n cells out in front of the façade, on a street cell."""
        a, b = x + d[0] * n, z + d[1] * n
        if street(a, b) and m.blocks.get((a, y, b), ("air",))[0] == "air":
            m.set(a, y, b, *blk)

    up = lambda d: STAIRS[DIR[(-d[0], -d[1])]] + 4          # noqa: E731  upside-down stair, tall side to the wall
    side = lambda v: STAIRS[DIR[v]] + 4                      # noqa: E731  upside-down stair, tall side toward v
    slab_top = ("stone_slab", H.tslab | 8)
    n_bal = 0
    win_h = 4 + int(H.xr.random() < 0.5) if old else 5     # MSCAI-32: old-town windows 2 x 4 or 5 blocks (1 x 2-2.5 m)
    for (d, kind), cs in H.bykey.items():
        if kind == "back":                                  # MSCAI-32: back and courtyard walls get plain windows
            for run in runs(cs, d):
                for c in bays(len(run), S["bay"]):
                    for f, y in enumerate(H.at(*run[c])[1][1:]):
                        cols = [j for j in (c, c + 1) if j < len(run)]
                        for j in cols:
                            x, z = run[j]
                            for yy in range(y + 2, y + 2 + win_h - (0 if old else 1)):
                                put(x, yy, z, d, ("air", 0), ("glass_pane", 0))
            continue
        if kind != "street":
            continue
        n = DIR[d]
        for run in runs(cs, d):
            L = len(run)
            centres = bays(L, S["bay"])
            w = 2 if old else 3
            span = lambda c: [j for j in range(c - (w - 1) // 2, c + w // 2 + 1) if 0 <= j < L]  # noqa: E731
            # ground floor: rustication, doorway, shop fronts or barred windows
            door_j = run.index(H.door[0]) if d == d0 and H.door[0] in run else None
            dw = 4 if old else 3
            door_span = [] if door_j is None else \
                [j for j in range(door_j - (dw - 1) // 2, door_j + dw // 2 + 1) if 0 <= j < L]
            mix = S.get("wall_mix")
            for j, (x, z) in enumerate(run):
                b = H.at(x, z)[0]
                if old and mix:                            # MSCAI-32: a stone plinth 1 m high, then large ashlar
                    for y in range(b + 1, b + GF + 1):
                        m.set(x, y, z, *(H.trim if y <= b + k else course_stone(y, mix, H.pid)))
                elif old:                                  # rusticated courses, 2 blocks high
                    for y in range(b + 1, b + GF + 1):
                        m.set(x, y, z, *(("stonebrick", 0) if ((y - b - 1) // 2) % 2 else ("stone", 6)))
                if k == 1 and j % S["lamp_every"] == S["lamp_every"] // 2 and j not in centres:  # MSCAI-33: none at bpm > 1
                    out(x, b + GF - 1, z, d, ("torch", TORCH[n]))
            if door_span:
                doorway(H, run, d, door_span, old, put, out)
            for c in centres:
                cols = span(c)
                if set(cols) & set(door_span) or len(cols) < 2:
                    continue
                if old or not H.style["shop"]:
                    window(H, run, d, cols, H.at(*run[c])[0] + (4 if old else 2), 4 if old else 6, old, put, out,
                           ground=True)
                else:
                    shop(H, run, d, cols, put, out)
            # upper floors
            deep = 1 if old else 2

            def free(cols, y):
                """Room for a balcony in front of run[cols] (one wider each side) at floor y."""
                spots = [(run[j][0] + d[0] * i, run[j][1] + d[1] * i) for j in
                         range(cols[0] - 1, cols[-1] + 2) if 0 <= j < L for i in range(1, deep + 1)]
                return (all(ahead(H.st, a, bb, d, need=3 * k) for a, bb in spots)
                        and not any((a, y, bb) in H.log["balcony_cells"] or (a, y, bb) in H.log["balcony_fronts"]
                                    or (a + d[0], y, bb + d[1]) in H.log["balcony_cells"] for a, bb in spots))
            fls = H.at(*run[0])[1]
            for f in range(1, len(fls)):
                # one long balcony along the first floor (later town, as building()'s long1)
                long1 = (f == 1 and H.style["long1"] and len(fls) > 2 and L >= 6
                         and free(list(range(1, L - 1)), fls[1]))
                if long1:
                    balcony(H, run, d, list(range(1, L - 1)), fls[1], deep, n)
                    n_bal += 1
                for c in centres:
                    cols = span(c)
                    if len(cols) < 2:
                        continue
                    x, z = run[c]
                    y = H.at(x, z)[1][f]
                    top_floor = f == len(H.at(x, z)[1]) - 1
                    if not long1 and S.get("window_skip", 0) > 0 and H.xr.random() < S["window_skip"]:
                        continue
                    bal = long1 or (not top_floor and H.xr.random() < H.style["balcony"] and free(cols, y))
                    if bal and not long1:
                        balcony(H, run, d, cols, y, deep, n)
                        n_bal += 1
                    if bal or not old:                     # French window (2.5 m) or a tall window
                        window(H, run, d, cols, y + 1, 5, old, put, out, juliet=not bal, door=bal)
                    else:                                  # old town: small window, 1 x 2-2.5 m, arched
                        window(H, run, d, cols, y + 2, win_h, old, put, out)
            # string courses and cornice
            for j, (x, z) in enumerate(run):
                fls, yt = H.at(x, z)[1], H.at(x, z)[2]
                if S.get("string_course") or not old:
                    for y in fls[1:]:
                        out(x, y, z, d, (H.cornice, up(d)))
                cornice(H, x, z, d, yt, out, slab_top, up)
    H.log.setdefault("bpm_balconies", {})[H.pid] = n_bal


def window(H, run, d, cols, y0, h, old, put, out, ground=False, juliet=False, door=False):
    """An opening over run[cols] from y0, h high: reveal, glazing, frame, sill, lintel or arch, shutters."""
    m, n = H.m, DIR[d]
    glass = ("iron_bars", 0) if ground and old else ("glass_pane", 0)
    for j in cols:
        x, z = run[j]
        for y in range(y0, y0 + h):
            inner = glass
            if door and y < y0 + 2 and j in cols[len(cols) // 2: len(cols) // 2 + 1]:
                inner = ("dark_oak_door", DOOR[n] if y == y0 else 8)
            if juliet and y == y0:
                put(x, y, z, d, ("iron_bars", 0), ("glass_pane", 0))
            else:
                put(x, y, z, d, ("air", 0), inner)
    lo, hi = cols[0] - 1, cols[-1] + 1
    trim = H.trim
    if H.S.get("frames"):                                         # stone frame: jambs and lintel
        for j in (lo, hi):
            if 0 <= j < len(run):
                for y in range(y0 - 1, y0 + h + 1):
                    m.set(*xyz(run[j], y), *trim)
        for j in range(max(lo, 0), min(hi, len(run) - 1) + 1):
            x, z = run[j]
            if old and j in cols:                                 # round arch: springers, keystone over the pair
                v = (run[cols[0]][0] - run[cols[-1]][0], run[cols[0]][1] - run[cols[-1]][1])
                v = (max(-1, min(1, v[0])), max(-1, min(1, v[1])))
                m.set(x, y0 + h - 1, z, "stone_brick_stairs", STAIRS[DIR[v if j == cols[0] else (-v[0], -v[1])]] + 4)
                m.set(x, y0 + h, z, "stonebrick", 3 if len(cols) == 2 else 0)
            else:
                m.set(x, y0 + h, z, *trim)
            if not (ground and not old):
                out(x, y0 - 1, z, d, ("stone_slab", H.tslab & 7))          # sill
            if not old:
                out(x, y0 + h, z, d, ("stone_slab", H.tslab & 7))          # hood moulding
    if H.style["shutters"] and not ground:
        for j in (lo, hi):
            if 0 <= j < len(run):
                for y in range(y0, y0 + h):
                    out(run[j][0], y, run[j][1], d, ("trapdoor", TRAP_OPEN[n]))


def xyz(c, y):
    return c[0], y, c[1]


def balcony(H, run, d, cols, y, deep, n):
    """A balcony one cell wider than the window each side, `deep` cells out: slab floor, iron railing on the open
    sides, upside-down stair brackets under its ends."""
    m = H.m
    js = [j for j in range(cols[0] - 1, cols[-1] + 2) if 0 <= j < len(run)]
    for j in js:
        x, z = run[j]
        for i in range(1, deep + 1):
            a, b = x + d[0] * i, z + d[1] * i
            m.set(a, y, b, "stone_slab", H.tslab)
            if i == deep or j in (js[0], js[-1]):
                m.set(a, y + 1, b, "iron_bars")
            H.log["balcony_cells"].add((a, y, b))
            H.log["balcony_fronts"].add((a + d[0], y, b + d[1]))
            if i == deep:                                  # the outer edge: check() looks past it
                H.log["balconies"].append((H.pid, a, b, d, y))
        if j in (js[0], js[-1]):
            for i in range(1, deep + 1):
                a, b = x + d[0] * i, z + d[1] * i
                if m.blocks.get((a, y - 1, b), ("",))[0] != "torch":
                    m.set(a, y - 1, b, H.cornice, STAIRS[DIR[(-d[0], -d[1])]] + 4)


def doorway(H, run, d, js, old, put, out):
    """The doorway over run[js]: a pair of doors (1 m) under panelled leaves and a fanlight, set back one block;
    old town a round arch of stairs with a keystone, later town a stone lintel and a hood of slabs."""
    m, n = H.m, DIR[d]
    b = H.base
    hgt = 7                                                            # 3.5 m clear
    mid = js[len(js) // 2 - (1 if len(js) % 2 == 0 else 0): len(js) // 2 + 1]
    for j in js:
        x, z = run[j]
        for y in range(b + 1, b + 1 + hgt):
            if y >= b + hgt:
                inner = ("glass_pane", 0)                              # fanlight
            elif j in mid and y <= b + 2:
                inner = ("dark_oak_door", DOOR[n] if y == b + 1 else 8)
            else:
                inner = ("planks", 5)                                  # dark oak leaves
            put(x, y, z, d, ("air", 0), inner)
    lo, hi = js[0] - 1, js[-1] + 1
    for j in (lo, hi):
        if 0 <= j < len(run):
            for y in range(b + 1, b + hgt + 1):
                m.set(*xyz(run[j], y), *H.trim)
    arch = H.S.get("door_arch", "none") != "none" and len(js) >= 3     # room for springers and a keystone
    for j in js:
        x, z = run[j]
        if arch and j in (js[0], js[-1]):
            v = (x - run[js[1]][0], z - run[js[1]][1]) if j == js[0] else (x - run[js[-2]][0], z - run[js[-2]][1])
            m.set(x, b + hgt, z, "stone_brick_stairs", STAIRS[DIR[v]] + 4)
            m.set(x, b + hgt + 1, z, *H.trim)
        elif arch:
            m.set(x, b + hgt, z, "air")
            if (x - d[0], z - d[1]) in H.cellset:
                m.set(x - d[0], b + hgt, z - d[1], "glass_pane", 0)
            m.set(x, b + hgt + 1, z, "stonebrick", 3 if j in mid else 0)
        else:
            m.set(x, b + hgt + 1, z, *H.trim)
            out(x, b + hgt + 1, z, d, ("stone_slab", H.tslab & 7))
    if arch:
        H.log.setdefault("arches", []).append((H.pid, *run[js[len(js) // 2]], d, "round"))
    x, z = H.door[0]
    H.log["doors"].append((H.pid, x, z, d, b + 1, int(H.hs[x + d[0], z + d[1]])))


def shop(H, run, d, cols, put, out):
    """A shop front over run[cols]: stall riser, glass to 3.5 m, a stone lintel, a striped awning two cells deep."""
    m = H.m
    b = H.at(*run[cols[0]])[0]
    for j in cols:
        x, z = run[j]
        put(x, b + 1, z, d, ("air", 0), H.trim)                             # stall riser
        for y in range(b + 2, b + 8):
            put(x, y, z, d, ("air", 0), ("glass_pane", 0))
        m.set(x, b + 8, z, *H.trim)
    stripe = int(H.xr.integers(2))
    for j in range(cols[0] - 1, cols[-1] + 2):
        if 0 <= j < len(run):
            x, z = run[j]
            blk = AWNING[(j + stripe) % 2]
            out(x, b + 8, z, d, blk)
            out(x, b + 7, z, d, blk, 2)


def cornice(H, x, z, d, yt, out, slab_top, up):
    """Three courses at the roof line (a slab band, an upside-down stair, a stair one further out), or two slab
    courses ("eaves"), or one ("plain")."""
    if H.edge == "cornice":
        out(x, yt - 2, z, d, slab_top)
        out(x, yt - 1, z, d, (H.cornice, up(d)))
        out(x, yt, z, d, H.trim)
        out(x, yt, z, d, (H.cornice, up(d)), 2)
    elif H.edge == "eaves":
        out(x, yt - 1, z, d, slab_top)
        out(x, yt, z, d, ("stone_slab", 12))
        out(x, yt, z, d, ("stone_slab", 4), 2)
    else:
        out(x, yt, z, d, slab_top)


def mixhash(*v):
    """A stable 32-bit hash of integers (no random stream is used, so the build's draws are unchanged)."""
    h = 2166136261
    for a in v:
        h = ((h ^ (int(a) & 0xffffffff)) * 16777619) & 0xffffffff
        h ^= h >> 13
    return (h * 2654435761) & 0xffffffff


def pick(mix, h):
    """The block of mix [[name, data, weight], ...] at the hash h."""
    total = sum(w for *_, w in mix)
    r = h / 2**32 * total
    for name, data, w in mix:
        r -= w
        if r < 0:
            return name, int(data)
    return mix[-1][0], int(mix[-1][1])


def ashlar(x, y, z, mix, seed=0, k=2):
    """MSCAI-32: the stone at (x, y, z) of an ashlar wall: courses one block (0.5 m) high, stones 2 or 3 blocks
    long along the wall (x + z runs along either axis), the joints offset course by course; each stone one block of
    the weighted mix. k: the stone length in blocks before the course's offset."""
    u = x + z + mixhash(y, seed) % 3
    length = k + mixhash(y, seed, 1) % 2
    return pick(mix, mixhash(u // length, y, seed, 7))


def course_stone(y, mix, seed=0):
    """MSCAI-33: calm coursed stone in place of ashlar's stone-by-stone mix: one tone per house or building (seed),
    and a 1 m course (2 blocks at bpm 2) in another tone of the mix one time in four."""
    own = pick(mix, mixhash(seed, 3))
    return pick(mix, mixhash(y // 2, seed, 5)) if mixhash(y // 2, seed, 9) % 4 == 0 else own


def retexture(m, cols, wall, trim, mix, seed=0):
    """Every `wall` block in the columns cols [(x, z, y0, y1, floor lines)], and the `trim` of the floor lines,
    drawn from the mix stone by stone (old-town façades at bpm > 1)."""
    wall, trim = tuple(wall), tuple(trim)
    for x, z, y0, y1, fls in cols:
        for y in range(y0, y1):
            b = m.blocks.get((x, y, z))
            if b is not None and (tuple(b) == wall or (y in fls and tuple(b) == trim)):
                m.set(x, y, z, *course_stone(y, mix, seed))
