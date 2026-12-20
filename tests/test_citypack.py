"""City packs: cities/<city>/city.json, the held-out guard, profiles for city.plan, photo credits."""

import citypack
import pytest


def test_packs_load():
    assert citypack.cities() == ["barcelona", "florence", "london", "split"]     # MSCAI-37: London, held out
    held = set()
    for c in citypack.cities():
        C = citypack.load(c)
        assert C["name"] == c and len(C["centre"]) == 2 and isinstance(C["build"], dict)
        assert C["outer_wall"] == {"enabled": False}                           # MSCAI-11: Roman first, no outer wall
        # MSCAI-20: the aqueduct serves the Roman town (split's pack is being filled in by another branch)
        assert C["aqueduct"].get("town", "roman") == "roman" and C["aqueduct"].get("source_distance") == 60
        if C.get("held_out"):
            held.add(c)
    assert held == {"london", "split"}


@pytest.mark.parametrize("city", ["split", "london"])
def test_held_out_guard(city):
    citypack.load(city)                                     # the final test may read it
    citypack.load(city, scale="real", bpm=2)
    with pytest.raises(PermissionError):
        citypack.load(city, for_tuning=True)
    with pytest.raises(PermissionError):
        citypack.profile(city, for_tuning=True)
    citypack.load("barcelona", for_tuning=True)


def test_profile_matches_city_profile():
    from city import profile
    a, b = vars(citypack.profile("barcelona")), vars(profile("barcelona"))
    for k in ("core", "forum", "block_t", "depth", "frontage", "square_area", "floors", "materials", "pitched",
              "roman", "drop", "core_min"):
        assert a[k] == b[k], k
    f, g = vars(citypack.profile("florence")), vars(profile("florence"))   # measured 17 Dec (city_stats)
    for k in ("block_t", "frontage", "square_area", "floors", "pitched"):
        assert f[k] == g[k], k


def test_photos(tmp_path, monkeypatch):
    d = tmp_path / "barri_gotic" / "assets"
    d.mkdir(parents=True)
    (d / "assets.csv").write_text("asset_id,asset,file,caption,author,licence,date,source,board\n"
                                  "09,facades,09_facades/a.jpg,A,X,CC BY 4.0,2020,https://e/a,1\n"
                                  "20a,aqueduct,20a_aqueduct/b.jpg,B,Y,CC0,2021,https://e/b,0\n")
    monkeypatch.setenv("CITY_PHOTOS", str(tmp_path))
    C = citypack.load("barcelona")
    assert C["photos"]("09_facades") == C["photos"](9) == [
        {"path": d / "09_facades/a.jpg", "caption": "A", "author": "X", "licence": "CC BY 4.0", "date": "2020",
         "source": "https://e/a"}]
    assert C["photos"]("20a")[0]["licence"] == "CC0"
    assert C["photos"]("30") == []


@pytest.mark.skipif(not (citypack.photo_root() / "barri_gotic" / "assets" / "assets.csv").exists(),
                    reason="photo folder not on this machine")
def test_real_photos_exist():
    ps = citypack.load("barcelona")["photos"]("09")
    assert ps and all(p["path"].exists() and p["licence"] for p in ps)


def test_split_pack_for_final_test():
    """MSCAI-16: Split has a measured layout and house targets for the final test, and stays guarded."""
    S, B = citypack.load("split"), citypack.load("barcelona")
    assert set(S["house_targets"]) - {"notes"} == set(B["house_targets"])
    assert set(S["house_targets"]["notes"]) == set(B["house_targets"]) - {"source"}
    p = citypack.profile("split")
    assert p.roman and p.targets_n["floors"] >= 50 and all(isinstance(k, int) for k in p.floors)
    with pytest.raises(PermissionError):
        citypack.profile("split", for_tuning=True)
    from judging.page5 import main
    with pytest.raises(PermissionError):                     # page5 refuses Split without --final
        main(["--city", "split"])
