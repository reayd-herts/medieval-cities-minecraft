"""P0 check: the exported maps load without Minecraft, A* routes across each,
the expansion counter works, results repeat exactly, and runs reach the CSV.

  ../../.venv/bin/python p0_check.py              # check, log to results/p0.csv
  ../../.venv/bin/python p0_check.py --figure     # also save images/test_maps.png
"""

import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "Unit3" / "minecraft" / "plugins" / "operations"))

import PathfindingUtilities as PF  # noqa: E402  (pure Python; no Amulet import)
from runlog import log_run  # noqa: E402

MAPS = ("flat", "steep", "river")


def load(name):
    d = np.load(HERE / "layers" / name / "layers.npz")
    return {k: d[k] for k in d.files}


def route(layers, rng):
    """Road between two random dry cells, as in CityGenerator (water passable as bridge)."""
    water = layers["is_water"]
    height = np.where(water, layers["water_top_y"], layers["ground_y"])
    dry = np.argwhere(~water)
    start, goal = (tuple(int(v) for v in dry[i]) for i in rng.choice(len(dry), 2, replace=False))
    stats = {}
    path, bridge = PF.findPath(height, np.ones_like(water), water, start, goal, stats=stats)
    return start, goal, path, sum(bridge), stats["expansions"]


def main():
    for name in MAPS:
        layers = load(name)
        for seed in range(3):
            t = time.time()
            a = route(layers, np.random.default_rng(seed))
            b = route(layers, np.random.default_rng(seed))
            assert a == b, f"{name} seed {seed} not repeatable"
            start, goal, path, bridges, exp = a
            assert path[0] == start and path[-1] == goal and exp >= len(path)
            log_run(HERE / "results" / "p0.csv", map=name, seed=seed, start=start, goal=goal,
                    path_len=len(path), bridge_tiles=bridges, expansions=exp,
                    seconds=round(time.time() - t, 3))
            print(f"{name:5s} seed {seed}: {len(path)} tiles, {bridges} bridge, {exp} expansions")
    print("P0 check ok")

    if "--figure" in sys.argv:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, axes = plt.subplots(1, 3, figsize=(12, 4))
        for ax, name in zip(axes, MAPS):
            L = load(name)
            im = ax.imshow(np.ma.masked_where(L["is_water"], L["ground_y"]), cmap="YlOrBr")
            ax.imshow(np.ma.masked_where(~L["is_water"], L["is_water"]), cmap="Blues", vmin=0, vmax=1.3)
            ax.set_title(name)
            fig.colorbar(im, ax=ax, shrink=0.8, label="ground y")
        fig.tight_layout()
        (HERE / "images").mkdir(exist_ok=True)
        fig.savefig(HERE / "images" / "test_maps.png", dpi=90)


if __name__ == "__main__":
    main()
