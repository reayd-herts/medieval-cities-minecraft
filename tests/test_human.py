"""Human check and feedback (generator/judging/human.py, tools/rate_server.py; MSCAI-26), with SIMULATED ratings.

A simulated rater is the panel with one judge weighted heavily, rescaled, plus noise. Its files are written to
pytest's tmp_path under names that are not the real ratings file names."""

import csv
import json
import shutil
import threading
import urllib.request
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

import citypack
import numpy as np
import pytest
from judging import human
from judging.elements import plot_context, toy_state
from judging.judges import mean_score

ROOT = Path(__file__).resolve().parent.parent
G = {"balcony": 0.6, "long_balcony": False, "shop": True, "shutters": True, "trim": 1, "floors": 5,
     "ground_floor": 5, "storey": 4, "bay": 3, "lamp_every": 8, "roof_steps": 2, "plot_levels": 1,
     "foundation": "cut_fill"}
TRUE = {"proportion": 0.1, "rhythm": 0.7, "features": 0.1, "light": 0.1}


def simulated(n=40, seed=0):
    """Sample rows with random judge scores and a simulated person who mostly looks at the window rhythm."""
    rng = np.random.default_rng(seed)
    rows, ratings = [], []
    for i in range(n):
        r = {"id": f"h{i + 1:02d}", "map": "toy", "plan_seed": 0, "plot": i, "floors": 5, "source": "random",
             "genome": json.dumps(G), **{q: round(float(rng.uniform(0, 10)), 2) for q in human.QUALITY},
             "door": 10.0, "walk": 10.0, "earth": round(float(rng.uniform(7, 10)), 2)}
        res = {k: {"score": r[k]} for k in ("door", "walk", "earth", *human.QUALITY)}
        r["panel"] = mean_score(res)
        rows.append(r)
        y = 0.8 * mean_score(res, TRUE) + 1 + rng.normal(0, 0.3)
        ratings.append({"id": r["id"], "type": "house", "score": round(float(np.clip(y, 0, 10)), 1),
                        "note": "too regular, windows repeat" if i == 3 else ""})
    return rows, ratings


def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def test_weights_default_unchanged():
    res = {"door": {"score": 10}, "walk": {"score": 9}, "earth": {"score": 8}, "proportion": {"score": 6},
           "rhythm": {"score": 2}, "features": {"score": 7}, "light": {"score": 5}, "likeness": {"score": None}}
    assert mean_score(res) == round(0.72 * 5, 3)
    assert mean_score(res, {q: 0.25 for q in human.QUALITY}) == mean_score(res)
    assert mean_score(res, {"rhythm": 1.0}) == round(0.72 * 2, 3)


def test_fit_recovers_heavy_judge(tmp_path):
    rows, ratings = simulated()
    write_csv(tmp_path / "sample.csv", rows)
    write_csv(tmp_path / "simulated_ratings_round1.csv", ratings)
    pack = tmp_path / "city.json"
    shutil.copy(human.PACK, pack)
    out = human.fit(tmp_path, pack, tmp_path / "simulated_ratings_round1.csv", tmp_path / "sample.csv")
    w = out["weights"]
    assert max(w, key=w.get) == "rhythm" and w["rhythm"] > 0.55 and abs(sum(w.values()) - 1) < 0.01
    assert out["loo_rmse"]["human_weights"] < out["loo_rmse"]["equal_weights"]
    assert out["n"] == 40 and out["agreement_spearman"]["rhythm"]["rho"] > 0.6
    assert out["agreement_spearman"]["door"]["rho"] is None                    # constant judge: no ranking
    assert "h04" in " ".join(out["notes_by_judge"]["rhythm"])
    # the pack gains judge_weights and nothing else; the real pack is untouched
    old, new = json.loads(human.PACK.read_text()), json.loads(pack.read_text())
    assert "judge_weights" not in old and {k: v for k, v in new.items() if k != "judge_weights"} == old
    assert new["judge_weights"] == w
    assert (tmp_path / "human_check_barcelona.md").exists()


@pytest.fixture(scope="module")
def toy():
    prof = citypack.profile("barcelona", for_tuning=True)
    targets = citypack.load("barcelona", for_tuning=True)["house_targets"]
    out = []
    for rise in (0, 3):
        st = toy_state()
        st.L["h"][:, 15:] += rise
        c = plot_context(st, 1, prof, [], targets)
        c.map, c.plan_seed = f"toy{rise}", 0
        out.append(c)
    return out


def test_evolve_round2_and_compare(toy, tmp_path):
    """Round 2 on a short setting writes its own files and a blind round-2 set; compare pairs by plot."""
    pack = tmp_path / "city.json"
    shutil.copy(human.PACK, pack)
    human.save_weights(pack, TRUE)
    out = human.evolve(tmp_path, tmp_path / "pages", pack, [toy[0]], toy, seeds=(0,), gens=2, pop=4,
                       round1={0: G}, exclude=set(), n_round2=2)
    assert out["weights"] == TRUE and out["plots"] == 2
    assert out["equal_panel"]["n"] == 2 and "round2_mean" in out["human_panel"]
    names = {p.name for p in tmp_path.iterdir()}
    assert {"human_round2_barcelona.json", "human_unseen_plots_barcelona_round2.csv",
            "human_evolution_seeds_barcelona_round2.csv", "human_sample_barcelona_round2.csv"} <= names
    idx = json.loads((tmp_path / "pages" / "round2" / "index.json").read_text())
    assert len(idx["items"]) == 4 and set(idx["items"][0]) == {"id", "type"}       # blind: id and type only
    for it in idx["items"]:
        for ext in (".json", ".bin.gz", ".png"):
            assert (tmp_path / "pages" / "round2" / f"{it['id']}{ext}").exists()
    meta = json.loads((tmp_path / "pages" / "round2" / f"{idx['items'][0]['id']}.json").read_text())
    assert meta["W"] <= 40 and meta["n"] > 100 and "front" in meta
    sample = list(csv.DictReader((tmp_path / "human_sample_barcelona_round2.csv").open()))
    fake = [{"id": r["id"], "score": 8 if r["source"].startswith("round2") else 4, "note": ""} for r in sample]
    write_csv(tmp_path / "simulated_ratings_round2.csv", fake)
    c = human.compare(tmp_path, tmp_path / "simulated_ratings_round2.csv")
    assert c["pairs"] == 2 and c["round2_mean"] == 8 and c["better"] == 2


def test_rate_server_writes_csv(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("rate_server", ROOT / "tools" / "rate_server.py")
    rs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rs)
    rs.Handler.results, rs.Handler.feedback = tmp_path, False
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(rs.Handler, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{httpd.server_port}"
    ids = [it["id"] for it in json.loads((ROOT / "tools/viewer/rate/round1/index.json").read_text())["items"]]
    body = f'id,type,score,note\n{ids[0]},house,7,"nice, but ""flat"""\n{ids[1]},house,3,\n'.encode()
    try:
        r = urllib.request.urlopen(urllib.request.Request(f"{url}/ratings?set=round1", body, method="POST"))
        assert json.loads(r.read())["n"] == 2
        rows = list(csv.DictReader((tmp_path / "human_ratings_barcelona_round1.csv").open()))
        assert rows[0]["note"] == 'nice, but "flat"' and rows[1]["score"] == "3"
        bad = urllib.request.Request(f"{url}/ratings?set=round1", b"id,score\nnope,5\n", method="POST")
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(bad)
        assert urllib.request.urlopen(f"{url}/tools/viewer/rate.html").status == 200
    finally:
        httpd.shutdown()
    assert not (ROOT / "results" / "human_ratings_barcelona_round1.csv").exists()
