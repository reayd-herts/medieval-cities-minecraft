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
    assert back["bytes"] == 4 * meta["n"] + 8 * C and len(a["x"]) == meta["n"] and len(a["cut_at"]) == C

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


def test_all_entry_and_thumbnail(tmp_path):
    """One --all job on the flat map: gzip export, index.json entry and thumbnail; a failing map gives an error."""
    spec = importlib.util.spec_from_file_location("export_viewer", ROOT / "tools" / "export_viewer.py")
    ev = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ev)
    e = ev.run(("barcelona", "flat", 0), tmp_path)
    assert "error" not in e and e["W"] == e["D"] == 128 and e["blocks"] > 0 and "aqueduct" in e
    assert (tmp_path / "barcelona_flat_s0.bin.gz").read_bytes()[:2] == b"\x1f\x8b"
    from PIL import Image
    assert Image.open(tmp_path / "thumbs" / "barcelona_flat.png").size == (256, 256)
    assert "error" in ev.run(("barcelona", "no_such_map", 0), tmp_path)
    names, skipped = ev.maps()
    assert "gotic256" in names and "full" in skipped
