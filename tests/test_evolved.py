"""Stage 1 into stage 2 (make_city --evolved): the best evolved genome becomes each style's build settings."""

import citypack
import make_city
from style import build_settings, style_builds


def test_evolved_builds_barcelona():
    C = citypack.load("barcelona", scale="real", bpm=2)
    styles = style_builds(C)
    out = make_city.evolved_builds(C, styles, "barcelona")
    for name, b in out.items():
        g = make_city.best_genome("barcelona", name)
        assert "floors" not in g                     # the city plan decides the floors
        assert b["bay"] == g["bay"] and b["foundation"] == g["foundation"]
        assert len(b["materials"]) == 1              # one wall block, from the style's photo palette
        build_settings({"build": {k: v for k, v in b.items()}})   # every key is a known setting
