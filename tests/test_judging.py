"""Element-level judging: one house built alone, the program judges, the inner loop (MSCAI-23)."""

import csv
import json

import citypack
import pytest
from judging.elements import build_house, clean, default_genome, plot_context, random_genome, toy_state
from judging.judges import WINDOW, LikenessJudge, mean_score, panel
from judging.loop import LLMOperator, RandomMutation, evaluate, run

G = {"balcony": 0.6, "long_balcony": False, "shop": True, "shutters": True, "trim": 1, "floors": 5,
     "ground_floor": 5, "storey": 4, "bay": 3, "lamp_every": 8, "roof_steps": 2, "plot_levels": 1,
     "foundation": "cut_fill"}


@pytest.fixture(scope="module")
def ctx():
    return plot_context(toy_state(), prof=citypack.profile("barcelona", for_tuning=True),
                        targets=citypack.load("barcelona", for_tuning=True)["house_targets"])


def scores(e):
    r = {j.name: j.score(e) for j in panel()}
    return mean_score(r), {k: v["score"] for k, v in r.items()}


def test_genome_reaches_building(ctx):
    for g in (G, dict(G, balcony=0.0, long_balcony=True, shop=False, shutters=False, trim=0, floors=7,
                      ground_floor=6, storey=5)):
        e = build_house(ctx, g)
        s = e.m.log["style"][ctx.pid]
        assert (s["balcony"], s["long1"], s["shop"], s["shutters"], s["floors"]) == \
            (g["balcony"], g["long_balcony"], g["shop"], g["shutters"], g["floors"])
        assert s["trim"] == ("stonebrick" if g["trim"] else "sandstone")
        assert e.floors == [e.base] + [e.base + g["ground_floor"] + g["storey"] * k for k in range(g["floors"] - 1)]
    assert build_house(ctx, G).m.blocks == build_house(ctx, G).m.blocks        # deterministic


def test_program_judges_graded(ctx):
    _, r = scores(build_house(ctx, G))
    assert all(0 <= v <= 10 for k, v in r.items() if k != "likeness")
    assert r["door"] == 10 and r["likeness"] is None
    # each judge moves with the setting it measures, by degrees
    prop = [scores(build_house(ctx, dict(G, floors=6, ground_floor=gf)))[1]["proportion"] for gf in (4, 5, 6, 7)]
    assert prop[0] < prop[1] < prop[2] > prop[3] > prop[0]             # peak at the target 5.5, smooth either side
    feat = [scores(build_house(ctx, dict(G, balcony=b)))[1]["features"] for b in (0.0, 0.4, 1.0)]
    assert feat[0] < feat[1] < feat[2]
    rhythm = [scores(build_house(ctx, dict(G, bay=b)))[1]["rhythm"] for b in (2, 3)]
    assert rhythm[0] < rhythm[1]
    # random genomes spread over a range of scores; some beat the default genome
    import numpy as np
    rng = np.random.default_rng(0)
    s = [evaluate(ctx, random_genome(rng, ctx.profile))[0] for _ in range(30)]
    assert max(s) - min(s) > 2


def test_degenerate_houses_score_low(ctx):
    """QDAIF warns of reward hacking: a house with one floor, no windows or one window per run must not
    keep a good panel score because the gate judges (door, walk, earth) are still 10."""
    base, _ = scores(build_house(ctx, default_genome(ctx)))
    one, r1 = scores(build_house(ctx, dict(default_genome(ctx), floors=1)))      # past clean(), on purpose
    assert r1["rhythm"] == 0 and r1["features"] == 0 and one < base - 3
    e = build_house(ctx, default_genome(ctx))
    for k, v in list(e.m.blocks.items()):
        if v[0] in WINDOW:
            e.m.blocks[k] = ("sandstone", 0)
    blind, r2 = scores(e)
    assert r2["rhythm"] == 0 and r2["features"] == 0 and blind < base - 3
    sparse, r3 = scores(build_house(ctx, dict(default_genome(ctx), bay=50)))
    assert r3["rhythm"] < 5 and sparse < base - 0.5
    # torches everywhere do not buy the light judge more than a sensible spacing
    lamps = [scores(build_house(ctx, dict(G, long_balcony=False, balcony=0.0, lamp_every=k)))[1]["light"]
             for k in (3, 8)]
    assert lamps[0] < lamps[1]


def test_long_balcony_keeps_street_torch(ctx):
    """Fixed 17 Dec: a long balcony's bracket used to replace the street torch (cell 4 of 8);
    gotic_build now leaves the torch, so the light judge sees the same lamp with or without the balcony."""
    a = panel()[4].score(build_house(ctx, dict(default_genome(ctx), long_balcony=True)))
    assert a["score"] > 0 and "replaced by balcony brackets" not in a["reason"]


def test_likeness_injected(ctx):
    e = build_house(ctx, G)
    e.photos = [{"path": "p.jpg"}]
    seen = []
    j = LikenessJudge(lambda renders, photos: seen.append(photos) or {"score": 12, "reason": "ok"})
    assert j.score(e) == {"score": 10.0, "reason": "ok"} and seen == [["p.jpg"]]


def test_loop_writes_csv_and_keeps_elites(ctx, tmp_path):
    out = tmp_path / "h.csv"
    rows = run(ctx, generations=3, pop=6, seed=0, out=out)
    best = [r["best"] for r in rows]
    assert best == sorted(best)                         # elitism: the best never falls
    assert rows[0]["default"] == evaluate(ctx, default_genome(ctx))[0]
    got = list(csv.DictReader(out.open()))
    assert [int(r["generation"]) for r in got] == [0, 1, 2]
    assert json.loads(got[-1]["genome"]) and json.loads(got[-1]["reasons"])


def test_elites_survive_poor_children(ctx):
    class Poor:                                         # every child is a bad house
        name = "poor"

        def propose(self, parents, n, rng, prof):
            return [dict(G, balcony=0.0, shutters=False, floors=4, bay=6)] * n
    rows = run(ctx, generations=3, pop=4, seed=0, operator=Poor(), out=None)
    assert rows[0]["best"] > 0 and [r["best"] for r in rows] == [rows[0]["best"]] * 3


def test_random_mutation_valid(ctx):
    import numpy as np
    kids = RandomMutation(rate=1.0).propose([(G, 5, {}), (dict(G, floors=8), 4, {})], 20, np.random.default_rng(0),
                                            ctx.profile)
    assert len(kids) == 20 and all(k == clean(k, ctx.profile) for k in kids)
    assert all(4 <= k["floors"] <= 8 and 0 <= k["balcony"] <= 1 and 2 <= k["bay"] <= 6 for k in kids)
    assert len({k["foundation"] for k in kids}) == 2


def test_loop_improves_on_toy_map(ctx):
    rows = run(ctx, generations=6, pop=8, seed=0, out=None)
    assert rows[-1]["best"] > rows[0]["best"] and rows[-1]["mean"] > rows[0]["mean"]


def test_loop_multi_plot_mode(ctx):
    """A list of plots: fitness is the mean over them, each plot keeps its planned floors (the floors gene is
    inert), and the best score never falls."""
    from judging.loop import evaluate_plots
    other = plot_context(toy_state(front=10), prof=ctx.profile, targets=ctx.targets)
    other.info = dict(other.info, floors=5)
    s, res = evaluate_plots([ctx, other], G)
    one = [evaluate(c, dict(G, floors=c.info["floors"]))[0] for c in (ctx, other)]
    assert s == pytest.approx(sum(one) / 2, abs=1e-3) and set(res) == {j.name for j in panel()}
    assert evaluate_plots([ctx, other], dict(G, floors=4)) == evaluate_plots([ctx, other], dict(G, floors=8))
    rows = run([ctx, other], generations=4, pop=6, seed=0, out=None)
    assert rows[0]["plot"] == "1+1" and all(b["best"] >= a["best"] for a, b in zip(rows, rows[1:]))


def test_select_plots_is_score_blind():
    from judging.page5 import select_plots
    st = toy_state()
    assert select_plots(st, 3) == []                       # flat: no rise
    st.L["h"][:, 15:] += 3                                  # a 3-block step across the plot
    assert select_plots(st, 3) == [(1, 8, 3)]


def test_llm_operator(ctx):
    import numpy as np
    parents = [(G, 7.0, {"door": {"score": 10, "reason": "fine"}}), (dict(G, floors=4), 5.0, {})]
    with pytest.raises(RuntimeError):
        LLMOperator().propose(parents, 1, None, ctx.profile)
    prompts = []

    def client(p):
        prompts.append(p)
        return 'not json\n' + json.dumps(dict(G, balcony=2, long_balcony=0, trim=0, floors=12, bay=9, foundation="x"))
    kids = LLMOperator(client).propose(parents, 2, np.random.default_rng(0), ctx.profile)
    assert kids[0] == dict(G, balcony=1.0, long_balcony=False, trim=0, floors=8, bay=6, foundation="cut_fill")
    p = prompts[0].splitlines()
    assert p[1].startswith("# score 5.00") and p[3].startswith("# score 7.00: door: fine")   # worst to best


def test_loop_cli_refuses_split():
    from judging.loop import main
    with pytest.raises(PermissionError):
        main(["--city", "split", "--map", "toy"])


@pytest.mark.slow
def test_loop_cli_real_plan(tmp_path):
    """On Barcelona plot 24 the loop raises best and mean and ends clearly above the default genome."""
    from judging.loop import main
    out = tmp_path / "h.csv"
    main(["--city", "barcelona", "--generations", "8", "--pop", "10", "--out", str(out)])
    rows = list(csv.DictReader(out.open()))
    assert len(rows) == 8
    best, mean, default = (float(rows[-1]["best"]), float(rows[-1]["mean"]), float(rows[0]["default"]))
    assert best > float(rows[0]["best"]) and mean > float(rows[0]["mean"]) and best > default + 2


def test_page5_city_florence(tmp_path, monkeypatch):
    """page5 --city florence plans with Florence's profile, selects plots by the same rule, runs one generation
    and writes _florence files only."""
    import city
    from judging import page5
    used = []

    def plan(name, seed, prof):
        used.append(prof.name)
        st = toy_state()
        st.L["h"][:, 15:] += 3
        return {"state": st}
    monkeypatch.setattr(city, "plan", plan)
    monkeypatch.setattr(page5, "RES", tmp_path)
    page5.main(["--city", "florence", "--seeds", "0", "--generations", "1", "--pop", "2",
                "--train", "toy:0", "--test", "toy"])
    assert set(used) == {"florence"}
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(
        f"{n}_florence.{e}" for n, e in [("page5_plots", "csv"), ("evolution_seeds", "csv"), ("evolution", "csv"),
                                        ("unseen_plots", "csv"), ("unseen", "csv"), ("unseen_stats", "json")])
    stats = json.loads((tmp_path / "unseen_stats_florence.json").read_text())
    assert stats["city"] == "florence" and stats["plots"]["n"] == 1
    plots = list(csv.DictReader((tmp_path / "page5_plots_florence.csv").open()))
    assert [(r["role"], r["plot"], r["rise"]) for r in plots] == [("train", "1", "3"), ("test", "1", "3")]
