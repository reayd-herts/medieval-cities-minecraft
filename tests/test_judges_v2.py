"""MSCAI-29: panel v2 (colour, detail, old town) and the element judges, each on a good and a bad case."""

from types import SimpleNamespace

import citypack
import pytest
from block_colours import lab_of
from judging.elements import build_house, default_genome, default_genome_v2, plot_context, toy_state
from judging.judges import (
    AqueductJudge,
    BridgeJudge,
    ColourJudge,
    DetailJudge,
    OldTownJudge,
    SquareJudge,
    WallJudge,
    get_panel,
    panel,
)
from style import style_builds


@pytest.fixture(scope="module")
def old_build():
    return style_builds(citypack.load("barcelona", scale="real"))["old_town"]


def house(genome=None, style=None, build=None, **targets):
    ctx = plot_context(toy_state(), 1, citypack.profile("barcelona"), targets={"floors": [3, 4], **targets},
                       style=style, build=build)
    return build_house(ctx, genome or default_genome(ctx)), ctx


def test_colour_judge_prefers_the_palette():
    e, _ = house()                                  # toy house: sandstone walls, sandstone or stone-brick trim
    e.targets["palette_lab"] = [list(lab_of("sandstone", 0)), list(lab_of("stonebrick", 0))]
    good = ColourJudge().score(e)["score"]
    e.targets["palette_lab"] = [list(lab_of("wool", 14))]          # red wool
    bad = ColourJudge().score(e)["score"]
    assert good > 7 and bad < 2, (good, bad)
    e.targets.pop("palette_lab")
    assert ColourJudge().score(e)["score"] is None


def test_detail_judge_rewards_frames_and_string_courses():
    plain = dict(shutters=False, balcony=0.0, long_balcony=False)
    e0, ctx = house(detail_share=0.35)
    g = dict(default_genome(ctx), **plain)
    bare = DetailJudge().score(build_house(ctx, g))["score"]
    framed = DetailJudge().score(build_house(ctx, dict(g, frames=True, string_course=True)))["score"]
    assert framed > bare + 2, (bare, framed)


def test_old_town_judge(old_build):
    e, ctx = house(style="old_town", build=old_build, balcony_share=0.1, arch_share=0.8, window="small")
    good = OldTownJudge().score(build_house(ctx, default_genome_v2(ctx)))
    assert any(a[0] == 1 for a in build_house(ctx, default_genome_v2(ctx)).m.log.get("arches", [])), "no arch built"
    bad_g = dict(default_genome_v2(ctx), door_arch="none", window="tall", balcony=0.9)
    bad = OldTownJudge().score(build_house(ctx, bad_g))
    assert good["score"] > bad["score"] + 3, (good, bad)
    later, _ = house(style="later_town")
    assert OldTownJudge().score(later)["score"] is None


def test_panels_by_name():
    assert [j.name for j in get_panel()] == [j.name for j in panel()]
    assert [j.name for j in get_panel("v2")][-3:] == ["colour", "detail", "old_town"]


Q = [153.8, 236.9, 518.5, 2374.3, 6593.7]


def test_square_judge():
    good = SquareJudge().score(SimpleNamespace(area=520, rect=1.0, flat=0, quantiles=Q))["score"]
    bad = SquareJudge().score(SimpleNamespace(area=40, rect=0.55, flat=4, quantiles=Q))["score"]
    assert good > 9 and bad < 3, (good, bad)


def test_bridge_judge():
    good = BridgeJudge().score(SimpleNamespace(fill=1.0, width=5, span=24, arches=2, parapet=True))["score"]
    bad = BridgeJudge().score(SimpleNamespace(fill=0.3, width=12, span=24, arches=0, parapet=False))["score"]
    assert good > 9 and bad < 2, (good, bad)


def test_wall_judge():
    good = WallJudge().score(SimpleNamespace(walk_largest_share=1.0, walk_sides=4, tower_spacing=17, tower_h=18,
                                             target_every=17, target_h=18))["score"]
    bad = WallJudge().score(SimpleNamespace(walk_largest_share=0.2, walk_sides=1, tower_spacing=60, tower_h=11,
                                            target_every=17, target_h=18))["score"]
    assert good > 9 and bad < 3, (good, bad)


def test_aqueduct_judge():
    t = dict(target_height=8, target_arcade=60, target_length=150)
    good = AqueductJudge().score(SimpleNamespace(status="ok", arcade_height_median=10, arcade_cells=90, length=180,
                                                 source=True, **t))["score"]
    bad = AqueductJudge().score(SimpleNamespace(status="ok", arcade_height_median=2, arcade_cells=5, length=20,
                                                source=False, **t))["score"]
    off = AqueductJudge().score(SimpleNamespace(status="no route", **t))["score"]
    assert good > 9 and bad < 3 and off == 0, (good, bad)
