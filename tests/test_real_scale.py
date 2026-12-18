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


# make_city plan and block-model hashes recorded before MSCAI-28 (compact = the pack as it was), seed 0, no furniture
COMPACT = {
    "barcelona/flat": ("a50b0f28673e70d8b5272b701c6d42a42a15107288b9cd9c46225a0e6cd819c1",
        "c4e25c4e1a95caf00a790311b75e1100f505c4ada3d4ccf98af35d6aab335924"),
    "barcelona/gotic256": ("758166a480f7699dd221e3421e01d49fe86c66c675aa1c96c06473319f9cf248",
        "5374e9e36a0b88b58745e7ec178e2bc7b5187def13db5fd630c22fbd80a54c2e"),
    "barcelona/hills256": ("8fd3edf91ea8c119ad1fb918c2d3bac1bbddc6ebbdc7206ddd18617fe8134443",
        "b60a476fed27aa53767bdc120617a478b45224d25e50aca10a9fdc4e8471c03b"),
    "florence/flat": ("1f173e6be92bf635d4c7ce4e12f327566f50c0153a3cf384ead397a448ef6228",
        "5d9969b0dce5af05c4433b8344b510b5fc106c782fc601f95714c9b9cdc58af0"),
    "florence/gotic256": ("1191c4a5290311d5878ad84de1f5ae89782a7f3fd9c379af68415f4a019a19c3",
        "8f2a968e0eba6baa2a4d772bc9fd7ae4b7e1fedd0a97f5021a1127fb7353afcc"),
    "florence/hills256": ("d7e9379d609b6a96c46fa26f9ad904f381889926b7cd0d1ebf197dbb23a2e214",
        "5413e1f7ee609a51dc2a4a43a1e6ed8ea9bfc2628925d88b72138d7165a9b9a4"),
    "split/flat": ("ed6ee4f9f82196d49d7236f8ebcd69cfce9f71a50a45c6bf8c6f42b7ff87b2f2",
        "4aa103ca0603221dfaf1346fed1b6faa995c408856c4f99c1d25db26a4d2d5a1"),
    "split/gotic256": ("bac1d4b6842a47c662fe9822d8d15700d076e430805cc784a2c2ba57a1ad2a05",
        "ffed91490716c8f704e99c245d0af24dc7694e52198f9987d5499ddf4c6379a9"),
    "split/hills256": ("90bfd5734dfda4fb6e7caa4f762e50c0c3c66a51d32841c260ffe256ceda3ef8",
        "8c4f942810e1b78167d2a9983ac312bb18e2ac9251b66bab0c0bf351c20a5e7d"),
}
# Re-recorded for MSCAI-29: at real scale the houses follow the pack's two design sets (old_town inside the Roman
# wall, later_town outside) and old_town.place removes the plots under the landmarks (plan hash: plots, placed);
# again after the landmark search was capped to the nearest candidates and the temple got smaller fallbacks.
REAL = {"barcelona/gotic256": ("552b2727417c9b5bfb52807c6fe76c46f062e290a370889d7ef357ede24133bf",
                               "2d6c40afe7a7e34ab8576aa8d75206732c397e3f1aa95b5657deecbd594bc7bb")}


def hashes(P, m):
    import hashlib
    st, h = P["state"], hashlib.sha256()
    for k in ("street", "square", "wall", "tower", "walled", "plots"):
        h.update(np.ascontiguousarray(getattr(st, k)).tobytes())
    h.update(repr(st.placed).encode())
    return h.hexdigest(), hashlib.sha256(repr(sorted(m.blocks.items())).encode()).hexdigest()


@pytest.mark.parametrize("key", ["barcelona/flat", "florence/flat", "split/flat"])
def test_compact_unchanged_fast(key):
    import make_city
    city, name = key.split("/")
    assert hashes(*make_city.make(city, name, 0, furnish=False, scale="compact")[:2]) == COMPACT[key]


@pytest.mark.slow
@pytest.mark.parametrize("key", [k for k in COMPACT if not k.endswith("/flat")])
def test_compact_unchanged(key):
    import make_city
    city, name = key.split("/")
    assert hashes(*make_city.make(city, name, 0, furnish=False, scale="compact")[:2]) == COMPACT[key]


def test_real_regression_hash(real_gotic256):
    P, m, s, S = real_gotic256
    assert hashes(P, m) == REAL["barcelona/gotic256"]


@pytest.mark.slow
def test_real_wall_walk_thin_wall_florence():
    """A 2-thick wall (Florence) has no inner parapet; the walk runs through the round towers."""
    import make_city
    import real_scale
    from style import build_settings
    P, m, s = make_city.make("florence", "hills256", 0, furnish=False)
    M = real_scale.wall_measures(P, m, build_settings({"build": citypack.load("florence", scale="real")["build"]}))
    assert M["walk_largest_share"] >= 0.95 and M["walk_sides"] == 4, M
