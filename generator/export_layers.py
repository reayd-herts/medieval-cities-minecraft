"""Export a build area's raw terrain layers to layers/<name>/ (P0).

Reads a Minecraft world with Amulet, scans one box with the Unit 3
TerrainFeatures.scanSurface, and writes:

  layers/<name>/layers.npz  ground_y, is_water, water_top_y, has_canopy, surface_name
  layers/<name>/meta.json   world path, box, dimension, shape

The world is never saved, so it is not modified. Everything after this
step reads the .npz and needs no Minecraft or Amulet.

Run with the Unit 3 venv (Amulet needs Python 3.8):

  ../../Unit3/minecraft/venv/bin/python export_layers.py WORLD X0 Z0 X1 Z1 --name river
  ../../Unit3/minecraft/venv/bin/python export_layers.py WORLD --overview

--overview prints the world's generated extent so a box can be chosen.
"""

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "Unit3" / "minecraft" / "plugins" / "operations"))

import amulet  # noqa: E402
from amulet.api.selection import SelectionBox  # noqa: E402

import TerrainFeatures as TF  # noqa: E402

DIMENSION = "minecraft:overworld"


def overview(level):
    xs, zs = zip(*level.all_chunk_coords(DIMENSION))
    print(f"{len(xs)} chunks; blocks x {min(xs) * 16}..{(max(xs) + 1) * 16}, "
          f"z {min(zs) * 16}..{(max(zs) + 1) * 16}")


def export(level, world, x0, z0, x1, z1, name, out_root):
    bounds = level.bounds(DIMENSION).selection_boxes[0]
    box = SelectionBox((x0, bounds.min_y, z0), (x1, bounds.max_y, z1))
    have = set(level.all_chunk_coords(DIMENSION))
    missing = [c for c in box.chunk_locations() if c not in have]
    if missing:
        sys.exit(f"{len(missing)} chunks in the box are not generated (e.g. {missing[0]}); see --overview")
    t = time.time()
    surf = TF.scanSurface(level, DIMENSION, box)
    out = out_root / name
    out.mkdir(parents=True, exist_ok=True)
    surf["surface_name"] = surf["surface_name"].astype(str)
    np.savez_compressed(out / "layers.npz", **surf)
    meta = {
        "name": name,
        "world": str(Path(world).resolve()),
        "dimension": DIMENSION,
        "box": {"x0": x0, "z0": z0, "x1": x1, "z1": z1},
        "shape": list(surf["ground_y"].shape),
        "scan_seconds": round(time.time() - t, 1),
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=2))
    print(f"wrote {out} in {meta['scan_seconds']} s")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("world")
    ap.add_argument("box", nargs="*", type=int, help="X0 Z0 X1 Z1 (x1, z1 exclusive)")
    ap.add_argument("--name")
    ap.add_argument("--out", type=Path, default=HERE / "layers")
    ap.add_argument("--overview", action="store_true")
    a = ap.parse_args()
    level = amulet.load_level(a.world)
    try:
        if a.overview:
            overview(level)
        elif len(a.box) == 4 and a.name:
            export(level, a.world, *a.box, a.name, a.out)
        else:
            ap.error("give X0 Z0 X1 Z1 and --name, or --overview")
    finally:
        level.close()


if __name__ == "__main__":
    main()
