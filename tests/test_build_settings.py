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
