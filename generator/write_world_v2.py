"""Write block models into a Minecraft Java 1.20 world (LOG D74).

Run with the Unit 3 venv (Amulet 1.9.19, PyMCTranslate up to Java 1.20.0):

  ../../Unit3/minecraft/venv/bin/python write_world_v2.py worlds/gotic_city_s14_v2 builds/gotic256_s14_v2
  ... write_world_v2.py worlds/city_<map>_<profile>_s0_v2 builds/city_<...>_v2 --window 8
      # --window M: convert only the chunks of the build box plus M chunks round it (GDMC worlds: 1.16-1.20)

As write_world.py, but the 1.12.2 source world is converted to Java 1.20 first (every
chunk read through Amulet's universal format and written into a new 1.20 world), so
that 1.14+ blocks (lantern, chain, ...) can be placed. Model blocks with a legacy name
are written as 1.12.2 (name, data) and translated by PyMCTranslate, exactly as before;
names in MODERN are written as 1.20 block states. The source world is copied to a
temporary folder first and never opened for writing. After saving, the world is reopened
and every distinct block type is read back: legacy ones through the 1.12.2 translator,
modern ones as 1.20 states.
"""

import json
import shutil
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

import amulet  # noqa: E402
from amulet.api.block import Block  # noqa: E402
from amulet.api.level import World  # noqa: E402
from amulet.api.selection import SelectionBox, SelectionGroup  # noqa: E402
from amulet.level.formats.anvil_world import AnvilFormat  # noqa: E402
from amulet_nbt import TAG_Int, TAG_String  # noqa: E402

DIM = "minecraft:overworld"
OLD, NEW = ("java", (1, 12, 2)), ("java", (1, 20, 0))
TREE = {"log", "log2", "leaves", "leaves2", "vine"}
AXIS = ("y", "x", "z")
# model name -> (1.20 block, properties from the data value); every name here is also in gotic_build.PALETTE
MODERN = {
    "lantern": lambda d: ("lantern", {"hanging": "true" if d else "false", "waterlogged": "false"}),
    "chain": lambda d: ("chain", {"axis": AXIS[d], "waterlogged": "false"}),
    "lightning_rod": lambda d: ("lightning_rod", {"facing": "up", "powered": "false", "waterlogged": "false"}),
    "polished_blackstone": lambda d: ("polished_blackstone", {}),
    **{n: (lambda n: lambda d: (n, {}))(n) for n in ("mud_bricks", "packed_mud", "tuff")},   # MSCAI-32
}
# In 1.13+ the connections of panes, fences and walls are stored in the block state (PyMCTranslate
# sets every side to connected), and Chunky draws what is stored; so they are written as 1.20
# states with the sides computed from the model's neighbours, as the game would.
COLOURS = ("white", "orange", "magenta", "light_blue", "yellow", "lime", "pink", "gray", "light_gray", "cyan",
           "purple", "blue", "brown", "green", "red", "black")
PANE = {"glass_pane": lambda d: "glass_pane", "iron_bars": lambda d: "iron_bars",
        "stained_glass_pane": lambda d: COLOURS[d] + "_stained_glass_pane"}
FENCE = {"fence": lambda d: "oak_fence", "nether_brick_fence": lambda d: "nether_brick_fence"}
WALL = {"cobblestone_wall": lambda d: ("cobblestone_wall", "mossy_cobblestone_wall")[d],
        "polished_blackstone_wall": lambda d: "polished_blackstone_wall"}
FULL = {"stone", "dirt", "grass", "planks", "hardened_clay", "stained_hardened_clay", "sandstone", "stonebrick",
        "double_stone_slab", "brick_block", "glowstone", "sea_lantern", "log", "wool", "leaves", "stained_glass",
        "polished_blackstone", "cobblestone", "quartz_block", "red_sandstone", "chiseled_stone", "mud_bricks", "packed_mud",
        "tuff"}
SIDES = (("north", (0, 0, -1)), ("south", (0, 0, 1)), ("west", (-1, 0, 0)), ("east", (1, 0, 0)))


def connected(name, data, pos, model):
    """1.20 block and properties of a pane, fence or wall at `pos`, from its neighbours in the model."""
    def nb(o):
        return model.get((pos[0] + o[0], pos[1] + o[1], pos[2] + o[2]), ("air", 0))[0]
    if name in PANE:
        props = {s: str(nb(o) in PANE or nb(o) in WALL or nb(o) in FULL).lower() for s, o in SIDES}
        return PANE[name](data), {**props, "waterlogged": "false"}
    if name in FENCE:
        props = {s: str(nb(o) == name or nb(o) in FULL).lower() for s, o in SIDES}
        return FENCE[name](data), {**props, "waterlogged": "false"}
    con = {s: nb(o) in WALL or nb(o) in PANE or nb(o) in FULL for s, o in SIDES}
    straight = (con["north"] and con["south"] and not con["east"] and not con["west"]) or \
               (con["east"] and con["west"] and not con["north"] and not con["south"])
    props = {s: "low" if c else "none" for s, c in con.items()}
    return WALL[name](data), {**props, "up": str(not straight or nb((0, 1, 0)) != "air").lower(), "waterlogged": "false"}


def convert(src, out, window=None):
    """A new Java 1.20 world at `out` holding every chunk of the world `src` (1.12.2 or newer), or only
    the chunks in `window` = (cx0, cz0, cx1, cz1), inclusive (the GDMC worlds hold 10,000+ chunks)."""
    wr = AnvilFormat(str(out))
    wr.create_and_open("java", NEW[1], SelectionGroup([SelectionBox((-30_000_000, -64, -30_000_000),
                                                                     (30_000_000, 320, 30_000_000))]), overwrite=False)
    wr.close()
    s, d = amulet.load_level(str(src)), World(str(out), AnvilFormat(str(out)))
    try:
        coords = sorted(s.all_chunk_coords(DIM))
        if window:
            coords = [(cx, cz) for cx, cz in coords if window[0] <= cx <= window[2] and window[1] <= cz <= window[3]]
        for cx, cz in coords:
            d.put_chunk(s.get_chunk(cx, cz, DIM), DIM)
        d.save()
    finally:
        d.close()
        s.close()
    print(f"converted {len(coords)} chunks to Java {'.'.join(map(str, NEW[1]))}")


def block(name, data, cache, pos=None, model=None):
    if name in PANE or name in FENCE or name in WALL:
        base, props = connected(name, data, pos, model)
        return NEW, Block("minecraft", base, {k: TAG_String(v) for k, v in props.items()})
    key = (name, data)
    if key not in cache:
        if name in MODERN:
            base, props = MODERN[name](data)
            cache[key] = (NEW, Block("minecraft", base, {k: TAG_String(v) for k, v in props.items()}))
        else:
            cache[key] = (OLD, Block("minecraft", name, {"block_data": TAG_Int(data)}))
    return cache[key]


def main(out, builds, margin=None):
    out = Path(out)
    if out.exists():
        sys.exit(f"{out} exists; choose a new folder")
    infos = [json.loads((Path(b) / "build.json").read_text()) for b in builds]
    worlds = {json.loads((HERE / "layers" / i["map"] / "meta.json").read_text())["world"] for i in infos}
    assert len(worlds) == 1, f"builds come from different worlds: {worlds}"
    w = Path(worlds.pop())
    tmp = out.with_name(out.name + "_src112")
    shutil.copytree(w if w.is_absolute() else ROOT / w, tmp)
    try:
        win = None
        if margin is not None:          # --window M: only the chunks of the build boxes plus M chunks round them
            bx = [i["box"] for i in infos]
            win = (min(b["x0"] for b in bx) // 16 - margin, min(b["z0"] for b in bx) // 16 - margin,
                   max(b["x1"] for b in bx) // 16 + margin, max(b["z1"] for b in bx) // 16 + margin)
        convert(tmp, out, win)
    finally:
        shutil.rmtree(tmp)

    level = amulet.load_level(str(out))
    assert level.level_wrapper.version >= 3462, level.level_wrapper.version      # data version of Java 1.20.0 in PyMCTranslate
    cache, written, joined = {}, {}, []
    try:
        for b, info in zip(builds, infos):
            M = np.load(Path(b) / "model.npz")
            x0, z0 = info["box"]["x0"], info["box"]["z0"]
            names = [str(n) for n in M["names"]]
            removed = 0
            for lx, lz in zip(*np.nonzero(M["deforest"])):
                g = int(M["surf"][lx, lz])
                for y in range(g + 1, g + 32):
                    blk, _ = level.get_version_block(x0 + lx, y, z0 + lz, DIM, OLD)
                    if blk.base_name in TREE:
                        level.set_version_block(x0 + lx, y, z0 + lz, DIM, *block("air", 0, cache))
                        removed += 1
            model = {(int(x), int(y), int(z)): (names[i], int(d)) for (x, y, z), i, d in zip(M["xyz"], M["name"], M["data"])}
            for p, (n, d) in model.items():
                v, blk = block(n, d, cache, p, model)
                level.set_version_block(x0 + p[0], p[1], z0 + p[2], DIM, v, blk)
                if v == NEW and n not in MODERN:
                    joined.append(((x0 + p[0], p[1], z0 + p[2]), blk))      # every pane, fence and wall is read back
                written.setdefault((n, d), ((x0 + p[0], p[1], z0 + p[2]), v, blk))
            print(f"{b}: {len(M['name'])} blocks, {removed} tree blocks removed")
        level.save()
    finally:
        level.close()

    level = amulet.load_level(str(out))
    bad, bad_joined = [], 0
    try:
        for (name, data), ((x, y, z), version, want) in sorted(written.items()):
            blk, _ = level.get_version_block(x, y, z, DIM, version)
            if not same(blk, want, version, name, data):
                bad.append(((name, data), blk.blockstate))
        for (x, y, z), want in joined:
            bad_joined += not same(level.get_version_block(x, y, z, DIM, NEW)[0], want, NEW)
    finally:
        level.close()
    print(f"read-back: {len(written) - len(bad)}/{len(written)} block types stored as written "
          f"({sum(1 for n, _ in written if n in MODERN)} of them 1.20-only); "
          f"{len(joined) - bad_joined}/{len(joined)} panes, fences and walls with their sides as computed")
    for want, got in bad:
        print(f"  MISMATCH wrote {want}, read {got}")
    return not bad and not bad_joined


def same(blk, want, version, name=None, data=None):
    if version == OLD:
        return (blk.base_name, int(blk.properties.get("block_data", TAG_Int(0)).py_int)) == (name, data)
    return blk.base_name == want.base_name and all(
        str(blk.properties.get(k, TAG_String("?")).py_str) == v.py_str for k, v in want.properties.items() if k != "waterlogged")   # Amulet keeps waterlogging apart


if __name__ == "__main__":
    a = sys.argv[1:]
    m = None
    if "--window" in a:
        i = a.index("--window")
        m = int(a[i + 1])
        del a[i:i + 2]
    ok = main(a[0], a[1:], m)
    sys.exit(0 if ok else 1)
