"""MSCAI-31: blocks per metre. bpm 1 is the pack as before; bpm 2 doubles lengths, quadruples areas, and builds
houses with half-metre detail that the judges measure in metres."""

import citypack
import pytest
from style import style_builds


def test_bpm2_scales_the_pack_once():
    one, two = citypack.load("barcelona", scale="real"), citypack.load("barcelona", scale="real", bpm=2)
    same = citypack.load("barcelona", scale="real", bpm=1)
    assert all(one[k] == same[k] for k in one if k != "photos") and "bpm" not in one["build"]
    assert two["layout"]["core"] == [2 * v for v in one["layout"]["core"]]
    assert two["layout"]["block_t"] == [4 * v for v in one["layout"]["block_t"]]
    assert two["streets"]["insula"] == 2 * one["streets"]["insula"]
    s1, s2 = style_builds(one), style_builds(two)
    for k in ("old_town", "later_town"):
        assert (s2[k]["storey"], s2[k]["bay"], s2[k]["ground_floor"]) == \
            tuple(2 * s1[k][v] for v in ("storey", "bay", "ground_floor"))
        assert s2[k]["bpm"] == 2 and s1[k]["bpm"] == 1
    with pytest.raises(ValueError):
        citypack.load("barcelona", scale="compact", bpm=2)


@pytest.mark.parametrize("style", ["old_town", "later_town"])
def test_bpm2_house_detail_and_judges_in_metres(style):
    from gotic_build import check
    from judging.elements import build_house, default_genome_v2, plot_context, toy_state
    from judging.judges import ProportionJudge, RhythmJudge

    st = toy_state(size=64, front=24, depth=24, street=12)
    S = style_builds(citypack.load("barcelona", scale="real", bpm=2))[style]
    ctx = plot_context(st, 1, prof=citypack.profile("barcelona", scale="real", bpm=2),
                       build=S,
                       targets={"ground_floor": 5, "storey": 4, "bay": S["bay"] / 2, "distinct_floors": 0.5})
    e = build_house(ctx, default_genome_v2(ctx))
    check(e.m, st)
    names = {n for n, _ in e.m.blocks.values()}
    assert {"stone_slab", "glass_pane", "iron_bars"} <= names and any(n.endswith("_stairs") for n in names)
    assert "ground floor 5 " in ProportionJudge().score(e)["reason"]
    spacing = float(RhythmJudge().score(e)["reason"].split("every ")[1].split(" ")[0])
    assert spacing == pytest.approx(S["bay"] / 2, abs=1.0)              # metres, not blocks
