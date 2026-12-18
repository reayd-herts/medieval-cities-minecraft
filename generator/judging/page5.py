"""Page 5 experiment (MSCAI-14): do evolved house settings beat the starting settings on unseen maps?

    python3 generator/judging/page5.py                 # about 5 minutes; writes the results/ files below
    python3 generator/judging/page5.py --city florence # same experiment with Florence's profile and targets
    python3 generator/judging/page5.py --cross         # each city's evolved genomes against both cities' targets
    python3 generator/judging/page5.py --city split --final            # held-out final test (MSCAI-16)
    python3 generator/judging/page5.py --cross --final --cities barcelona,florence,split   # 3 x 3 check

Training: one house style (genome) is scored on every training plot; fitness = mean panel score. Training
plots come from development maps only (TRAIN). Test: every other GDMC map in generator/layers/, plan seed 0,
up to 3 plots each, chosen by the same rule (select_plots), which looks only at the plan, never at a score.
Each plot keeps its planned number of floors in both settings (evaluate_plots), so floors are not a confound.
Split is the held-out test city. Its pack is read only with --final (for_tuning=False), which changes nothing
in the method (frozen at git tag method-freeze): same plot rule, training and test maps, search and judges.
Without --final the held-out pack is refused (citypack.load(..., for_tuning=True)).

Writes: results/evolution.csv (mean over seeds), evolution_seeds.csv, page5_plots.csv (plots used),
unseen_plots.csv (raw: one row per plot, setting and search seed), unseen.csv (judge,setting,mean,sd,n),
unseen_stats.json (Wilcoxon signed-rank tests and effect sizes). For a city other than Barcelona every file
name gets a _<city> suffix (results/evolution_florence.csv, ...), so the Barcelona files stay as they are.
--cross writes results/cross_city.csv and cross_city.json from both cities' unseen_stats files; with --cities
naming three cities, cross_city_3.csv and cross_city_3.json.
"""

import argparse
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

from judging.elements import build_house, default_genome, plot_context, street_fronts  # noqa: E402
from judging.judges import mean_score, panel  # noqa: E402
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


def suffix(city):
    return "" if city == "barcelona" else f"_{city}"


def test_maps(train=TRAIN):
    names = {m for m, _ in train}
    return sorted(p.name for p in LAYERS.iterdir() if p.name.startswith("gdmc") and p.name not in names)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--city", default="barcelona")
    a.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS))
    a.add_argument("--generations", type=int, default=GENS)
    a.add_argument("--pop", type=int, default=POP)
    a.add_argument("--train", nargs="+", help="training plans as map:plan_seed (default TRAIN)")
    a.add_argument("--test", nargs="+", help="test maps (default every other gdmc map)")
    a.add_argument("--cross", action="store_true", help="cross-city check from the saved genomes, then stop")
    a.add_argument("--cities", default="barcelona,florence", help="cities for --cross, comma-separated")
    a.add_argument("--final", action="store_true",
                   help="held-out final test: read the packs with for_tuning=False (method unchanged)")
    o = a.parse_args(argv)
    tune = not o.final
    if o.cross:
        return cross(tuple(o.cities.split(",")), tune)
    city, sfx, seeds, gens = o.city, suffix(o.city), tuple(o.seeds), o.generations
    TR = [(m, int(s)) for m, s in (t.split(":") for t in o.train)] if o.train else TRAIN
    C = citypack.load(city, for_tuning=tune)              # refuses the held-out city unless --final
    prof, targets = citypack.profile(city, for_tuning=tune), C["house_targets"]
    log = []
    train = [c for m, s in TR for c in contexts(m, s, 1, prof, targets, "train", log)]
    test = [c for m in (o.test or test_maps(TR)) for c in contexts(m, 0, 3, prof, targets, "test", log)]
    write(RES / f"page5_plots{sfx}.csv", log, ["role", "map", "plan_seed", "plot", "longest_run", "rise", "floors", "note"])
    print(f"{len(train)} training plots, {len(test)} test plots on {len({c.map for c in test})} maps")

    # evolution: one search per seed on all training plots together
    seed_rows, best = [], {}
    for s in seeds:
        rows = run(train, gens, o.pop, s, out=None)
        best[s] = json.loads(rows[-1]["genome"])
        seed_rows += rows
        print(f"seed {s}: default {rows[0]['default']:.2f}, best {rows[0]['best']:.2f} -> {rows[-1]['best']:.2f}")
    write(RES / f"evolution_seeds{sfx}.csv", seed_rows, ["seed", "generation", "best", "mean", "default", "plot", "genome",
                                                   "scores"])
    write(RES / f"evolution{sfx}.csv", [{"generation": g, **{k: round(float(np.mean([float(r[k]) for r in seed_rows
                                                                               if r["generation"] == g])), 3)
                                                       for k in ("best", "mean", "default")}} for g in range(gens)])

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
    write(RES / f"unseen_plots{sfx}.csv", raw, ["map", "plan_seed", "plot", "setting", "search_seed", "panel",
                                          "panel_no_light", *JUDGES, "genome"])
    names = {**{j: j.capitalize() for j in JUDGES}, "panel": "Panel", "panel_no_light": "Panel (no light)"}
    write(RES / f"unseen{sfx}.csv", [{"judge": names[k], "setting": st, "mean": round(float(np.mean(v)), 3),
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
        "per_seed": {str(s): paired(a, [r["panel"] for r in raw if r["search_seed"] == s]) for s in seeds},
        "judges": {j: paired([p["start"][j] for p in per_plot], [p["evolved"][j] for p in per_plot]) for j in JUDGES},
        "genomes": {str(s): g for s, g in best.items()},
        "city": city, "search": {"seeds": list(seeds), "generations": gens, "pop": o.pop},
        "split": split_note(),
    }
    (RES / f"unseen_stats{sfx}.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps({k: stats[k] for k in ("plots", "maps", "plots_no_light", "split")}, indent=1))


def cross(cities=("barcelona", "florence"), tune=True):
    """Likeness check: on each city's test plots (same rule and maps as main), build every saved evolved genome
    of both cities once and score it against both cities' targets. If the targets carry the style, each city's
    genomes should score best against its own targets. Writes cross_city.csv (one row per plots, targets,
    genomes) and cross_city.json (Wilcoxon: own genomes against the other city's, per plot, under own targets)."""
    G = {c: json.loads((RES / f"unseen_stats{suffix(c)}.json").read_text())["genomes"] for c in cities}
    T = {c: citypack.load(c, for_tuning=tune)["house_targets"] for c in cities}
    rows, out = [], {}
    for pc in cities:
        prof = citypack.profile(pc, for_tuning=tune)
        test = [c for m in test_maps() for c in contexts(m, 0, 3, prof, T[pc], "test", [])]
        score = {(t, gc): [] for t in cities for gc in cities}           # per plot: mean over that city's genomes
        for c in test:
            per = {k: [] for k in score}
            for gc in cities:
                for g in G[gc].values():
                    e = build_house(c, dict(g, floors=int(c.info["floors"])))
                    for t in cities:
                        e.targets = T[t]
                        per[(t, gc)].append(mean_score({j.name: j.score(e) for j in panel()}))
            for k in score:
                score[k].append(float(np.mean(per[k])))
        for (t, gc), v in score.items():
            rows.append({"plots": pc, "targets": t, "genomes": gc, "mean": round(float(np.mean(v)), 3),
                         "sd": round(float(np.std(v, ddof=1)), 3), "n": len(v)})
        for t in cities:
            for other in (gc for gc in cities if gc != t):
                key = f"plots_{pc}_targets_{t}" + ("" if len(cities) == 2 else f"_vs_{other}")
                out[key] = {"own": t, "other": other, **paired(score[(t, other)], score[(t, t)])}
    name = "cross_city" if len(cities) == 2 else f"cross_city_{len(cities)}"
    write(RES / f"{name}.csv", rows)
    (RES / f"{name}.json").write_text(json.dumps(out, indent=1))
    print("\n".join(f"{r['plots']:>9} plots, {r['targets']:>9} targets, {r['genomes']:>9} genomes: {r['mean']:.2f}"
                    for r in rows))
    return rows


def split_note():
    """Split is loaded only to check what can be judged; nothing from it is used in training or selection."""
    S = citypack.load("split")
    missing = [k for k in ("layout", "house_targets") if not isinstance(S.get(k), dict)]
    return f"not judged: Split pack has no {' and no '.join(missing)}" if missing else "judgeable"


if __name__ == "__main__":
    main()
