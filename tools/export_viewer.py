"""Export a built city for the browser viewer (tools/viewer/index.html).

    python3 tools/export_viewer.py                    # -> tools/viewer/data/barcelona_gotic256_s0.{json,bin.gz}
    python3 tools/export_viewer.py florence hills256 3
    python3 tools/export_viewer.py --all              # every city pack x every map, seed 0, in parallel:
                                                      # data/*, data/index.json and data/thumbs/<city>_<map>.png
    python3 tools/export_viewer.py --bpm2 barcelona m1024_06   # MSCAI-32: one build at 2 blocks per metre;
    python3 tools/export_viewer.py --merge            # its entry (data/entries/) into index.json, labelled "2x"

The city is the one generator/make_city.py builds (the pack's settings). The blocks are written in "story"
order (STAGES): the Roman town (earthworks, streets, wall, houses), then the medieval city over the map,
then the rest, each stage in the order the generator placed its blocks (Model.order). Air and
blocks hidden on all six sides are dropped. The .bin holds, one after another: x, y, z, colour (uint8,
one per block), then per column (row-major, x * D + z) the terrain height, terrain colour, height after the
build's cuts, water level (uint8) and the block index at which the cut happens (uint32, 2**32-1 for none).
The .bin is stored gzipped (.bin.gz); the .json's "bytes" is its uncompressed length.

Format version 2 (MSCAI-27): a palette entry is [colour, opacity, shape], shape an index into "shapes", each a
list of boxes [x0, y0, z0, x1, y1, z1] in sixteenths of a block (shapes[0] the full cube): slabs, stairs, doors,
trapdoors, torches, lanterns, carpets, chains, flowers, and fences, walls, panes and bars as a post with arms
to the neighbours they connect to. The .bin is unchanged; files without "version" draw every block as a cube.

Format version 3 (MSCAI-28, maps larger than 256 x 256): the .bin starts x (uint16, little-endian), z (uint16),
then y and colour (uint8), then the column arrays as before. Heights stay uint8. load() and blocks.js
loadExport() read versions 1-2 (uint8 x, y, z, colour) as well.
"""

import gzip
import json
import os
import sys
import traceback
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "generator"))

OUT = ROOT / "tools" / "viewer" / "data"

# the story told by the viewer, in this order; build() stage names map onto these
STAGES = ["Earthworks (Roman town)", "Roman streets", "Roman wall", "Roman houses", "Medieval streets",
          "Earthworks (medieval city)", "Medieval houses", "Squares, courtyards and church", "Bridges", "Outer wall",
          "Aqueduct", "Street furniture"]
STAGE_OF = {"roman wall": 2, "roman houses": 3, "medieval houses": 6, "street stairs and courtyards": 7,
            "arcade and church": 7, "outer wall": 9, "aqueduct": 10, "furniture": 11}

# colour (hex) and opacity per block name, or per (name, data) where the data value is the colour
COLOURS = {
    "stone": "7d7d7d", "dirt": "866043", "grass": "5f9f35", "planks": "9c7f4e", ("planks", 1): "6b5030",
    ("planks", 5): "3e2912", "hardened_clay": "965d43", "sandstone": "d9cf9a", "stonebrick": "7a7a7a",
    "sandstone_stairs": "d2c690", "stone_brick_stairs": "747474", "stone_slab": "a8a8a8",
    "double_stone_slab": "a3a3a3", "dark_oak_door": "4a3219", "trapdoor": "7a5c34", "brick_block": "965040",
    "brick_stairs": "8f4b3c", "cobblestone_wall": "6e6e6e", "cobblestone": "6e6e6e", "log": "6a5433",
    "leaves": "3f7a26", "dark_oak_stairs": "40301a", "fence": "8f7348", "nether_brick_fence": "2c1519",
    "cauldron": "3a3a3a", "chain": "3a3d45", "polished_blackstone_wall": "36313a", "lightning_rod": "c0703f",
    "red_flower": "c0281f", "yellow_flower": "e8d53a", "mud_bricks": "89684f", "packed_mud": "8e6b50", "tuff": "6c6d67",
    ("stained_hardened_clay", 0): "d2b2a1", ("stained_hardened_clay", 1): "a2541f",
    ("stained_hardened_clay", 4): "ba8523", ("stained_hardened_clay", 8): "876a61",
    "stained_hardened_clay": "a0705a", "wool": "e9ecec", ("wool", 14): "a12722", "carpet": "a12722",
    "torch": "ffd84a", "glowstone": "f7d77a", "sea_lantern": "c9e6dc", "lantern": "ffc24a",
    "glass_pane": ("c4e3ea", 0.35), "stained_glass_pane": ("8fb8c9", 0.45), "stained_glass": ("8fb8c9", 0.45),
    "iron_bars": ("4b4b4b", 0.55), "water": ("2f5fd0", 0.6),
}
FALLBACK = "ff00ff"
# blocks that fill their cell and hide what is behind them (used to drop hidden blocks)
OPAQUE = {"stone", "dirt", "grass", "planks", "hardened_clay", "stained_hardened_clay", "sandstone", "stonebrick",
          "double_stone_slab", "brick_block", "cobblestone", "log", "wool", "glowstone", "sea_lantern",
          "mud_bricks", "packed_mud", "tuff"}


FULL = [0, 0, 0, 16, 16, 16]
STAIR_DIR = {0: (1, 0), 1: (-1, 0), 2: (0, 1), 3: (0, -1)}     # legacy stairs data & 3 -> tall side (x, z)
DOOR_DIR = {0: (1, 0), 1: (0, 1), 2: (-1, 0), 3: (0, -1)}      # legacy door data & 3 -> facing
TRAP_DIR = {0: (0, -1), 1: (0, 1), 2: (-1, 0), 3: (1, 0)}      # legacy trapdoor data & 3 -> facing
TORCH_DIR = {1: (1, 0), 2: (-1, 0), 3: (0, 1), 4: (0, -1)}     # legacy wall torch: pointing away from its wall
SIDES = [(1, 0), (-1, 0), (0, 1), (0, -1)]                      # connection mask bits 1, 2, 4, 8


def side(d, t0, t1, lo=0, hi=16, w0=0, w1=16):
    """The box from t0 to t1 sixteenths in from the side d (x, z) of the cell, y lo..hi, w0..w1 across."""
    dx, dz = d
    a, b = (16 - t1, 16 - t0) if dx + dz > 0 else (t0, t1)
    return [a, lo, w0, b, hi, w1] if dx else [w0, lo, a, w1, hi, b]


def group(name):
    """Blocks drawn as a post with arms: "fence", "wall" or "pane" (panes and iron bars), else None."""
    if name.endswith("fence"):
        return "fence"
    if name.endswith("_wall"):
        return "wall"
    if name.endswith("pane") or name == "iron_bars":
        return "pane"
    return None


def shape(name, data, below=None, mask=0):
    """The boxes (sixteenths) drawn for one block: `below` is the block under it (a door's upper half takes its
    facing from the lower half), `mask` the sides a fence, wall or pane connects to (bits as SIDES)."""
    g = group(name)
    if g:
        arms = [d for i, d in enumerate(SIDES) if mask >> i & 1]
        if g == "fence":
            return [[6, 0, 6, 10, 16, 10]] + [side(d, 0, 6, lo, lo + 3, 7, 9) for d in arms for lo in (6, 12)]
        if g == "wall":
            straight = mask in (3, 12)                  # a straight run has no post (Minecraft 1.16+)
            return ([] if straight else [[4, 0, 4, 12, 16, 12]]) + [side(d, 0, 8 if straight else 4, 0, 14, 5, 11)
                                                                     for d in arms]
        arms = arms or SIDES                            # a lone pane: a cross, as in 1.12
        return [[7, 0, 7, 9, 16, 9]] + [side(d, 0, 7, 0, 16, 7, 9) for d in arms]
    if name.endswith("_slab") and not name.startswith("double_"):
        return [[0, 8, 0, 16, 16, 16] if data & 8 else [0, 0, 0, 16, 8, 16]]
    if name.endswith("_stairs"):
        lo = 8 if data & 4 else 0                       # upside down: the slab half on top
        return [[0, lo, 0, 16, lo + 8, 16], side(STAIR_DIR[data & 3], 0, 8, 8 - lo, 16 - lo)]
    if name.endswith("_door"):
        if data & 8:
            data = below[1] if below and below[0] == name and not below[1] & 8 else 0
        dx, dz = DOOR_DIR[data & 3]
        return [side((-dx, -dz), 0, 3)]                 # closed: against the side opposite its facing
    if name == "trapdoor":
        if data & 4:
            dx, dz = TRAP_DIR[data & 3]
            return [side((-dx, -dz), 0, 3)]
        return [[0, 13, 0, 16, 16, 16] if data & 8 else [0, 0, 0, 16, 3, 16]]
    if name == "torch":
        if data in TORCH_DIR:
            dx, dz = TORCH_DIR[data]
            return [side((-dx, -dz), 1, 3, 3, 13, 7, 9)]
        return [[7, 0, 7, 9, 10, 9]]
    if name == "lantern":
        return [[5, 1, 5, 11, 9, 11] if data & 1 else [5, 0, 5, 11, 7, 11]]
    if name in ("chain", "lightning_rod"):
        return [[7, 0, 7, 9, 16, 9]]
    if name == "carpet":
        return [[0, 0, 0, 16, 1, 16]]
    if name.endswith("_flower"):
        return [[7, 0, 3, 9, 11, 13], [3, 0, 7, 13, 11, 9]]
    return [FULL]


# MSCAI-29: the colour of a block is the mean of its Minecraft texture (generator/block_colours.json) where there is
# one; COLOURS keeps the opacity, and the colour of the blocks the game tints (grass, leaves, water) or that are
# mostly see-through or light sources drawn by hand
HAND = {"grass", "leaves", "water", "glass_pane", "torch"}
TEX = json.loads((ROOT / "generator" / "block_colours.json").read_text())["colours"]


def colour(name, data, texture=True):
    c = COLOURS.get((name, data), COLOURS.get(name, FALLBACK))
    hexc, op = c if isinstance(c, tuple) else (c, 1.0)
    if texture and name not in HAND:
        hexc = TEX.get(f"{name}:{data}", TEX.get(name, hexc))
    return hexc, op


def build_city(city, name, seed, scale="real"):
    """The city make_city.py builds: the pack's plan and build settings (Roman core first, city over the map)."""
    import make_city
    P, m, _ = make_city.make(city, name, seed, scale=scale)
    return P, m


def story(m, st):
    """(stage index, seq) per block key. Paving is split by where it lies: bridges over water, squares,
    Roman streets inside the Roman zone (city.plan's walled mask, else the core rectangle), the rest medieval."""
    W, D = st.plots.shape
    roman = getattr(st, "walled", None)
    if roman is None:
        x0, z0, cw, cd = st.core
        roman = np.zeros((W, D), dtype=bool)
        roman[max(0, x0 - 2):x0 + cw + 2, max(0, z0 - 2):z0 + cd + 2] = True
    out = {}
    for k, (seq, stage) in m.order.items():
        x, z = min(max(k[0], 0), W - 1), min(max(k[2], 0), D - 1)
        if stage in STAGE_OF:
            s = STAGE_OF[stage]
        elif stage == "earthworks":
            s = 0 if roman[x, z] else 5
        elif st.L["water"][x, z]:
            s = 8
        elif st.square[x, z]:
            s = 7
        else:
            s = 1 if roman[x, z] else 4
        out[k] = (s, seq)
    return out


def export(m, st, path):
    L = st.L
    W, D = L["h"].shape
    # MSCAI-32: heights are stored as uint8; a build reaching y 254 or more (bpm 2 landmarks on high ground) is shifted
    # down by y_offset (meta), as little as fits, never so far that the ground goes below 1
    top = max(int(L["h"].max()), max(k[1] for k in m.blocks)) + 2
    off = max(0, top - 256)
    # ponytail: a span over 255 (florence m1024_08: deep valley floors and a tall landmark) clips the lowest ground
    # at y_offset + 1 in the viewer only; a second byte for y would keep it, add if a clipped floor matters
    h = np.maximum(L["h"].astype(int) - off, 1)
    # blocks below y 0 or off the map (a few cellar and earthworks blocks on low maps) cannot be stored as uint8
    keys = sorted((k for k in m.blocks if 0 <= k[0] < W and 0 <= k[2] < D and k[1] >= off),
                  key=story(m, st).__getitem__)
    order = {k: i for i, k in enumerate(keys)}
    # terrain after the build: a column drops to just below the lowest block the build set at or below the ground
    cut_top, cut_idx = h.copy(), np.full((W, D), 2**32 - 1, dtype=np.uint64)
    for k in keys:
        x, y, z = k
        y -= off
        if y <= h[x, z]:
            cut_top[x, z] = min(cut_top[x, z], y - 1)
            cut_idx[x, z] = min(cut_idx[x, z], order[k])
    # occupancy for hiding blocks: opaque blocks plus the ground after the cuts
    Y = max(int(h.max()), max(k[1] for k in keys) - off) + 2
    assert Y <= 256, "heights must fit in uint8"
    solid = np.arange(Y)[None, None, :] <= cut_top[:, :, None]
    for k in keys:
        if m.blocks[k][0] in OPAQUE:
            solid[k[0], k[2], k[1] - off] = True
    pad = np.pad(solid, 1, constant_values=False)
    hidden = pad[2:, 1:-1, 1:-1] & pad[:-2, 1:-1, 1:-1] & pad[1:-1, 2:, 1:-1] & pad[1:-1, :-2, 1:-1] \
        & pad[1:-1, 1:-1, 2:] & pad[1:-1, 1:-1, :-2]
    stages = story(m, st)
    shown = [k for k in keys if m.blocks[k][0] != "air" and not hidden[k[0], k[2], k[1] - off]]
    # the cut indices refer to the shown list: the first shown block at or after the cut
    shown_pos = np.array([order[k] for k in shown])
    cut = np.where(cut_idx < 2**32 - 1, np.searchsorted(shown_pos, cut_idx), 2**32 - 1).astype(np.uint32)
    palette, pidx, shapes, sidx = [], {}, [[FULL]], {repr([FULL]): 0}
    cols = np.empty(len(shown), dtype=np.uint8)
    for i, k in enumerate(shown):
        x, y, z = k
        name, data = m.blocks[k]
        mask = 0
        if group(name):                     # connects to its own kind and to full blocks (and the ground)
            for b, (dx, dz) in enumerate(SIDES):
                nb = m.blocks.get((x + dx, y, z + dz))
                if (nb and group(nb[0]) == group(name)) or pad[x + dx + 1, z + dz + 1, y - off + 1]:
                    mask |= 1 << b
        boxes = shape(name, data, m.blocks.get((x, y - 1, z)), mask)
        if repr(boxes) not in sidx:
            sidx[repr(boxes)] = len(shapes)
            shapes.append(boxes)
        c = (*colour(name, data), sidx[repr(boxes)])
        if c not in pidx:
            pidx[c] = len(palette)
            palette.append(c)
        cols[i] = pidx[c]
    assert len(palette) < 256, f"{len(palette)} colour and shape pairs: more than a uint8 holds"
    xyz = np.array(shown, dtype=np.int64).reshape(-1, 3)
    starts = [int(np.searchsorted([stages[k][0] for k in shown], s)) for s in range(len(STAGES))]
    tcol = np.where(L["water"], 2, np.where(L["tree"], 1, np.where(L["steep"], 3, 0))).astype(np.uint8)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = b"".join(np.ascontiguousarray(a).tobytes() for a in (
        xyz[:, 0].astype("<u2"), xyz[:, 2].astype("<u2"), (xyz[:, 1] - off).astype(np.uint8), cols, h.astype(np.uint8),
        tcol, np.maximum(cut_top, 0).astype(np.uint8), np.maximum(L["h_w"].astype(int) - off, 0).astype(np.uint8), cut))
    path.with_suffix(".bin.gz").write_bytes(gzip.compress(raw, 9, mtime=0))
    meta = {"W": W, "D": D, "n": len(shown), "bytes": len(raw), "version": 3,
            "palette": [list(c) for c in palette], "shapes": shapes,
            "terrain_palette": ["5f9f35", "3f6b2a", "2f5fd0", "8a8a80"],
            "stages": [{"name": s, "start": starts[i]} for i, s in enumerate(STAGES)],
            "core": [int(v) for v in st.core], "blocks_total": len(m.blocks),
            "dropped": len(m.blocks) - len(keys), **({"y_offset": off} if off else {}),
            **({"ground_clipped": int((L["h"].astype(int) - off < 1).sum())} if off >= int(L["h"].min()) else {})}
    path.with_suffix(".json").write_text(json.dumps(meta))
    return meta


def load(path):
    """Read an export back: (meta, dict of arrays), the layout written by export()."""
    path = Path(path)
    meta = json.loads(path.with_suffix(".json").read_text())
    raw = gzip.decompress(path.with_suffix(".bin.gz").read_bytes())
    assert len(raw) == meta["bytes"]
    n, C = meta["n"], meta["W"] * meta["D"]
    a, o = {}, 0
    head = ((("x", n, "<u2"), ("z", n, "<u2"), ("y", n, np.uint8)) if meta.get("version", 1) >= 3 else
            (("x", n, np.uint8), ("y", n, np.uint8), ("z", n, np.uint8)))
    for k, size, dt in (*head, ("c", n, np.uint8), ("h", C, np.uint8), ("tc", C, np.uint8), ("cut", C, np.uint8),
                        ("hw", C, np.uint8), ("cut_at", C, np.uint32)):
        a[k] = np.frombuffer(raw, dt, size, o)
        o += size * np.dtype(dt).itemsize
    return meta, a


def thumbnail(path, out, px=256):
    """Top-down picture of the finished city: the colour of the highest block per column, else the terrain."""
    from PIL import Image
    meta, a = load(path)
    W, D = meta["W"], meta["D"]
    rgb = lambda hexes: np.array([[int(h[i:i + 2], 16) for i in (0, 2, 4)] for h in hexes], dtype=np.uint8)  # noqa: E731
    img = rgb(meta["terrain_palette"])[a["tc"]].reshape(W, D, 3)
    o = np.argsort(a["y"], kind="stable")               # numpy fancy assignment: the last (highest) write wins
    img[a["x"][o], a["z"][o]] = rgb([e[0] for e in meta["palette"]])[a["c"][o]]
    im = Image.fromarray(img.transpose(1, 0, 2)).resize((px, px), Image.NEAREST)   # x across, z down
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    im.save(out, optimize=True)


def maps():
    """Every map under generator/layers/ the export can hold (uint16 x and z: at most 65535 a side)."""
    out, skipped = [], {}
    for d in sorted((ROOT / "generator" / "layers").iterdir()):
        if (d / "meta.json").exists():
            W, D = json.loads((d / "meta.json").read_text())["shape"]
            if max(W, D) > 65535:
                skipped[d.name] = f"{W} x {D} is larger than the export's 65535 x 65535"
            else:
                out.append(d.name)
    return out, skipped


def run(job, out=OUT, scale="real", bpm=None, extra=None):
    """One export for --all: the index.json entry, with "error" when make_city fails on the map.
    bpm (MSCAI-32): blocks per metre (None: the pack's); extra(P, m, summary, entry): more fields for the entry."""
    city, name, seed = job
    e = {"city": city, "map": name, "seed": seed}
    try:
        import make_city
        P, m, summary = make_city.make(city, name, seed, scale=scale, **({"bpm": bpm} if bpm else {}))
        meta = export(m, P["state"], out / f"{city}_{name}_s{seed}.json")
        thumbnail(out / f"{city}_{name}_s{seed}.json", out / "thumbs" / f"{city}_{name}.png")
        e.update(W=meta["W"], D=meta["D"], blocks=meta["n"], blocks_total=meta["blocks_total"],
                 stages=len({s["start"] for s in meta["stages"]} - {meta["n"]}),     # stages with blocks
                 aqueduct=summary["aqueduct"], **({"y_offset": meta["y_offset"]} if "y_offset" in meta else {}))
        if extra:
            extra(P, m, summary, e)
    except Exception as ex:
        e["error"] = f"{type(ex).__name__}: {ex}"
        traceback.print_exc()
    print(f"{city} {name}: {e.get('error') or e['blocks']}", flush=True)
    return e


def export_all(seed=0, workers=None):
    import citypack
    names, skipped = maps()
    jobs = [(c, n, seed) for c in citypack.cities() for n in names]
    for f in [*OUT.glob("*_s*.*"), *OUT.glob("thumbs/*.png")]:   # old exports: a map that now fails leaves nothing
        f.unlink()
    with Pool(workers or min(6, os.cpu_count() or 1)) as pool:
        index = pool.map(run, jobs, chunksize=1)
    index += [{"city": c, "map": n, "seed": seed, "error": why, "skipped": True}
              for c in citypack.cities() for n, why in skipped.items()]
    (OUT / "index.json").write_text(json.dumps(index, indent=0))
    failed = [f"{e['city']}/{e['map']}" for e in index if "error" in e]
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print(f"{len(index) - len(failed)} exports, {size / 1e6:.1f} MB in {OUT}; failed: {', '.join(failed) or 'none'}")


ENTRIES = OUT / "entries"


def one(city, name, bpm=2, seed=0):
    """MSCAI-32: one city at bpm blocks per metre, exported next to the others; its index entry (labelled "2x", with
    the build's time, size, landmarks and wall walk) goes to data/entries/ and merge() adds it to index.json, so
    builds run in parallel never write index.json at once. The other exports are not touched."""
    import resource
    import time
    t = time.time()

    def extra(P, m, summary, e):
        import citypack
        import real_scale
        import space_measures
        from style import build_settings
        S = build_settings({"build": citypack.load(city, scale="real", bpm=bpm)["build"]})
        e.update(bpm=bpm, label=f"{bpm}x", core=summary["core"], plots=summary["plots"],
                 landmarks=summary["landmarks"], walk=real_scale.wall_measures(P, m, S),
                 bridges=len(getattr(P["state"], "bridges", [])), aqueduct_info={
                     k: (m.log.get("aqueduct") or {}).get(k) for k in ("length", "arcade_height_median", "source",
                                                                        "castellum", "fountain", "arcade", "view",
                                                                        "view_box")})
        e["space"] = space_measures.of_plan(P, city, name, bpm)   # MSCAI-36: open space, aqueduct arches
        hstyle, roman = m.log.get("house_style", {}), m.log.get("roman", {})   # MSCAI-33: the town inside the wall
        inside = [k for k, v in hstyle.items() if v in ("old_town", "roman")]
        e["old_town"] = {"plots": len(inside), "roman": len(roman),
                         "roman_share": round(len(roman) / max(1, len(inside)), 2),
                         "domus": sum(v == "domus" for v in roman.values()),
                         "insula": sum(v == "insula" for v in roman.values()),
                         "forum_columns": m.log.get("forum_columns", 0)}
        st = P["state"]                       # places to look at (map cells), for screenshots
        e["poi"] = {"core": list(st.core), "forum": list(st.forum), "gates": [list(g) for g, _ in st.gates],
                    "landmarks": m.log.get("landmarks", []), "squares": getattr(st, "square_rects", []),
                    "bridges": [[list(b["cells"][0]), list(b["cells"][-1]), b["w"]]
                                for b in getattr(st, "bridges", [])],
                    "gate_dirs": [list(d) for _, d in st.gates], **eye_views(st, m, bpm)}
    e = run((city, name, seed), bpm=bpm, extra=extra)
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6
    e.update(seconds=round(time.time() - t), max_rss_gb=round(rss, 1))
    ENTRIES.mkdir(parents=True, exist_ok=True)
    (ENTRIES / f"{city}_{name}_s{seed}.json").write_text(json.dumps(e, indent=0, default=int))
    return e


def eye_views(st, m, q):
    """MSCAI-33: places for screenshots (map cells, world heights): an eye-level camera (1.75 m) along a straight street
    beside Roman houses, one beside medieval houses inside the Roman wall and one in the later town outside it
    ([x, y, z, tx, ty, tz]), and the box of the largest domus."""
    from gotic import groups
    hs = m.hs
    style = m.log.get("house_style", {})
    W, D = st.street.shape
    plots = groups(st.plots)
    kind = np.zeros(st.street.shape, dtype=np.int8)           # 1 Roman, 2 medieval old town, 3 later town
    for pid, cells in plots.items():
        s = style.get(int(pid))
        kind[tuple(cells.T)] = {"roman": 1, "old_town": 2}.get(s, 3 if s else 0)
    fx, fz = st.forum
    out = {}
    run = 40 * q
    near = np.zeros(st.street.shape, dtype=bool)               # the later town: within 150 m of the forum
    near[max(0, int(fx) - 150 * q):int(fx) + 150 * q, max(0, int(fz) - 150 * q):int(fz) + 150 * q] = True
    for k, key, zone in ((1, "roman_street", st.walled), (2, "old_street", st.walled),
                         (3, "later_street", near & ~st.walled)):
        best = None
        for x, z in zip(*np.nonzero(st.street & zone & np.isfinite(hs))):
            for dx, dz in ((1, 0), (0, 1), (-1, 0), (0, -1)):
                ex, ez = x + dx * run, z + dz * run
                if not (0 <= ex < W and 0 <= ez < D) or (x + z) % 3:
                    continue
                line = [(x + dx * i, z + dz * i) for i in range(0, run + 1, 2)]
                if not all(st.street[a, b] for a, b in line):
                    continue
                side = sum(kind[a + dz * j, b + dx * j] == k for a, b in line for j in (-3 * q, 3 * q)
                           if 0 <= a + dz * j < W and 0 <= b + dx * j < D)
                score = side - abs(x - fx) / 200 - abs(z - fz) / 200
                if best is None or score > best[0]:
                    best = (score, x, z, ex, ez)
        if best:
            _, x, z, ex, ez = best
            y = float(hs[x, z])
            out[key] = [int(x), round(y + 1.75 * q, 1), int(z), int(ex), round(y + 1.75 * q, 1), int(ez)]
    roman = m.log.get("roman", {})
    dom = [(-len(plots[p]), p) for p, v in roman.items() if v == "domus" and p in plots]     # the largest domus
    if dom:
        c = plots[min(dom)[1]]
        out["domus"] = [int(c[:, 0].min()), int(c[:, 0].max()) + 1, int(c[:, 1].min()), int(c[:, 1].max()) + 1]
    return out


def merge():
    """MSCAI-32: data/entries/*.json into index.json (an entry replaces the one for the same city, map and seed)."""
    index = json.loads((OUT / "index.json").read_text())
    for f in sorted(ENTRIES.glob("*.json")):
        e = json.loads(f.read_text())
        index = [x for x in index if (x["city"], x["map"], x["seed"]) != (e["city"], e["map"], e["seed"])] + [e]
    (OUT / "index.json").write_text(json.dumps(index, indent=0))
    return index


def main(city="barcelona", name="gotic256", seed=0):
    if city == "--all":
        return export_all()
    if city == "--bpm2":                      # --bpm2 CITY MAP: one build at 2 blocks per metre (MSCAI-32)
        return print(json.dumps(one(name, seed), default=int))
    if city == "--merge":
        return print(len(merge()), "entries in", OUT / "index.json")
    P, m = build_city(city, name, int(seed))
    meta = export(m, P["state"], OUT / f"{city}_{name}_s{seed}.json")
    print(f"{meta['n']} visible blocks of {meta['blocks_total']}; stages "
          + ", ".join(f"{s['name']}@{s['start']}" for s in meta["stages"]))


if __name__ == "__main__":
    main(*sys.argv[1:])
