"""MSCAI-39: the best house of every generation of the bpm-2 house searches, for tools/viewer/evolution.html.

    python3 tools/export_evolution.py              # every set -> tools/viewer/data/evolution/
    python3 tools/export_evolution.py --verify     # also rebuild generation 19 on all six training plots and compare
    python3 tools/export_evolution.py london later_town

Reads only results/evolution_seeds_v2_<style>[_<city>]_2x.csv (judging/evolve_2x.py evolve): per seed and generation
the best genome and its scores, which are means over the six training plots. Each best genome is built again with
elements.build_house at bpm 2 on one representative plot, the first of the training plot list (map m1024_06, plan
seed 0), with that plot's floors, and written as a viewer block file (export format 3, gzip) by human.write_house_v2.
A genome met again (an elite carried over) reuses its file. index.json holds, per set and seed, the recorded scores,
the shown house's own scores on its plot, the genome and the file name.

Plans come from evolve_2x.plan (cache generator/cache/plans_2x/, planned when missing: about 4 GB and 2-5 minutes
each; --verify needs the six training plans of each city). The plans must be the ones the search ran on. The
committed searches ran on plans cached before the MSCAI-36 planner changes were merged; a plan made now is the same
in every run but has other plots (barcelona m1024_06 seed 0: first training plot 621, recorded 716), so a set whose
first plot differs from the record is skipped and reported (its earlier index entry kept).
"""

import argparse
import csv
import hashlib
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "generator"))
sys.path.insert(0, str(ROOT / "tools"))

from judging import evolve_2x as E  # noqa: E402
from judging.human import write_house_v2  # noqa: E402
from judging.judges import GATES, panel_v2  # noqa: E402
from judging.loop import evaluate, evaluate_plots  # noqa: E402

OUT = ROOT / "tools" / "viewer" / "data" / "evolution"
STYLES = ("old_town", "later_town")
ELITES = 2                      # loop.run's default, used by evolve_2x


def parts(scores):
    """(gate factor, quality mean) of one house's judge scores: judges.mean_score = gate x quality mean."""
    q = [v for k, v in scores.items() if v is not None and k not in GATES]
    gate = math.prod(scores[k] / 10 for k in GATES if scores.get(k) is not None)
    return round(gate, 3), round(sum(q) / len(q), 3) if q else None


def house(ctx, genome, out, name):
    """Write <name>.json/.bin.gz/.png for the genome on ctx's plot (its floors); return its panel and judge scores."""
    g = dict(genome, floors=int(ctx.info["floors"]))
    write_house_v2({"id": name, "genome": json.dumps(g)}, ctx, out)
    s, res = evaluate(ctx, g, panel_v2())
    return s, {k: r["score"] for k, r in res.items()}


def rows(city, style):
    return list(csv.DictReader((E.RES / f"evolution_seeds{E.suffix(style, city)}.csv").open()))


def export_set(city, style, out=OUT):
    R = rows(city, style)
    plots = [int(p) for p in R[0]["plot"].split("+")]
    m, s = E.TRAIN[0]
    ctx = E.contexts(city, style, m, s, 1, "train", [])[0]
    assert ctx.pid == plots[0], f"{city} {style}: plot {ctx.pid}, recorded {plots[0]} (plan cache differs?)"
    key, done, seeds = f"{city}_{style}", {}, {}
    out.mkdir(parents=True, exist_ok=True)
    for r in R:
        g = json.loads(r["genome"])
        h = json.dumps(dict(g, floors=0), sort_keys=True)       # floors are the plot's in every build
        if h not in done:
            name = f"{key}_{hashlib.sha1(h.encode()).hexdigest()[:8]}"
            done[h] = (name, *house(ctx, g, out, name))
        name, ps, pj = done[h]
        sc = json.loads(r["scores"])
        seeds.setdefault(r["seed"], []).append({
            "generation": int(r["generation"]), "best": float(r["best"]), "mean": float(r["mean"]),
            "default": float(r["default"]), "scores": sc, "parts": parts(sc), "genome": g, "file": name,
            "plot_panel": ps, "plot_scores": pj, "plot_parts": parts(pj)})
    print(f"{key}: {len(R)} generations, {len(done)} houses", flush=True)
    return {"key": key, "city": city, "style": style, "plots": plots,
            "shown": {"map": m, "plan_seed": s, "plot": ctx.pid, "floors": int(ctx.info["floors"])},
            "seeds": {k: sorted(v, key=lambda e: e["generation"]) for k, v in seeds.items()}}


def verify(city, style, tol=0.01):
    """Rebuild the last generation's best of each seed on all six training plots: (seed, recorded, rebuilt, ok)."""
    train = [c for m, s in E.TRAIN for c in E.contexts(city, style, m, s, 1, "train", [])]
    R = rows(city, style)
    last = max(int(r["generation"]) for r in R)
    out = []
    for r in (r for r in R if int(r["generation"]) == last):
        s, _ = evaluate_plots(train, json.loads(r["genome"]), panel_v2())
        out.append((int(r["seed"]), float(r["best"]), s, abs(s - float(r["best"])) <= tol))
        print(f"{city} {style} seed {r['seed']} generation {last}: recorded {r['best']}, rebuilt {s}"
              f" {'ok' if out[-1][3] else 'MISMATCH'}", flush=True)
    return out


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("sets", nargs="*", help="city style (default: every set with a results file)")
    a.add_argument("--verify", action="store_true", help="check generation 19 on the six training plots")
    a.add_argument("--out", type=Path, default=OUT)
    o = a.parse_args(argv)
    todo = [tuple(o.sets[i:i + 2]) for i in range(0, len(o.sets), 2)] or \
        [(c, s) for c in E.CITIES for s in STYLES if (E.RES / f"evolution_seeds{E.suffix(s, c)}.csv").exists()]
    idx_path = o.out / "index.json"
    old = json.loads(idx_path.read_text())["sets"] if idx_path.exists() else []
    sets = {d["key"]: d for d in old}
    bad = []
    for c, s in todo:
        try:
            sets[f"{c}_{s}"] = export_set(c, s, o.out)
        except AssertionError as e:          # plans made by a later planner than the search's: the plot differs
            print(f"skipped: {e}", flush=True)
            bad.append((c, s, str(e)))
            continue
        if o.verify:
            bad += [(c, s, *v) for v in verify(c, s) if not v[3]]
    order = [f"{c}_{s}" for c in E.CITIES for s in STYLES]
    idx = {"version": 1, "bpm": E.BPM, "gates": list(GATES), "judges": [j.name for j in panel_v2()],
           "search": {"seeds": list(E.SEEDS), "generations": E.GENS, "population": E.POP, "elites": ELITES,
                      "operator": "uniform crossover of two of the better half, then each gene changed with "
                                  "probability 0.3", "training_plots": len(E.TRAIN)},
           "sets": sorted(sets.values(), key=lambda d: order.index(d["key"]))}
    idx_path.write_text(json.dumps(idx, separators=(",", ":")))
    size = sum(f.stat().st_size for f in o.out.iterdir())
    print(f"{len(idx['sets'])} sets -> {o.out} ({size / 1e6:.2f} MB)")
    if bad:
        print(f"score mismatches: {bad}")
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
