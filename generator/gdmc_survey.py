"""Fast terrain survey of a Minecraft Java 1.16+ world from chunk heightmaps, to choose 256 x 256 windows.

  ../../Unit3/minecraft/venv/bin/python -I gdmc_survey.py WORLD OUT.npz

Reads each region file directly (no Amulet, no block scan): per column the OCEAN_FLOOR and
MOTION_BLOCKING_NO_LEAVES heightmaps, and per chunk the biome at y 64. Only fully generated
chunks are kept. Ground is the lower of the two heightmaps (leaves count in OCEAN_FLOOR, water
in MOTION_BLOCKING_NO_LEAVES); water is MBNL > OCEAN_FLOOR. This is a survey only: the chosen
windows are then scanned block by block with export_layers.py.
"""
import struct
import sys
import zlib
from pathlib import Path

import amulet_nbt
import numpy as np


def unpack(longs, bits=9, n=256):
    per = 64 // bits
    out = np.zeros(n, dtype=int)
    for i in range(n):
        v = int(longs[i // per]) & ((1 << 64) - 1)
        out[i] = (v >> ((i % per) * bits)) & ((1 << bits) - 1)
    return out


def chunks(region):
    data = region.read_bytes()
    for i in range(1024):
        off = int.from_bytes(data[4 * i:4 * i + 3], "big") * 4096
        if not off:
            continue
        length, comp = struct.unpack(">IB", data[off:off + 5])
        if comp != 2:
            continue
        yield amulet_nbt.load(zlib.decompress(data[off + 5:off + 4 + length]), compressed=False)


def main(world, out):
    cols = {}
    for r in sorted(Path(world, "region").glob("r.*.mca")):
        for nbt in chunks(r):
            t = nbt.compound if hasattr(nbt, "compound") else nbt.value
            old = "Level" in t          # 1.16-1.17 layout: everything under Level, y from 0, no section biomes
            if old:
                t = t["Level"]
            if str(t.get("Status", "")).strip('"').replace("minecraft:", "") != "full":
                continue
            hm = t.get("Heightmaps", {})
            if "OCEAN_FLOOR" not in hm or "MOTION_BLOCKING_NO_LEAVES" not in hm:
                continue
            miny = 0 if old else int(t.get("yPos", -4)) * 16
            of = unpack(hm["OCEAN_FLOOR"]) + miny - 1
            mb = unpack(hm["MOTION_BLOCKING_NO_LEAVES"]) + miny - 1
            biome = "?"
            for s in ([] if old else t["sections"]):
                if int(s["Y"]) == 4 and "biomes" in s:
                    biome = str(s["biomes"]["palette"][0]).strip('"').replace("minecraft:", "")
            cols[(int(t["xPos"]), int(t["zPos"]))] = (of.reshape(16, 16), mb.reshape(16, 16), biome)
    cx = np.array([k[0] for k in cols])
    cz = np.array([k[1] for k in cols])
    X0, Z0 = cx.min(), cz.min()
    W, D = cx.max() - X0 + 1, cz.max() - Z0 + 1
    of = np.full((W * 16, D * 16), -999, dtype=np.int16)
    mb = np.full((W * 16, D * 16), -999, dtype=np.int16)
    biomes = sorted({v[2] for v in cols.values()})
    bio = np.full((W, D), -1)
    for (x, z), (a, b, name) in cols.items():
        # heightmap index is z * 16 + x
        of[(x - X0) * 16:(x - X0) * 16 + 16, (z - Z0) * 16:(z - Z0) * 16 + 16] = a.T
        mb[(x - X0) * 16:(x - X0) * 16 + 16, (z - Z0) * 16:(z - Z0) * 16 + 16] = b.T
        bio[x - X0, z - Z0] = biomes.index(name)
    np.savez_compressed(out, ocean_floor=of, mbnl=mb, biome=bio, biomes=np.array(biomes), origin=np.array([X0 * 16, Z0 * 16]))
    print(f"{len(cols)} full chunks, origin {X0 * 16},{Z0 * 16}, size {W * 16}x{D * 16}; biomes {biomes}")


if __name__ == "__main__":
    assert unpack([1 | (2 << 9)], n=2).tolist() == [1, 2]
    main(sys.argv[1], sys.argv[2])
