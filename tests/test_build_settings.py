"""Building and terrain settings (MSCAI-21, MSCAI-22).

The regression hashes were recorded from gotic_build.py before its constants became settings:
with the default settings the block model, and so the random-number stream, must not change.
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
    assert model_hash(m) == "fb5aafc8785929d044c5ab4cd8e1d9193520af35024cdd206ff3ecb08173bfcf"


@pytest.mark.slow
def test_default_build_unchanged_gotic256():
    _, m = built("gotic256", 14)
    assert model_hash(m) == "f8eadd0e4a6ba87cc41286f86d9f17ef70b26310cdcfd76e26062e9663b20b96"


@pytest.mark.slow
def test_default_build_unchanged_hills256():
    _, m = built("hills256", 14)
    assert model_hash(m) == "fc0b8d4ca2316c1fd53e760cb076b6b8e764d411c69cc8aadcd76ecd711d0fa1"


@pytest.mark.slow
def test_default_build_unchanged_v2_furnished():
    from gotic_build import build
    from landmarks import plan_v2

    m = build(plan_v2("gotic256", 14), 14, furnish=True)
    assert model_hash(m) == "f7bdc0800a20c69a6f969a7b98f5f607d26f40467fefaf2a70804128121bca8a"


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
