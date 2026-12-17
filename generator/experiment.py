"""P4 experiment: run maps x methods x seeds, log one CSV row per run, analyse.

  ../../.venv/bin/python experiment.py run --seeds 30 --out results/runs.csv
  ../../.venv/bin/python experiment.py analyse results/runs.csv

`run` refuses to append to an existing file, so a finished experiment is
never mixed with a later one. `analyse` prints per-map medians and
Mann-Whitney U tests (astar against euclid and greedy) and writes
images/<csv stem>_box.png and _scatter.png.
"""

import argparse
import csv
import math
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from metrics import measure
from runlog import log_run
from village import plan

HERE = Path(__file__).resolve().parent
MAPS = ("flat", "steep", "river")
METHODS = ("greedy", "euclid", "astar")


def one(job):
    name, method, seed = job
    t = time.time()
    row = measure(plan(name, seed, method))
    return {"map": name, "method": method, "seed": seed, **row, "seconds": round(time.time() - t, 2)}


def run(seeds, out, procs):
    if out.exists():
        raise SystemExit(f"{out} exists; choose a new file")
    jobs = [(m, k, s) for m in MAPS for s in range(seeds) for k in METHODS]
    with Pool(procs) as pool:
        for i, row in enumerate(pool.imap(one, jobs), 1):
            log_run(out, **row)
            print(f"{i}/{len(jobs)} {row['map']} {row['method']} seed {row['seed']}: road {row['road_cost']}")


def mann_whitney(a, b):
    """Two-sided Mann-Whitney U, normal approximation with tie correction.
    Returns (U for a, p). Adequate for n >= 8 per group."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    n1, n2 = len(a), len(b)
    allv = np.concatenate([a, b])
    order = allv.argsort()
    ranks = np.empty(len(allv))
    ranks[order] = np.arange(1, len(allv) + 1)
    for v in np.unique(allv):           # average ranks for ties
        ranks[allv == v] = ranks[allv == v].mean()
    u = ranks[:n1].sum() - n1 * (n1 + 1) / 2
    n = n1 + n2
    _, counts = np.unique(allv, return_counts=True)
    sigma = math.sqrt(n1 * n2 / 12 * ((n + 1) - (counts ** 3 - counts).sum() / (n * (n - 1))))
    if sigma == 0:
        return u, 1.0
    z = (u - n1 * n2 / 2) / sigma
    return u, math.erfc(abs(z) / math.sqrt(2))


def analyse(path):
    rows = list(csv.DictReader(open(path)))
    get = lambda m, k, col: np.array([float(r[col]) for r in rows if r["map"] == m and r["method"] == k])
    cols = ("road_cost", "bridge_cells", "terrain_moved", "suitability", "unplaced", "circuity", "clark_evans")
    for m in MAPS:
        print(f"\n{m} (median per method, n = {len(get(m, 'astar', 'road_cost'))})")
        print("  " + "".join(f"{c:>15}" for c in ("method",) + cols))
        for k in METHODS:
            print("  " + f"{k:>15}" + "".join(f"{np.median(get(m, k, c)):>15.3f}" for c in cols))
        a = get(m, "astar", "road_cost")
        for k in ("euclid", "greedy"):
            b = get(m, k, "road_cost")
            _, p = mann_whitney(a, b)
            dr = np.median(a) / np.median(b) - 1
            ds = np.median(get(m, "astar", "suitability")) / np.median(get(m, k, "suitability")) - 1
            print(f"  astar relative to {k} (medians): road cost {dr:+.1%}, suitability {ds:+.1%}; road cost p = {p:.4f}")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    stem = Path(path).stem
    fig, axes = plt.subplots(1, 3, figsize=(13, 4), sharey=False)
    for ax, m in zip(axes, MAPS):
        ax.boxplot([get(m, k, "road_cost") for k in METHODS], tick_labels=METHODS)
        ax.set_title(m)
        ax.set_ylabel("road + bridge cost")
    fig.tight_layout()
    (HERE / "images").mkdir(exist_ok=True)
    fig.savefig(HERE / "images" / f"{stem}_box.png", dpi=90)
    fig, axes = plt.subplots(1, 3, figsize=(13, 4))
    for ax, m in zip(axes, MAPS):
        for k in METHODS:
            ax.scatter(get(m, k, "terrain_moved"), get(m, k, "road_cost"), s=12, label=k)
        ax.set_title(m)
        ax.set_xlabel("terrain moved (blocks)")
        ax.set_ylabel("road + bridge cost")
    axes[0].legend()
    fig.tight_layout()
    fig.savefig(HERE / "images" / f"{stem}_scatter.png", dpi=90)
    print(f"\nimages/{stem}_box.png, images/{stem}_scatter.png")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--seeds", type=int, default=30)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--procs", type=int, default=12)
    a = sub.add_parser("analyse")
    a.add_argument("csv")
    args = ap.parse_args()
    if args.cmd == "run":
        run(args.seeds, args.out, args.procs)
    else:
        # Mann-Whitney check against a known case: fully separated groups of 10
        _, p = mann_whitney(range(10), range(10, 20))
        assert p < 0.001
        analyse(args.csv)
