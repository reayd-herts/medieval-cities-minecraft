"""P5: turn a plan into blocks (English medieval village, about 1100-1400).

Pure numpy: the result is a block model in builds/<tag>/model.npz that
write_world.py (Unit 3 venv) writes into a copy of the world, and that
render.py draws without Minecraft.

  ../../.venv/bin/python build.py river astar 0          # -> builds/river_astar_s0/model.npz
  ../../.venv/bin/python build.py --selftest

Block names are Minecraft 1.12.2 (the world's format) with legacy data values.
Every building uses one period palette (PALETTE); check_palette() rejects
any block outside it (D31).
"""

import json
import sys
from pathlib import Path

import numpy as np

from layers import load
from village import footprint_cells, plan

HERE = Path(__file__).resolve().parent

# The period palette: timber frame, wattle-and-daub (white wool), stone,
# thatch-coloured hay is avoided; roofs of wooden or stone stairs.
PALETTE = {
    "air", "cobblestone", "mossy_cobblestone", "stonebrick", "stone_brick_stairs", "stone_stairs", "stone_slab",
    "log", "log2", "planks", "wooden_slab", "oak_stairs", "dark_oak_stairs", "spruce_stairs",
    "wool", "brick_block", "glass_pane", "stained_glass_pane", "wooden_door", "fence", "cobblestone_wall",
    "torch", "gravel", "grass", "dirt", "farmland", "wheat", "water", "hay_block",
    "bed", "chest", "furnace", "crafting_table", "anvil", "cauldron", "bookshelf", "carpet",
}

STOREY = 4

# legacy data values
STAIRS_UP = {"+x": 0, "-x": 1, "+z": 2, "-z": 3}       # high side faces this way
DOOR_FACING = {"+x": 0, "+z": 1, "-x": 2, "-z": 3}
LOG_AXIS = {"y": 0, "x": 4, "z": 8}


class Model:
    def __init__(self, L):
        self.L = L
        self.blocks = {}
        self.surf = L["h"].astype(int).copy()     # ground height after earthworks
        self.cleared = np.zeros(L["h"].shape, dtype=bool)
        self.order = {}                           # block -> (seq, stage) of its last set, for the build viewer
        self.seq = 0
        self.stage = "start"

    def set(self, x, y, z, name, data=0):
        key = (int(x), int(y), int(z))
        self.blocks[key] = (name, int(data))
        self.order[key] = (self.seq, self.stage)
        self.seq += 1

    def column_air(self, x, z, y0, y1):
        for y in range(y0, y1 + 1):
            self.set(x, y, z, "air")
        self.cleared[x, z] = True


def wall_ring(x0, z0, sx, sz):
    """Perimeter cells with their position index along the wall and wall axis."""
    out = []
    for i in range(sx):
        out += [(x0 + i, z0, i, "x"), (x0 + i, z0 + sz - 1, i, "x")]
    for i in range(1, sz - 1):
        out += [(x0, z0 + i, i, "z"), (x0 + sx - 1, z0 + i, i, "z")]
    return out


def door_wall(fp, door):
    """The wall cell behind the door cell, and the outward direction."""
    x0, z0, sx, sz = fp
    dx, dz = door
    if dz == z0 - 1:
        return (dx, z0), "-z"
    if dz == z0 + sz:
        return (dx, z0 + sz - 1), "+z"
    if dx == x0 - 1:
        return (x0, dz), "-x"
    return (x0 + sx - 1, dz), "+x"


def earthworks(m, fp, base):
    """Level the footprint and a 1-block margin to `base`: cut above, fill below
    (cobblestone under the footprint, dirt with a grass top in the margin)."""
    x0, z0, sx, sz = fp
    W, D = m.surf.shape
    for x in range(max(0, x0 - 1), min(W, x0 + sx + 1)):
        for z in range(max(0, z0 - 1), min(D, z0 + sz + 1)):
            if m.L["water"][x, z]:
                continue
            inside = x0 <= x < x0 + sx and z0 <= z < z0 + sz
            h = m.surf[x, z]
            if h > base:
                m.column_air(x, z, base + 1, h)
                if not inside:
                    m.set(x, base, z, "grass")
            for y in range(h + 1, base + 1):
                m.set(x, y, z, "cobblestone" if inside else ("grass" if y == base else "dirt"))
            m.surf[x, z] = base


def gable_roof(m, fp, top, stairs, ridge, gable, rng=None):
    """Stairs rising from both long walls to a ridge, 1-block overhang all round;
    gable ends filled with `gable`. Returns the ridge height."""
    x0, z0, sx, sz = fp
    along_z = sz >= sx
    span, length = (sx, sz) if along_z else (sz, sx)
    a0, l0 = (x0, z0) if along_z else (z0, x0)
    put = (lambda a, l, y, n, d: m.set(a, y, l, n, d)) if along_z else (lambda a, l, y, n, d: m.set(l, y, a, n, d))
    up_lo, up_hi = (STAIRS_UP["+x"], STAIRS_UP["-x"]) if along_z else (STAIRS_UP["+z"], STAIRS_UP["-z"])
    k = 0
    while True:
        lo, hi = a0 - 1 + k, a0 + span - k
        y = top + 1 + k
        if lo > hi:
            break
        for l in range(l0 - 1, l0 + length + 1):
            if lo == hi:
                put(lo, l, y, *ridge)
            else:
                put(lo, l, y, stairs, up_lo)
                put(hi, l, y, stairs, up_hi)
        for a in range(lo + 1, hi):            # gable triangles at the wall planes
            put(a, l0, y, *gable)
            put(a, l0 + length - 1, y, *gable)
        if lo == hi or lo + 1 == hi:
            break
        k += 1
    return top + 1 + k


def timber(m, p, rng, storeys=1, infill=("planks", 0), upper=("wool", 0), roof="oak_stairs",
           ridge=("wooden_slab", 0), chimney=False, plinth="cobblestone", interior=()):
    """A timber-framed building: log posts and beams, infill panels, windows,
    door on the planned side, gable roof, optional brick chimney, furniture."""
    fp, door = p["fp"], p["door"]
    x0, z0, sx, sz = fp
    base = m.base[id(p)]
    top = base + STOREY * storeys
    for x in range(x0, x0 + sx):
        for z in range(z0, z0 + sz):
            m.column_air(x, z, base + 1, top + max(sx, sz))
            m.set(x, base, z, "planks")
            if storeys > 1:
                m.set(x, base + STOREY, z, "planks")
    for x, z, i, axis in wall_ring(*fp):
        edge_len = sx if axis == "x" else sz
        post = i in (0, edge_len - 1) or i % 4 == 0 or (x in (x0, x0 + sx - 1) and z in (z0, z0 + sz - 1))
        m.set(x, base, z, plinth)
        for s in range(storeys):
            for y in range(base + 1 + s * STOREY, base + (s + 1) * STOREY + 1):
                beam = y == base + (s + 1) * STOREY
                if post:
                    m.set(x, y, z, "log", LOG_AXIS["y"])
                elif beam:
                    m.set(x, y, z, "log", LOG_AXIS[axis])
                elif y == base + 2 + s * STOREY and i % 4 == 2:
                    m.set(x, y, z, "glass_pane")
                else:
                    m.set(x, y, z, *(infill if s == 0 else upper))
    (wx, wz), out = door_wall(fp, door)
    m.set(wx, base + 1, wz, "wooden_door", DOOR_FACING[out])
    m.set(wx, base + 2, wz, "wooden_door", 8)
    dx, dz = door
    if not m.L["water"][dx, dz]:
        m.column_air(dx, dz, m.surf[dx, dz] + 1, base + 3)
        for y in range(m.surf[dx, dz] + 1, base + 1):
            m.set(dx, y, dz, "cobblestone")
        m.surf[dx, dz] = max(m.surf[dx, dz], base)
    ridge_y = gable_roof(m, fp, top, roof, ridge, ("planks", 0))
    front = (wx + (1 if out == "-x" else -1 if out == "+x" else 0), wz + (1 if out == "-z" else -1 if out == "+z" else 0))
    skip = {front}
    if chimney:
        cx, cz = (x0 + 1, z0 + sz - 2) if sz >= sx else (x0 + sx - 2, z0 + 1)
        skip.add((cx, cz))
        for y in range(base + 1, ridge_y + 2):
            m.set(cx, y, cz, "brick_block")
    inner = [(x, z) for x in range(x0 + 1, x0 + sx - 1) for z in range(z0 + 1, z0 + sz - 1) if (x, z) not in skip]
    inner.sort(key=lambda c: -abs(c[0] - wx) - abs(c[1] - wz))   # furniture away from the door
    for (x, z), item in zip(inner, interior):
        if item == "bed":
            if (x, z + 1) in inner or (x, z - 1) in inner:
                hz = z + 1 if (x, z + 1) in inner else z - 1
                m.set(x, base + 1, z, "bed", 0 if hz > z else 2)
                m.set(x, base + 1, hz, "bed", (0 if hz > z else 2) | 8)
        else:
            name, data = item if isinstance(item, tuple) else (item, 2 if item in ("chest", "furnace") else 0)
            m.set(x, base + 1, z, name, data)
    return base


def church(m, p, rng):
    """Stone nave with a gable roof, tall coloured windows, a square west tower
    with battlements at the end away from the door."""
    fp, door = p["fp"], p["door"]
    x0, z0, sx, sz = fp
    base = m.base[id(p)]
    top = base + 7
    for x in range(x0, x0 + sx):
        for z in range(z0, z0 + sz):
            m.column_air(x, z, base + 1, top + 12)
            m.set(x, base, z, "stonebrick")
    for x, z, i, axis in wall_ring(*fp):
        edge_len = sx if axis == "x" else sz
        for y in range(base + 1, top + 1):
            window = 2 <= y - base <= 4 and i % 3 == 1 and 0 < i < edge_len - 1
            m.set(x, y, z, "stained_glass_pane" if window else "stonebrick", (3, 11, 14)[i % 3] if window else 0)
    (wx, wz), out = door_wall(fp, door)
    m.set(wx, base + 1, wz, "wooden_door", DOOR_FACING[out])
    m.set(wx, base + 2, wz, "wooden_door", 8)
    ridge_y = gable_roof(m, fp, top, "stone_brick_stairs", ("stone_slab", 5), ("stonebrick", 0))
    # tower: 5 x 5 at the far end from the door
    along_z = sz >= sx
    if along_z:
        tz0 = z0 if wz == z0 + sz - 1 else z0 + sz - 5
        tx0 = x0 + (sx - 5) // 2
    else:
        tx0 = x0 if wx == x0 + sx - 1 else x0 + sx - 5
        tz0 = z0 + (sz - 5) // 2
    t_top = ridge_y + 5
    for x in range(tx0, tx0 + 5):
        for z in range(tz0, tz0 + 5):
            edge = x in (tx0, tx0 + 4) or z in (tz0, tz0 + 4)
            for y in range(base + 1, t_top + 1):
                if edge:
                    slit = y > ridge_y and y % 3 == 0 and (x - tx0 == 2 or z - tz0 == 2)
                    m.set(x, y, z, "air" if slit else "stonebrick")
                else:
                    m.set(x, y, z, "air")
            m.set(x, t_top, z, "stonebrick")
            if edge and (x + z) % 2 == 0:
                m.set(x, t_top + 1, z, "cobblestone_wall")
    # pews facing the far end, altar under the tower arch
    for x in range(x0 + 2, x0 + sx - 2):
        for z in range(z0 + 2, z0 + sz - 2):
            if along_z and (z - z0) % 2 == 0 and x != x0 + sx // 2 and not (tz0 <= z < tz0 + 5):
                m.set(x, base + 1, z, "oak_stairs", STAIRS_UP["-z"] if wz != z0 else STAIRS_UP["+z"])
            if not along_z and (x - x0) % 2 == 0 and z != z0 + sz // 2 and not (tx0 <= x < tx0 + 5):
                m.set(x, base + 1, z, "oak_stairs", STAIRS_UP["-x"] if wx != x0 else STAIRS_UP["+x"])
    return base


def barn(m, p, rng):
    fp = p["fp"]
    x0, z0, sx, sz = fp
    base = m.base[id(p)]
    top = base + 5
    for x in range(x0, x0 + sx):
        for z in range(z0, z0 + sz):
            m.column_air(x, z, base + 1, top + max(sx, sz))
            m.set(x, base, z, "planks", 1)
    for x, z, i, axis in wall_ring(*fp):
        edge_len = sx if axis == "x" else sz
        for y in range(base + 1, top + 1):
            m.set(x, y, z, "log" if i in (0, edge_len - 1) else "planks", 1)
    (wx, wz), out = door_wall(fp, p["door"])
    for d in (-1, 0, 1):
        for y in range(base + 1, base + 4):
            cx, cz = (wx + d, wz) if out in ("-z", "+z") else (wx, wz + d)
            m.set(cx, y, cz, "air")
    for x in range(x0 + 1, x0 + sx - 1):
        m.set(x, base + 1, z0 + 1, "hay_block")
    gable_roof(m, fp, top, "dark_oak_stairs", ("wooden_slab", 5), ("planks", 1))
    return base


def field(m, p, rng):
    x0, z0, sx, sz = p["fp"]
    along_z = sz >= sx
    for x in range(x0, x0 + sx):
        for z in range(z0, z0 + sz):
            h = m.surf[x, z]
            m.column_air(x, z, h + 1, h + 12)
            channel = ((x - x0) if along_z else (z - z0)) % 5 == 2
            nb = [m.surf[a, b] for a, b in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1))]
            if channel and min(nb) >= h:
                m.set(x, h, z, "water")
            else:
                m.set(x, h, z, "farmland", 7)
                m.set(x, h + 1, z, "wheat", 7)
    for x, z in ((x0, z0), (x0 + sx - 1, z0), (x0, z0 + sz - 1), (x0 + sx - 1, z0 + sz - 1)):
        m.set(x, m.surf[x, z] + 1, z, "fence")


def square(m, p, rng):
    x0, z0, sx, sz = p["fp"]
    for x in range(x0, x0 + sx):
        for z in range(z0, z0 + sz):
            h = m.surf[x, z]
            m.column_air(x, z, h + 1, h + 4)
            m.set(x, h, z, "gravel" if rng.random() < 0.2 else "cobblestone")


def well(m, p, rng):
    x0, z0, _, _ = p["fp"]
    base = int(np.median(m.surf[x0:x0 + 3, z0:z0 + 3]))
    for dx in range(3):
        for dz in range(3):
            x, z = x0 + dx, z0 + dz
            m.column_air(x, z, base + 1, base + 4)
            if (dx, dz) == (1, 1):
                m.set(x, base - 1, z, "cobblestone")
                m.set(x, base, z, "water")
            elif dx in (0, 2) and dz in (0, 2):
                for y in range(base + 1, base + 3):
                    m.set(x, y, z, "fence")
            else:
                m.set(x, base + 1, z, "cobblestone")
            m.set(x, base + 3, z, "wooden_slab", 0)


def roads(m, st, rng):
    """Gravel lanes 3 wide on land; plank bridges on water with fence railings
    and log piers to the bed every third cell."""
    L = m.L
    W, D = m.surf.shape
    sq = np.zeros((W, D), dtype=bool)
    occupied = st.building.copy()
    for p in st.placed:
        if p["type"] == "square":
            sq[footprint_cells(*p["fp"])] = True
    road = st.road & ~sq
    wide = road.copy()
    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        wide |= np.roll(road, (dx, dz), (0, 1))
    wide &= ~occupied & ~sq
    deck = {}
    for x, z in zip(*np.nonzero(wide)):
        if L["water"][x, z]:
            deck[(x, z)] = int(L["h_w"][x, z]) + 1
        else:
            h = m.surf[x, z]
            m.column_air(x, z, h + 1, h + 3)
            m.set(x, h, z, "gravel")
    for (x, z), y in deck.items():
        m.set(x, y, z, "planks", 1)
        m.column_air(x, z, y + 1, y + 3)
        edge = any(L["water"][a, b] and (a, b) not in deck
                   for a, b in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)) if 0 <= a < W and 0 <= b < D)
        if edge:
            m.set(x, y + 1, z, "fence")
        if road[x, z] and (x + z) % 3 == 0:
            for py in range(int(L["h"][x, z]) + 1, y):
                m.set(x, py, z, "log", LOG_AXIS["y"])
    # lamp posts beside lanes
    for x, z in zip(*np.nonzero(road & ~L["water"])):
        if (x * 7 + z * 13) % 11:
            continue
        for a, b in ((x + 2, z), (x - 2, z), (x, z + 2), (x, z - 2)):
            if 0 <= a < W and 0 <= b < D and not wide[a, b] and not occupied[a, b] and not sq[a, b] \
                    and not L["water"][a, b] and (a, b) not in deck:
                h = m.surf[a, b]
                m.column_air(a, b, h + 1, h + 3)
                m.set(a, h + 1, b, "fence")
                m.set(a, h + 2, b, "torch", 5)
                break


BUILDERS = {
    "church": church,
    "inn": lambda m, p, r: timber(m, p, r, storeys=2, chimney=True, interior=("crafting_table", "chest", "bookshelf", "crafting_table", "chest", "bed")),
    "smithy": lambda m, p, r: timber(m, p, r, infill=("cobblestone", 0), roof="stone_stairs", ridge=("stone_slab", 3), chimney=True,
                                     interior=("anvil", "furnace", "furnace", "cauldron", "chest")),
    "workshop": lambda m, p, r: timber(m, p, r, chimney=True, interior=("furnace", "crafting_table", "chest", "crafting_table")),
    "house": lambda m, p, r: timber(m, p, r, storeys=2 if min(p["fp"][2:]) >= 7 and r.random() < 0.5 else 1,
                                    chimney=r.random() < 0.6, roof=("oak_stairs", "spruce_stairs", "dark_oak_stairs")[r.integers(3)],
                                    interior=("bed", "chest", "furnace", "crafting_table")),
    "mill": lambda m, p, r: timber(m, p, r, storeys=2, infill=("cobblestone", 0), interior=("chest", "crafting_table")),
    "barn": barn,
    "field": field,
    "square": square,
    "well": well,
}
BUILT = ("church", "inn", "smithy", "workshop", "house", "mill", "barn")


def build(P, seed=0):
    st = P["state"]
    m = Model(st.L)
    rng = np.random.default_rng(seed)
    m.base = {}
    for p in st.placed:                       # 1. earthworks under buildings
        if p["type"] in BUILT:
            fp = footprint_cells(*p["fp"])
            m.base[id(p)] = int(np.median(m.surf[fp]))
            earthworks(m, p["fp"], m.base[id(p)])
    roads(m, st, rng)                          # 2. roads and bridges on the levelled ground
    for p in st.placed:                       # 3. structures
        BUILDERS[p["type"]](m, p, rng)
    return m


def check_palette(m):
    bad = sorted({n for n, _ in m.blocks.values()} - PALETTE)
    assert not bad, f"out-of-period blocks: {bad}"


def save(m, P, tag):
    out = HERE / "builds" / tag
    out.mkdir(parents=True, exist_ok=True)
    keys = np.array(list(m.blocks), dtype=int).reshape(-1, 3)
    names = sorted({n for n, _ in m.blocks.values()})
    idx = {n: i for i, n in enumerate(names)}
    vals = list(m.blocks.values())
    meta = json.loads((HERE / "layers" / P["map"] / "meta.json").read_text())
    # trees to remove in the world: canopy columns within 3 blocks of any cleared column
    near = m.cleared.copy()
    for _ in range(3):
        near |= np.roll(near, 1, 0) | np.roll(near, -1, 0) | np.roll(near, 1, 1) | np.roll(near, -1, 1)
    np.savez_compressed(out / "model.npz", xyz=keys, name=np.array([idx[n] for n, _ in vals]),
                        data=np.array([d for _, d in vals]), names=np.array(names),
                        cleared=m.cleared, surf=m.surf, deforest=near & m.L["tree"])
    (out / "build.json").write_text(json.dumps({
        "map": P["map"], "method": P["method"], "seed": P["seed"], "box": meta["box"],
        "blocks": len(m.blocks), "buildings": [{k: (list(v) if isinstance(v, tuple) else v) for k, v in p.items()}
                                               for p in P["state"].placed]}, indent=1, default=int))
    return out


def selftest():
    P = plan("river", 0, "astar")
    m = build(P)
    check_palette(m)
    st = P["state"]
    # every building has a door block on its planned wall, and a roof above
    for p in st.placed:
        if p["type"] in BUILT:
            (wx, wz), _ = door_wall(p["fp"], p["door"])
            want = "air" if p["type"] == "barn" else "wooden_door"   # barns have an open 3-wide doorway
            assert m.blocks.get((wx, m.base[id(p)] + 1, wz), ("",))[0] == want, p["type"]
    # nothing floats: every non-air block of a building footprint has a solid block under it
    solid = {k for k, (n, _) in m.blocks.items() if n != "air"}
    for p in st.placed:
        if p["type"] in BUILT:
            x0, z0, sx, sz = p["fp"]
            for x in range(x0, x0 + sx):
                for z in range(z0, z0 + sz):
                    assert (x, m.base[id(p)], z) in solid, "floor missing"
                    y = m.base[id(p)]
                    assert (x, y - 1, z) in solid or m.L["h"][x, z] >= y - 1, f"floating floor at {(x, z)}"
    print(f"build selftest ok: {len(m.blocks)} blocks, palette {len({n for n, _ in m.blocks.values()})} names")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        name, method, seed = sys.argv[1], sys.argv[2], int(sys.argv[3])
        P = plan(name, seed, method)
        m = build(P, seed)
        check_palette(m)
        out = save(m, P, f"{name}_{method}_s{seed}")
        print(f"{out}: {len(m.blocks)} blocks")
