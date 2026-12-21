"""MSCAI-39: tools/export_evolution.py writes one generation's best house as a viewer file that reads back, with the
panel score the judges give it (gate factor x quality mean)."""

import importlib.util
import json
from pathlib import Path

import citypack
import pytest
from judging.elements import default_genome_v2, plot_context, toy_state
from judging.evolve_v2 import style_targets
from judging.judges import panel_v2
from judging.loop import evaluate
from style import palette_blocks, style_builds

ROOT = Path(__file__).resolve().parent.parent


def tool(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_one_generation_round_trip(tmp_path):
    ex, ev = tool("export_evolution"), tool("export_viewer")
    C = citypack.load("barcelona", scale="real", bpm=2)
    sty = C["styles"]["later_town"]
    ctx = plot_context(toy_state(size=64, front=24, depth=24, street=12), 1,
                       citypack.profile("barcelona", scale="real", bpm=2), targets=style_targets(sty),
                       style="later_town", build=style_builds(C)["later_town"], palette=palette_blocks(sty))
    g = dict(default_genome_v2(ctx), floors=9)                 # floors: the plot's, not the genome's
    panel, scores = ex.house(ctx, g, tmp_path, "h")
    meta, a = ev.load(tmp_path / "h.json")
    assert meta["version"] == 3 and meta["n"] == len(a["x"]) > 100 and "centre" in meta
    assert (tmp_path / "h.png").exists()
    want, res = evaluate(ctx, dict(g, floors=int(ctx.info["floors"])), panel_v2())
    assert panel == want and scores == {k: r["score"] for k, r in res.items()}
    gate, quality = ex.parts(scores)
    assert gate * quality == pytest.approx(panel, abs=0.01)
    json.dumps({"scores": scores, "parts": [gate, quality]})   # what index.json stores is plain JSON
