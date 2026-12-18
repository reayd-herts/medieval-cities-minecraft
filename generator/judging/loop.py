"""Inner evolutionary loop for houses (architecture.md section 12, MSCAI-23).

    python3 generator/judging/loop.py --city barcelona --generations 5 --pop 8 --seed 0
    python3 generator/judging/loop.py --city barcelona --map toy          # one plot on a flat 32 x 32 map, fast

The plan comes from --plan-seed (default 0), so runs with different --seed evolve houses on the same plot.

A population of house genomes is built one house at a time on the same plot and scored by the panel of
judges (mean of the judges that return a score). The best `elites` go to the next generation unchanged;
the rest are children from an Operator:
  RandomMutation   uniform crossover of two parents, then each gene changed with probability `rate`
  LLMOperator      LMX / OPRO prompt (parents worst to best, with scores and the judges' reasons);
                   needs an injected client(prompt) -> str, never called otherwise
One row per generation is appended to results/elements_houses.csv, with the default genome's score
(elements.default_genome) and each judge's score of the best house.
"""

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))     # run as a script: generator/ on the path

import citypack  # noqa: E402

from judging.elements import (  # noqa: E402
    GENES,
    bounds,
    build_house,
    clean,
    default_genome,
    plot_context,
    random_genome,
    toy_state,
)
from judging.judges import mean_score, panel  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "results" / "elements_houses.csv"
FIELDS = ["city", "map", "plan_seed", "plot", "seed", "operator", "generation", "best", "mean", "default",
          "genome", "reasons", "scores"]


class RandomMutation:
    name = "random"

    def __init__(self, rate=0.3, genes=None):
        self.rate, self.genes = rate, genes or GENES

    def propose(self, parents, n, rng, prof):
        """parents: [(genome, score, results)] best first. Returns n child genomes."""
        top = parents[:max(2, len(parents) // 2)]
        out = []
        for _ in range(n):
            a, b = (top[int(i)][0] for i in rng.integers(len(top), size=2))
            g = {k: (a if rng.random() < 0.5 else b)[k] for k in a}
            for k in g:
                if rng.random() >= self.rate:
                    continue
                kind = self.genes[k][0]
                if kind == "float":
                    lo, hi = bounds(k, prof, self.genes)
                    g[k] = float(np.clip(g[k] + rng.normal(0, 0.2), lo, hi))
                elif kind == "int":
                    lo, hi = bounds(k, prof, self.genes)
                    g[k] = int(np.clip(g[k] + rng.choice([-1, 1]), lo, hi))
                elif kind == "bool":
                    g[k] = not g[k]
                else:
                    g[k] = self.genes[k][1][int(rng.integers(len(self.genes[k][1])))]
            out.append(clean(g, prof, self.genes))
        return out


class LLMOperator:
    """Children from a language model, following LMX (Meyerson et al.) with OPRO's scores in the prompt."""

    name = "llm"

    def __init__(self, client=None, title="a medieval city", n_parents=4, tries=3):
        self.client, self.title, self.n_parents, self.tries = client, title, n_parents, tries

    def prompt(self, parents):
        lines = [f"House settings for {self.title}, sorted from worst to best score (0-10), "
                 "each with the judges' comments. Write one better house as a JSON line."]
        for g, s, res in reversed(parents[:self.n_parents]):
            notes = "; ".join(f"{k}: {r['reason']}" for k, r in res.items() if r["score"] is not None)
            lines += [f"# score {s:.2f}: {notes}", json.dumps(g, sort_keys=True)]
        return "\n".join(lines) + "\n"

    def propose(self, parents, n, rng, prof):
        if self.client is None:
            raise RuntimeError("no language-model client configured: LLMOperator(client=callable(prompt) -> str)")
        out = []
        for _ in range(n * self.tries):
            for line in self.client(self.prompt(parents)).splitlines():
                try:
                    out.append(clean(json.loads(line), prof))
                except (ValueError, KeyError, TypeError):
                    continue                     # LMX: invalid lines are rejected
            if len(out) >= n:
                return out[:n]
        raise RuntimeError(f"language model gave {len(out)} valid children of {n}")


def evaluate(ctx, g, judges=None, build_seed=0, weights=None):
    """(panel mean, {judge: result}) of the house g on ctx's plot. weights: see judges.mean_score."""
    e = build_house(ctx, g, build_seed)
    res = {j.name: j.score(e) for j in judges or panel()}
    return mean_score(res, weights), res


def evaluate_plots(ctxs, g, judges=None, build_seed=0, weights=None):
    """One house style g on several plots: (mean panel score, {judge: {"score": mean, "reason": first plot's}}).
    Each plot keeps its planned number of floors, so the style is the façade and terrain settings only."""
    per = [evaluate(c, dict(g, floors=int(c.info["floors"])), judges, build_seed, weights) for c in ctxs]
    res = {}
    for k, r in per[0][1].items():
        v = [p[1][k]["score"] for p in per if p[1][k]["score"] is not None]
        res[k] = {"score": round(float(np.mean(v)), 3) if v else None, "reason": r["reason"]}
    return round(float(np.nanmean([s for s, _ in per])), 3), res


def run(ctx, generations=5, pop=8, seed=0, operator=None, judges=None, elites=2, out=OUT, tags=None,
        build_seed=0, weights=None, genes=None, start=None):
    """Returns the rows written. weights: the panel's quality-judge weights (judges.mean_score); None: equal. ctx: one plot context, or a list of them (fitness = evaluate_plots).
    `seed` drives the search; every house is built with `build_seed`, so a
    genome's score is the same in every run and generation, and the elites carried over mean the best score
    never falls. MSCAI-29: `genes` (elements.GENES_V2 or genes_for(style)) and `start` (the starting genome
    function, default elements.default_genome) for the v2 search; the defaults give the search as before."""
    rng = np.random.default_rng(seed)
    operator = operator or RandomMutation(genes=genes)
    judges = judges or panel()
    many = isinstance(ctx, (list, tuple))
    one = ctx[0] if many else ctx
    ev = (lambda c, g: evaluate_plots(c, g, judges, build_seed, weights)) if many else \
        (lambda c, g: evaluate(c, g, judges, build_seed, weights))
    base = ev(ctx, (start or default_genome)(one))[0]
    cache = {}

    def score(g):
        key = json.dumps(g, sort_keys=True)
        if key not in cache:
            cache[key] = ev(ctx, g)
        return cache[key]

    population = [random_genome(rng, one.profile, genes) for _ in range(pop)]
    rows = []
    for gen in range(generations):
        scored = sorted(((g, *score(g)) for g in population), key=lambda t: -t[1])
        g, s, res = scored[0]
        pid = "+".join(str(c.pid) for c in ctx) if many else ctx.pid
        rows.append({**(tags or {}), "plot": pid, "seed": seed, "operator": operator.name, "generation": gen,
                     "best": s, "mean": round(float(np.mean([t[1] for t in scored])), 3), "default": base,
                     "genome": json.dumps(g, sort_keys=True),
                     "reasons": json.dumps({k: r["reason"] for k, r in res.items()}),
                     "scores": json.dumps({k: r["score"] for k, r in res.items()})})
        if gen < generations - 1:
            population = [t[0] for t in scored[:elites]] + operator.propose(scored, pop - elites, rng, one.profile)
    if out:
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        new = not out.exists()
        with out.open("a", newline="") as f:
            w = csv.DictWriter(f, FIELDS)
            if new:
                w.writeheader()
            w.writerows({k: r.get(k, "") for k in FIELDS} for r in rows)
    return rows


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--city", default="barcelona")
    a.add_argument("--map", default="gotic256", help="a map in generator/layers/, or 'toy'")
    a.add_argument("--plot", type=int, help="plot id; default a plot with typical frontage (plot_context)")
    a.add_argument("--generations", type=int, default=5)
    a.add_argument("--pop", type=int, default=8)
    a.add_argument("--seed", type=int, default=0, help="seed of the search")
    a.add_argument("--plan-seed", type=int, default=0, help="seed of the city plan (so the plot is the same)")
    a.add_argument("--out", default=str(OUT))
    o = a.parse_args(argv)
    C = citypack.load(o.city, for_tuning=True)          # refuses the held-out city
    prof = citypack.profile(o.city, for_tuning=True)
    if o.map == "toy":
        st = toy_state()
    else:
        from city import plan
        st = plan(o.map, o.plan_seed, prof)["state"]
    try:
        photos = C["photos"]("09")
    except OSError:
        photos = []                                      # photo folder not on this machine
    ctx = plot_context(st, o.plot, prof, photos, C.get("house_targets"))
    rows = run(ctx, o.generations, o.pop, o.seed, out=o.out,
               tags={"city": o.city, "map": o.map, "plan_seed": o.plan_seed})
    for r in rows:
        print(f"generation {r['generation']}: best {r['best']:.2f}, mean {r['mean']:.2f}  {r['genome']}")
    print(f"default genome: {rows[0]['default']:.2f}; best house's reasons: {rows[-1]['reasons']}")
    print(f"-> {o.out}")


if __name__ == "__main__":
    main()
