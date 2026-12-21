"""MSCAI-40: the vision-judge loop (tools/vision_evolve.py) with the fake judge on the toy plot: no network."""

import importlib.util
import json
from pathlib import Path

import citypack
from judging.elements import default_genome_v2, genes_for, plot_context, toy_state
from style import style_builds

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("vision_evolve", ROOT / "tools" / "vision_evolve.py")
V = importlib.util.module_from_spec(spec)
spec.loader.exec_module(V)


def test_loop_with_fake_judge(tmp_path):
    C = citypack.load("barcelona", scale="real", bpm=2)
    S = style_builds(C)["later_town"]
    ctx = plot_context(toy_state(size=48, front=16, depth=16, street=8), 1,
                       prof=citypack.profile("barcelona", scale="real", bpm=2), build=S,
                       targets=C["styles"]["later_town"]["house_targets"])
    start = default_genome_v2(ctx)
    judge = V.FakeJudge(max_calls=9)
    run = V.search(ctx, genes_for(C["styles"]["later_town"]), start, judge, tmp_path, generations=3, population=4,
                   log=lambda s: None)
    assert len(run["noise"]) == 3 and {h["genome"] == start for h in run["noise"]} == {True}
    assert any(h["genome"] == start for h in run["generations"][0])
    # elites are not judged again; the cap stops the run and keeps what was judged
    assert judge.calls == 9 and run["stopped"] == "API call cap reached (9 calls)"
    assert run["usage"]["calls"] == judge.calls and run["partial_generation"]    # every call counted, none lost
    assert run["generations"][0][[h["genome"] for h in run["generations"][0]].index(start)]["judged_before"]
    best = [g[0]["fitness"] for g in run["generations"]]
    assert best == sorted(best)                                   # elites carried over: the best never falls
    for h in run["generations"][0]:
        assert h["fitness"] == round(h["vision"] * h["gate"], 3) and 0 <= h["gate"] <= 1
        assert (tmp_path / "pictures" / h["front"]).exists() and max(V.Image.open(tmp_path / "pictures" /
                                                                              h["front"]).size) <= V.LONG_SIDE
    viewer = tmp_path / "viewer"
    V.write(run, {"judge": "fake"}, tmp_path, viewer)
    index = json.loads((viewer / "index.json").read_text())
    assert index["judge"] == "fake" and len(index["generations"]) == len(run["generations"])
    assert (viewer / index["generations"][-1]["best"]["front"]).exists()
    assert len(index["noise"]["scores"]) == 3 and (tmp_path / "summary.csv").exists()
