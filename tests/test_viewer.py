"""Build-order recording (Model.order) and the viewer export (tools/export_viewer.py), on the flat map."""

import hashlib
import importlib.util
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent


def test_order_recorded_and_export(tmp_path):
    from gotic import plan
    from gotic_build import build

    P = plan("flat", 14)
    m = build(P, 14)
    # recording the order does not change the block model (same hash as test_build_settings)
    assert hashlib.sha256(repr(sorted(m.blocks.items())).encode()).hexdigest() == \
        "c5abb9b6ad82d3c58b73228e64233ff24599bab7038bb39c3c68c3b9480589b1"
    assert m.order.keys() == m.blocks.keys()
    assert {s for _, s in m.order.values()} >= {"streets", "roman houses", "roman wall"}
    assert len({q for q, _ in m.order.values()}) == len(m.order)

    spec = importlib.util.spec_from_file_location("export_viewer", ROOT / "tools" / "export_viewer.py")
    ev = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ev)
    st = P["state"]
    meta = ev.export(m, st, tmp_path / "flat.json")
    assert json.loads((tmp_path / "flat.json").read_text())["n"] == meta["n"]
    C = meta["W"] * meta["D"]
    back, a = ev.load(tmp_path / "flat.json")          # gzipped .bin read back: same layout and length
    assert back["bytes"] == 6 * meta["n"] + 8 * C and len(a["x"]) == meta["n"] and len(a["cut_at"]) == C

    # visible blocks counted independently: not air, and not opaque on all six sides
    h = st.L["h"].astype(int)
    ground = {}
    for (x, y, z) in m.blocks:
        if y <= h[x, z]:
            ground[(x, z)] = min(ground.get((x, z), h[x, z]), y - 1)

    def solid(x, y, z):
        nd = m.blocks.get((x, y, z))
        if nd is not None:
            return nd[0] in ev.OPAQUE
        return 0 <= x < h.shape[0] and 0 <= z < h.shape[1] and y <= ground.get((x, z), h[x, z])

    sides = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
    visible = sum(1 for (x, y, z), nd in m.blocks.items() if nd[0] != "air"
                  and not all(solid(x + a, y + b, z + c) for a, b, c in sides))
    assert meta["n"] == visible
    starts = [s["start"] for s in meta["stages"]]
    assert starts == sorted(starts) and np.all(np.array(starts) <= meta["n"])

    # format 2: every palette entry names a shape; partial blocks are not cubes; fences connect to neighbours
    assert meta["version"] == 3 and meta["shapes"][0] == [ev.FULL]
    assert all(0 <= p[2] < len(meta["shapes"]) for p in meta["palette"]) and len(meta["shapes"]) > 5


def test_shapes():
    spec = importlib.util.spec_from_file_location("export_viewer", ROOT / "tools" / "export_viewer.py")
    ev = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ev)
    assert ev.shape("stone_slab", 5) == [[0, 0, 0, 16, 8, 16]] and ev.shape("stone_slab", 13) == [[0, 8, 0, 16, 16, 16]]
    assert ev.shape("double_stone_slab", 8) == [ev.FULL] and ev.shape("stonebrick", 0) == [ev.FULL]
    assert ev.shape("sandstone_stairs", 0) == [[0, 0, 0, 16, 8, 16], [8, 8, 0, 16, 16, 16]]       # tall side +x
    assert ev.shape("sandstone_stairs", 4 + 3) == [[0, 8, 0, 16, 16, 16], [0, 0, 0, 16, 8, 8]]   # upside down, -z
    assert ev.shape("dark_oak_door", 8, ("dark_oak_door", 0)) == ev.shape("dark_oak_door", 0) == [[0, 0, 0, 3, 16, 16]]
    assert ev.shape("trapdoor", 4) == [[0, 0, 13, 16, 16, 16]]          # open, facing -z: against the +z side
    assert len(ev.shape("fence", 0, None, 0)) == 1 and len(ev.shape("fence", 0, None, 1 | 4)) == 5
    assert len(ev.shape("cobblestone_wall", 0, None, 3)) == 2           # straight run: no post
    assert ev.shape("iron_bars", 0, None, 0) == ev.shape("iron_bars", 0, None, 15)   # a lone pane is a cross


def test_all_entry_and_thumbnail(tmp_path):
    """One --all job on the flat map: gzip export, index.json entry and thumbnail; a failing map gives an error."""
    spec = importlib.util.spec_from_file_location("export_viewer", ROOT / "tools" / "export_viewer.py")
    ev = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ev)
    e = ev.run(("barcelona", "flat", 0), tmp_path, scale="compact")      # flat (128) has no room at real scale
    assert "error" not in e and e["W"] == e["D"] == 128 and e["blocks"] > 0 and "aqueduct" in e
    assert (tmp_path / "barcelona_flat_s0.bin.gz").read_bytes()[:2] == b"\x1f\x8b"
    from PIL import Image
    assert Image.open(tmp_path / "thumbs" / "barcelona_flat.png").size == (256, 256)
    assert "error" in ev.run(("barcelona", "no_such_map", 0), tmp_path)
    names, skipped = ev.maps()
    assert "gotic256" in names and "full" in names and not skipped     # format 3: maps over 256 too


def test_wide_map_round_trip_and_old_format(tmp_path):
    """MSCAI-28, format 3: x and z beyond 255 survive export/load; a format-2 file (uint8 x, y, z) still loads."""
    import gzip
    from types import SimpleNamespace

    from build import Model
    spec = importlib.util.spec_from_file_location("export_viewer", ROOT / "tools" / "export_viewer.py")
    ev = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ev)
    W, D = 300, 280
    z = np.zeros((W, D), dtype=bool)
    L = {"h": np.full((W, D), 60), "h_w": np.full((W, D), 60), "water": z, "tree": z, "steep": z}
    m = Model(L)
    for x, y, zz in ((0, 61, 0), (299, 70, 279), (257, 61, 3)):
        m.set(x, y, zz, "stonebrick")
    st = SimpleNamespace(L=L, plots=np.zeros((W, D), int), square=z, walled=z, core=(10, 10, 20, 20))
    ev.export(m, st, tmp_path / "wide.json")
    back, a = ev.load(tmp_path / "wide.json")
    assert back["version"] == 3 and sorted(zip(a["x"].tolist(), a["y"].tolist(), a["z"].tolist())) == \
        [(0, 61, 0), (257, 61, 3), (299, 70, 279)]
    # a format-2 file written by hand: uint8 x, y, z, colour, then the column arrays
    n, C = 2, 4
    raw = b"".join(np.array(v, dtype=dt).tobytes() for v, dt in (
        ([1, 2], np.uint8), ([60, 61], np.uint8), ([0, 1], np.uint8), ([0, 0], np.uint8),
        ([60] * C, np.uint8), ([0] * C, np.uint8), ([60] * C, np.uint8), ([60] * C, np.uint8),
        ([2**32 - 1] * C, np.uint32)))
    (tmp_path / "old.bin.gz").write_bytes(gzip.compress(raw))
    (tmp_path / "old.json").write_text(json.dumps({"W": 2, "D": 2, "n": n, "bytes": len(raw), "version": 2}))
    _, a = ev.load(tmp_path / "old.json")
    assert a["x"].tolist() == [1, 2] and a["y"].tolist() == [60, 61] and a["z"].tolist() == [0, 1]
