"""Export a built city for the browser viewer (tools/viewer/index.html).

    python3 tools/export_viewer.py                    # -> tools/viewer/data/barcelona_gotic256_s0.{json,bin.gz}
    python3 tools/export_viewer.py florence hills256 3
    python3 tools/export_viewer.py --all              # every city pack x every map, seed 0, in parallel:
                                                      # data/*, data/index.json and data/thumbs/<city>_<map>.png

The city is the one generator/make_city.py builds (the pack's settings). The blocks are written in "story"
order (STAGES): the Roman town (earthworks, streets, wall, houses), then the medieval city over the map,
then the rest, each stage in the order the generator placed its blocks (Model.order). Air and
blocks hidden on all six sides are dropped. The .bin holds, one after another: x, y, z, colour (uint8,
one per block), then per column (row-major, x * D + z) the terrain height, terrain colour, height after the
build's cuts, water level (uint8) and the block index at which the cut happens (uint32, 2**32-1 for none).
The .bin is stored gzipped (.bin.gz); the .json's "bytes" is its uncompressed length.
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
    "red_flower": "c0281f", "yellow_flower": "e8d53a",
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
          "double_stone_slab", "brick_block", "cobblestone", "log", "wool", "glowstone", "sea_lantern"}


def colour(name, data):
    c = COLOURS.get((name, data), COLOURS.get(name, FALLBACK))
    return c if isinstance(c, tuple) else (c, 1.0)


def build_city(city, name, seed):
    """The city make_city.py builds: the pack's plan and build settings (Roman core first, city over the map)."""
    import make_city
    P, m, _ = make_city.make(city, name, seed)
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
    h = L["h"].astype(int)
    # blocks below y 0 or off the map (a few cellar and earthworks blocks on low maps) cannot be stored as uint8
    keys = sorted((k for k in m.blocks if 0 <= k[0] < W and 0 <= k[2] < D and k[1] >= 0),
                  key=story(m, st).__getitem__)
    order = {k: i for i, k in enumerate(keys)}
    # terrain after the build: a column drops to just below the lowest block the build set at or below the ground
    cut_top, cut_idx = h.copy(), np.full((W, D), 2**32 - 1, dtype=np.uint64)
    for k in keys:
        x, y, z = k
        if y <= h[x, z]:
            cut_top[x, z] = min(cut_top[x, z], y - 1)
            cut_idx[x, z] = min(cut_idx[x, z], order[k])
    # occupancy for hiding blocks: opaque blocks plus the ground after the cuts
    Y = max(int(h.max()), max(k[1] for k in keys)) + 2
    assert Y <= 256, "heights must fit in uint8"
    solid = np.arange(Y)[None, None, :] <= cut_top[:, :, None]
    for k in keys:
        if m.blocks[k][0] in OPAQUE:
            solid[k[0], k[2], k[1]] = True
    pad = np.pad(solid, 1, constant_values=False)
    hidden = pad[2:, 1:-1, 1:-1] & pad[:-2, 1:-1, 1:-1] & pad[1:-1, 2:, 1:-1] & pad[1:-1, :-2, 1:-1] \
        & pad[1:-1, 1:-1, 2:] & pad[1:-1, 1:-1, :-2]
    stages = story(m, st)
    shown = [k for k in keys if m.blocks[k][0] != "air" and not hidden[k[0], k[2], k[1]]]
    # the cut indices refer to the shown list: the first shown block at or after the cut
    shown_pos = np.array([order[k] for k in shown])
    cut = np.where(cut_idx < 2**32 - 1, np.searchsorted(shown_pos, cut_idx), 2**32 - 1).astype(np.uint32)
    palette, pidx = [], {}
    cols = np.empty(len(shown), dtype=np.uint8)
    for i, k in enumerate(shown):
        c = colour(*m.blocks[k])
        if c not in pidx:
            pidx[c] = len(palette)
            palette.append(c)
        cols[i] = pidx[c]
    assert len(palette) < 256
    xyz = np.array(shown, dtype=np.uint8).reshape(-1, 3)
    starts = [int(np.searchsorted([stages[k][0] for k in shown], s)) for s in range(len(STAGES))]
    tcol = np.where(L["water"], 2, np.where(L["tree"], 1, np.where(L["steep"], 3, 0))).astype(np.uint8)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = b"".join(np.ascontiguousarray(a).tobytes() for a in (
        xyz[:, 0], xyz[:, 1], xyz[:, 2], cols, h.astype(np.uint8), tcol,
        np.maximum(cut_top, 0).astype(np.uint8), L["h_w"].astype(np.uint8), cut))
    path.with_suffix(".bin.gz").write_bytes(gzip.compress(raw, 9, mtime=0))
    meta = {"W": W, "D": D, "n": len(shown), "bytes": len(raw), "palette": [[c, a] for c, a in palette],
            "terrain_palette": ["5f9f35", "3f6b2a", "2f5fd0", "8a8a80"],
            "stages": [{"name": s, "start": starts[i]} for i, s in enumerate(STAGES)],
            "core": [int(v) for v in st.core], "blocks_total": len(m.blocks),
            "dropped": len(m.blocks) - len(keys)}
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
    for k, size, dt in (("x", n, np.uint8), ("y", n, np.uint8), ("z", n, np.uint8), ("c", n, np.uint8),
                        ("h", C, np.uint8), ("tc", C, np.uint8), ("cut", C, np.uint8), ("hw", C, np.uint8),
                        ("cut_at", C, np.uint32)):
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
    img[a["x"][o], a["z"][o]] = rgb([c for c, _ in meta["palette"]])[a["c"][o]]
    im = Image.fromarray(img.transpose(1, 0, 2)).resize((px, px), Image.NEAREST)   # x across, z down
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    im.save(out, optimize=True)


def maps():
    """Every map under generator/layers/ the export can hold (uint8 coordinates: at most 256 x 256)."""
    out, skipped = [], {}
    for d in sorted((ROOT / "generator" / "layers").iterdir()):
        if (d / "meta.json").exists():
            W, D = json.loads((d / "meta.json").read_text())["shape"]
            if max(W, D) > 256:
                skipped[d.name] = f"{W} x {D} is larger than the export's 256 x 256"
            else:
                out.append(d.name)
    return out, skipped


def run(job, out=OUT):
    """One export for --all: the index.json entry, with "error" when make_city fails on the map."""
    city, name, seed = job
    e = {"city": city, "map": name, "seed": seed}
    try:
        import make_city
        P, m, summary = make_city.make(city, name, seed)
        meta = export(m, P["state"], out / f"{city}_{name}_s{seed}.json")
        thumbnail(out / f"{city}_{name}_s{seed}.json", out / "thumbs" / f"{city}_{name}.png")
        e.update(W=meta["W"], D=meta["D"], blocks=meta["n"], blocks_total=meta["blocks_total"],
                 stages=len({s["start"] for s in meta["stages"]} - {meta["n"]}),     # stages with blocks
                 aqueduct=summary["aqueduct"])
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


def main(city="barcelona", name="gotic256", seed=0):
    if city == "--all":
        return export_all()
    P, m = build_city(city, name, int(seed))
    meta = export(m, P["state"], OUT / f"{city}_{name}_s{seed}.json")
    print(f"{meta['n']} visible blocks of {meta['blocks_total']}; stages "
          + ", ".join(f"{s['name']}@{s['start']}" for s in meta["stages"]))


if __name__ == "__main__":
    main(*sys.argv[1:])
