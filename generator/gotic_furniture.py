"""Gothic mode, build stage: street furniture, lighting and greenery (Barri Gòtic photos).

  ../../.venv/bin/python gotic_build.py gotic256 14 --furnish      # -> builds/gotic256_s14_furnished/
  ../../.venv/bin/python gotic_furniture.py --selftest
  ../../.venv/bin/python gotic_furniture.py --sweep gotic256 14     # lantern spacing vs light target
  ../../.venv/bin/python gotic_furniture.py --light builds/gotic256_s14 builds/gotic256_s14_furnished
                                                                    # light report + images/light_map_s14.png

Called from gotic_build.build(..., furnish=True) after the buildings and the Roman wall.
It reads the plan (street, square, plots, wall, tower, water) and the built model and
only writes to cells that are air (or not yet in the model and above the terrain), so
the plan and every building block stay exactly as in the bare build. Its own RNG.
Catalogue and photo references: style_reference/barri_gotic/street_furniture.md.

Prefabs (1 block = 1 m; y = feet level = paving + 1; Minecraft 1.12.2 legacy blocks):
  lantern   wall lantern: glowstone at y+2 hanging from a nether-brick-fence bracket at y+3,
            on the street cell in front of a façade or the Roman wall (no footprint)
  fanal     ornate lamp post (squares): nether-brick-fence post 4 high with a torch on top
            and up to four fence arms at y+2, each with a torch (a candelabra of flames,
            after the Sant Jaume and Plaça Reial fanals); at least two arms
  post      the same post without arms (street fill pass only)
  paving    flush paving light: a sea lantern in place of a paving block, on the
            intersections of the square's stone-brick grid (nothing above it)
  plane     plane tree: birch-log trunk (pale, mottled), oak-leaf canopy y+3..y+6, radius 2
  palm      palm: jungle-log trunk 6 high, jungle-leaf fronds radius 2 (largest square only)
  bench     two dark-oak stairs side by side, back to the nearest façade
  terrace   café set: two chairs (dark-oak stairs) facing an oak-fence table/parasol pole,
            white-wool parasol 3x3 at y+2
  fountain  5x5 octagon: stone-brick slab rim, water, a cobblestone-wall pillar
  bin       litter bin (paperera): a cauldron
  shopbin   private bin by a shop door: green terracotta with a carpet lid
  container recycling containers: a row of three grey terracotta blocks with yellow,
            blue and green carpet lids
  bollard   cobblestone wall post
  planter   terracotta pot (hardened clay) with an oak-leaf shrub

Placement rules (in this order; every placement goes through put()):
  1. Lanterns on every lane: mount points are street/square cells next to a plot, wall or
     tower cell whose block at the bracket height is solid. Corners (within 2 of a
     junction) first, then the rest in raster order, accepted if no lamp within
     LANTERN_SPACING with a clear line along open cells (so lamps on the far side of a
     building do not count). Never in front of a door.
  2. Square centres: the forum gets a fountain; other squares a fountain (>= 400 cells) or
     a tree (palm in the largest non-forum square) at the most interior cell.
  3. Fanals: one as near the centre as it fits, and on the forum and squares > 150 cells
     at most one near each corner of the square's bounding box. No other posts in squares.
  4. Trees in squares >= 250 cells, >= 4 from the edge (canopy clear of façades), 7 apart.
  5. Benches 3 from the edge of squares, back to the façade; on wide streets against a façade.
  6. Café terraces in the forum and squares >= 400 cells, 3-4 from the edge, in front of
     shop plots, so the 2 cells along the façade stay free.
  7. Planters against façades in squares and on wide streets.
  8. Bollards where a street enters a square, every third cell, at most one per 40 cells of square.
  9. Litter bins against façades near junctions and along square edges.
 10. Recycling containers (three in a row) against façades on wide streets / squares near
     junctions, CONTAINER_SPACING apart.
 11. Private bins beside some shop doors (not in front of them).
 12. Paving lights on a diamond lattice over every square: grid intersections with
     (x, z) = (0, 0) or (4, 4) mod 8, so no open cell is more than 4 steps from one
     (light 14 at the feet above, 10 at 4 steps). Flush, so they may sit in the path.
 13. Fill pass: wherever feet-level block light is still below TARGET: in a square, a
     paving light at the nearest grid intersection within 3 (else any paving cell within 2);
     otherwise the nearest free lantern mount within 3, else a paving light within 2 steps,
     else a post within 3, else a lamp
     on a bridge parapet or a
     lamp post on open ground beside the lane (dead ends leaving the city). If a cell still
     cannot be lit, the nearest bench/bin/container/planter/bollard/terrace within 4 is
     removed and the fill pass runs once more.
v2 (LOG D74-D77; st.v2 set by landmarks.plan_v2, Java 1.20 world via write_world_v2.py; v1 unchanged):
  lantern2  wall lantern: iron-bar bracket at y+4, chain at y+3, lantern hanging at y+2 (short form
            without the chain, bracket at y+3, where a balcony takes y+4)
  fanal2    square lamp post (Sant Jaume): blackstone-wall post 4 high, two iron arms at y+3 each
            with a hanging lantern, a lantern on top; post2: post 3 high with a lantern on top
  gaudi     Gaudí lamp post (plaza): carved stone base, post 5 high, four arms with hanging
            lanterns, a lantern on top and a copper finial
  palm2     jungle trunk 7-9 high stepping once sideways half way up, eight-armed frond crown
  bed       planted bed: grass under the footprint, hedge (parks) or iron railing (plaza) round
            the edge, flowers, plane trees or palms inside
  fountain7 7x7 octagonal basin with a carved pedestal and an upper basin (plaza)
  v2 rules: plaza() then parks() before squares(); squares get fanals 9 apart on the rings 3 and
  7 in from the façades (centre fanal as before), palms in the two largest non-forum squares; no
  paving-light lattice: paving lights come only from the fill pass, which uses lantern2 and post2.
Paving lights are the one exception to writing only into air: they replace a paving
block (double stone slab or stone brick) at the paving height, never a building block.
Why bare: in 1.12 a slab on top would block the light (slabs have light opacity 255);
carpet passes light in the game but Chunky renders the covered lamp as dark (LOG D68).
put() refuses a prefab if any of its blocks is not free, a footprint cell is water, not
walkable, a door's front cell, or at a different paving height from the rest, or if it
removes any other cell from the set of cells covered by a free 2x2 square, or changes the
number of connected groups of 2x2 walker positions within 3 cells (so a clear path at
least 2 wide survives everywhere it existed, and stays connected). Canopies and parasols are at y+2
or higher, above head height.
"""

import sys
from types import SimpleNamespace

import numpy as np

TARGET = 8                 # block light at feet level; 7 or less lets hostile mobs spawn (1.12)
LANTERN_SPACING = 7        # chosen with --sweep (LOG D66)
CONTAINER_SPACING = 45
LANTERN_M, LANTERN_FILL_M = 14, 6   # MSCAI-33, bpm > 1: wall lanterns every 14 m, the fill pass's at least 6 m apart

EMIT = {"glowstone": 15, "sea_lantern": 15, "lit_pumpkin": 15, "torch": 14, "lantern": 15}
# transparent to light (cost 1 per step); water costs 3; everything else is treated as opaque,
# including slabs and stairs (as in 1.12), so the measured light is a lower bound
CLEAR = {"air", "torch", "glass_pane", "iron_bars", "fence", "nether_brick_fence", "cobblestone_wall", "dark_oak_door",
         "trapdoor", "carpet", "cauldron", "leaves",
         # v2 (Minecraft 1.20 blocks): lanterns, chains and walls let light through, as glass and flowers do
         "lantern", "chain", "polished_blackstone_wall", "lightning_rod", "red_flower", "yellow_flower",
         "stained_glass", "stained_glass_pane"}
STAIRS = {(1, 0): 0, (-1, 0): 1, (0, 1): 2, (0, -1): 3}    # tall side towards this direction
N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))


# ---------------------------------------------------------------- prefabs: (blocks, footprint)

def lantern(x, z, y, d, up=0):
    """up (MSCAI-32): raised this many blocks (2 at 2 blocks per metre, so it hangs at about 2.5 m, not 1 m)."""
    return [(x, y + 2 + up, z, "glowstone", 0), (x, y + 3 + up, z, "nether_brick_fence", 0)], []


def fanal(x, z, y, arms=()):
    b = [(x, y + k, z, "nether_brick_fence", 0) for k in range(4)] + [(x, y + 4, z, "torch", 5)]
    for a, c in arms:
        b += [(x + a, y + 2, z + c, "nether_brick_fence", 0), (x + a, y + 3, z + c, "torch", 5)]
    return b, [(x, z)]


def disc(r, corners=False):
    return [(a, c) for a in range(-r, r + 1) for c in range(-r, r + 1) if corners or abs(a) + abs(c) < 2 * r or r < 2]


def plane(x, z, y):
    b = [(x, y + k, z, "log", 2) for k in range(5)]
    for k, r in ((3, 2), (4, 2), (5, 1)):
        b += [(x + a, y + k, z + c, "leaves", 4) for a, c in disc(r) if (a, c) != (0, 0) or k > 4]
    b += [(x + a, y + 6, z + c, "leaves", 4) for a, c in ((0, 0),) + N4]
    return b, [(x, z)]


def palm(x, z, y):
    b = [(x, y + k, z, "log", 3) for k in range(6)] + [(x, y + 6, z, "leaves", 7)]
    for a, c in N4:
        b += [(x + a, y + 6, z + c, "leaves", 7), (x + 2 * a, y + 5, z + 2 * c, "leaves", 7)]
    b += [(x + a, y + 6, z + c, "leaves", 7) for a in (-1, 1) for c in (-1, 1)]
    return b, [(x, z)]


def bench(x, z, y, back):
    side = (back[1], back[0])
    cells = [(x, z), (x + side[0], z + side[1])]
    return [(a, y, c, "dark_oak_stairs", STAIRS[back]) for a, c in cells], cells


def terrace(x, z, y, along):
    b = [(x, y, z, "fence", 0), (x, y + 1, z, "fence", 0)]
    for s in (1, -1):
        d = (along[0] * s, along[1] * s)
        b.append((x + d[0], y, z + d[1], "dark_oak_stairs", STAIRS[d]))   # chair, back away from the table
    b += [(x + a, y + 2, z + c, "wool", 0) for a, c in disc(1, True)]
    return b, [(x, z), (x + along[0], z + along[1]), (x - along[0], z - along[1])]


def fountain(x, z, y):
    b, foot = [], []
    for a, c in disc(2):
        foot.append((x + a, z + c))
        ring = max(abs(a), abs(c))
        if ring == 2:
            b.append((x + a, y, z + c, "stone_slab", 5))
        elif ring == 1:
            b.append((x + a, y, z + c, "water", 0))
    b += [(x, y, z, "cobblestone_wall", 0), (x, y + 1, z, "cobblestone_wall", 0), (x, y + 2, z, "stone_slab", 5)]
    return b, foot


def single(name, data, lid=None):
    def make(x, z, y):
        return [(x, y, z, name, data)] + ([(x, y + 1, z, *lid)] if lid else []), [(x, z)]
    return make


bin_ = single("cauldron", 0)
shopbin = single("stained_hardened_clay", 13, ("carpet", 13))
bollard = single("cobblestone_wall", 0)
planter = single("hardened_clay", 0, ("leaves", 4))


def container(x, z, y, along):
    b, foot = [], []
    for i, lid in enumerate((4, 11, 13)):        # plastics yellow, paper blue, glass green
        a, c = x + along[0] * i, z + along[1] * i
        b += [(a, y, c, "stained_hardened_clay", 7), (a, y + 1, c, "carpet", lid)]
        foot.append((a, c))
    return b, foot


# ---------------------------------------------------------------- v2 prefabs (Minecraft 1.20; write_world_v2.py)

POST = "polished_blackstone_wall"        # dark cast-iron post: a wall block is a slender column in 1.20


def lantern2(x, z, y, d, chain=True, up=0):
    """Wall lantern (fanal de braç): an iron-bar bracket from the wall at paving + 5, a chain,
    and a lantern hanging at paving + 3; all in the street cell in front of the wall. Where a
    balcony or cornice takes paving + 5, the short form: the bracket at paving + 4, no chain."""
    y += up                                  # MSCAI-33: raised at bpm > 1 (as lantern's up)
    if not chain:
        return [(x, y + 2, z, "lantern", 1), (x, y + 3, z, "iron_bars", 0)], []
    return [(x, y + 2, z, "lantern", 1), (x, y + 3, z, "chain", 0), (x, y + 4, z, "iron_bars", 0)], []


def put_lantern(F, x, z, d):
    if F.q > 1 and not F.v2:                 # MSCAI-33: at bpm > 1 a lantern on a bracket, not a glowstone block
        up = 2 * (F.q - 1)
        return put(F, "lantern", lantern2, x, z, d, True, up) or put(F, "lantern", lantern2, x, z, d, False, up)
    if not F.v2:
        return put(F, "lantern", lantern, x, z, d, *((2 * (F.q - 1),) if F.q > 1 else ()))
    return put(F, "lantern", lantern2, x, z, d) or put(F, "lantern", lantern2, x, z, d, False)


def fanal2(x, z, y, axis=(1, 0)):
    """Square lamp post after the Sant Jaume fanal: a dark post 4 high, two iron arms at
    paving + 4 with a lantern hanging from each, and a third lantern standing on top."""
    b = [(x, y + k, z, POST, 0) for k in range(4)] + [(x, y + 4, z, "lantern", 0)]
    for s in (1, -1):
        a, c = x + axis[0] * s, z + axis[1] * s
        b += [(a, y + 3, c, "iron_bars", 0), (a, y + 2, c, "lantern", 1)]
    return b, [(x, z)]


def post2(x, z, y):
    """Plain lamp post (fill pass): a dark post 3 high with a lantern on top."""
    return [(x, y + k, z, POST, 0) for k in range(3)] + [(x, y + 3, z, "lantern", 0)], [(x, z)]


def gaudi(x, z, y):
    """Gaudí's lamp post (Plaça Reial): a carved stone base, a dark column 5 high, four iron arms
    at paving + 5 each with a hanging lantern, a lantern on top and a copper finial (the helmet)."""
    b = [(x, y, z, "stonebrick", 3)] + [(x, y + k, z, POST, 0) for k in range(1, 6)]
    b += [(x, y + 6, z, "lantern", 0), (x, y + 7, z, "lightning_rod", 0)]
    for a, c in N4:
        b += [(x + a, y + 4, z + c, "iron_bars", 0), (x + a, y + 3, z + c, "lantern", 1)]
    return b, [(x, z)]


def palm2(x, z, y, lean=None, h=None):
    """Palm: a jungle-log trunk 7-9 high that steps once sideways half way up (a slight lean),
    and a crown of jungle-leaf fronds: eight arms, drooping at the tips."""
    lean = lean or N4[(7 * x + 3 * z) % 4]
    h = h or 7 + (x + 2 * z) % 3
    k0 = h // 2
    b = [(x, y + k, z, "log", 3) for k in range(k0 + 1)]
    tx, tz = x + lean[0], z + lean[1]
    b += [(tx, y + k, tz, "log", 3) for k in range(k0, h)]
    t = y + h
    b += [(tx, t, tz, "leaves", 7), (tx, t + 1, tz, "leaves", 7)]
    for a, c in N4:
        b += [(tx + a, t, tz + c, "leaves", 7), (tx + 2 * a, t, tz + 2 * c, "leaves", 7),
              (tx + 3 * a, t - 1, tz + 3 * c, "leaves", 7)]
    for a in (-1, 1):
        for c in (-1, 1):
            b += [(tx + a, t, tz + c, "leaves", 7), (tx + 2 * a, t - 1, tz + 2 * c, "leaves", 7)]
    return b, [(x, z)]


FLOWERS = [("red_flower", 0), ("red_flower", 3), ("red_flower", 8), ("yellow_flower", 0), ("red_flower", 1), ("red_flower", 6)]


def bed(x, z, y, cells, edge="leaves", trees=(), palms=(), lean=None, h=None, lamps=False):
    """A planted bed: grass in place of the paving under every cell, a low hedge (or an iron
    railing) round the edge, flowers inside, and plane trees or palms at the given cells.
    lamps (LOG D82, plaza): a lantern standing on the railing at two opposite corners."""
    cs = set(cells)
    b = []
    tops = {}
    for a, c in sorted(cs):
        b.append((a, y - 1, c, "grass", 0))
        ring = any((a + e, c + f) not in cs for e, f in N4)
        tops[(a, c)] = (edge, 4 if edge == "leaves" else 0) if ring else FLOWERS[(3 * a + 5 * c) % len(FLOWERS)]
    for t in trees:
        tops.pop(t, None)
        b += plane(t[0], t[1], y)[0]
    for t in palms:
        tops.pop(t, None)
        b += palm2(t[0], t[1], y, lean, h)[0]
    b += [(a, y, c, *v) for (a, c), v in tops.items()]
    if lamps:
        (a0, c0), (a1, c1) = min(cs), max(cs)
        b += [(a0, y + 1, c0, "lantern", 0), (a1, y + 1, c1, "lantern", 0)]
    return b, sorted(cs)


def fountain7(x, z, y):
    """Plaça Reial fountain: a 7x7 octagonal basin with a stone-brick slab rim, water, and a
    carved pedestal with a small upper basin."""
    b, foot = [], []
    cells = [(a, c) for a in range(-3, 4) for c in range(-3, 4) if abs(a) + abs(c) <= 4]
    cs = set(cells)
    for a, c in cells:
        foot.append((x + a, z + c))
        rim = any((a + e, c + f) not in cs for e, f in N4)
        if (a, c) != (0, 0):
            b.append((x + a, y, z + c, "stone_slab" if rim else "water", 5 if rim else 0))
    b += [(x, y, z, "stonebrick", 3), (x, y + 1, z, "cobblestone_wall", 0), (x, y + 2, z, "stonebrick", 3),
          (x, y + 3, z, "stone_slab", 5)]
    b += [(x + a, y + 2, z + c, "stone_slab", 5) for a, c in N4]
    return b, foot


COLUMN = {"log", "leaves", "cobblestone_wall", "stonebrick"}


def scaled(prefab, q):
    """MSCAI-32: a 1 block = 1 m prefab at q blocks per metre: each block becomes q x q across; trunks, leaves and
    stone (COLUMN) also q high, the rest (slabs, water, flowers) one block at the scaled height. q 1: the prefab."""
    if q == 1:
        return prefab

    def make(x, z, y, *args):
        blocks, foot = prefab(0, 0, 0, *args)
        out = {}
        for a, k, c, n, d in blocks:
            for i in range(q):
                for j in range(q):
                    for h in (range(k * q, (k + 1) * q) if n in COLUMN else (k * q,)):
                        out[(x + a * q + i, y + h, z + c * q + j)] = (n, d)
        cells = {(x + a * q + i, z + c * q + j) for a, c in foot for i in range(q) for j in range(q)}
        return [(*p, *v) for p, v in out.items()], sorted(cells)
    make.__name__ = prefab.__name__
    return make


# ---------------------------------------------------------------- placement machinery

def open2(w):
    """Cells of w covered by at least one all-True 2x2 square."""
    q = w[:-1, :-1] & w[1:, :-1] & w[:-1, 1:] & w[1:, 1:]
    out = np.zeros_like(w)
    out[:-1, :-1] |= q
    out[1:, :-1] |= q
    out[:-1, 1:] |= q
    out[1:, 1:] |= q
    return out


def walker_parts(w):
    """Number of connected groups of 2x2 walker positions in w."""
    from gotic_stats import label
    q = w[:-1, :-1] & w[1:, :-1] & w[:-1, 1:] & w[1:, 1:]
    return len(label(q)[1])


def free(F, x, y, z):
    W, D = F.net.shape
    if not (0 <= x < W and 0 <= z < D):
        return False
    b = F.m.blocks.get((x, y, z))
    return b[0] == "air" if b else y > F.st.L["h"][x, z]


def put(F, kind, prefab, *args):
    x, z = args[0], args[1]
    y = int(F.hs[x, z]) + 1
    blocks, foot = prefab(x, z, y, *args[2:])
    W, D = F.net.shape
    if in_portal(F, [(a, c) for a, _, c, _, _ in blocks] + list(foot)):
        return False
    for a, c in foot:
        if not (0 <= a < W and 0 <= c < D) or not F.walk[a, c] or F.st.L["water"][a, c] or (a, c) in F.fronts \
                or F.hs[a, c] != y - 1:
            return False
    fs = set(foot)

    def ok(a, b, c):                   # a bed may replace the paving block under its own footprint
        if (a, c) in fs and b == F.hs[a, c]:
            return F.m.blocks.get((a, b, c), ("",))[0] in PAVING
        return free(F, a, b, c)
    if not all(ok(a, b, c) for a, b, c, _, _ in blocks) or len({(a, b, c) for a, b, c, _, _ in blocks}) != len(blocks):
        return False
    if any((a, c) not in fs and F.net[a, c] and b < F.hs[a, c] + 3 for a, b, c, _, _ in blocks):
        return False                   # overhangs must clear head height of the cell below them
    if foot:
        xs, zs = zip(*foot)
        x0, x1, z0, z1 = max(min(xs) - 3, 0), min(max(xs) + 4, W), max(min(zs) - 3, 0), min(max(zs) + 4, D)
        w = F.walk[x0:x1, z0:z1].copy()
        before, nb = open2(w), walker_parts(w)
        for a, c in foot:
            w[a - x0, c - z0] = False
        if (before & ~open2(w) & w).any() or walker_parts(w) != nb:
            return False
    F.undo.append(([((a, b, c), F.m.blocks.get((a, b, c))) for a, b, c, _, _ in blocks], foot))
    for a, b, c, n, d in blocks:
        F.m.set(a, b, c, n, d)
        F.written.add((a, b, c))
    for a, c in foot:
        F.walk[a, c] = False
    F.placed.append((kind, x, z))
    if any(n in EMIT for *_, n, _ in blocks):
        F.lamps.append((x, z))
    return True


def in_portal(F, cells):
    """LOG D82 (st.portal set only by landmarks(..., fix=True)): nothing stands in front of the church portal."""
    zone = getattr(F.st, "portal", None)
    if zone is None:
        return False
    W, D = zone.shape
    return any(0 <= a < W and 0 <= c < D and zone[a, c] for a, c in cells)


def put_fanal(F, x, z, kind="fanal"):
    """An ornate fanal (arms on every free side, at least two), or a plain post."""
    if not F.walk[x, z]:
        return False
    y = int(F.hs[x, z]) + 1
    if F.v2:
        if kind != "fanal":
            return put(F, kind, post2, x, z)
        return any(put(F, kind, fanal2, x, z, ax) for ax in ((1, 0), (0, 1)))
    arms = tuple((a, c) for a, c in N4 if free(F, x + a, y + 2, z + c) and free(F, x + a, y + 3, z + c)
                 and not (F.net[x + a, z + c] and y + 2 < F.hs[x + a, z + c] + 3))
    if kind == "fanal" and len(arms) < 2:
        return False
    return put(F, kind, fanal, x, z, arms if kind == "fanal" else ())


PAVING = ("double_stone_slab", "stonebrick")


def put_paving(F, x, z):
    """A sea lantern in place of the paving block: flush, so it does not narrow the path."""
    if not F.walk[x, z]:
        return False
    y = int(F.hs[x, z])
    b = F.m.blocks.get((x, y, z))
    if not F.walk[x, z] or F.st.L["water"][x, z] or not b or b[0] not in PAVING:
        return False
    F.undo.append(([((x, y, z), b)], []))
    F.m.set(x, y, z, "sea_lantern", 0)
    F.written.add((x, y, z))
    F.placed.append(("paving", x, z))
    F.lamps.append((x, z))
    return True


def paving(F):
    """12. The diamond lattice of paving lights over every square."""
    for x, z in np.argwhere(F.st.square & F.area):
        if (x % 8, z % 8) in ((0, 0), (4, 4)):
            put_paving(F, int(x), int(z))


def sight(F, a, b):
    """True if the straight line between two cells runs over open (street/square) cells."""
    n = int(max(abs(a[0] - b[0]), abs(a[1] - b[1]))) + 1
    xs = np.rint(np.linspace(a[0], b[0], n)).astype(int)
    zs = np.rint(np.linspace(a[1], b[1], n)).astype(int)
    return bool(F.net[xs, zs].all())


def spaced(F, x, z, r, kinds):
    for k, a, c in F.placed:
        if k in kinds and (a - x) ** 2 + (c - z) ** 2 < r * r and sight(F, (a, c), (x, z)):
            return False
    return True


def mounts(F):
    """Lantern mount points: (x, z, d) with d pointing from the street cell to the wall."""
    st = F.st
    wallish = (st.plots > 0) | st.wall | st.tower | getattr(st, "church", False)
    W, D = F.net.shape
    out = []
    for x, z in zip(*np.nonzero(F.net & F.area & ~st.L["water"])):
        if (x, z) in F.fronts:
            continue
        for d in N4:
            a, c = x + d[0], z + d[1]
            if 0 <= a < W and 0 <= c < D and wallish[a, c] and not free(F, a, int(F.hs[x, z]) + 4 + 2 * (F.q - 1), c):
                out.append((int(x), int(z), d))
                break
    return out


def walkable(m, net, hs):
    """Open cells with nothing collidable at feet or head height (fountain water counts as blocking)."""
    w = net & np.isfinite(hs)
    for x, z in zip(*np.nonzero(w)):
        for y in (int(hs[x, z]) + 1, int(hs[x, z]) + 2):
            if m.blocks.get((x, y, z), ("air",))[0] not in ("air", "torch"):
                w[x, z] = False
    return w


def context(m, st, hs, area, seed):
    from layers import bfs
    net = (st.street | st.square) & area
    walk = walkable(m, net, hs)        # a few bare-build cells on steep lanes have a balcony at feet level
    F = SimpleNamespace(m=m, st=st, hs=hs, area=area, net=net, walk=walk, walk0=walk.copy(), placed=[], lamps=[],
                        written=set(), undo=[], removed=[], rng=np.random.default_rng(10_000 + seed),
                        v2=getattr(st, "v2", False), q=getattr(getattr(st, "w", None), "bpm", 1))
    F.fronts = {(x + d[0], z + d[1]) for _, x, z, d, _, _ in m.log["doors"]}
    F.door_sides = {}
    for pid, x, z, d, _, _ in m.log["doors"]:
        for s in (1, -1):
            F.door_sides[(x + d[0] + d[1] * s, z + d[1] + d[0] * s)] = (pid, (-d[0], -d[1]))
    F.edge, F.nx, F.nz = bfs(~(st.street | st.square))            # distance to the nearest non-open cell
    q = F.q                                  # MSCAI-32: distances in metres (lamp spacing and light stay in blocks)
    arms = sum(np.roll(st.street, (-dx * 3 * q, -dz * 3 * q), (0, 1)).astype(int) for dx, dz in N4)
    F.junction = st.street & (arms >= 3)
    near = F.junction.copy()
    for _ in range(2 * q):
        near = near | np.roll(near, 1, 0) | np.roll(near, -1, 0) | np.roll(near, 1, 1) | np.roll(near, -1, 1)
    F.near_junction = near
    wide = F.edge >= 3 * q
    for _ in range(3 * q):
        wide = wide | np.roll(wide, 1, 0) | np.roll(wide, -1, 0) | np.roll(wide, 1, 1) | np.roll(wide, -1, 1)
    F.wide = wide & net                                            # within 3 of a cell 3 from any wall: >= 5 wide
    return F


def to_wall(F, x, z):
    """Unit direction from (x, z) to its nearest non-open cell."""
    v = (F.nx[x, z] - x, F.nz[x, z] - z)
    return (int(np.sign(v[0])), 0) if abs(v[0]) >= abs(v[1]) else (0, int(np.sign(v[1])))


def lanterns(F, spacing):
    ms = mounts(F)
    first = [mm for mm in ms if F.near_junction[mm[0], mm[1]]]
    rest = [mm for mm in ms if not F.near_junction[mm[0], mm[1]]]
    for x, z, d in first + rest:
        if spaced(F, x, z, spacing, {"lantern", "fanal"}):
            put_lantern(F, x, z, d)


def squares(F):
    from gotic_stats import label
    st = F.st
    special = getattr(st, "plaza", False) | (getattr(st, "park", 0) > 0)
    lab, sizes, _ = label(st.square & F.area & ~special)
    order = np.argsort(sizes)[::-1]
    forum = lab[st.forum]
    palms = [k + 1 for k in order if k + 1 != forum][:2 if F.v2 else 1]       # v2: palms in the two largest
    q = F.q
    fountain_ = scaled(fountain, q)
    for k in order:
        i, n = k + 1, int(sizes[k]) // (q * q)        # n: the square's area in m2
        cells = np.argwhere(lab == i)
        e = F.edge[tuple(cells.T)]
        cen = cells.mean(0)
        best = cells[np.lexsort((((cells - cen) ** 2).sum(1), -e))]
        tree = scaled((palm2 if F.v2 else palm) if i in palms else plane, q)
        # 2. centre feature
        for x, z in best[:10]:
            x, z = int(x), int(z)
            if i == forum or n >= 400:
                if put(F, "fountain", fountain_, x, z):
                    break
            elif F.edge[x, z] >= 4 * q and put(F, tree.__name__, tree, x, z):
                break
        inner = [tuple(map(int, c)) for c in best]
        # 3. fanals: one near the centre, one near each corner of larger squares
        near_c = sorted(inner, key=lambda c: (c[0] - cen[0]) ** 2 + (c[1] - cen[1]) ** 2)
        any(put_fanal(F, x, z) for x, z in near_c[:60])
        if F.v2:                       # v2: fanals 10 apart on the ring 3 in from the façades
            for x, z in inner:
                if F.edge[x, z] in (3, 7) and spaced(F, x, z, 9, {"fanal"}):
                    put_fanal(F, x, z)
        elif i == forum or n > 150:
            (x0, z0), (x1, z1) = cells.min(0), cells.max(0)
            for cx, cz in ((x0, z0), (x0, z1), (x1, z0), (x1, z1)):
                by = sorted(inner, key=lambda c: (c[0] - cx) ** 2 + (c[1] - cz) ** 2)[:25]
                any(F.edge[x, z] >= 2 * q and spaced(F, x, z, 6 * q, {"fanal"}) and put_fanal(F, x, z) for x, z in by)
        # 4. trees
        if n >= 250 and i != forum:
            got = 0
            for x, z in inner[::-1]:
                if got < n // 150 and F.edge[x, z] >= 4 * q and spaced(F, x, z, 7 * q, {"plane", "palm", "palm2"}) \
                        and spaced(F, x, z, 3 * q, {"fanal", "fountain"}) and put(F, tree.__name__, tree, x, z):
                    got += 1
        # 5. benches, 3 from the edge, back to the façade
        got = 0
        for x, z in inner[::-1]:
            if got < n // 80 and F.edge[x, z] == 3 * q and spaced(F, x, z, 6 * q, {"bench", "terrace"}) \
                    and put(F, "bench", bench, x, z, to_wall(F, x, z)):
                got += 1
        # 6. café terraces in front of shop plots
        if i == forum or n >= 400:
            got = 0
            for x, z in inner[::-1]:
                pid = st.plots[F.nx[x, z], F.nz[x, z]]
                if got < n // 60 and F.edge[x, z] in (3 * q, 4 * q) and pid and F.m.log["style"].get(int(pid), {}).get("shop") \
                        and spaced(F, x, z, 4 * q, {"terrace", "bench"}):
                    w = to_wall(F, x, z)
                    if put(F, "terrace", terrace, x, z, (w[1], w[0])):
                        got += 1
        # 7. planters against façades
        got = 0
        for x, z in inner[::-1]:
            if got < n // 60 and F.edge[x, z] == 1 and (x, z) not in F.door_sides \
                    and spaced(F, x, z, 8 * q, {"planter"}) and put(F, "planter", planter, x, z):
                got += 1
        # 8. bollards where a street enters
        got = 0
        for x, z in inner:
            if got < n // 40 and (x + z) % (3 * q) == 0 and any(st.street[x + a, z + c] for a, c in N4 if 0 <= x + a < lab.shape[0]
                                        and 0 <= z + c < lab.shape[1]) and put(F, "bollard", bollard, x, z):
                got += 1


def streets(F):
    st = F.st
    q = F.q
    edge1 = [tuple(map(int, c)) for c in np.argwhere(F.net & (F.edge == 1))]
    # 5./7. benches and planters on wide streets, against a façade
    for x, z in edge1:
        if st.street[x, z] and F.wide[x, z] and (x, z) not in F.door_sides:
            if spaced(F, x, z, 20 * q, {"bench"}) and put(F, "bench", bench, x, z, to_wall(F, x, z)):
                continue
            if spaced(F, x, z, 15 * q, {"planter"}):
                put(F, "planter", planter, x, z)
    # 9. litter bins near junctions and along square edges
    for x, z in edge1:
        if (F.near_junction[x, z] or st.square[x, z]) and (x, z) not in F.door_sides \
                and spaced(F, x, z, 15 * q, {"bin"}):
            put(F, "bin", bin_, x, z)
    # 10. recycling containers on wide streets / squares near junctions
    for x, z in edge1:
        if F.wide[x, z] and F.near_junction[x, z] and spaced(F, x, z, CONTAINER_SPACING * q, {"container"}) \
                and not (q > 1 and st.walled[x, z]):         # MSCAI-33: no recycling containers in the old town
            w = to_wall(F, x, z)
            for along in ((w[1], w[0]), (-w[1], -w[0])):
                if put(F, "container", container, x, z, along):
                    break
    # 11. private bins beside shop doors
    for (x, z), (pid, w) in sorted(F.door_sides.items()):
        if 0 <= x < F.net.shape[0] and 0 <= z < F.net.shape[1] and F.net[x, z] \
                and F.m.log["style"].get(pid, {}).get("shop") and F.rng.random() < 0.35:
            put(F, "shopbin", shopbin, x, z)


def plaza(F):
    """v2: the Plaça Reial-style square (landmarks.py): a fountain in the centre, Gaudí lamp posts
    either side of it on the long axis, two rows of palms in railed beds, café terraces along
    the arcades."""
    st = F.st
    if getattr(st, "plaza_rect", None) is None:
        return
    x0, z0, sx, sz = st.plaza_rect
    cx, cz = x0 + sx // 2, z0 + sz // 2
    long_x = sx >= sz
    hu, hv = (sx // 2, sz // 2) if long_x else (sz // 2, sx // 2)

    def at(u, v):
        return (cx + u, cz + v) if long_x else (cx + v, cz + u)
    put(F, "fountain", fountain7, cx, cz)
    if getattr(st, "v2_fix", False):
        return plaza_fixed(F, at, hu, hv, long_x)
    for s in (1, -1):
        put(F, "gaudi", gaudi, *at(7 * s, 0))
    for u in (-10, -5, 5, 10):                         # equal heights and leans, so the crowns 5 apart interleave
        for v in (-5, 5):
            x, z = at(u, v)
            lean = (0, -np.sign(v)) if long_x else (-np.sign(v), 0)
            put(F, "palm_bed", bed, x, z, [(x + a, z + c) for a in (-1, 0, 1) for c in (-1, 0, 1)], "iron_bars", (),
                [(x, z)], tuple(map(int, lean)), 8)
    # café terraces: any open cell, nearest the arcades first, 5 apart, chairs along the long axis
    cells = [(u, v) for u in range(-hu + 3, hu - 2) for v in range(-hv + 3, hv - 2)]
    got = 0
    for u, v in sorted(cells, key=lambda q: (min(hu - abs(q[0]), hv - abs(q[1])), abs(q[0]))):
        x, z = at(u, v)
        if got < 8 and spaced(F, x, z, 5, {"terrace"}) and put(F, "terrace", terrace, x, z, (1, 0) if long_x else (0, 1)):
            got += 1


PALM_CLEAR, PALM_H = 2, 12      # LOG D82: open cells between a crown and the arcade; trunk height


def plaza_fixed(F, at, hu, hv, long_x):
    """plaza() with the D81 fixes: palms in two rows of four at v = +-4 leaning inwards, tall (crowns
    at paving + 13, inner ones 3 lower, well above the arcade roof at paving + 6) and with no palm block within PALM_CLEAR
    cells of the arcade ring (a bare palm where its railed bed does not fit); four Gaudí lamps in a
    cross round the fountain (moved along their axis if blocked); café terraces as before. The arcade carries a lantern in every bay (landmarks.build_arcade)."""
    from landmarks import ARCADE
    st = F.st
    lim_u, lim_v = hu - ARCADE - PALM_CLEAR, hv - ARCADE - PALM_CLEAR       # last cell a palm block may take
    for s in (1, -1):                  # two on the long axis, two on the cross axis: a cross round the fountain
        any(put(F, "gaudi", gaudi, *at(u * s, 0)) for u in (7, 8, 6, 9))
        any(put(F, "gaudi", gaudi, *at(0, v * s)) for v in (6, 7, 5))
    for s in (1, -1):
        for v in (-4, 4):
            for u0 in (8, 4):
                for u in (u0, u0 - 1, u0 + 1):
                    if abs(u) + 3 > lim_u or abs(v) + 2 > lim_v:     # crown arms reach 3 out from the top (v: lean 1 in)
                        continue
                    x, z = at(u * s, v)
                    lean = (0, -int(np.sign(v))) if long_x else (-int(np.sign(v)), 0)
                    h = PALM_H if u0 == 8 else PALM_H - 3       # inner crowns 3 lower, so they pass under the outer ones
                    if put(F, "palm_bed", bed, x, z, [(x + a, z + c) for a in (-1, 0, 1) for c in (-1, 0, 1)], "iron_bars",
                           (), [(x, z)], lean, h, True) or put(F, "palm2", palm2, x, z, lean, h):   # no room for a bed
                        break
    cells = [(u, v) for u in range(-hu + 3, hu - 2) for v in range(-hv + 3, hv - 2)]
    got = 0
    for u, v in sorted(cells, key=lambda q: (min(hu - abs(q[0]), hv - abs(q[1])), abs(q[0]))):
        x, z = at(u, v)
        if got < 8 and spaced(F, x, z, 5, {"terrace"}) and put(F, "terrace", terrace, x, z, (1, 0) if long_x else (0, 1)):
            got += 1


def parks(F):
    """v2: pocket parks (landmarks.py). Cells 4 or more in from the park's edge (3, 2 for small
    parks) are planted: hedged beds with flowers, plane trees 5 apart, a 3-wide cross path through
    large beds; the ring outside the beds stays paved, with benches backing onto the beds and
    fanals beside the beds, 8 apart."""
    from layers import bfs
    from gotic_stats import label
    st = F.st
    park = getattr(st, "park", None)
    if park is None:
        return
    for i in range(1, int(park.max()) + 1):
        own = (park == i) & F.walk
        if not own.any():
            continue
        d, _, _ = bfs(~(park == i))
        for k in (4, 3, 2):
            bedm = own & (d >= k)
            if bedm.sum() >= 4:
                break
        cells = np.argwhere(own)
        c = np.rint(cells.mean(0)).astype(int)
        bc = np.argwhere(bedm)
        if len(bc) and np.ptp(bc[:, 0]) >= 8:
            bedm[c[0] - 1:c[0] + 2, :] = False
        if len(bc) and np.ptp(bc[:, 1]) >= 8:
            bedm[:, c[1] - 1:c[1] + 2] = False
        lab, sizes, _ = label(bedm)
        for j in range(len(sizes)):
            piece = np.argwhere(lab == j + 1)
            hh = F.hs[tuple(piece.T)]
            y = np.bincount(hh.astype(int) - int(hh.min())).argmax() + int(hh.min())
            pc = [tuple(map(int, q)) for q in piece if F.hs[q[0], q[1]] == y]
            if len(pc) < 3:
                continue
            ps = set(pc)
            inner = [q for q in pc if all((q[0] + a, q[1] + b) in ps for a, b in N4)]
            m = np.mean(pc, axis=0)
            trees = []
            for q in sorted(inner, key=lambda q: (q[0] - m[0]) ** 2 + (q[1] - m[1]) ** 2):
                if all((q[0] - t[0]) ** 2 + (q[1] - t[1]) ** 2 >= 25 for t in trees):
                    trees.append(q)
            # a bed that cannot take its trees (a canopy cell not free) is tried with fewer
            for n in range(len(trees), -1, -1):
                if put(F, "park_bed", bed, pc[0][0], pc[0][1], pc, "leaves", trees[:n]):
                    break
        # benches on the paved ring, backs to a bed, and one lamp post near the centre
        got = 0
        ring = [tuple(map(int, q)) for q in np.argwhere(own & F.walk)]
        for x, z in sorted(ring, key=lambda q: (q[0] - c[0]) ** 2 + (q[1] - c[1]) ** 2):
            back = next(((a, b) for a, b in N4 if 0 <= x + a < bedm.shape[0] and 0 <= z + b < bedm.shape[1]
                         and bedm[x + a, z + b] and not F.walk[x + a, z + b]), None)
            if back and got < max(1, len(cells) // 60) and spaced(F, x, z, 6, {"bench"}) and put(F, "bench", bench, x, z, back):
                got += 1
        for x, z in sorted(ring, key=lambda q: (q[0] - c[0]) ** 2 + (q[1] - c[1]) ** 2):
            near_bed = any(0 <= x + a < bedm.shape[0] and 0 <= z + b < bedm.shape[1] and bedm[x + a, z + b] for a, b in N4)
            if (near_bed or not bedm.any()) and spaced(F, x, z, 8, {"fanal"}):
                put_fanal(F, x, z)


def fill(F, target=TARGET, rounds=12, retry=True):
    """12. Add lamps where the light is still below target. Returns the number added."""
    added = 0
    ms = {(x, z): d for x, z, d in mounts(F)}
    W, D = F.net.shape
    for _ in range(rounds):
        feet = feet_light(F.m, F.st, F.hs, F.net)
        dark = [tuple(map(int, c)) for c in np.argwhere(F.walk & (feet < target))]
        if not dark:
            break
        done = np.zeros_like(F.net)
        n0 = added
        for x, z in dark:
            if done[x, z]:
                continue
            ok = False
            if F.st.square[x, z]:            # squares: flush paving lights, grid intersections first
                sq = sorted(((a % 4 > 0 or c % 4 > 0, (a - x) ** 2 + (c - z) ** 2, a, c)
                             for a in range(x - 3, x + 4) for c in range(z - 3, z + 4)
                             if 0 <= a < W and 0 <= c < D and F.st.square[a, c] and (a % 4 == 0 and c % 4 == 0
                                                                                    or abs(a - x) + abs(c - z) <= 2)))
                ok = any(put_paving(F, a, c) for *_, a, c in sq)
            near = sorted(((a - x) ** 2 + (c - z) ** 2, a, c) for a in range(x - 3, x + 4) for c in range(z - 3, z + 4)
                          if (a, c) in ms)
            ok = ok or any(put_lantern(F, a, c, ms[(a, c)]) for _, a, c in near
                           if F.q == 1 or spaced(F, a, c, LANTERN_FILL_M * F.q, {"lantern", "fanal"}))
            if not ok and F.q == 1:          # lanes: a flush paving light on or next to the dark cell (MSCAI-33: not
                #                              at bpm > 1, where lanes get their light from wall lanterns only)
                near = sorted((abs(a - x) + abs(c - z), a, c) for a in range(x - 2, x + 3) for c in range(z - 2, z + 3)
                              if 0 <= a < W and 0 <= c < D and abs(a - x) + abs(c - z) <= 2)
                ok = any(put_paving(F, a, c) for _, a, c in near)
            if not ok and F.q == 1:          # MSCAI-33: no lamp posts in the lanes at bpm > 1
                near = sorted(((a - x) ** 2 + (c - z) ** 2, a, c) for a in range(x - 3, x + 4) for c in range(z - 3, z + 4)
                              if 0 <= a < W and 0 <= c < D and F.walk[a, c])
                ok = any(put_fanal(F, a, c, "post") for _, a, c in near)
            ring = sorted(((a * a + c * c, a, c) for a in range(-2, 3) for c in range(-2, 3) if a or c))
            for _, a, c in ring if not ok and F.q == 1 else ():
                p = (x + a, z + c)
                if not (0 <= p[0] < W and 0 <= p[1] < D) or F.net[p]:
                    continue
                L = F.st.L
                if F.st.L["water"][x, z] and F.m.blocks.get((p[0], int(F.hs[x, z]) + 1, p[1]), ("",))[0] == "cobblestone_wall":
                    ok = put_post(F, p, int(F.hs[x, z]) + 2, 0, "parapet")     # bridge: on the parapet
                elif not (L["water"][p] or F.st.plots[p] or F.st.wall[p] or F.st.tower[p] or F.st.courtyard[p]) \
                        and abs(L["h"][p] - F.hs[x, z]) <= 1:
                    ok = put_post(F, p, int(L["h"][p]) + 1, 2, "verge")         # open ground beside the lane
                if ok:
                    break
            if ok:
                added += 1
                done[max(x - 3, 0):x + 4, max(z - 3, 0):z + 4] = True
        if added == n0:
            break
    if dark and retry:
        # last resort: take away the nearest non-lamp prefab that shades or blocks a cell no lamp can reach
        for x, z in dark:
            near = [(max(abs(a - x), abs(c - z)), i) for i, (k, a, c) in enumerate(F.placed)
                    if k in MOVABLE and max(abs(a - x), abs(c - z)) <= 4]
            if near:
                remove(F, min(near)[1])
        added += fill(F, target, rounds, retry=False)
    return added


MOVABLE = {"container", "bench", "planter", "bin", "shopbin", "bollard", "terrace"}


def remove(F, i):
    """Undo placement i: restore the cells it wrote and free its footprint."""
    cells, foot = F.undo.pop(i)
    for key, prev in cells:
        if prev is None:
            del F.m.blocks[key]
        else:
            F.m.blocks[key] = prev
        F.written.discard(key)
    for c in foot:
        F.walk[c] = True
    F.removed.append(F.placed.pop(i))


def put_post(F, p, y, posts, kind):
    """A glowstone lamp on `posts` fence blocks from height y, on a cell off the walkway."""
    blocks = [(p[0], y + k, p[1], POST if F.v2 else "nether_brick_fence", 0) for k in range(posts)] + \
        [(p[0], y + posts, p[1], *(("lantern", 0) if F.v2 or F.q > 1 else ("glowstone", 0)))]
    if not all(free(F, a, b, c) for a, b, c, _, _ in blocks) or in_portal(F, [p]):
        return False
    F.undo.append(([((a, b, c), F.m.blocks.get((a, b, c))) for a, b, c, _, _ in blocks], []))
    for a, b, c, n, d in blocks:
        F.m.set(a, b, c, n, d)
        F.written.add((a, b, c))
    F.placed.append((kind, *p))
    F.lamps.append(p)
    return True


def furnish(m, st, hs, area, seed, spacing=LANTERN_SPACING, rest=True, do_fill=True):
    """Place everything; returns the context (placed list, written cells, fill count)."""
    F = context(m, st, hs, area, seed)
    lanterns(F, spacing if F.q == 1 else LANTERN_M * F.q)
    if rest:
        if F.v2:
            plaza(F)
            parks(F)
        squares(F)
        streets(F)
        if not F.v2:                   # v2: paving lights only where the fill pass needs them
            paving(F)
    F.filled = fill(F) if do_fill else 0
    return F


# ---------------------------------------------------------------- light model

def light_grid(m, L, y0, y1, extra=None):
    """Block light (Minecraft rules) on x, z, y in [y0, y1): emitters give their level,
    each step to a neighbour costs 1 (3 through water), opaque blocks stop it."""
    W, D = L["h"].shape
    ys = np.arange(y0, y1)[None, None, :]
    cost = np.where(ys <= L["h"][:, :, None], 0, 1).astype(np.int8)
    cost[(ys <= L["h_w"][:, :, None]) & (ys > L["h"][:, :, None]) & L["water"][:, :, None]] = 3
    emit = np.zeros(cost.shape, dtype=np.int8)
    for (x, y, z), (n, _) in m.blocks.items():
        if y0 <= y < y1 and 0 <= x < W and 0 <= z < D:
            cost[x, z, y - y0] = 1 if n in CLEAR else 3 if n == "water" else 0
            emit[x, z, y - y0] = EMIT.get(n, 0)
    lit = emit.copy()
    for _ in range(15):
        p = np.pad(lit, 1)
        nb = np.maximum.reduce([p[2:, 1:-1, 1:-1], p[:-2, 1:-1, 1:-1], p[1:-1, 2:, 1:-1], p[1:-1, :-2, 1:-1],
                                p[1:-1, 1:-1, 2:], p[1:-1, 1:-1, :-2]])
        new = np.maximum(emit, np.where(cost > 0, nb - cost, 0)).astype(np.int8)
        if (new == lit).all():
            break
        lit = new
    return lit


def feet_light(m, st, hs, net):
    """Block light at feet level (paving + 1) on every open cell; nan elsewhere."""
    ok = net & np.isfinite(hs)
    y0 = int(np.nanmin(hs[ok])) - 1
    y1 = int(np.nanmax(hs[ok])) + 12
    lit = light_grid(m, st.L, y0, y1)
    out = np.full(net.shape, np.nan)
    xs, zs = np.nonzero(ok)
    out[xs, zs] = lit[xs, zs, hs[xs, zs].astype(int) + 1 - y0]
    return out


# ---------------------------------------------------------------- checks

def walker_doors(walk, doors):
    """Doors grouped by the connected 2x2-walker area whose squares cover their front cell:
    a set of frozensets. Equal before and after furniture = every door is reachable from
    exactly the same doors as before along a path at least 2 wide."""
    from gotic_stats import label
    q = walk[:-1, :-1] & walk[1:, :-1] & walk[:-1, 1:] & walk[1:, 1:]
    lab, _, _ = label(q)
    groups = {}
    for x, z in doors:
        for a in (x - 1, x):
            for c in (z - 1, z):
                if 0 <= a < lab.shape[0] and 0 <= c < lab.shape[1] and lab[a, c]:
                    groups.setdefault(lab[a, c], set()).add((x, z))
    return {frozenset(g) for g in groups.values()}


def check(m, st, F):
    """Footprints off water and door fronts; the 2x2 walker still reaches the same doors;
    no cell lost its 2-wide clear path. Returns the number of doors reached."""
    foot = F.net & F.walk0 & ~F.walk       # furniture footprints (LOG D82: not cells the bare build already blocks)
    assert not (foot & st.L["water"]).any(), "furniture on water"
    assert not any(foot[f] for f in F.fronts if 0 <= f[0] < foot.shape[0] and 0 <= f[1] < foot.shape[1]), "a door front is blocked"
    before = walker_doors(F.walk0, F.fronts)
    after = walker_doors(F.walk, F.fronts)
    assert before == after, f"{len(before - after)} door groups changed on the 2-wide path network"
    assert (F.walk == walkable(m, F.net, F.hs)).all(), "footprint bookkeeping differs from the model"
    lost = open2(F.walk0) & ~open2(F.walk) & F.walk
    assert not lost.any(), f"{int(lost.sum())} cells lost their 2-wide clear path"
    return sum(map(len, after))


def counts(F):
    from collections import Counter
    return dict(sorted(Counter(k for k, _, _ in F.placed).items()))


def selftest():
    """A lone torch: 14 at the torch, 14 - distance around it, 0 behind a wall."""
    from build import Model
    W = 21
    L = {"h": np.zeros((W, W)), "h_w": np.zeros((W, W)), "water": np.zeros((W, W), dtype=bool)}
    m = Model(L)
    m.set(10, 5, 10, "torch", 5)
    for z in range(W):
        for y in range(1, 15):
            m.set(13, y, z, "stone")
    lit = light_grid(m, L, 1, 15)
    assert lit[10, 10, 4] == 14
    assert lit[10, 10 + 3, 4] == 11 and lit[8, 10, 2] == 10 and lit[12, 10, 4] == 12
    assert lit[13, 10, 4] == 0 and (lit[14:, :, :] == 0).all(), "light passed through the wall"
    w = np.ones((6, 4), dtype=bool)                # a 4-wide lane: an object at the wall keeps a 2-wide path
    w2 = w.copy(); w2[2, 0] = False
    assert not (open2(w) & ~open2(w2) & w2).any()
    w3 = w.copy(); w3[2, 1] = False                # one cell in from the wall leaves a 1-wide gap
    assert (open2(w) & ~open2(w3) & w3).any()
    z = np.ones((8, 3), dtype=bool); z[3, 0] = False      # 3-wide lane, objects zigzag on both sides
    z[4, 2] = False
    assert not (open2(np.ones((8, 3), dtype=bool)) & ~open2(z) & z).any() and walker_parts(z) == 2
    print("gotic_furniture selftest ok")


# ---------------------------------------------------------------- CLI: sweep and light report

def sweep(name, seed):
    from gotic_build import build
    from gotic import plan
    P = plan(name, seed)
    st = P["state"]
    print(f"target: every walkable street/square cell (bridges included) has block light >= {TARGET} at feet level")
    import copy
    base = build(P, seed)
    net = st.street | st.square
    f0 = feet_light(base, st, base.hs, net)
    print(f"bare build (wall torches every {8} bays): {np.mean(f0[net] >= TARGET):.1%} of {int(net.sum())} cells")
    print(f"{int((net & ~walkable(base, net, base.hs)).sum())} open cells have a building block at feet/head height")
    for sp in (12, 9, 8, 7, 6, 5):
        m = copy.copy(base)
        m.blocks = dict(base.blocks)
        F = furnish(m, st, m.hs, np.ones(net.shape, dtype=bool), seed, spacing=sp, do_fill=False)
        f1 = feet_light(m, st, m.hs, net)
        n1 = len(F.lamps)
        lane, sq = F.walk & ~st.square, F.walk & st.square
        added = fill(F)
        f2 = feet_light(m, st, m.hs, net)
        dark = np.argwhere(F.walk & (f2 < TARGET))
        print(f"spacing {sp:2d}: {n1} lamps (lanes {np.mean(f1[lane] >= TARGET):.1%}, squares {np.mean(f1[sq] >= TARGET):.1%} "
              f">= {TARGET}); fill +{added} -> {np.mean(f2[F.walk] >= TARGET):.2%}, total {len(F.lamps)} lamps; "
              f"dark left {len(dark)}: {dark[:6].tolist()} bridge {int(st.L['water'][tuple(dark.T)].sum()) if len(dark) else 0}")


def light_report(bare, furnished):
    import json
    from pathlib import Path
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from gotic import plan
    from gotic_build import street_heights
    HERE = Path(__file__).resolve().parent
    info = json.loads((Path(furnished) / "build.json").read_text())
    P = plan(info["map"], info["seed"])
    st = P["state"]
    hs = street_heights(st)
    net = st.street | st.square
    fig, axs = plt.subplots(1, 2, figsize=(13, 6.2), layout="constrained")
    for ax, b in zip(axs, (bare, furnished)):
        M = np.load(Path(b) / "model.npz")
        m = SimpleNamespace(blocks={tuple(k): (str(M["names"][i]), int(d)) for k, i, d in zip(M["xyz"].tolist(), M["name"], M["data"])})
        f = feet_light(m, st, hs, net)
        walk = walkable(m, net, hs)
        ok = f[walk] >= TARGET
        lamps = sum(1 for n, _ in m.blocks.values() if n in EMIT)
        print(f"{Path(b).name}: {ok.mean():.2%} of {int(walk.sum())} walkable cells >= {TARGET} "
              f"(min {np.nanmin(f[walk]):.0f}, median {np.nanmedian(f[walk]):.0f}); {lamps} light-emitting blocks; "
              f"{int((~ok).sum())} cells below; {int((net & ~walk).sum())} open cells not walkable")
        img = np.where(walk, f, np.nan).T
        ax.imshow(np.where(st.plots > 0, 1, np.where(net & ~walk, 2.2, np.nan)).T, cmap="Greys", vmin=0, vmax=3, origin="lower")
        im = ax.imshow(img, cmap="magma", vmin=0, vmax=15, origin="lower")
        from matplotlib.colors import ListedColormap
        ax.imshow(np.where(walk & (f < TARGET), 1, np.nan).T, cmap=ListedColormap(["#00c8ff"]), origin="lower")
        ax.set_title(f"{'bare' if b == bare else 'furnished'}: {ok.mean():.1%} of {int(walk.sum())} walkable cells ≥ {TARGET}\n"
                     f"cyan: below {TARGET}; dark grey: furniture or building at feet height", fontsize=10)
        ax.set_xticks([]); ax.set_yticks([])
    fig.colorbar(im, ax=axs, shrink=0.8, label="block light at feet level (night)")
    fig.suptitle(f"Seed {info['seed']}: modelled block light on streets and squares (Minecraft 1.12 rules)")
    out = HERE / "images" / f"light_map_s{info['seed']}.png"
    fig.savefig(out, dpi=110)
    print(out.relative_to(HERE))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["--selftest"]:
        selftest()
    elif a[:1] == ["--sweep"]:
        sweep(a[1], int(a[2]))
    elif a[:1] == ["--light"]:
        light_report(a[1], a[2])
    else:
        sys.exit(__doc__)
