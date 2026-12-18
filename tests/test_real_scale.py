"""MSCAI-28: one scale, 1 block = 1 m (make_city's default); --scale compact keeps the earlier plans and builds."""

import citypack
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
