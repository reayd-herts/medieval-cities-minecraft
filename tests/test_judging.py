"""Element-level judging: one house built alone, the program judges, the inner loop (MSCAI-23)."""

import csv
import json

import citypack
import pytest
from judging.elements import build_house, plot_context, toy_state
from judging.judges import LikenessJudge, panel
from judging.loop import LLMOperator, RandomMutation, run

G = {"balcony": 0.6, "long_balcony": False, "shop": True, "shutters": True, "trim": 1, "floors": 5}


@pytest.fixture(scope="module")
def ctx():
    return plot_context(toy_state(), prof=citypack.profile("barcelona", for_tuning=True))


def test_genome_reaches_building(ctx):
    for g in (G, dict(G, balcony=0.0, long_balcony=True, shop=False, shutters=False, trim=0, floors=7)):
        e = build_house(ctx, g)
        s = e.m.log["style"][ctx.pid]
        assert (s["balcony"], s["long1"], s["shop"], s["shutters"], s["floors"]) == \
            (g["balcony"], g["long_balcony"], g["shop"], g["shutters"], g["floors"])
        assert s["trim"] == ("stonebrick" if g["trim"] else "sandstone")
        assert len(e.floors) == g["floors"]
    assert build_house(ctx, G).m.blocks == build_house(ctx, G).m.blocks        # deterministic


def test_program_judges(ctx):
    e = build_house(ctx, G)
    for j in panel()[:4]:
        r = j.score(e)
        assert 0 <= r["score"] <= 10 and r["reason"], j.name
    r = {j.name: j.score(e) for j in panel()}
    assert r["door"]["score"] == 10
    assert r["likeness"] == {"score": None, "reason": "vision judge not configured"}
    # fewer floors than any real building lowers proportion; no balconies lowers variety
    assert panel()[2].score(build_house(ctx, dict(G, floors=4)))["score"] < panel()[2].score(
        build_house(ctx, dict(G, floors=6)))["score"]
    assert panel()[1].score(build_house(ctx, dict(G, balcony=0.0, shutters=False)))["score"] <= r["variety"]["score"]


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
    got = list(csv.DictReader(out.open()))
    assert [int(r["generation"]) for r in got] == [0, 1, 2]
    assert json.loads(got[-1]["genome"]) and json.loads(got[-1]["reasons"])


def test_elites_survive_poor_children(ctx):
    class Poor:                                         # every child is a bad house
        name = "poor"

        def propose(self, parents, n, rng, prof):
            return [dict(G, balcony=0.0, shutters=False, floors=4)] * n
    rows = run(ctx, generations=3, pop=4, seed=0, operator=Poor(), out=None)
    assert rows[0]["best"] > 0 and [r["best"] for r in rows] == [rows[0]["best"]] * 3


def test_random_mutation_valid(ctx):
    import numpy as np
    kids = RandomMutation(rate=1.0).propose([(G, 5, {}), (dict(G, floors=8), 4, {})], 20, np.random.default_rng(0),
                                            ctx.profile)
    assert len(kids) == 20 and all(4 <= k["floors"] <= 8 and 0 <= k["balcony"] <= 1 for k in kids)


def test_llm_operator(ctx):
    import numpy as np
    parents = [(G, 7.0, {"door": {"score": 10, "reason": "fine"}}), (dict(G, floors=4), 5.0, {})]
    with pytest.raises(RuntimeError):
        LLMOperator().propose(parents, 1, None, ctx.profile)
    prompts = []

    def client(p):
        prompts.append(p)
        return 'not json\n{"balcony": 2, "long_balcony": 0, "shop": 1, "shutters": 1, "trim": 0, "floors": 12}'
    kids = LLMOperator(client).propose(parents, 2, np.random.default_rng(0), ctx.profile)
    assert kids[0] == {"balcony": 1.0, "long_balcony": False, "shop": True, "shutters": True, "trim": 0, "floors": 8}
    p = prompts[0].splitlines()
    assert p[1].startswith("# score 5.00") and p[3].startswith("# score 7.00: door: fine")   # worst to best


def test_loop_cli_refuses_split():
    from judging.loop import main
    with pytest.raises(PermissionError):
        main(["--city", "split", "--map", "toy"])


@pytest.mark.slow
def test_loop_cli_real_plan(tmp_path):
    from judging.loop import main
    out = tmp_path / "h.csv"
    main(["--city", "barcelona", "--generations", "2", "--pop", "4", "--out", str(out)])
    assert len(list(csv.DictReader(out.open()))) == 2
