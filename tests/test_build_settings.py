"""Building and terrain settings (MSCAI-21, MSCAI-22).

The regression hashes were recorded from gotic_build.py before its constants became settings:
with the default settings the block model, and so the random-number stream, must not change.
Re-recorded 17 Dec after the bracket fix: the only change is balcony brackets no longer replacing street
torches (11-39 torches per map), plus a few lanterns moved by the furniture pass in the furnished build.
"""

import hashlib

import pytest


def model_hash(m):
    return hashlib.sha256(repr(sorted(m.blocks.items())).encode()).hexdigest()


def built(name, seed, **kw):
    from gotic import plan
    from gotic_build import build

    P = plan(name, seed)
    return P, build(P, seed, **kw)


def test_default_build_unchanged_flat():
    _, m = built("flat", 14)
    assert model_hash(m) == "c5abb9b6ad82d3c58b73228e64233ff24599bab7038bb39c3c68c3b9480589b1"


@pytest.mark.slow
def test_default_build_unchanged_gotic256():
    _, m = built("gotic256", 14)
    assert model_hash(m) == "b59c67a19bfe58f19b4cd30703e215ed3471a65e44b5cf03e5481932ff1df31e"


@pytest.mark.slow
def test_default_build_unchanged_hills256():
    _, m = built("hills256", 14)
    assert model_hash(m) == "72ef13c9aff62c80785ab3ddaabbf41a9cfc0cb6931bbfb3479761dd52b0cde9"


@pytest.mark.slow
def test_default_build_unchanged_v2_furnished():
    from gotic_build import build
    from landmarks import plan_v2

    m = build(plan_v2("gotic256", 14), 14, furnish=True)
    assert model_hash(m) == "b8ec333c9a8af3b8df843fd7a9d1a2e2c7c9ed7b81b31efc7ae7a40ff0330fd6"


def test_bays_default_spacing_matches_old_formula():
    from gotic_build import bays

    def old(n):                       # gotic_build.bays before MSCAI-21
        if n < 3:
            return [n // 2]
        k = (n + 1) // 3
        return [(n - (3 * k - 2)) // 2 + 3 * i for i in range(k)]

    assert all(bays(n) == bays(n, 3) == old(n) for n in range(1, 100))
    assert bays(9, 4) == [2, 6]          # piers at both ends


def test_build_settings_merge():
    from style import DEFAULT_BUILD, build_settings

    assert build_settings(None) == DEFAULT_BUILD
    assert build_settings({"build": {"bay": 4}})["bay"] == 4
    with pytest.raises(KeyError):
        build_settings({"build": {"bays": 4}})


def test_terraces_split_a_slope():
    import numpy as np
    from gotic_build import terraces

    h = np.add.outer(np.arange(12) // 2, np.zeros(6, dtype=int))     # ground rises 1 every 2 cells along x
    cells = np.argwhere(np.ones((12, 6), dtype=bool))
    assert terraces(cells, h, 1, (0, 0)) == {}
    off = terraces(cells, h, 3, (0, 0))
    assert sorted(set(off.values())) == [0, 2, 4]                       # three bands, the door's at 0
    assert off[(0, 0)] == 0 and off[(11, 5)] == 4
    assert set(terraces(cells, h, 3, (0, 0), {(11, 5): 6}).values()) == {0, 2, 6}
    assert terraces(cells, np.zeros((12, 6)), 3, (0, 0)) == {}          # level ground: one level


def test_slope_settings_pass_checks_flat():
    from gotic_build import check, door_reach

    for s in ({"foundation": "plinth", "plot_levels": 3}, {"street_stairs": True}):
        P, m = built("flat", 14, settings=s)
        check(m, P["state"])
        assert door_reach(m, P["state"], m.hs)[0] == 86


@pytest.mark.slow
def test_plinth_and_terraces_move_less_earth_hills256():
    from gotic import plan
    from gotic_build import build, check, door_reach, earthworks

    P = plan("hills256", 14)
    st = P["state"]
    m0 = build(P, 14)
    m1 = build(P, 14, settings={"foundation": "plinth", "plot_levels": 3})
    m2 = build(P, 14, settings={"street_stairs": True})
    e0, e1 = earthworks(m0, st), earthworks(m1, st)
    assert e1["cut"] < e0["cut"] and e1["fill"] < e0["fill"] and e1["plinth"] <= e0["plinth"]
    r0 = door_reach(m0, st, m0.hs)
    for m in (m1, m2):
        check(m, st)
        assert door_reach(m, st, m.hs)[0] >= r0[0]
    assert m2.log["stairs"] > 0 and earthworks(m2, st) == e0


def test_profiles_use_default_build_and_bad_keys_fail():
    from city import profile
    from gotic_build import build
    from style import DEFAULT_BUILD, build_settings

    assert build_settings(profile("barcelona")) == DEFAULT_BUILD
    with pytest.raises(KeyError):
        build({"state": None}, settings={"plot_level": 3})


@pytest.mark.slow
def test_slope_settings_furnished_v2():
    from gotic_build import build, check, door_reach, earthworks
    from gotic_furniture import check as check_furniture
    from landmarks import plan_v2

    P = plan_v2("gotic256", 14)
    st = P["state"]
    m0 = build(P, 14, furnish=True)
    m1 = build(P, 14, furnish=True, settings={"foundation": "plinth", "plot_levels": 3, "street_stairs": True})
    check(m1, st)
    assert check_furniture(m1, st, m1.furniture) == check_furniture(m0, st, m0.furniture)
    assert door_reach(m1, st, m1.hs, m1.furniture.walk)[0] >= door_reach(m0, st, m0.hs, m0.furniture.walk)[0]
    assert earthworks(m1, st)["earth"] < earthworks(m0, st)["earth"] and m1.log["stairs"] > 0
