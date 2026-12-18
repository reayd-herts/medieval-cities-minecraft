"""MSCAI-31: a map at 2 blocks per metre from a 1 block = 1 m map, without exporting a new window from the world.

    python3 tools/upsample_map.py m512_06            # -> generator/layers/m1024_06/ (local; not committed)

Each cell becomes k x k cells (k = 2). Heights are measured from the lowest ground and multiplied by k (a hill 10 m
high is 20 blocks high at 2 blocks per metre) and interpolated bilinearly, so slopes stay smooth; water, canopy and
the surface block are copied from the nearest cell. Water tops are scaled the same way and kept above the ground.
"""

import json
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import zoom

LAYERS = Path(__file__).resolve().parent.parent / "generator" / "layers"


def upsample(raw, k=2):
    h = raw["ground_y"].astype(float)
    lo = float(h.min())
    near = lambda a: np.repeat(np.repeat(a, k, 0), k, 1)                # noqa: E731
    out = {k_: near(v) for k_, v in raw.items() if k_ not in ("ground_y", "water_top_y")}
    out["ground_y"] = np.rint(lo + k * (zoom(h, k, order=1, mode="nearest") - lo)).astype(np.int64)
    wt = near(lo + k * (raw["water_top_y"].astype(float) - lo))
    out["water_top_y"] = np.maximum(np.rint(wt), out["ground_y"] + 1).astype(np.int64)
    out["water_top_y"] = np.where(out["is_water"], out["water_top_y"], out["ground_y"])
    return out


def main(name, k=2):
    d = np.load(LAYERS / name / "layers.npz")
    raw = upsample({n: d[n] for n in d.files}, k)
    new = name.replace("512", str(512 * k)) if "512" in name else f"{name}_x{k}"
    out = LAYERS / new
    out.mkdir(exist_ok=True)
    np.savez_compressed(out / "layers.npz", **raw)
    meta = json.loads((LAYERS / name / "meta.json").read_text())
    meta.update(name=new, shape=list(raw["ground_y"].shape), source=f"tools/upsample_map.py {name}: {k} blocks per "
                f"metre (heights bilinear and x{k}, the rest nearest)", bpm=k)
    (out / "meta.json").write_text(json.dumps(meta, indent=2))
    return out


if __name__ == "__main__":
    print(main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 2))
