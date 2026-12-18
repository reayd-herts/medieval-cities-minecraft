"""Block colours from the real Minecraft textures, and photo palettes mapped to blocks (MSCAI-29).

    python3 generator/block_colours.py textures              # -> generator/block_colours.json (needs the jar)
    python3 generator/block_colours.py palette barcelona     # k-means of each style's façade photos -> the pack

textures: the alpha-weighted mean colour (sRGB) of each block's texture in ~/.chunky/resources/minecraft.jar
(Minecraft 1.20.4, see photos.py), for every 1.12.2 (name, data) the generator writes (TEXTURE). Grass, leaves and
water are grey in the jar (tinted by the biome in game) and are left out: the viewer keeps its own colours for
them. The table is committed, so the viewer, the judges and the tests never need the jar.

palette: for each style of a city pack ("styles"), the façade pixels of the photographs named in its
"palette_photos" (sky and shadow masked out: L* < 30, or blue and bright) are clustered by k-means (k = 5)
in CIELAB; each cluster centre is mapped to the nearest wall block by Lab distance among the muted stone,
terracotta and render blocks (WALL_CANDIDATES). Written to styles.<style>.palette with the photo names.
"""

import json
import sys
import zipfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
TABLE = HERE / "block_colours.json"
JAR = Path.home() / ".chunky" / "resources" / "minecraft.jar"
DYES = ["white", "orange", "magenta", "light_blue", "yellow", "lime", "pink", "gray", "light_gray", "cyan", "purple",
        "blue", "brown", "green", "red", "black"]
SLABS = ["smooth_stone", "sandstone", "oak_planks", "cobblestone", "bricks", "stone_bricks", "nether_bricks",
         "quartz_block_side"]
TEXTURE = {
    **{f"stone:{d}": t for d, t in enumerate(["stone", "granite", "polished_granite", "diorite", "polished_diorite",
                                               "andesite", "polished_andesite"])},
    "dirt": "dirt", "planks:0": "oak_planks", "planks:1": "spruce_planks", "planks:5": "dark_oak_planks",
    "hardened_clay": "terracotta", **{f"stained_hardened_clay:{d}": f"{c}_terracotta" for d, c in enumerate(DYES)},
    "sandstone:0": "sandstone", "sandstone:1": "chiseled_sandstone", "sandstone:2": "cut_sandstone",
    **{f"stonebrick:{d}": t for d, t in enumerate(["stone_bricks", "mossy_stone_bricks", "cracked_stone_bricks",
                                                    "chiseled_stone_bricks"])},
    "sandstone_stairs": "sandstone", "stone_brick_stairs": "stone_bricks", "brick_stairs": "bricks",
    "brick_block": "bricks", **{f"stone_slab:{d}": t for d, t in enumerate(SLABS)},
    **{f"stone_slab:{d + 8}": t for d, t in enumerate(SLABS)}, "double_stone_slab": "smooth_stone",
    "dark_oak_door": "dark_oak_door_bottom", "trapdoor": "oak_trapdoor", "iron_bars": "iron_bars",
    "cobblestone_wall": "cobblestone", "cobblestone": "cobblestone", "log": "oak_log", "dark_oak_stairs": "dark_oak_planks",
    "fence": "oak_planks", "nether_brick_fence": "nether_bricks", **{f"wool:{d}": f"{c}_wool" for d, c in enumerate(DYES)},
    "carpet": "red_wool", "glowstone": "glowstone", "sea_lantern": "sea_lantern", "cauldron": "cauldron_side",
    "chain": "chain", "polished_blackstone_wall": "polished_blackstone", "lightning_rod": "lightning_rod",
    "red_flower": "poppy", "yellow_flower": "dandelion", "lantern": "lantern",
    "mud_bricks": "mud_bricks", "packed_mud": "packed_mud", "tuff": "tuff",      # MSCAI-32: old-town ashlar mix
    **{f"stained_glass:{d}": f"{c}_stained_glass" for d, c in enumerate(DYES)},
    **{f"stained_glass_pane:{d}": f"{c}_stained_glass" for d, c in enumerate(DYES)},
}
# wall blocks a photo colour may map to: stone, terracotta and render-like blocks, no bright dyes or wood
WALL_CANDIDATES = ["stone:0", "stone:1", "stone:3", "stone:5", "stone:6", "sandstone:0", "sandstone:2", "stonebrick:0",
                   "stonebrick:2", "hardened_clay", "brick_block",
                   *[f"stained_hardened_clay:{d}" for d in (0, 1, 4, 7, 8, 9, 12, 13, 14)]]


def textures(jar=JAR, out=TABLE):
    from PIL import Image
    z = zipfile.ZipFile(jar)
    table = {}
    for key, tex in TEXTURE.items():
        im = np.asarray(Image.open(z.open(f"assets/minecraft/textures/block/{tex}.png")).convert("RGBA"),
                        dtype=float)[:16]                          # animated textures: the first frame
        a = im[..., 3:] / 255
        rgb = (im[..., :3] * a).sum((0, 1)) / max(a.sum(), 1e-9)
        table[key] = "".join(f"{int(round(v)):02x}" for v in rgb)
    out.write_text(json.dumps({"source": f"alpha-weighted mean of the {jar.name} (1.20.4) textures", "colours": table},
                              indent=1))
    return table


def load():
    """{"name:data" or "name": "rrggbb"} from the committed table."""
    return json.loads(TABLE.read_text())["colours"]


def hex_of(name, data, table=None):
    t = table if table is not None else _TABLE()
    return t.get(f"{name}:{data}", t.get(name))


_cache = {}


def _TABLE():
    if "t" not in _cache:
        _cache["t"] = load()
    return _cache["t"]


def to_lab(rgb):
    """sRGB (0-255, (..., 3)) to CIELAB (D65)."""
    c = np.asarray(rgb, dtype=float) / 255
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    xyz = c @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]])
    xyz /= np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def lab_of(name, data):
    h = hex_of(name, data)
    return None if h is None else to_lab([int(h[i:i + 2], 16) for i in (0, 2, 4)])


def facade_pixels(path, px=200):
    """Lab of the pixels of one photograph that can be façade: not sky (bright and blue), not deep shadow."""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    im.thumbnail((px, px))
    lab = to_lab(np.asarray(im).reshape(-1, 3))
    keep = (lab[:, 0] >= 30) & ~((lab[:, 2] < -8) & (lab[:, 0] > 55)) & (lab[:, 0] < 97)
    return lab[keep]


def kmeans(X, k=5, seed=29, iters=50):
    rng = np.random.default_rng(seed)
    C = X[rng.choice(len(X), k, replace=False)]
    for _ in range(iters):
        lab = ((X[:, None] - C[None]) ** 2).sum(-1).argmin(1)
        C = np.array([X[lab == i].mean(0) if (lab == i).any() else C[i] for i in range(k)])
    lab = ((X[:, None] - C[None]) ** 2).sum(-1).argmin(1)
    return C, np.bincount(lab, minlength=k) / len(X)


def nearest_block(lab, candidates=WALL_CANDIDATES):
    labs = {c: to_lab([int(hex_of(*c.split(":"))[i:i + 2], 16) for i in (0, 2, 4)]) if ":" in c
            else to_lab([int(hex_of(c, 0)[i:i + 2], 16) for i in (0, 2, 4)]) for c in candidates}
    best = min(labs, key=lambda c: float(((labs[c] - lab) ** 2).sum()))
    return best, float(np.sqrt(((labs[best] - lab) ** 2).sum()))


def palette(paths, k=5):
    X = np.concatenate([facade_pixels(p) for p in paths])
    C, share = kmeans(X, k)
    out = []
    for c, s in sorted(zip(C, share), key=lambda t: -t[1]):
        blk, dist = nearest_block(c)
        name, _, data = blk.partition(":")
        out.append({"lab": [round(float(v), 1) for v in c], "share": round(float(s), 3),
                    "block": [name, int(data or 0)], "lab_distance": round(dist, 1)})
    return out


def pack_palettes(city):
    import citypack
    path = citypack.ROOT / city / "city.json"
    C = json.loads(path.read_text(encoding="utf-8"))
    folder = citypack.photo_root() / C["photos"]
    for name, sty in (C.get("styles") or {}).items():
        files = sty.get("palette_photos") if isinstance(sty, dict) else None
        if not files:
            continue
        cols = palette([folder / f for f in files])
        sty["palette"] = {"source": f"k-means (k = 5) in CIELAB of the façade pixels of {len(files)} photographs "
                                    "(generator/block_colours.py); block = nearest wall block by texture-average Lab",
                          "colours": cols}
        print(city, name, [(c["block"], c["share"], c["lab_distance"]) for c in cols])
    path.write_text(json.dumps(C, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:2] == ["textures"]:
        print(len(textures()), "colours ->", TABLE)
    elif sys.argv[1:2] == ["palette"]:
        pack_palettes(sys.argv[2])
    else:
        sys.exit(__doc__)
