"""MSCAI-29: the house search with panel v2, one search per design set (Barcelona old_town and later_town).

    python3 generator/judging/evolve_v2.py --style old_town      # about 15 minutes
    python3 generator/judging/evolve_v2.py --style later_town

Same settings as page 5 (page5.py: seeds 0-2, 20 generations, population 12, 2 elites, RandomMutation), with
the v2 genome (elements.genes_for(style): the page-5 genes, the detail and old-town genes and the palette wall
block) and panel v2 (judges.panel_v2). Plans are the real-scale plans of make_city (1 block = 1 m). Plots are
chosen by page5.select_plots (score-blind), keeping the plots of the style's zone: inside the Roman wall for
old_town, outside for later_town. Training: one plot per page-5 training plan (page5.TRAIN); test: up to 3 plots
per unseen map (page5.test_maps), plan seed 0. The judges see the style's targets with its photo palette, and
old_town plots a profile whose floor shares are the style's (3-4 storeys).

Writes (never the page-5 files): results/evolution_v2_<style>.csv, evolution_seeds_v2_<style>.csv,
plots_v2_<style>.csv, unseen_plots_v2_<style>.csv, unseen_stats_v2_<style>.json (Wilcoxon signed-rank, start
against evolved, per plot and per map, panel v2 and each judge). Barcelona only; Split is never read.
"""

import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import citypack  # noqa: E402
from gotic import groups  # noqa: E402
from style import palette_blocks, style_builds  # noqa: E402

from judging.elements import default_genome_v2, genes_for, plot_context  # noqa: E402
from judging.judges import panel_v2  # noqa: E402
from judging.loop import evaluate, run  # noqa: E402
from judging.page5 import GENS, POP, SEEDS, TRAIN, paired, select_plots, test_maps, write  # noqa: E402

CITY = "barcelona"
RES = Path(__file__).resolve().parents[2] / "results"
JUDGES = ["proportion", "rhythm", "features", "light", "door", "walk", "earth", "colour", "detail", "old_town"]


def style_targets(sty):
    """The style's house targets with the Lab centres of its photo palette (sky clusters left out)."""
    cols = [c for c in (sty.get("palette") or {}).get("colours", []) if c["share"] >= 0.1 and c["lab_distance"] <= 20]
    return {**sty["house_targets"], "palette_lab": [c["lab"] for c in cols]}


def style_profile(prof, sty):
    if not sty.get("floors"):
        return prof
    return SimpleNamespace(**{**vars(prof), "floors": {int(k): v for k, v in sty["floors"].items()}})


PLANS = {}


def contexts(city, style, name, seed, k, role, log):
    import make_city
    C = citypack.load(city, for_tuning=True, scale="real")
    prof = citypack.profile(city, for_tuning=True, scale="real")
    sty = C["styles"][style]
    try:
        if (city, name, seed) not in PLANS:          # the two styles' plots come from one plan per map
            PLANS[(city, name, seed)] = make_city.plan_for(city, name, seed, "real")["state"]
        st = PLANS[(city, name, seed)]
    except Exception as e:                       # a map the planner cannot use: logged, not hidden
        log.append({"role": role, "map": name, "plan_seed": seed, "plot": "", "note": f"plan failed: {e}"})
        return []
    plots = groups(st.plots)
    zone = (lambda p: st.walled[tuple(plots[p][0])]) if style == "old_town" else \
        (lambda p: not st.walled[tuple(plots[p][0])])
    chosen = [c for c in select_plots(st, 10 ** 6) if zone(c[0])][:k]
    if not chosen:
        log.append({"role": role, "map": name, "plan_seed": seed, "plot": "", "note": f"no eligible {style} plot"})
    out = []
    for pid, longest, up in chosen:
        c = plot_context(st, pid, style_profile(prof, sty), [], style_targets(sty), style=style,
                         build=style_builds(C)[style], palette=palette_blocks(sty))
        c.map, c.plan_seed = name, seed
        log.append({"role": role, "map": name, "plan_seed": seed, "plot": pid, "longest_run": longest, "rise": up,
                    "floors": c.info["floors"], "note": ""})
        out.append(c)
    return out


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--style", required=True, choices=["old_town", "later_town"])
    a.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS))
    a.add_argument("--generations", type=int, default=GENS)
    a.add_argument("--pop", type=int, default=POP)
    a.add_argument("--test", nargs="+", help="test maps (default page5.test_maps())")
    o = a.parse_args(argv)
    style, sfx = o.style, f"_v2_{o.style}"
    C = citypack.load(CITY, for_tuning=True, scale="real")
    genes = genes_for(C["styles"][style])
    judges = panel_v2()
    log = []
    train = [c for m, s in TRAIN for c in contexts(CITY, style, m, s, 1, "train", log)]
    test = [c for m in (o.test or test_maps()) for c in contexts(CITY, style, m, 0, 3, "test", log)]
    write(RES / f"plots{sfx}.csv", log, ["role", "map", "plan_seed", "plot", "longest_run", "rise", "floors", "note"])
    print(f"{style}: {len(train)} training plots, {len(test)} test plots on {len({c.map for c in test})} maps",
          flush=True)

    seed_rows, best = [], {}
    for s in o.seeds:
        rows = run(train, o.generations, o.pop, s, judges=judges, out=None, genes=genes, start=default_genome_v2)
        best[s] = json.loads(rows[-1]["genome"])
        seed_rows += rows
        print(f"seed {s}: start {rows[0]['default']:.2f}, best {rows[0]['best']:.2f} -> {rows[-1]['best']:.2f}",
              flush=True)
    write(RES / f"evolution_seeds{sfx}.csv", seed_rows, ["seed", "generation", "best", "mean", "default", "plot",
                                                         "genome", "scores"])
    write(RES / f"evolution{sfx}.csv", [{"generation": g, **{k: round(float(np.mean(
        [float(r[k]) for r in seed_rows if r["generation"] == g])), 3) for k in ("best", "mean", "default")}}
        for g in range(o.generations)])

    raw, per_plot = [], []
    for c in test:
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
    write(RES / f"unseen_plots{sfx}.csv", raw, ["map", "plan_seed", "plot", "setting", "search_seed", "panel", *JUDGES,
                                                "genome"])
    maps = sorted({p["map"] for p in per_plot})
    by_map = lambda st, k: [np.mean([p[st][k] for p in per_plot if p["map"] == m]) for m in maps]  # noqa: E731
    judged = [j for j in JUDGES if all(p["start"][j] is not None and p["evolved"][j] is not None for p in per_plot)]
    stats = {
        "city": CITY, "style": style, "panel": "v2",
        "search": {"seeds": list(o.seeds), "generations": o.generations, "pop": o.pop},
        "plots": paired([p["start"]["panel"] for p in per_plot], [p["evolved"]["panel"] for p in per_plot]),
        "maps": paired(by_map("start", "panel"), by_map("evolved", "panel")),
        "start_mean": round(float(np.mean([p["start"]["panel"] for p in per_plot])), 3),
        "evolved_mean": round(float(np.mean([p["evolved"]["panel"] for p in per_plot])), 3),
        "judges": {j: {**paired([p["start"][j] for p in per_plot], [p["evolved"][j] for p in per_plot]),
                       "start_mean": round(float(np.mean([p["start"][j] for p in per_plot])), 3),
                       "evolved_mean": round(float(np.mean([p["evolved"][j] for p in per_plot])), 3)}
                   for j in judged},
        "genomes": {str(s): g for s, g in best.items()},
    }
    (RES / f"unseen_stats{sfx}.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps({k: stats[k] for k in ("plots", "maps", "start_mean", "evolved_mean")}, indent=1))


if __name__ == "__main__":
    main()
