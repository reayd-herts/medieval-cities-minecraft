"""Page 5 experiment (MSCAI-14): do evolved house settings beat the starting settings on unseen maps?

    python3 generator/judging/page5.py                 # about 5 minutes; writes the results/ files below

Training: one house style (genome) is scored on every training plot; fitness = mean panel score. Training
plots come from development maps only (TRAIN). Test: every other GDMC map in generator/layers/, plan seed 0,
up to 3 plots each, chosen by the same rule (select_plots), which looks only at the plan, never at a score.
Each plot keeps its planned number of floors in both settings (evaluate_plots), so floors are not a confound.
Split is not judged: it has no layout profile and no house_targets, and every quality judge needs targets.

Writes: results/evolution.csv (mean over seeds), evolution_seeds.csv, page5_plots.csv (plots used),
unseen_plots.csv (raw: one row per plot, setting and search seed), unseen.csv (judge,setting,mean,sd,n),
unseen_stats.json (Wilcoxon signed-rank tests and effect sizes).
"""

import csv
import json
import sys
from pathlib import Path

import numpy as np
from scipy.stats import rankdata, wilcoxon

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import citypack  # noqa: E402
from gotic import groups  # noqa: E402
from gotic_build import runs  # noqa: E402

from judging.elements import default_genome, plot_context, street_fronts  # noqa: E402
from judging.judges import mean_score  # noqa: E402
from judging.loop import evaluate, run  # noqa: E402

RES = Path(__file__).resolve().parents[2] / "results"
LAYERS = Path(__file__).resolve().parents[1] / "layers"
TRAIN = [("gotic256", 0), ("gotic256", 1), ("gotic256", 2), ("gdmc22m_01", 0), ("gdmc23_01", 0), ("gdmc24_b", 0)]
SEEDS, POP, GENS = (0, 1, 2), 12, 20
JUDGES = ["proportion", "rhythm", "features", "light", "door", "walk", "earth"]


def select_plots(st, k, min_run=6, rise=(2, 8)):
    """Up to k plots with a straight street front of at least min_run cells and a ground rise (max - min height
    over the plot) within `rise`; longest front first, then steeper, then lower id. Score-blind."""
    h = st.L["h"]
    out = []
    for pid, cells in groups(st.plots).items():
        by = {}
        for c, d in street_fronts(st, cells):
            by.setdefault(d, []).append(c)
        longest = max((len(r) for d, cs in by.items() for r in runs(cs, d)), default=0)
        up = int(np.ptp(h[cells[:, 0], cells[:, 1]]))
        if longest >= min_run and rise[0] <= up <= rise[1]:
            out.append((-longest, -up, int(pid)))
    return [(pid, -a, -b) for a, b, pid in sorted(out)[:k]]


def contexts(name, seed, k, prof, targets, role, log):
    from city import plan
    try:
        st = plan(name, seed, prof)["state"]
    except Exception as e:                       # a map the planner cannot use: logged, not hidden
        log.append({"role": role, "map": name, "plan_seed": seed, "plot": "", "note": f"plan failed: {e}"})
        return []
    chosen = select_plots(st, k)
    if not chosen:
        log.append({"role": role, "map": name, "plan_seed": seed, "plot": "", "note": "no eligible plot"})
    out = []
    for pid, longest, up in chosen:
        c = plot_context(st, pid, prof, [], targets)
        c.map, c.plan_seed = name, seed
        log.append({"role": role, "map": name, "plan_seed": seed, "plot": pid, "longest_run": longest, "rise": up,
                    "floors": c.info["floors"], "note": ""})
        out.append(c)
    return out


def write(path, rows, fields=None):
    fields = fields or list(rows[0])
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def paired(a, b):
    """Wilcoxon signed-rank of b - a; matched-pairs rank-biserial r; mean and median difference; Cohen's dz."""
    d = np.asarray(b) - np.asarray(a)
    nz = d[d != 0]
    r = rankdata(np.abs(nz))
    rb = float((r[nz > 0].sum() - r[nz < 0].sum()) / r.sum()) if nz.size else 0.0
    return {"n": int(d.size), "p": float(wilcoxon(a, b).pvalue) if nz.size else 1.0, "rank_biserial": round(rb, 3),
            "mean_diff": round(float(d.mean()), 3), "median_diff": round(float(np.median(d)), 3),
            "cohen_dz": round(float(d.mean() / d.std(ddof=1)), 3) if d.std() > 0 else None,
            "better": int((d > 0).sum()), "worse": int((d < 0).sum())}


def no_light(res):
    return mean_score({k: v for k, v in res.items() if k != "light"})


def main():
    C = citypack.load("barcelona", for_tuning=True)
    prof, targets = citypack.profile("barcelona", for_tuning=True), C["house_targets"]
    log = []
    train = [c for m, s in TRAIN for c in contexts(m, s, 1, prof, targets, "train", log)]
    train_maps = {m for m, _ in TRAIN}
    test_maps = sorted(p.name for p in LAYERS.iterdir() if p.name.startswith("gdmc") and p.name not in train_maps)
    test = [c for m in test_maps for c in contexts(m, 0, 3, prof, targets, "test", log)]
    write(RES / "page5_plots.csv", log, ["role", "map", "plan_seed", "plot", "longest_run", "rise", "floors", "note"])
    print(f"{len(train)} training plots, {len(test)} test plots on {len({c.map for c in test})} maps")

    # evolution: one search per seed on all training plots together
    seed_rows, best = [], {}
    for s in SEEDS:
        rows = run(train, GENS, POP, s, out=None)
        best[s] = json.loads(rows[-1]["genome"])
        seed_rows += rows
        print(f"seed {s}: default {rows[0]['default']:.2f}, best {rows[0]['best']:.2f} -> {rows[-1]['best']:.2f}")
    write(RES / "evolution_seeds.csv", seed_rows, ["seed", "generation", "best", "mean", "default", "plot", "genome",
                                                   "scores"])
    write(RES / "evolution.csv", [{"generation": g, **{k: round(float(np.mean([float(r[k]) for r in seed_rows
                                                                               if r["generation"] == g])), 3)
                                                       for k in ("best", "mean", "default")}} for g in range(GENS)])

    # test: default genome vs each seed's evolved genome on every unseen plot
    raw, per_plot = [], []
    for c in test:
        tag = {"map": c.map, "plan_seed": c.plan_seed, "plot": c.pid}
        s, res = evaluate(c, default_genome(c))
        d = {"panel": s, "panel_no_light": no_light(res), **{j: res[j]["score"] for j in JUDGES}}
        raw.append({**tag, "setting": "start", "search_seed": "", **d})
        ev = []
        for seed, g in best.items():
            s, res = evaluate(c, dict(g, floors=int(c.info["floors"])))
            ev.append({"panel": s, "panel_no_light": no_light(res), **{j: res[j]["score"] for j in JUDGES}})
            raw.append({**tag, "setting": "evolved", "search_seed": seed, **ev[-1], "genome": json.dumps(g)})
        per_plot.append({**tag, "start": d, "evolved": {k: float(np.mean([e[k] for e in ev])) for k in d}})
    write(RES / "unseen_plots.csv", raw, ["map", "plan_seed", "plot", "setting", "search_seed", "panel",
                                          "panel_no_light", *JUDGES, "genome"])
    names = {**{j: j.capitalize() for j in JUDGES}, "panel": "Panel", "panel_no_light": "Panel (no light)"}
    write(RES / "unseen.csv", [{"judge": names[k], "setting": st, "mean": round(float(np.mean(v)), 3),
                                "sd": round(float(np.std(v, ddof=1)), 3), "n": len(v)}
                               for k in names for st in ("start", "evolved")
                               for v in [[p[st][k] for p in per_plot]]])

    a, b = [p["start"]["panel"] for p in per_plot], [p["evolved"]["panel"] for p in per_plot]
    maps = sorted({p["map"] for p in per_plot})
    by_map = lambda st, k: [np.mean([p[st][k] for p in per_plot if p["map"] == m]) for m in maps]  # noqa: E731
    stats = {
        "plots": paired(a, b),
        "maps": paired(by_map("start", "panel"), by_map("evolved", "panel")),
        "plots_no_light": paired([p["start"]["panel_no_light"] for p in per_plot],
                                 [p["evolved"]["panel_no_light"] for p in per_plot]),
        "per_seed": {str(s): paired(a, [r["panel"] for r in raw if r["search_seed"] == s]) for s in SEEDS},
        "judges": {j: paired([p["start"][j] for p in per_plot], [p["evolved"][j] for p in per_plot]) for j in JUDGES},
        "genomes": {str(s): g for s, g in best.items()},
        "split": split_note(),
    }
    (RES / "unseen_stats.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps({k: stats[k] for k in ("plots", "maps", "plots_no_light", "split")}, indent=1))


def split_note():
    """Split is loaded only to check what can be judged; nothing from it is used in training or selection."""
    S = citypack.load("split")
    missing = [k for k in ("layout", "house_targets") if not isinstance(S.get(k), dict)]
    return f"not judged: Split pack has no {' and no '.join(missing)}" if missing else "judgeable"


if __name__ == "__main__":
    main()
