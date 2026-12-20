"""MSCAI-35: the house experiments again at 2 blocks per metre (bpm 2), with the final generator and panel v2.

    python3 generator/judging/evolve_2x.py maps                     # the upsampled test maps (x2_*, local)
    python3 generator/judging/evolve_2x.py plans barcelona          # plan cache, one plan at a time (~2 min each)
    python3 generator/judging/evolve_2x.py evolve barcelona old_town
    python3 generator/judging/evolve_2x.py evolve split later_town  # E3: the held-out city (for_tuning=False)
    python3 generator/judging/evolve_2x.py cross                    # E2: each city's evolved styles x each targets

The method is evolve_v2's (page-5 search: seeds 0-2, 20 generations, population 12, 2 elites, RandomMutation;
the v2 genome; panel v2), moved to bpm 2 without changing the generator or the judges:
- plans: make_city.plan_for(city, map, seed, "real", bpm=2), cached in generator/cache/plans_2x/ (git-ignored);
- training: one plot per plan on the maps the bpm-2 city was developed on (m1024_06 and m1024_08, plan seeds 0-2);
- test: up to 3 plots per unseen map, plan seed 0: the other m1024 maps and the page-5 test maps upsampled to
  2 blocks per metre (tools/upsample_map.upsample, folders generator/layers/x2_<map>, git-ignored);
- plots: page5.select_plots with its thresholds in metres (front 6 m = 12 cells, rise 2-8 m = 4-16 blocks), of the
  style's zone; old-town plots on blocks built as Roman houses (roman.roman_blocks) are left out, because the house
  genome does not reach them; an old-town plot's floors are the ones building() draws at bpm 2 (2-3), so that
  the judges see the floors that are built;
- genome: elements.genes_for(style) with the genes that are lengths (ground_floor, storey, bay, roof_steps; the
  build settings citypack.per_metre scales) multiplied by bpm; lamp_every stays in blocks, as in the generator.

Writes results/{plots,evolution_seeds,evolution,unseen_plots,unseen_stats}_v2_<style>[_<city>]_2x.{csv,json} and,
for cross, results/cross_city_2x_<style>.{csv,json} (--one-style) or cross_city_2x.{csv,json}; report: results/
experiments_2x.{json,md} (the tables between "## Results" and "## Figures" are replaced; the text kept) and figures.
Held-out cities (held_out in the pack: Split, London) are read with for_tuning=False (MSCAI-37: from the pack).
"""

import argparse
import gzip
import json
import pickle
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import citypack  # noqa: E402
from gotic import groups  # noqa: E402
from style import palette_blocks, style_builds  # noqa: E402

from judging.elements import build_house, default_genome_v2, genes_for, plot_context  # noqa: E402
from judging.evolve_v2 import JUDGES, style_profile, style_targets  # noqa: E402
from judging.judges import mean_score, panel_v2  # noqa: E402
from judging.loop import evaluate, run  # noqa: E402
from judging.page5 import GENS, POP, SEEDS, paired, select_plots, write  # noqa: E402
from judging.page5 import test_maps as page5_test_maps  # noqa: E402

BPM = 2
ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "results"
LAYERS = ROOT / "generator" / "layers"
CACHE = ROOT / "generator" / "cache" / "plans_2x"
TRAIN = [(m, s) for m in ("m1024_06", "m1024_08") for s in (0, 1, 2)]
M1024_TEST = ["m1024_01", "m1024_07", "m1024_10", "m1024_11", "m1024_12"]
LENGTH_GENES = ("ground_floor", "storey", "bay", "roof_steps")
CITIES = tuple(citypack.cities())            # MSCAI-37: every pack (London added), not a fixed list


def held_out(city):
    """MSCAI-37: the pack's held_out flag (Split, London), read from city.json, not a fixed name."""
    return bool(json.loads((citypack.ROOT / city / "city.json").read_text()).get("held_out"))


def test_maps():
    return M1024_TEST + [f"x2_{m}" for m in page5_test_maps()]


def suffix(style, city):
    return f"_v2_{style}" + ("" if city == "barcelona" else f"_{city}") + "_2x"


def make_maps():
    """generator/layers/x2_<map> for every page-5 test map: tools/upsample_map.upsample (k = 2)."""
    sys.path.insert(0, str(ROOT / "tools"))
    from upsample_map import upsample
    for name in page5_test_maps():
        out = LAYERS / f"x2_{name}"
        if (out / "layers.npz").exists():
            continue
        d = np.load(LAYERS / name / "layers.npz")
        raw = upsample({n: d[n] for n in d.files}, BPM)
        out.mkdir(exist_ok=True)
        np.savez_compressed(out / "layers.npz", **raw)
        meta = json.loads((LAYERS / name / "meta.json").read_text())
        meta.update(name=out.name, shape=list(raw["ground_y"].shape), bpm=BPM,
                    source=f"tools/upsample_map.upsample({name}, {BPM}) via judging/evolve_2x.py maps")
        (out / "meta.json").write_text(json.dumps(meta, indent=2))
        print(out, flush=True)


def tune(city):
    return not held_out(city)


def pack(city):
    return citypack.load(city, for_tuning=tune(city), scale="real", bpm=BPM)


def plan(city, name, seed):
    """The bpm-2 plan's state, from the cache or planned now (and cached). Raises if the planner fails."""
    path = CACHE / f"{city}_{name}_{seed}.pkl.gz"
    if path.exists():
        with gzip.open(path, "rb") as f:
            return pickle.load(f)
    fail = path.with_suffix(".failed")
    if fail.exists():                            # a plan that failed before fails again (deterministic)
        raise RuntimeError(fail.read_text())
    import make_city
    try:
        st = make_city.plan_for(city, name, seed, "real", BPM)["state"]
    except Exception as e:
        CACHE.mkdir(parents=True, exist_ok=True)
        fail.write_text(str(e))
        raise
    CACHE.mkdir(parents=True, exist_ok=True)
    with gzip.open(path.with_suffix(".tmp"), "wb", compresslevel=1) as f:
        pickle.dump(st, f, protocol=5)
    path.with_suffix(".tmp").rename(path)
    return st


def all_plans(city, prefix=""):
    for name, seed in [p for p in TRAIN + [(m, 0) for m in test_maps()] if p[0].startswith(prefix)]:
        try:
            plan(city, name, seed)
            print(f"{city} {name} {seed}: ok", flush=True)
        except Exception as e:                   # logged again (as "plan failed") when the contexts are made
            print(f"{city} {name} {seed}: plan failed: {e}", flush=True)


def drawn_floors(pid, lo, hi):
    """The floors gotic_build.building draws for an old-town house at bpm > 1 (its own stream [pid, 29])."""
    return int(np.random.default_rng([int(pid), 29]).integers(lo, hi + 1))


def contexts(city, style, name, seed, k, role, log):
    """Up to k plots of the style's zone on the bpm-2 plan (select_plots in metres), as plot contexts."""
    import roman
    C = pack(city)
    prof = citypack.profile(city, for_tuning=tune(city), scale="real", bpm=BPM)
    sty, build = C["styles"][style], style_builds(C)[style]
    try:
        st = plan(city, name, seed)
    except Exception as e:                       # a map the planner cannot use: logged, not hidden
        log.append({"role": role, "map": name, "plan_seed": seed, "plot": "", "note": f"plan failed: {e}"})
        return []
    plots = groups(st.plots)
    romans = roman.roman_blocks(st, build["roman_share"]) if style == "old_town" and build.get("roman_share") \
        else set()
    if style == "old_town":
        zone = lambda p: st.walled[tuple(plots[p][0])] and int(st.block[tuple(plots[p][0])]) not in romans  # noqa: E731
    else:
        zone = lambda p: not st.walled[tuple(plots[p][0])]  # noqa: E731
    chosen = [c for c in select_plots(st, 10 ** 6, min_run=6 * BPM, rise=(2 * BPM, 8 * BPM)) if zone(c[0])][:k]
    if not chosen:
        log.append({"role": role, "map": name, "plan_seed": seed, "plot": "", "note": f"no eligible {style} plot"})
    out = []
    for pid, longest, up in chosen:
        c = plot_context(st, pid, style_profile(prof, sty), [], style_targets(sty), style=style, build=build,
                         palette=palette_blocks(sty))
        if build.get("floors_range"):            # bpm > 1: building() draws the floors in the range
            c.info = dict(c.info, floors=drawn_floors(pid, *build["floors_range"]))
        c.map, c.plan_seed = name, seed
        log.append({"role": role, "map": name, "plan_seed": seed, "plot": pid, "longest_run": longest, "rise": up,
                    "floors": c.info["floors"], "note": ""})
        out.append(c)
    return out


def genes_2x(sty):
    g = genes_for(sty)
    for k in LENGTH_GENES:
        kind, lo, hi = g[k]
        g[k] = (kind, lo * BPM, hi * BPM)
    return g


def evolve(city, style, seeds=SEEDS, gens=GENS, pop=POP, test=None):
    sfx = suffix(style, city)
    C = pack(city)
    genes, judges, log = genes_2x(C["styles"][style]), panel_v2(), []
    train = [c for m, s in TRAIN for c in contexts(city, style, m, s, 1, "train", log)]
    print(f"{city} {style}: {len(train)} training plots", flush=True)
    seed_rows, best = [], {}
    for s in seeds:
        rows = run(train, gens, pop, s, judges=judges, out=None, genes=genes, start=default_genome_v2)
        best[s] = json.loads(rows[-1]["genome"])
        seed_rows += rows
        print(f"seed {s}: start {rows[0]['default']:.2f}, best {rows[0]['best']:.2f} -> {rows[-1]['best']:.2f}",
              flush=True)
    write(RES / f"evolution_seeds{sfx}.csv", seed_rows, ["seed", "generation", "best", "mean", "default", "plot",
                                                         "genome", "scores"])
    write(RES / f"evolution{sfx}.csv", [{"generation": g, **{k: round(float(np.mean(
        [float(r[k]) for r in seed_rows if r["generation"] == g])), 3) for k in ("best", "mean", "default")}}
        for g in range(gens)])

    del train                                    # the test plans are loaded one map at a time (memory)
    raw, per_plot = [], []
    for c in (c for m in (test or test_maps()) for c in contexts(city, style, m, 0, 3, "test", log)):
        tag = {"map": c.map, "plan_seed": c.plan_seed, "plot": c.pid}
        s, res = evaluate(c, default_genome_v2(c), judges)
        d = {"panel": s, **{j: res[j]["score"] for j in JUDGES}}
        raw.append({**tag, "setting": "start", "search_seed": "", **d, "genome": json.dumps(default_genome_v2(c))})
        ev = []
        for seed, g in best.items():
            s, res = evaluate(c, dict(g, floors=int(c.info["floors"])), judges)
            ev.append({"panel": s, **{j: res[j]["score"] for j in JUDGES}})
            raw.append({**tag, "setting": "evolved", "search_seed": seed, **ev[-1], "genome": json.dumps(g)})
        mean = lambda vs: float(np.mean(vs)) if all(v is not None for v in vs) else None  # noqa: E731
        per_plot.append({**tag, "start": d, "evolved": {k: mean([e[k] for e in ev]) for k in d}})
    write(RES / f"plots{sfx}.csv", log, ["role", "map", "plan_seed", "plot", "longest_run", "rise", "floors", "note"])
    print(f"{len(per_plot)} test plots on {len({p['map'] for p in per_plot})} maps", flush=True)
    write(RES / f"unseen_plots{sfx}.csv", raw, ["map", "plan_seed", "plot", "setting", "search_seed", "panel", *JUDGES,
                                                "genome"])
    stats = {"city": city, "style": style, "panel": "v2", "bpm": BPM, "train": TRAIN,
             "search": {"seeds": list(seeds), "generations": gens, "pop": pop}, **summary(per_plot),
             "genomes": {str(s): g for s, g in best.items()}}
    (RES / f"unseen_stats{sfx}.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps({k: stats[k] for k in ("plots", "maps", "start_mean", "evolved_mean")}, indent=1))
    return stats


def summary(per_plot):
    """Wilcoxon signed-rank (page5.paired) of evolved against start, per plot and per map (means of the map's plots),
    for the panel and for each judge that scores every plot."""
    maps = sorted({p["map"] for p in per_plot})
    by_map = lambda st, k: [np.mean([p[st][k] for p in per_plot if p["map"] == m]) for m in maps]  # noqa: E731
    judged = [j for j in JUDGES if all(p["start"][j] is not None and p["evolved"][j] is not None for p in per_plot)]
    mean = lambda st, k: round(float(np.mean([p[st][k] for p in per_plot])), 3)  # noqa: E731
    return {"plots": paired([p["start"]["panel"] for p in per_plot], [p["evolved"]["panel"] for p in per_plot]),
            "maps": paired(by_map("start", "panel"), by_map("evolved", "panel")),
            "start_mean": mean("start", "panel"), "evolved_mean": mean("evolved", "panel"),
            "judges": {j: {**paired([p["start"][j] for p in per_plot], [p["evolved"][j] for p in per_plot]),
                           "start_mean": mean("start", j), "evolved_mean": mean("evolved", j)} for j in judged}}


def cross(cities=CITIES, styles=("old_town", "later_town"), maps=None):
    """E2: on each city's test plots of a style, every city's evolved genomes of that style, scored against every
    city's targets (panel v2). Writes cross_city_2x.csv (style, plots, targets, genomes: mean over plots of the mean
    over that city's three genomes) and cross_city_2x.json (own genomes against each other city's, per plot, under
    own targets, on own plots; Wilcoxon signed-rank)."""
    G = {(c, s): json.loads((RES / f"unseen_stats{suffix(s, c)}.json").read_text())["genomes"]
         for c in cities for s in styles}
    rows, out = [], {}
    for s in styles:
        T = {c: style_targets(pack(c)["styles"][s]) for c in cities}
        for pc in cities:
            score = {(t, gc): [] for t in cities for gc in cities}
            for c in (c for m in (maps or test_maps()) for c in contexts(pc, s, m, 0, 3, "test", [])):
                per = {k: [] for k in score}
                for gc in cities:
                    for g in G[(gc, s)].values():
                        e = build_house(c, dict(g, floors=int(c.info["floors"])))
                        for t in cities:
                            e.targets = T[t]
                            per[(t, gc)].append(mean_score({j.name: j.score(e) for j in panel_v2()}))
                for k in score:
                    score[k].append(float(np.mean(per[k])))
            for (t, gc), v in score.items():
                rows.append({"style": s, "plots": pc, "targets": t, "genomes": gc, "mean": round(float(np.mean(v)), 3),
                             "sd": round(float(np.std(v, ddof=1)), 3), "n": len(v)})
            for other in (gc for gc in cities if gc != pc):
                out[f"{s}_plots_{pc}_targets_{pc}_vs_{other}"] = {"style": s, "own": pc, "other": other,
                                                                   **paired(score[(pc, other)], score[(pc, pc)])}
            print(f"{s} {pc}: {len(score[(pc, pc)])} plots", flush=True)
    name = "cross_city_2x" + ("" if len(styles) > 1 else f"_{styles[0]}")
    write(RES / f"{name}.csv", rows)
    (RES / f"{name}.json").write_text(json.dumps(out, indent=1))
    return rows


SETS = [(c, s) for c in CITIES for s in ("old_town", "later_town")]
IMG = ROOT / "docs" / "img"


def report():
    """E5: results/experiments_2x.json and .md from the files above; docs/img/experiments_2x_unseen.png (start
    against evolved per plot, one panel per city and design set) and cross_city_2x.png (E2 heat tables)."""
    import csv

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    S = {f"{c}_{s}": json.loads((RES / f"unseen_stats{suffix(s, c)}.json").read_text()) for c, s in SETS
         if (RES / f"unseen_stats{suffix(s, c)}.json").exists()}
    names = [n for n in ("cross_city_2x", "cross_city_2x_old_town", "cross_city_2x_later_town")
             if (RES / f"{n}.csv").exists()]
    cross_rows = [r for n in names for r in csv.DictReader((RES / f"{n}.csv").open())]
    cross_p = {k: v for n in names for k, v in json.loads((RES / f"{n}.json").read_text()).items()}
    out = {"bpm": BPM, "train": TRAIN, "test_maps": test_maps(), "sets": {}, "cross": {}}
    for k, st in S.items():
        out["sets"][k] = {x: st[x] for x in ("plots", "maps", "start_mean", "evolved_mean", "judges")}
        c, sty = k.split("_", 1)
        out["sets"][k].update(decompose(list(csv.DictReader((RES / f"unseen_plots{suffix(sty, c)}.csv").open()))))
    for s in ("old_town", "later_town"):
        rows = [r for r in cross_rows if r["style"] == s and r["plots"] == r["targets"]]
        tab = {t: {r["genomes"]: float(r["mean"]) for r in rows if r["targets"] == t} for t in CITIES}
        out["cross"][s] = {"own_plots_table": tab, "own_best": {t: max(v, key=v.get) == t for t, v in tab.items() if v},
                           "tests": {k: v for k, v in cross_p.items() if v["style"] == s}}
    (RES / "experiments_2x.json").write_text(json.dumps(out, indent=1))
    md, path = markdown(out), RES / "experiments_2x.md"
    if path.exists() and "## Results" in path.read_text() and "## Figures" in path.read_text():
        text = path.read_text()               # keep the hand-written text around the tables
        md = text[:text.index("## Results")] + "## Results\n\n" + md + "\n" + text[text.index("## Figures"):]
    path.write_text(md)

    # figures: flat matplotlib, no textures
    IMG.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(len(CITIES), 2, figsize=(9, 3.2 * len(CITIES)), sharey=True, squeeze=False)
    for ax, (c, s) in zip(axes.flat, SETS):
        path = RES / f"unseen_plots{suffix(s, c)}.csv"
        ax.set_title(f"{c.capitalize()}, {s.replace('_', ' ')}", fontsize=10)
        if not path.exists():
            ax.set_axis_off()
            continue
        raw = list(csv.DictReader(path.open()))
        keys = sorted({(r["map"], r["plot"]) for r in raw})
        of = lambda k, st, raw=raw: [float(r["panel"]) for r in raw  # noqa: E731
                            if (r["map"], r["plot"]) == k and r["setting"] == st]
        a = [of(k, "start")[0] for k in keys]
        b = [float(np.mean(of(k, "evolved"))) for k in keys]
        for y0, y1 in zip(a, b):
            ax.plot([1, 2], [y0, y1], color="#bbbbbb", lw=0.6, zorder=1)
        ax.boxplot([a, b], tick_labels=["start", "evolved"], widths=0.4, zorder=2)
        st = S[f"{c}_{s}"]["plots"]
        ax.text(0.02, 0.03, f"n {st['n']}, better {st['better']}, worse {st['worse']}\np {st['p']:.2g}, "
                f"r {st['rank_biserial']}", transform=ax.transAxes, fontsize=8)
        ax.set_ylabel("panel v2 score (0-10)")
    fig.suptitle("Unseen plots at 2 blocks per metre: starting against evolved house settings", fontsize=11)
    fig.tight_layout()
    fig.savefig(IMG / "experiments_2x_unseen.png", dpi=120)
    plt.close(fig)
    if cross_rows:
        fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
        for ax, s in zip(axes, ("old_town", "later_town")):
            tab = out["cross"][s]["own_plots_table"]
            M = np.array([[tab[t].get(g, np.nan) for g in CITIES] for t in CITIES])
            ax.imshow(M, cmap="Blues", vmin=np.nanmin(M) - 0.3, vmax=np.nanmax(M) + 0.1)
            for i in range(len(CITIES)):
                j = int(np.nanargmax(M[i]))
                for jj in range(len(CITIES)):
                    ax.text(jj, i, f"{M[i, jj]:.2f}", ha="center", va="center", fontsize=9,
                            fontweight="bold" if jj == j else "normal")
            ax.set_xticks(range(len(CITIES)), [c.capitalize() for c in CITIES])
            ax.set_yticks(range(len(CITIES)), [c.capitalize() for c in CITIES])
            ax.set_xlabel("evolved settings of")
            ax.set_ylabel("targets and plots of")
            ax.set_title(s.replace("_", " "), fontsize=10)
        fig.suptitle("Cross-city check at 2 blocks per metre (panel v2; row best in bold)", fontsize=11)
        fig.tight_layout()
        fig.savefig(IMG / "cross_city_2x.png", dpi=120)
        plt.close(fig)
    return out


def decompose(raw):
    """From one unseen_plots file: per plot (start; evolved = mean over the search seeds) the panel's two parts,
    the gate (product of door, walk, earth / 10) and the mean of the quality judges that scored
    (judges.mean_score), each start against evolved; and the panel on the m1024 test maps only."""
    from judging.judges import GATES

    def parts(r):
        q = [float(r[j]) for j in JUDGES if j not in GATES and r[j] not in ("", None)]
        return float(np.prod([float(r[g]) / 10 for g in GATES])), float(np.mean(q)), float(r["panel"])
    keys = sorted({(r["map"], r["plot"]) for r in raw})
    per = {}
    for key in keys:
        rs = [r for r in raw if (r["map"], r["plot"]) == key]
        st = parts(next(r for r in rs if r["setting"] == "start"))
        ev = np.mean([parts(r) for r in rs if r["setting"] == "evolved"], axis=0)
        per[key] = (st, ev)
    col = lambda i, w, ks=keys: [per[k][w][i] for k in ks]  # noqa: E731
    mean = lambda v: round(float(np.mean(v)), 3)  # noqa: E731
    out = {f"{n}_part": {**paired(col(i, 0), col(i, 1)), "start_mean": mean(col(i, 0)), "evolved_mean": mean(col(i, 1))}
           for i, n in ((0, "gate"), (1, "quality"))}
    mk = [k for k in keys if k[0].startswith("m1024")]
    maps = sorted({k[0] for k in mk})
    by_map = lambda w: [float(np.mean([per[k][w][2] for k in mk if k[0] == m])) for m in maps]  # noqa: E731
    out["m1024_only"] = {"plots": paired(col(2, 0, mk), col(2, 1, mk)), "maps": paired(by_map(0), by_map(1)),
                         "start_mean": mean(col(2, 0, mk)), "evolved_mean": mean(col(2, 1, mk))}
    return out


def markdown(out):
    """The tables of experiments_2x.md (the text around them is written by hand after a run)."""
    f = lambda d: f"{d['p']:.3g}"  # noqa: E731
    L = ["### E1 and E3: starting against evolved house settings on unseen plots", "",
         "| City | design set | plots | start mean | evolved mean | better / worse | p (plots) | r | maps | p (maps) "
         "| r (maps) |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, d in out["sets"].items():
        c, s = k.split("_", 1)
        P, M = d["plots"], d["maps"]
        L.append(f"| {c} | {s} | {P['n']} | {d['start_mean']} | {d['evolved_mean']} | {P['better']} / {P['worse']} | "
                 f"{f(P)} | {P['rank_biserial']} | {M['n']} | {f(M)} | {M['rank_biserial']} |")
    L += ["", "#### The panel's two parts and the m1024 maps alone", "",
          "Panel = gate (door x walk x earth / 1000) x mean of the quality judges that score. Per plot, start -> "
          "evolved means, Wilcoxon p, better / worse. m1024 only: the five full-size bpm-2 test maps.", "",
          "| Set | gate | quality mean | m1024 only: plots, start -> evolved | better / worse | p (plots) "
          "| p (maps, n 5) |",
          "|---|---|---|---|---|---|---|"]
    for k, d in out["sets"].items():
        g, q, m = d["gate_part"], d["quality_part"], d["m1024_only"]
        L.append(f"| {k} | {g['start_mean']} -> {g['evolved_mean']} (p {f(g)}; {g['better']}/{g['worse']}) | "
                 f"{q['start_mean']} -> {q['evolved_mean']} (p {f(q)}; {q['better']}/{q['worse']}) | "
                 f"{m['plots']['n']}, {m['start_mean']} -> {m['evolved_mean']} | {m['plots']['better']} / "
                 f"{m['plots']['worse']} | {f(m['plots'])} | {f(m['maps'])} |")
    L += ["", "#### Per judge (mean start -> evolved; Wilcoxon p; better / worse plots)", ""]
    judges = [j for j in JUDGES if any(j in d["judges"] for d in out["sets"].values())]
    L += ["| Set | " + " | ".join(judges) + " |", "|---" * (len(judges) + 1) + "|"]
    for k, d in out["sets"].items():
        cells = []
        for j in judges:
            v = d["judges"].get(j)
            cells.append("-" if v is None else f"{v['start_mean']} -> {v['evolved_mean']} (p {f(v)}; "
                         f"{v['better']}/{v['worse']})")
        L.append(f"| {k} | " + " | ".join(cells) + " |")
    L += ["", "### E2: cross-city (each city's own test plots and targets; mean panel v2 score)", ""]
    for s, d in out["cross"].items():
        tab = d["own_plots_table"]
        L += [f"**{s}** (rows: targets and plots of; columns: evolved settings of)", "",
              "| | " + " | ".join(CITIES) + " | own best |", "|---" * (len(CITIES) + 2) + "|"]
        L += [f"| {t} | " + " | ".join(f"{tab[t].get(g, float('nan')):.3f}" for g in CITIES) +
              f" | {'yes' if d['own_best'].get(t) else 'no'} |" for t in CITIES if tab.get(t)]
        L += ["", "| own against other (own plots, own targets) | n | own better / worse | p | r |",
              "|---|---|---|---|---|"]
        L += [f"| {v['own']} vs {v['other']} | {v['n']} | {v['better']} / {v['worse']} | {f(v)} | "
              f"{v['rank_biserial']} |" for v in d["tests"].values()]
        L.append("")
    return "\n".join(L) + "\n"


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("cmd", choices=["maps", "plans", "evolve", "cross", "report"])
    a.add_argument("city", nargs="?", default="barcelona", choices=CITIES)
    a.add_argument("style", nargs="?", default="old_town", choices=["old_town", "later_town"])
    a.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS))
    a.add_argument("--generations", type=int, default=GENS)
    a.add_argument("--pop", type=int, default=POP)
    a.add_argument("--test", nargs="+", help="test maps (default test_maps())")
    a.add_argument("--one-style", action="store_true", help="cross: only the given style (cross_city_2x_<style>.*)")
    a.add_argument("--prefix", default="", help="plans: only the maps whose name starts with this")
    o = a.parse_args(argv)
    if o.cmd == "maps":
        return make_maps()
    if o.cmd == "plans":
        return all_plans(o.city, o.prefix)
    if o.cmd == "report":
        return report()
    if o.cmd == "cross":
        return cross(styles=(o.style,) if o.one_style else ("old_town", "later_town"), maps=o.test)
    return evolve(o.city, o.style, tuple(o.seeds), o.generations, o.pop, o.test)


if __name__ == "__main__":
    main()
