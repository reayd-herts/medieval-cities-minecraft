"""MSCAI-28: one scale, 1 block = 1 m (make_city's default); --scale compact keeps the earlier plans and builds."""

import citypack
import numpy as np
import pytest

C_REAL = {c: __import__("json").loads((citypack.ROOT / c / "city.json").read_text())["real_scale"]
          for c in ("barcelona", "florence", "split")}


def test_scale_overlay():
    for city in ("barcelona", "florence", "split"):
        c, r = citypack.load(city), citypack.load(city, scale="real")
        assert "real_scale" not in c and c["scale"] == "compact" and r["scale"] == "real"
        assert r["layout"]["core"] != c["layout"]["core"] and r["streets"]["block_scale"] == 1.0
        assert r["layout"]["square_quantiles"] and r["streets"]["square_rect"] is True
        assert all(r["layout"][k] == v for k, v in c["layout"].items() if k not in C_REAL[city]["layout"])
    assert citypack.load("barcelona", scale="real")["layout"]["core"] == [360, 300]       # Barcino, about 1.3 km round
    with pytest.raises(ValueError):
        citypack.load("barcelona", scale="huge")


def test_real_plan_on_256_shrinks_and_squares_are_rectangles():
    """On a 256 map the real-scale Roman town does not fit: it is shrunk (and says so); every planned square is
    one whole rectangle on the map, its area within the measured 5-95% range."""
    import make_city
    from city import check
    P = make_city.plan_for("barcelona", "gotic256", 0)
    st = P["state"]
    check(P, citypack.profile("barcelona", scale="real"))
    assert P["core_scale"] < 1 and P["core_used"].startswith("shrunk")
    q = citypack.load("barcelona", scale="real")["layout"]["square_quantiles"]
    assert st.square_rects
    for x, z, a, b in st.square_rects:
        assert 0 <= x and 0 <= z and x + a <= 256 and z + b <= 256
        assert st.square[x:x + a, z:z + b].all()
        assert 0.9 * q[0] <= a * b <= 1.1 * q[-1] or min(a, b) == 6
    assert st.w.wall_t == 4 and st.w.tower_out == 3


@pytest.mark.slow
def test_real_plan_512_full_size_core():
    """On a 512 map the Roman town can be built at Barcino's size; about 76-78 towers, as Barcino had."""
    import make_city
    from gotic_stats import label
    P = make_city.plan_for("barcelona", "m512_08", 0)
    st = P["state"]
    _, sizes, _ = label(st.tower)
    assert P["core_scale"] == 1 and 60 <= len(sizes) <= 90, (P["core_used"], len(sizes))


@pytest.fixture(scope="module")
def real_gotic256():
    import make_city
    from style import build_settings
    P, m, s = make_city.make("barcelona", "gotic256", 0, furnish=False)
    return P, m, s, build_settings({"build": citypack.load("barcelona", scale="real")["build"]})


def test_real_wall_walk_towers_and_squares(real_gotic256):
    """M4: the wall walk goes all round without a step over one block; towers project, with doors to the walk,
    and the gate towers hold stairs. M3: every square is paved at one height and is a whole rectangle."""
    import real_scale
    P, m, s, S = real_gotic256
    M = real_scale.measures(P, m, S)
    assert M["wall"]["walk_largest_share"] >= 0.95 and M["wall"]["walk_sides"] == 4, M["wall"]
    assert m.log["wall"]["stairs"] >= 4 and m.log["wall"]["doors"] >= M["wall"]["towers"]
    assert M["squares"]["flat_max"] == 0 and M["squares"]["rect_min"] >= 0.99, M["squares"]


def test_compact_wall_walk_is_broken():
    """The measure on the earlier (compact) build: towers solid to the top, the walk cut at every tower."""
    import make_city
    import real_scale
    from style import build_settings
    P, m, s = make_city.make("barcelona", "flat", 0, furnish=False, scale="compact")
    M = real_scale.wall_measures(P, m, build_settings({"build": citypack.load("barcelona")["build"]}))
    assert M["walk_largest_share"] < 0.5


def test_straighten_makes_one_axis_bridge():
    """M5: a path crossing a river on the diagonal becomes a straight run along one axis between two bank cells,
    and the route goes on from the far bridge head over land."""
    from city import straighten
    W = 40
    L = {"water": np.zeros((W, W), dtype=bool), "h": np.zeros((W, W))}
    L["water"][:, 15:22] = True                                       # a river along x, 7 wide
    path = [c for i in range(30) for c in ((5 + i, i), (6 + i, i))]  # a staircase across it, on the diagonal
    out, spans = straighten(L, path)
    assert len(spans) == 1
    run = spans[0]
    assert len({c[0] for c in run}) == 1 or len({c[1] for c in run}) == 1      # one axis
    assert not L["water"][run[0]] and not L["water"][run[-1]] and all(L["water"][c] for c in run[1:-1])
    assert all(abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1 for a, b in zip(out, out[1:]))   # 4-connected
    assert not any(L["water"][c] for c in out if c not in set(run))


def test_grand_profile():
    """M6: the channel never rises, stays above the ground, and clears a street by OVER_STREET."""
    import aqueduct as aq
    g = np.zeros((60, 3), dtype=int)
    g[:10, :] = 20                                                    # high ground at the source
    street = np.zeros((60, 3), dtype=bool)
    street[40, :] = True
    path = [(x, 1, 24) for x in range(60)]
    need = g + 1
    out = aq.grand_profile(path, g, street, need, {"max_height": 20})
    ys = [y for _, _, y in out]
    assert all(b <= a for a, b in zip(ys, ys[1:]))
    assert all(y >= g[x, z] + 1 for x, z, y in out)
    assert out[40][2] - g[40, 1] >= aq.OVER_STREET
    assert sum(y - g[x, z] >= 3 for x, z, y in out) > 30                # an arcade over the low ground


def test_real_bridges_and_aqueduct(real_gotic256):
    """M5 and M6 on a real build: straight arch bridges, and an aqueduct from a reservoir on arches."""
    P, m, s, S = real_gotic256
    st = P["state"]
    assert st.bridges and all(len({c[0] for c in b["cells"]}) == 1 or len({c[1] for c in b["cells"]}) == 1
                              for b in st.bridges)
    assert m.log["bridges"]["arches"] >= len(st.bridges)
    aq = m.log["aqueduct"]
    assert aq["status"] == "ok" and aq["arcade_cells"] > 0 and aq["arcade_height_median"] >= 5, aq
