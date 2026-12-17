"""P5: write block models (build.py) into a fresh copy of the source world.

Run with the Unit 3 venv (Amulet, Python 3.8):

  ../../Unit3/minecraft/venv/bin/python write_world.py worlds/villages builds/flat_astar_s0 builds/river_astar_s0

The source world (`world` in each build's layers meta.json) is copied to the
output folder first and never opened for writing. The output folder must not
exist. After saving, the world is reopened and every distinct (block, data)
pair is read back to check that it was stored as written.
"""

import json
import shutil
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]          # "Artificial Intelligence Programming"

import amulet  # noqa: E402
from amulet.api.block import Block  # noqa: E402
from amulet_nbt import TAG_Int  # noqa: E402

DIM = "minecraft:overworld"
TREE = {"log", "log2", "leaves", "leaves2", "vine"}


def main(out, builds):
    out = Path(out)
    if out.exists():
        sys.exit(f"{out} exists; choose a new folder")
    infos = [json.loads((Path(b) / "build.json").read_text()) for b in builds]
    worlds = {json.loads((HERE / "layers" / i["map"] / "meta.json").read_text())["world"] for i in infos}
    assert len(worlds) == 1, f"builds come from different worlds: {worlds}"
    w = Path(worlds.pop())
    shutil.copytree(w if w.is_absolute() else ROOT / w, out)

    level = amulet.load_level(str(out))
    version = ("java", (1, 12, 2))   # legacy names; Amulet translates them for newer worlds (GDMC 1.20.2)
    cache = {}
    written = {}
    try:
        for b, info in zip(builds, infos):
            M = np.load(Path(b) / "model.npz")
            x0, z0 = info["box"]["x0"], info["box"]["z0"]
            names = [str(n) for n in M["names"]]
            # 1. remove trees near cleared ground, so no leaves float
            removed = 0
            for lx, lz in zip(*np.nonzero(M["deforest"])):
                g = int(M["surf"][lx, lz])
                for y in range(g + 1, g + 32):
                    blk, _ = level.get_version_block(x0 + lx, y, z0 + lz, DIM, version)
                    if blk.base_name in TREE:
                        level.set_version_block(x0 + lx, y, z0 + lz, DIM, version, block("air", 0, cache))
                        removed += 1
            # 2. the model
            for (x, y, z), i, d in zip(M["xyz"], M["name"], M["data"]):
                level.set_version_block(x0 + int(x), int(y), z0 + int(z), DIM, version, block(names[i], int(d), cache))
                written.setdefault((names[i], int(d)), (x0 + int(x), int(y), z0 + int(z)))
            print(f"{b}: {len(M['name'])} blocks, {removed} tree blocks removed")
        level.save()
    finally:
        level.close()

    level = amulet.load_level(str(out))
    bad = []
    try:
        for (name, data), (x, y, z) in sorted(written.items()):
            blk, _ = level.get_version_block(x, y, z, DIM, version)
            got = (blk.base_name, int(blk.properties.get("block_data", TAG_Int(0)).py_int))
            if got != (name, data):
                bad.append(((name, data), got))
    finally:
        level.close()
    print(f"read-back: {len(written) - len(bad)}/{len(written)} block types stored as written")
    for want, got in bad:
        print(f"  MISMATCH wrote {want}, read {got}")
    return not bad


def block(name, data, cache):
    key = (name, data)
    if key not in cache:
        cache[key] = Block("minecraft", name, {"block_data": TAG_Int(data)})
    return cache[key]


if __name__ == "__main__":
    ok = main(sys.argv[1], sys.argv[2:])
    sys.exit(0 if ok else 1)
