"""Texture atlas for the viewer, the rating page's 3D view and the card pictures (MSCAI-30).

    python3 tools/texture_atlas.py          # -> tools/viewer/textures/atlas.png and atlas.json (needs the jar)

Reads the 16 x 16 block textures from your own Minecraft jar (~/.chunky/resources/minecraft.jar, 1.20.4, the one
generator/photos.py uses) for every block the generator places (generator/block_colours.TEXTURE plus the blocks the
viewer colours by hand). Minecraft's textures are Mojang's copyright: the atlas is made locally and is git-ignored
(tools/viewer/textures/), never committed; without it the viewer draws flat colours.

Per block: a top, side and bottom tile (logs, grass, sandstone, smooth stone slabs, quartz, cauldrons) and, for
doors, the upper half's side. Grass top, leaves and water are grey in the jar and are tinted here (plains biome).
Tiles are baked for the shader: opaque blocks get full alpha (holes filled with the mean colour), cut-out blocks
(leaves, bars, torches, flowers, trapdoors) alpha 0 or 255, glass and water keep their alpha with a floor so
panes stay visible. Lantern, chain, lightning rod: one flat mean-colour tile (their models do not map onto a box).

atlas.json: {"tile": 16, "cols": C, "tiles": [names], "blocks": {"name:data": [top, side, bottom, upper]},
"by_colour": {hex: [top, side, bottom, upper]}, "names": {hex: "name:data"},
"terrain": [[top, side, bottom, side below] per terrain colour], "water": tile}. Exports name no blocks, only
the colour export_viewer.colour gives (old and current tables), so the browser finds a block's tiles by that
colour; door halves share a colour and are told apart by the block below.
"""

import json
import sys
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "generator"))

from block_colours import JAR, TEXTURE  # noqa: E402
from export_viewer import COLOURS, HAND, colour  # noqa: E402

OUT = ROOT / "tools" / "viewer" / "textures"
GRASS, FOLIAGE, WATER, TREES = (145, 189, 89), (72, 181, 24), (63, 118, 228), (110, 150, 70)
CUTOUT = {"leaves", "iron_bars", "torch", "red_flower", "yellow_flower", "trapdoor"}
GLASS = {"glass_pane", "stained_glass", "stained_glass_pane", "water"}
FLAT = {"lantern", "chain", "lightning_rod"}
# (top, side, bottom[, upper side]) where they differ; a texture "name*tint" is multiplied by the tint
FACES = {
    "log": ("oak_log_top", "oak_log", "oak_log_top"),
    "grass": ("grass_block_top*grass", "grass_block_side", "dirt"),
    "leaves": ("oak_leaves*foliage",) * 3, "water": ("water_still*water",) * 3, "glass_pane": ("glass",) * 3,
    "torch": ("torch",) * 3, "cauldron": ("cauldron_top", "cauldron_side", "cauldron_bottom"),
    "dark_oak_door": ("dark_oak_door_bottom",) * 3 + ("dark_oak_door_top",),
    "double_stone_slab": ("smooth_stone",) * 3,
    **{k: ("sandstone_top", "sandstone", "sandstone_bottom") for k in
       ("sandstone:0", "sandstone_stairs", "stone_slab:1", "stone_slab:9")},
    "sandstone:1": ("sandstone_top", "chiseled_sandstone", "sandstone_top"),
    "sandstone:2": ("sandstone_top", "cut_sandstone", "sandstone_top"),
    **{k: ("smooth_stone", "smooth_stone_slab_side", "smooth_stone") for k in ("stone_slab:0", "stone_slab:8")},
    **{k: ("quartz_block_top", "quartz_block_side", "quartz_block_top") for k in ("stone_slab:7", "stone_slab:15")},
}
TINTS = {"grass": GRASS, "foliage": FOLIAGE, "water": WATER, "trees": TREES}
TERRAIN = [("grass_block_top*grass", "grass_block_side", "dirt", "dirt"),      # terrain_palette order: grass,
           ("grass_block_top*trees", "grass_block_side", "dirt", "dirt"),      # trees, river bed, steep rock
           ("gravel",) * 4, ("stone",) * 4]


def keys():
    """(name, data) of every block with a colour: block_colours.TEXTURE, the hand-coloured blocks, COLOURS."""
    out = {}
    for k in [*TEXTURE, *HAND, *(k if isinstance(k, str) else f"{k[0]}:{k[1]}" for k in COLOURS)]:
        name, _, d = k.partition(":")
        out[(name, int(d or 0))] = k
    return out


def faces(name, data, key):
    f = FACES.get(f"{name}:{data}") or FACES.get(name)
    if not f:
        t = TEXTURE.get(key) or TEXTURE.get(f"{name}:{data}") or TEXTURE.get(name)
        if t is None:
            return None
        f = (t,) * 3
    return tuple(f) + (f[1],) * (4 - len(f))


def tile(z, spec, mode):
    """One baked 16 x 16 RGBA tile (uint8)."""
    tex, _, tint = spec.partition("*")
    a = np.asarray(Image.open(z.open(f"assets/minecraft/textures/block/{tex}.png")).convert("RGBA"),
                   dtype=float)[:16]                                       # animated: the first frame
    if tint:
        a[..., :3] *= np.array(TINTS[tint]) / 255
    w = a[..., 3:] / 255
    mean = (a[..., :3] * w).sum((0, 1)) / max(w.sum(), 1e-9)
    if mode == "flat":
        a[..., :3], a[..., 3] = mean, 255
    elif mode == "cutout":
        a[..., 3] = np.where(a[..., 3] >= 128, 255, 0)
    elif mode == "glass":                                                  # clear pixels: a pale tint, 30 %
        clear = a[..., 3] < 77
        a[clear] = (196, 227, 234, 77)
    else:
        a[..., :3] = np.where(a[..., 3:] < 128, mean, a[..., :3])
        a[..., 3] = 255
    return a.round().clip(0, 255).astype(np.uint8)


def mode_of(name):
    return ("cutout" if name in CUTOUT else "glass" if name in GLASS else "flat" if name in FLAT else "opaque")


def build(jar=JAR, out=OUT):
    z = zipfile.ZipFile(jar)
    tiles, index = [], {}

    def tid(spec, mode):
        if (spec, mode) not in index:
            index[(spec, mode)] = len(tiles)
            tiles.append((spec, mode, tile(z, spec, mode)))
        return index[(spec, mode)]

    blocks, by_colour, names, clash = {}, {}, {}, []
    for (name, data), key in sorted(keys().items()):
        f = faces(name, data, key)
        if f is None:
            print("no texture:", key)
            continue
        t = [tid(s, mode_of(name)) for s in f]
        blocks[f"{name}:{data}"] = t
        for tex in (True, False):                       # current (texture means) and older (hand) colours
            h = colour(name, data, texture=tex)[0]
            if h in by_colour and by_colour[h] != t:
                if tex:
                    clash.append((h, f"{name}:{data}"))
                continue
            by_colour[h] = t
            names[h] = f"{name}:{data}"
    terrain = [[tid(s, "opaque") for s in f] for f in TERRAIN]
    water = blocks["water:0"][1]
    cols = 16
    rows = -(-len(tiles) // cols)
    img = np.zeros((rows * 16, cols * 16, 4), dtype=np.uint8)
    for i, (_, _, a) in enumerate(tiles):
        img[i // cols * 16:(i // cols + 1) * 16, i % cols * 16:(i % cols + 1) * 16] = a
    out.mkdir(parents=True, exist_ok=True)
    Image.fromarray(img).save(out / "atlas.png")
    (out / "atlas.json").write_text(json.dumps({
        "source": f"{jar.name}, made by tools/texture_atlas.py; Mojang's textures: do not commit",
        "tile": 16, "cols": cols, "tiles": [f"{s} ({m})" for s, m, _ in tiles], "blocks": blocks,
        "by_colour": by_colour, "names": names, "terrain": terrain, "water": water}))
    return blocks, by_colour, clash


def check(by_colour):
    """Palette colours of the committed exports that the atlas does not resolve (drawn flat)."""
    seen = set()
    for f in [*(ROOT / "tools/viewer/data").glob("*.json"), *(ROOT / "tools/viewer/rate").glob("*/*.json")]:
        meta = json.loads(f.read_text())
        if isinstance(meta, dict):
            seen |= {p[0] for p in meta.get("palette", [])}
    return sorted(seen - set(by_colour))


if __name__ == "__main__":
    blocks, by_colour, clash = build()
    print(f"{len(blocks)} blocks, {len(by_colour)} colours -> {OUT / 'atlas.png'}")
    print("colours shared by blocks with different textures (first kept):", clash or "none")
    print("export colours without a texture (drawn flat):", check(by_colour) or "none")
