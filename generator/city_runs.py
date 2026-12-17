"""City mode: every profile on every map, seeds 0-1 (0-2 before D78). No parameter is changed from the derived profiles.

  ../../.venv/bin/python city_runs.py        # -> results/maps_runs.json, images/city_<map>_<profile>_s<seed>.png

A run fails if plan() raises (no site even for the smallest core) or city.check() fails.
"""

import json
import sys
import traceback
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from city import check, figure, plan, profile
from city_stats import SEVEN
from gotic_stats import measure

HERE = Path(__file__).resolve().parent
MAPS = sorted(p.name for p in (HERE / "layers").iterdir() if (p / "layers.npz").exists())
PROFILES = sorted(p.stem for p in (HERE / "profiles").glob("*.json"))
SEEDS = (0, 1)


def run(job):
    name, prof, seed = job
    rec = {"map": name, "profile": prof, "seed": seed}
    try:
        p = profile(prof)
        P = plan(name, seed, p)
        rec["core_used"], rec["core"] = P["core_used"], [int(v) for v in P["state"].core]
        check(P, p)
        M = measure(P)
        rec["status"] = "ok"
        rec["values"] = {k: f(M) for k, f in SEVEN.items()}
        figure(P, HERE / "images" / f"city_{name}_{prof}_s{seed}.png", M)
    except Exception as e:   # every failure is recorded
        rec["status"] = "failed"
        rec["error"] = f"{type(e).__name__}: {e}"
        rec["where"] = traceback.extract_tb(e.__traceback__)[-1].name
    print(name, prof, seed, rec["status"], rec.get("core_used", ""), rec.get("error", ""), flush=True)
    return rec


def main(redo=False):
    jobs = [(m, p, s) for m in MAPS for p in PROFILES for s in SEEDS]
    if redo:   # rerun only the runs that failed in measuring, not in planning or checking
        old = json.loads((HERE / "results" / "maps_runs.json").read_text())["runs"]
        again = [i for i, r in enumerate(old) if r["status"] == "failed" and r["where"] not in ("place_core", "check")]
        with Pool(8) as pool:
            new = pool.map(run, [jobs[i] for i in again], chunksize=1)
        runs = old
        for i, r in zip(again, new):
            runs[i] = r
    else:
        with Pool(8) as pool:
            runs = pool.map(run, jobs, chunksize=1)
    targets = {p: profile(p).targets for p in PROFILES}
    rate = {m: f"{sum(r['status'] == 'ok' for r in runs if r['map'] == m)}/{len(PROFILES) * len(SEEDS)}" for m in MAPS}
    dev = {}
    for p in PROFILES:   # mean relative deviation from the real value over successful runs, per statistic
        ok = [r["values"] for r in runs if r["profile"] == p and r["status"] == "ok"]
        dev[p] = {k: (round(float(np.mean([(v[k] - t) / t for v in ok if v[k] is not None])), 3) if ok and t else None)
                  for k, t in targets[p].items()}
    out = {"note": "profiles derived, not fitted (LOG.md D72); seeds 0-1 are reported, none was used to set a parameter",
           "success_rate": rate, "mean_relative_deviation": dev, "targets": targets, "runs": runs}
    (HERE / "results" / "maps_runs.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(rate, indent=1))
    print(json.dumps(dev, indent=1))


if __name__ == "__main__":
    if sys.argv[1:] == ["--redo"]:
        main(redo=True)
    elif sys.argv[1:]:
        print(run((sys.argv[1], sys.argv[2], int(sys.argv[3]))))
    else:
        main()
