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


@pytest.mark.parametrize("style", ["old_town", "later_town"])
def test_bpm2_detail_target_per_metre(style):
    """MSCAI-32: the detail target divides by bpm (lines one block thick on a façade bpm squared times the cells)."""
    from judging.elements import build_house, default_genome_v2, plot_context, toy_state
    from judging.judges import DetailJudge

    st = toy_state(size=64, front=24, depth=24, street=12)
    C = citypack.load("barcelona", scale="real", bpm=2)
    S = style_builds(C)[style]
    t = C["styles"][style]["house_targets"].get("detail_share", 0.35)
    ctx = plot_context(st, 1, prof=citypack.profile("barcelona", scale="real", bpm=2), build=S,
                       targets={"detail_share": t})
    r = DetailJudge().score(build_house(ctx, default_genome_v2(ctx)))
    assert f"target {t / 2:.0%}" in r["reason"]
    print(style, r["reason"], r["score"])


def test_bpm2_prefabs_and_ashlar():
    """MSCAI-32: furniture prefabs at q blocks per metre (q 1: unchanged); the ashlar mix is stable and weighted."""
    from gotic_furniture import fountain, plane, scaled
    from house_detail import ashlar

    assert scaled(plane, 1) is plane
    b1, f1 = plane(0, 0, 0)
    b2, f2 = scaled(plane, 2)(0, 0, 0)
    assert len(f2) == 4 * len(f1) and max(y for _, y, *_ in b2) >= 2 * max(y for _, y, *_ in b1)
    _, foot = scaled(fountain, 2)(0, 0, 0)
    assert len(foot) == 4 * len(fountain(0, 0, 0)[1])
    mix = [["a", 0, 90], ["b", 0, 10]]
    picks = [ashlar(x, y, 7, mix) for x in range(60) for y in range(60)]
    assert picks == [ashlar(x, y, 7, mix) for x in range(60) for y in range(60)]
    assert 0.8 < sum(p[0] == "a" for p in picks) / len(picks) < 0.97
