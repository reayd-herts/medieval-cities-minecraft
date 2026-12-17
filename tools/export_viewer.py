"""Export a built city for the browser viewer (tools/viewer/index.html).

    python3 tools/export_viewer.py                    # -> tools/viewer/data/barcelona_gotic256_s0.{json,bin}
    python3 tools/export_viewer.py florence hills256 3

The city is the one generator/make_city.py builds (the pack's settings). The blocks are written in "story"
order (STAGES): the Roman town (earthworks, streets, wall, houses), then the medieval city over the map,
then the rest, each stage in the order the generator placed its blocks (Model.order). Air and
blocks hidden on all six sides are dropped. The .bin holds, one after another: x, y, z, colour (uint8,
one per block), then per column (row-major, x * D + z) the terrain height, terrain colour, height after the
build's cuts, water level (uint8) and the block index at which the cut happens (uint32, 2**32-1 for none).
"""

import json
import sys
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
    keys = sorted(m.blocks, key=story(m, st).__getitem__)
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
    assert all(0 <= k[0] < W and 0 <= k[2] < D and k[1] >= 0 for k in keys)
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
    with open(path.with_suffix(".bin"), "wb") as f:
        for a in (xyz[:, 0], xyz[:, 1], xyz[:, 2], cols, h.astype(np.uint8), tcol,
                  np.maximum(cut_top, 0).astype(np.uint8), L["h_w"].astype(np.uint8), cut):
            f.write(np.ascontiguousarray(a).tobytes())
    meta = {"W": W, "D": D, "n": len(shown), "palette": [[c, a] for c, a in palette],
            "terrain_palette": ["5f9f35", "3f6b2a", "2f5fd0", "8a8a80"],
            "stages": [{"name": s, "start": starts[i]} for i, s in enumerate(STAGES)],
            "core": [int(v) for v in st.core], "blocks_total": len(m.blocks)}
    path.with_suffix(".json").write_text(json.dumps(meta))
    return meta


def main(city="barcelona", name="gotic256", seed=0):
    P, m = build_city(city, name, int(seed))
    meta = export(m, P["state"], OUT / f"{city}_{name}_s{seed}.json")
    print(f"{meta['n']} visible blocks of {meta['blocks_total']}; stages "
          + ", ".join(f"{s['name']}@{s['start']}" for s in meta["stages"]))


if __name__ == "__main__":
    main(*sys.argv[1:])
