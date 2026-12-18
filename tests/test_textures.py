"""Texture atlas (tools/texture_atlas.py) and textured card pictures (tools/block_picture.py), MSCAI-30.
The atlas needs the local Minecraft jar (Mojang's textures, never committed): those tests skip without it."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import block_picture  # noqa: E402

BLOCKS = {(x, y, 0): ("stonebrick", 0) for x in range(3) for y in range(3)}
BLOCKS[(1, 0, -1)] = ("dark_oak_door", 3)
BLOCKS[(1, 1, -1)] = ("dark_oak_door", 8)


def test_no_atlas_draws_flat(monkeypatch):
    monkeypatch.setattr(block_picture, "atlas", lambda: None)
    for f in (block_picture.elevation, block_picture.oblique):
        assert np.array_equal(np.asarray(f(BLOCKS, textures=True)), np.asarray(f(BLOCKS)))


def test_atlas_resolves_every_colour(tmp_path, monkeypatch):
    import texture_atlas
    if not texture_atlas.JAR.exists():
        pytest.skip("no Minecraft jar")
    blocks, by_colour, _ = texture_atlas.build(out=tmp_path)
    A = json.loads((tmp_path / "atlas.json").read_text())
    assert A["tile"] == 16 and len(A["tiles"]) <= 256
    from export_viewer import COLOURS, colour
    for k in COLOURS:                                      # every colour an export can hold has its tiles
        name, data = (k, 0) if isinstance(k, str) else k
        assert colour(name, data)[0] in by_colour and colour(name, data, texture=False)[0] in by_colour
    door = blocks["dark_oak_door:0"]
    assert door[3] != door[1]                              # upper half: its own texture
    real = block_picture.atlas.__wrapped__
    monkeypatch.setattr(block_picture, "atlas", lambda: real(tmp_path))
    flat, tex = block_picture.elevation(BLOCKS), block_picture.elevation(BLOCKS, textures=True)
    assert flat.size == tex.size and not np.array_equal(np.asarray(flat), np.asarray(tex))
    assert block_picture.oblique(BLOCKS, scale=16, textures=True).size == block_picture.oblique(BLOCKS, scale=16).size
