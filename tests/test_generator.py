"""Smoke tests for the generator moved in from the coursework journal.

They import the modules and run the self-tests the modules already have. generator/ is on
sys.path through pyproject.toml (pythonpath), which is also how layers.py finds the copy of
TerrainFeatures.py that sits beside it.
"""

import importlib
from pathlib import Path

import pytest

GENERATOR = Path(__file__).resolve().parents[1] / "generator"

CORE = ["layers", "gotic", "gotic_stats", "gotic_build", "gotic_furniture", "landmarks", "city", "city_build",
        "city_stats", "city_runs", "village", "metrics", "holdout", "build", "render"]


@pytest.mark.parametrize("name", CORE)
def test_import(name):
    importlib.import_module(name)


@pytest.mark.parametrize("name", ["write_world", "write_world_v2"])
def test_import_world_writers(name):
    pytest.importorskip("amulet", reason="world writing runs in the Python 3.8 env (requirements-amulet.txt)")
    importlib.import_module(name)


@pytest.mark.parametrize("name", ["layers", "gotic_stats", "gotic_furniture"])
def test_selftest_fast(name):
    importlib.import_module(name).selftest()


def test_metrics_pure():
    # the asserts from metrics.py's __main__, without its village.plan call
    from metrics import clark_evans, hull_area

    assert hull_area([(0, 0), (4, 0), (4, 3), (0, 3), (2, 1)]) == 12.0
    grid = [(x, z) for x in range(0, 50, 10) for z in range(0, 50, 10)]
    assert clark_evans(grid) > 1.5
    assert clark_evans([(0, 0), (1, 0), (0, 1), (1, 1), (40, 40), (41, 40), (40, 41), (41, 41)]) < 1


@pytest.mark.slow
@pytest.mark.parametrize("name", ["gotic", "gotic_build", "build", "city", "village"])
def test_selftest_slow(name):
    importlib.import_module(name).selftest()


@pytest.mark.slow
@pytest.mark.skipif(not (GENERATOR.parent / "style_reference" / "barri_gotic" / "maps" / "osm_data" / "gotic.json")
                    .exists(), reason="needs the Barcelona OpenStreetMap extract, not in this repository")
def test_city_stats_selftest():
    importlib.import_module("city_stats").selftest()
