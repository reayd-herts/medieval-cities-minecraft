"""MSCAI-40: a vision-model fitness judge for one house, evolved for a few generations (proof of method).

    python3 tools/vision_evolve.py --dry-run                      # fake judge, no network (tests, local check)
    python3 tools/vision_evolve.py --generations 10 --population 6 # real judge: needs ANTHROPIC_API_KEY

One design set (Barcelona later_town, 2 blocks per metre), one plot: the first training plot evolve_2x picks
(make_city.plan_for on m1024_06, plan seed 0; page5.select_plots). Each house is built alone (elements.build_house)
and drawn twice with flat block colours (tools/block_picture: the front elevation and an oblique view; never
Minecraft textures). Claude (claude-opus-5-5) sees the pack's four later-town photographs, then the two
pictures, and returns {score 0-10, reason, suggestion}. Fitness = vision score x the gate of panel v2 (door x
walk x earth / 1000), so a house that breaks a gate cannot win; panel v2's own score is recorded beside it.

Search: generation 0 is the style's starting genome (evolve_2x's default_genome_v2) and population-1 mutants of
it; then 2 elites and loop.RandomMutation children (crossover and mutation), seed 0. A genome is judged once
(cached), so elites are not judged again. Before generation 0 the starting house is judged 3 times (noise).
Every API call counts against --max-calls; when the cap or an API error stops the run, what was done is written.

Writes results/vision_run_<date>/ (per house: genome, pictures, scores, reason, suggestion, tokens;
summary.csv, run.json) and tools/viewer/data/vision/ (index.json and the best house's pictures, for
tools/viewer/vision.html). A dry run writes to results/vision_dry_run_<date>/ and marks index.json judge "fake".
"""

import argparse
import base64
import csv
import datetime
import hashlib
import io
import json
import math
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "generator"))
sys.path.insert(0, str(ROOT / "tools"))

from block_picture import elevation, oblique  # noqa: E402
from judging.elements import build_house  # noqa: E402
from judging.human import front  # noqa: E402
from judging.judges import GATES, mean_score, panel_v2  # noqa: E402
from judging.loop import RandomMutation  # noqa: E402

CITY, STYLE, MAP, PLAN_SEED = "barcelona", "later_town", "m1024_06", 0
PHOTOS = ROOT / "tools" / "viewer" / "rate" / "photos" / CITY
PHOTO_SET = "later_house"                      # photos.json: the four nineteenth-century façades of the later town
VIEWER = ROOT / "tools" / "viewer" / "data" / "vision"
MODEL = "claude-opus-5-5"
EFFORT = "medium"
LONG_SIDE = 1000                                # pixels, longest side of every picture sent
PRICE = {"input": 4.0, "output": 20.0, "cache_write": 5.0, "cache_read": 0.20}   # US$ per million tokens

SYSTEM = """You judge how closely a house built in Minecraft resembles the architecture in a set of reference \
photographs. The house is drawn with plain coloured blocks, two blocks to the metre, without textures, so judge \
the architecture and not the drawing: ignore the blockiness, the flat colours, the missing people, trees and \
street furniture, and fine ornament that blocks cannot show. The side walls without windows are party walls: in \
the street they are hidden by the neighbouring houses, so do not count them against the house.

Compare these points:
- proportions: height against width, the height of the ground floor and of each storey;
- the number of storeys and how the ground floor differs from the floors above;
- windows and balconies: their size, spacing and rhythm, and whether there are iron balconies;
- the materials and colour of the walls;
- the roof line and the cornice.

Score from 0 to 10, using the whole scale: 0 means nothing in common with the photographs, 5 the same kind of \
building with clear differences, 10 a faithful block version of the street fronts in the photographs. Give the \
score, a reason of one or two sentences that names what matches and what does not, and one concrete change to \
the house that would bring it closer to the photographs."""

INTRO = "Reference photographs: nineteenth-century apartment façades in the later town of Barcelona."
HOUSE = ("The house to judge. First its front elevation, seen straight on from the street; then a view from above "
         "at an angle, from the street side.")
VERDICT = {"type": "object", "properties": {"score": {"type": "number"}, "reason": {"type": "string"},
                                          "suggestion": {"type": "string"}},
           "required": ["score", "reason", "suggestion"], "additionalProperties": False}   # 0-10: clamped in code
ASK = "How closely does this house resemble the architectural style of the reference photographs?"


# ---------------------------------------------------------------- pictures

def fit(im, long_side=LONG_SIDE):
    """Scale a block picture (nearest neighbour, flat colours stay flat) so its longest side is at most long_side,
    enlarging small pictures by a whole factor."""
    k = long_side / max(im.size)
    if k >= 2:
        k = int(k)
    elif k >= 1:
        return im
    return im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.NEAREST)


def pictures(e):
    """(front elevation, oblique view) of the house alone: its plot cells and the street row in front of it, above
    street level (the earth filled under a house on a slope is left out)."""
    own = set(map(tuple, e.cells.tolist()))
    dx, dz = front(e)
    keep = lambda x, y, z: y >= e.base and ((x, z) in own or ((x - dx, z - dz) in own and y > e.base))  # noqa: E731
    elev = elevation(e.m.blocks, (dx, dz), keep=keep)
    near = {k: v for k, v in e.m.blocks.items() if keep(*k)}
    view = oblique(near, scale=8, yaw=(dx or 1, dz or 1))   # seen from the street side (block_picture.oblique)
    return fit(elev), fit(view)


def png(im):
    b = io.BytesIO()
    im.save(b, "PNG", optimize=True)
    return b.getvalue()


def reference_photos(city=CITY, which=PHOTO_SET):
    """[(entry from photos.json, JPEG bytes at most LONG_SIDE long)] in the file's order (stable: the cached prefix)."""
    meta = json.loads((PHOTOS / "photos.json").read_text())[which]
    out = []
    for p in meta:
        im = Image.open(PHOTOS / p["file"]).convert("RGB")
        im.thumbnail((LONG_SIDE, LONG_SIDE), Image.LANCZOS)
        b = io.BytesIO()
        im.save(b, "JPEG", quality=85)
        out.append((p, b.getvalue()))
    return out


# ---------------------------------------------------------------- judges

def b64(data):
    return base64.standard_b64encode(data).decode()


class ClaudeJudge:
    """The vision judge: the reference photographs (cached prefix), then the house's two pictures; structured output
    {score, reason, suggestion}. Raises CallCap when max_calls are used; API errors are raised as RuntimeError with
    the kind of failure."""

    name = "claude"

    def __init__(self, photos, max_calls=80):
        import anthropic  # only here: the dry run and the tests need no SDK

        self.anthropic = anthropic
        self.client = anthropic.Anthropic()        # ANTHROPIC_API_KEY from the environment
        self.max_calls, self.calls = max_calls, 0
        blocks = [{"type": "text", "text": INTRO}]
        for p, data in photos:
            blocks += [{"type": "text", "text": f"Photograph: {p['caption']}."},
                       {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64(data)}}]
        blocks[-1]["cache_control"] = {"type": "ephemeral"}    # system + photographs: the same bytes every call
        self.prefix = blocks

    def __call__(self, front_png, view_png):
        if self.calls >= self.max_calls:
            raise CallCap(self.max_calls)
        self.calls += 1
        a = self.anthropic
        content = self.prefix + [
            {"type": "text", "text": HOUSE},
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b64(front_png)}},
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b64(view_png)}},
            {"type": "text", "text": ASK}]
        try:
            r = self.client.beta.messages.create(
                model=MODEL, max_tokens=16000, system=SYSTEM, thinking={"type": "adaptive"},
                output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": VERDICT}},
                betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                messages=[{"role": "user", "content": content}])
        except a.AuthenticationError as e:
            raise RuntimeError(f"authentication failed (check the ANTHROPIC_API_KEY secret): {e.message}") from e
        except a.PermissionDeniedError as e:
            raise RuntimeError(f"the key may not use {MODEL}: {e.message}") from e
        except a.BadRequestError as e:
            raise RuntimeError(f"bad request: {e.message}") from e
        except a.RateLimitError as e:
            raise RuntimeError(f"rate limited after the SDK's retries: {e.message}") from e
        except a.APIStatusError as e:
            raise RuntimeError(f"API error {e.status_code}: {e.message}") from e
        except a.APIConnectionError as e:
            raise RuntimeError(f"network error: {e}") from e
        u = r.usage
        tokens = {"input": u.input_tokens, "output": u.output_tokens,
                  "cache_write": u.cache_creation_input_tokens or 0, "cache_read": u.cache_read_input_tokens or 0}
        out = {"tokens": tokens, "model": r.model, "request_id": r._request_id}
        if r.stop_reason == "refusal":           # check before reading content (empty on a refusal)
            why = r.stop_details.category if r.stop_details else None
            return {**out, "score": None, "reason": f"no verdict (refused: {why})", "suggestion": ""}
        try:                                     # max_tokens can cut the JSON short
            v = json.loads(next(b.text for b in r.content if b.type == "text"))
            return {**out, "score": round(min(max(float(v["score"]), 0.0), 10.0), 2), "reason": str(v["reason"]),
                    "suggestion": str(v["suggestion"])}
        except (StopIteration, ValueError, KeyError, TypeError):
            return {**out, "score": None, "reason": f"no verdict (unreadable answer, stop reason {r.stop_reason})",
                    "suggestion": ""}


class CodeJudge:
    """The same judge through Claude Code with the student's subscription (CLAUDE_CODE_OAUTH_TOKEN, from
    `claude setup-token`): the photographs and the house's pictures are written to a folder and `claude -p` reads them
    with its Read tool, then answers with the same structured verdict (--json-schema). Untested beyond a local call:
    image input in print mode is not documented. ANTHROPIC_API_KEY is removed from its environment, so the
    subscription is used."""

    name = "claude-code"

    def __init__(self, photos, max_calls=80, model="opus", work=None):
        import shutil
        import tempfile
        self.claude = shutil.which("claude")
        if not self.claude:
            raise SystemExit("claude (Claude Code) is not installed: npm install -g @anthropic-ai/claude-code")
        self.max_calls, self.calls, self.model = max_calls, 0, model
        self.dir = Path(work or tempfile.mkdtemp(prefix="vision_judge_"))
        self.dir.mkdir(parents=True, exist_ok=True)
        self.photos = []
        for i, (p, data) in enumerate(photos, 1):
            (self.dir / f"photo_{i}.jpg").write_bytes(data)
            self.photos.append((f"photo_{i}.jpg", p["caption"]))

    def prompt(self):
        lines = [INTRO, ""] + [f"- {f}: {c}." for f, c in self.photos]
        return "\n".join(lines + ["", HOUSE, "- house_front.png: the front elevation.",
                                   "- house_view.png: the view from above at an angle.", "",
                                   "Open all six images in this folder with the Read tool before you answer. " + ASK])

    def __call__(self, front_png, view_png):
        import os
        import subprocess
        if self.calls >= self.max_calls:
            raise CallCap(self.max_calls)
        self.calls += 1
        (self.dir / "house_front.png").write_bytes(front_png)
        (self.dir / "house_view.png").write_bytes(view_png)
        env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
        cmd = [self.claude, "-p", self.prompt(), "--model", self.model, "--output-format", "json",
               "--json-schema", json.dumps(VERDICT), "--system-prompt", SYSTEM, "--allowedTools", "Read",
               "--max-turns", "12", "--strict-mcp-config", "--setting-sources", ""]
        try:
            r = subprocess.run(cmd, cwd=self.dir, env=env, capture_output=True, text=True, timeout=600)
        except subprocess.TimeoutExpired as e:
            raise RuntimeError("claude -p took over 10 minutes") from e
        try:
            d = json.loads(r.stdout)
        except ValueError as e:
            raise RuntimeError(f"claude -p failed (exit {r.returncode}): {(r.stderr or r.stdout)[-500:]}") from e
        u = d.get("usage") or {}
        tokens = {"input": u.get("input_tokens", 0), "output": u.get("output_tokens", 0),
                  "cache_write": u.get("cache_creation_input_tokens", 0),
                  "cache_read": u.get("cache_read_input_tokens", 0)}
        out = {"tokens": tokens, "model": f"claude-code:{self.model}", "request_id": d.get("session_id", "")}
        if d.get("is_error"):
            msg = str(d.get("result") or d.get("subtype"))
            if any(w in msg.lower() for w in ("limit", "auth", "login", "credit")):
                raise RuntimeError(f"Claude Code: {msg[:300]}")
            return {**out, "score": None, "reason": f"no verdict ({msg[:200]})", "suggestion": ""}
        v = d.get("structured_output")
        try:
            return {**out, "score": round(min(max(float(v["score"]), 0.0), 10.0), 2), "reason": str(v["reason"]),
                    "suggestion": str(v["suggestion"])}
        except (TypeError, ValueError, KeyError):
            return {**out, "score": None, "reason": "no verdict (no structured answer)", "suggestion": ""}


class FakeJudge:
    """Dry run: no network. A smooth made-up preference (balconies near 0.6, storeys near 3.5 m) plus noise, so
    the loop, the files and the page can be checked; it never looks at the pictures."""

    name = "fake"

    def __init__(self, seed=0, max_calls=80, noise=0.4):
        self.rng, self.max_calls, self.calls, self.noise = np.random.default_rng([seed, 40]), max_calls, 0, noise
        self.genome = None                         # set by the loop before each call (the fake judge reads genes)

    def __call__(self, front_png, view_png):
        if self.calls >= self.max_calls:
            raise CallCap(self.max_calls)
        self.calls += 1
        g = self.genome or {}
        s = 3 + 4 * math.exp(-((g.get("balcony", 0) - 0.6) / 0.3) ** 2) \
            + 3 * math.exp(-((g.get("storey", 7) / 2 - 3.5) / 0.8) ** 2) + self.rng.normal(0, self.noise)
        return {"score": round(min(max(s, 0.0), 10.0), 2), "reason": "fake judge (dry run): no model was asked",
                "suggestion": "none (dry run)", "tokens": {"input": 0, "output": 0, "cache_write": 0, "cache_read": 0},
                "model": "fake", "request_id": ""}


class CallCap(Exception):
    def __init__(self, n):
        super().__init__(f"API call cap reached ({n} calls)")


# ---------------------------------------------------------------- the search

def key(g):
    return hashlib.sha1(json.dumps(g, sort_keys=True).encode()).hexdigest()[:10]


def assess(ctx, g, judge, pics):
    """Build, draw and judge one house. Writes its pictures to pics/<key>_{front,view}.png."""
    e = build_house(ctx, g)
    res = {j.name: j.score(e) for j in panel_v2()}
    gate = math.prod(res[k]["score"] / 10 for k in GATES if res[k]["score"] is not None)
    fr, vw = pictures(e)
    k = key(g)
    pf, pv = png(fr), png(vw)
    (pics / f"{k}_front.png").write_bytes(pf)
    (pics / f"{k}_view.png").write_bytes(pv)
    judge.genome = g
    v = judge(pf, pv)
    vision = v["score"]
    return {"key": k, "genome": g, "vision": vision, "gate": round(gate, 3),
            "fitness": round(vision * gate, 3) if vision is not None else 0.0,
            "panel": mean_score(res), "panel_scores": {n: r["score"] for n, r in res.items()},
            "reason": v["reason"], "suggestion": v["suggestion"], "tokens": v["tokens"], "model": v["model"],
            "request_id": v["request_id"], "front": f"{k}_front.png", "view": f"{k}_view.png"}


def search(ctx, genes, start, judge, out, generations=10, population=6, seed=0, elites=2, noise_repeats=3, log=print):
    """Returns {"noise": [...], "generations": [[house, ...] best first], "stopped": None or why}. Houses judged
    once per genome (cache)."""
    pics = out / "pictures"
    pics.mkdir(parents=True, exist_ok=True)
    run = {"noise": [], "generations": [], "stopped": None}
    cache, houses = {}, []
    try:
        for i in range(noise_repeats):
            run["noise"].append(assess(ctx, start, judge, pics))
            log(f"noise check {i + 1}/{noise_repeats}: vision {run['noise'][-1]['vision']}")
        if run["noise"]:                         # generation 0 reuses the first noise verdict (no fourth call)
            cache[json.dumps(start, sort_keys=True)] = run["noise"][0]
        rng = np.random.default_rng(seed)
        op = RandomMutation(genes=genes)
        pop = [start] + op.propose([(start, 0.0, {})], population - 1, rng, ctx.profile)
        for gen in range(generations):
            houses = []
            for g in pop:
                k = json.dumps(g, sort_keys=True)
                again = k in cache
                if not again:
                    cache[k] = assess(ctx, g, judge, pics)
                houses.append(dict(cache[k], judged_before=again))
            houses.sort(key=lambda h: -h["fitness"])
            run["generations"].append(houses)
            b = houses[0]
            log(f"generation {gen}: best fitness {b['fitness']:.2f} (vision {b['vision']}, gate {b['gate']:.2f}, "
                f"panel v2 {b['panel']:.2f}), mean {np.mean([h['fitness'] for h in houses]):.2f}; {b['reason']}")
            houses = []
            if gen < generations - 1:
                parents = [(h["genome"], h["fitness"], {}) for h in run["generations"][-1]]
                pop = [h["genome"] for h in run["generations"][-1][:elites]] + op.propose(
                    parents, population - elites, rng, ctx.profile)
    except CallCap as e:
        run["stopped"] = str(e)
    except RuntimeError as e:                    # an API failure (ClaudeJudge): keep what was judged
        run["stopped"] = f"API error: {e}"
    except Exception as e:                       # anything else: keep what was judged, then fail
        run["stopped"] = f"error: {type(e).__name__}: {e}"
    if houses:                                   # a generation cut short: its judged houses are kept, marked
        run["partial_generation"] = sorted(houses, key=lambda h: -h["fitness"])
    run["usage"] = usage(run["noise"] + [h for h in cache.values() if not any(h is n for n in run["noise"])])
    return run


def usage(judged):
    """Calls, tokens and estimated cost of every house judged (each one call)."""
    tot = {k: sum(h["tokens"][k] for h in judged) for k in ("input", "output", "cache_write", "cache_read")}
    return {"calls": len(judged), "tokens": tot, "cost_usd": round(sum(tot[k] * PRICE[k] for k in tot) / 1e6, 4),
            "price_per_mtok": PRICE}


# ---------------------------------------------------------------- outputs

def summary_rows(run):
    rows = [{"generation": -1, "rank": i, **flat(h)} for i, h in enumerate(run["noise"])]
    for gen, houses in enumerate(run["generations"]):
        rows += [{"generation": gen, "rank": i, **flat(h)} for i, h in enumerate(houses)]
    cut = run.get("partial_generation", [])   # the generation the stop cut short
    rows += [{"generation": len(run["generations"]), "rank": i, **flat(h), "partial": True} for i, h in enumerate(cut)]
    return rows


def flat(h):
    return {"key": h["key"], "fitness": h["fitness"], "vision": h["vision"], "gate": h["gate"],
            "panel": h["panel"], "judged_before": h.get("judged_before", False), "reason": h["reason"],
            "suggestion": h["suggestion"], **{f"tokens_{k}": v for k, v in h["tokens"].items()},
            "model": h["model"], "front": h["front"], "view": h["view"], "genome": json.dumps(h["genome"],
                                                                                              sort_keys=True)}


def write(run, meta, out, viewer=VIEWER):
    rows = summary_rows(run)
    with (out / "summary.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, [*rows[0], "partial"] if rows else ["generation"], restval=False)
        w.writeheader()
        w.writerows(rows)
    (out / "run.json").write_text(json.dumps({**meta, **run}, indent=1))
    # the viewer: per generation the best house (pictures copied), and the noise check
    if viewer.exists():
        shutil.rmtree(viewer)
    viewer.mkdir(parents=True)
    keep = {h["key"] for h in run["noise"][:1]} | {g[0]["key"] for g in run["generations"]}
    for k in keep:
        for side in ("front", "view"):
            shutil.copy(out / "pictures" / f"{k}_{side}.png", viewer / f"{k}_{side}.png")
    noise = [h["vision"] for h in run["noise"] if h["vision"] is not None]
    gens = [{"generation": i, "best": short(g[0]), "mean_fitness": round(float(np.mean([h["fitness"] for h in g])), 3),
             "mean_vision": mean_or_none([h["vision"] for h in g]), "best_vision": g[0]["vision"],
             "new_houses": sum(not h["judged_before"] for h in g)} for i, g in enumerate(run["generations"])]
    index = {**meta, "noise": {"scores": noise, "mean": mean_or_none(noise),
                               "sd": round(float(np.std(noise, ddof=1)), 3) if len(noise) > 1 else None,
                               "start": short(run["noise"][0]) if run["noise"] else None},
             "generations": gens, "stopped": run["stopped"], "usage": run["usage"],
             "partial_generation_houses": len(run.get("partial_generation", []))}
    (viewer / "index.json").write_text(json.dumps(index, indent=1))


def short(h):
    return {k: h[k] for k in ("key", "fitness", "vision", "gate", "panel", "reason", "suggestion", "front", "view",
                              "genome")}


def mean_or_none(v):
    v = [x for x in v if x is not None]
    return round(float(np.mean(v)), 3) if v else None


# ---------------------------------------------------------------- main

def setup():
    """(plot context, genes, starting genome) for the one house: evolve_2x's first training plot of the style."""
    from judging import evolve_2x as E
    log = []
    ctx = E.contexts(CITY, STYLE, MAP, PLAN_SEED, 1, "train", log)
    if not ctx:
        raise SystemExit(f"no plot: {log}")
    from judging.elements import default_genome_v2
    return ctx[0], E.genes_2x(E.pack(CITY)["styles"][STYLE]), default_genome_v2(ctx[0])


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--generations", type=int, default=10)
    a.add_argument("--population", type=int, default=6)
    a.add_argument("--seed", type=int, default=0)
    a.add_argument("--max-calls", type=int, default=80, help="hard cap on API calls (noise check included)")
    a.add_argument("--dry-run", action="store_true", help="fake judge, no network")
    a.add_argument("--judge", choices=["api", "claude-code"], default="api",
                   help="api: Anthropic API (ANTHROPIC_API_KEY); claude-code: claude -p with the subscription token")
    a.add_argument("--out", help="results folder (default results/vision_run_<date>)")
    o = a.parse_args(argv)
    day = datetime.date.today().isoformat()
    out = Path(o.out) if o.out else ROOT / "results" / f"vision_{'dry_run' if o.dry_run else 'run'}_{day}"
    out.mkdir(parents=True, exist_ok=True)
    photos = reference_photos()
    judge = (FakeJudge(o.seed, o.max_calls) if o.dry_run else CodeJudge(photos, o.max_calls) if o.judge == "claude-code"
             else ClaudeJudge(photos, o.max_calls))
    ctx, genes, start = setup()
    print(f"{CITY} {STYLE}: plot {ctx.pid} on {MAP} (plan seed {PLAN_SEED}), {ctx.info['floors']} floors; "
          f"judge {judge.name}; {o.generations} generations x {o.population}; at most {o.max_calls} calls", flush=True)
    run = search(ctx, genes, start, judge, out, o.generations, o.population, o.seed,
                 log=lambda s: print(s, flush=True))
    meta = {"city": CITY, "style": STYLE, "map": MAP, "plan_seed": PLAN_SEED, "plot": int(ctx.pid), "bpm": 2,
            "judge": judge.name, "effort": EFFORT,
            "model": {"claude": MODEL, "claude-code": "claude-code:opus"}.get(judge.name, "fake"),
            "generations_asked": o.generations, "population": o.population, "seed": o.seed, "elites": 2,
            "max_calls": o.max_calls, "date": day, "results": str(out.relative_to(ROOT)) if out.is_relative_to(ROOT)
            else str(out), "photos": [{k: p[k] for k in ("file", "caption", "author", "licence", "source")}
                                      for p, _ in photos],
            "prompt": {"system": SYSTEM, "intro": INTRO, "house": HOUSE, "ask": ASK}}
    write(run, meta, out)
    u = run["usage"]
    print(f"calls {u['calls']}; tokens {u['tokens']}; estimated cost US${u['cost_usd']:.2f} "
          f"(Opus 5.5: $4 in, $20 out, $5 cache write, $0.20 cache read per million)")
    print(f"-> {out}, {VIEWER}")
    if run["stopped"]:
        print(f"stopped early: {run['stopped']}")
        return 0 if run["stopped"].startswith("API call cap") else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
