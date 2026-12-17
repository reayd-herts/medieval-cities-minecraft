"""In-game pictures of a written world with Chunky (path-traced, real Minecraft block models).

  python3 photos.py WORLD BUILD [--spp 64]
  python3 photos.py worlds/gotic_block_s0 builds/gotic256_s0_block    # -> images/photo_<tag>_<k>.png

Shots: an aerial view of the whole build, then for up to four doors (gotic builds) a
view of the façade from the street and one from across the street at an angle, to see
balconies, shutters and the cornice. Camera positions come from build.json and the model, so no hand placing.

Needs Java 11+ and Chunky 2.4.6 (GPL) in ~/tools/chunky/lib (the jars bundled in
chunky-2.4.6.jar), with Minecraft textures in ~/.chunky/resources/minecraft.jar
(`-download-mc 1.20.4`; the 1.12.2 jar's texture names are not found by Chunky 2.4).
Scenes are written to ~/.chunky/scenes/<tag>_<k>/. Plain Python, no venv needed.
"""

import json
import os
import math
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHUNKY = Path.home() / "tools" / "chunky"
SCENES = Path.home() / ".chunky" / "scenes"
TEXTURES = Path.home() / ".chunky" / "resources" / "minecraft.jar"


def look(pos, target):
    """Chunky yaw and pitch from a camera position to a target point.
    Measured: yaw 0 looks -x, pi/2 +z, pi +x; pitch -pi/2 is level, larger looks down."""
    dx, dy, dz = (t - p for t, p in zip(target, pos))
    return math.atan2(dz, -dx), -math.pi / 2 - math.atan2(dy, math.hypot(dx, dz))


def render(name, world, pos, target, chunks, size=(1280, 800), spp=64, fov=70, extra=None):
    """`extra` overrides scene fields (e.g. a saved camera, or night settings)."""
    d = SCENES / name
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    yaw, pitch = look(pos, target)
    scene = {"sdfVersion": 9, "name": name, "width": size[0], "height": size[1], "exposure": 1.0,
             "postprocess": "GAMMA", "renderTime": 0, "spp": 0, "sppTarget": spp, "rayDepth": 5, "pathTrace": True,
             "dumpFrequency": 1000, "saveSnapshots": False, "world": {"path": str(Path(world).resolve()), "dimension": 0},
             "camera": {"name": "camera 1", "position": dict(zip("xyz", pos)),
                        "orientation": {"roll": 0.0, "pitch": pitch, "yaw": yaw},
                        "projectionMode": "PINHOLE", "fov": fov, "dof": "Infinity", "focalOffset": 2.0},
             "sun": {"altitude": 0.85, "azimuth": 0.9, "intensity": 1.25,
                     "color": {"red": 1, "green": 0.95, "blue": 0.85}, "drawTexture": True},
             "chunkList": chunks}
    scene.update(extra or {})
    (d / f"{name}.json").write_text(json.dumps(scene))
    cp = ":".join(str(p) for p in sorted((CHUNKY / "lib").glob("*.jar")))
    r = subprocess.run(["java", "-cp", cp, "se.llbit.chunky.main.Chunky", "-texture", str(TEXTURES),
                        "-scene-dir", str(SCENES), "-render", name, "-reload-chunks", "-f", "-threads", os.environ.get("CHUNKY_THREADS", "16"),
                        "-target", str(spp)], capture_output=True, text=True)
    snaps = sorted((d / "snapshots").glob("*.png")) if (d / "snapshots").exists() else []
    if not snaps:
        sys.exit(f"Chunky produced no image for {name}:\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
    return snaps[-1]


def shots(build):
    """(label, camera, target) in world coordinates, from build.json and the model."""
    import numpy as np
    info = json.loads((build / "build.json").read_text())
    M = np.load(build / "model.npz")
    x0, z0 = info["box"]["x0"], info["box"]["z0"]
    names = list(M["names"])
    solid = np.array([names[i] != "air" for i in M["name"]])
    xyz = M["xyz"][solid]
    lo, hi = xyz.min(0), xyz.max(0)
    c = (lo + hi) / 2
    span = max(hi[0] - lo[0], hi[2] - lo[2])
    out = [("aerial", (x0 + lo[0] - 0.35 * span, hi[1] + 0.6 * span, z0 + hi[2] + 0.35 * span),
            (x0 + c[0], lo[1] + 0.3 * (hi[1] - lo[1]), z0 + c[2]))]
    doors = info.get("doors", [])
    for pid, x, z, d, y, street in doors[:3]:
        wx, wz = x0 + x + 0.5, z0 + z + 0.5
        eye = street + 1.7
        side = (d[1], d[0])                 # along the façade
        out.append((f"plot{pid}_street", (wx + 7 * d[0] + 3 * side[0], eye, wz + 7 * d[1] + 3 * side[1]), (wx, eye + 4, wz)))
        out.append((f"plot{pid}_across", (wx + 12 * d[0] + 10 * side[0], eye + 9, wz + 12 * d[1] + 10 * side[1]),
                    (wx, eye + 9, wz)))
    return out, (lo, hi, x0, z0)


def main(world, build, spp=64):
    build = Path(build)
    tag = build.name
    views, (lo, hi, x0, z0) = shots(build)
    chunks = [[cx, cz] for cx in range((x0 + int(lo[0])) // 16 - 3, (x0 + int(hi[0])) // 16 + 4)
              for cz in range((z0 + int(lo[2])) // 16 - 3, (z0 + int(hi[2])) // 16 + 4)]
    (HERE / "images").mkdir(exist_ok=True)
    for k, (label, pos, target) in enumerate(views):
        png = render(f"{tag}_{k}", world, pos, target, chunks, spp=spp, fov=60 if label == "aerial" else 75)
        out = HERE / "images" / f"photo_{tag}_{k}_{label}.png"
        shutil.copy(png, out)
        print(out.relative_to(HERE))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2], int(sys.argv[sys.argv.index("--spp") + 1]) if "--spp" in sys.argv else 64)
