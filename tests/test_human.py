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
        ratings.append({"id": r["id"], "type": "house", "likeness": likert(y), "quality": likert(10 - y),
                        "note": "too regular, windows repeat" if i == 3 else ""})
    return rows, ratings


def likert(y):
    """A 0-10 value as a 7-point Likert answer: rounded and clipped to 1-7."""
    return int(np.clip(round(1 + 0.6 * y), 1, 7))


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
    real = human.PACK.read_bytes()
    out = human.fit(tmp_path, pack, tmp_path / "simulated_ratings_round1.csv", tmp_path / "sample.csv")
    w = out["weights"]
    assert max(w, key=w.get) == "rhythm" and w["rhythm"] > 0.55 and abs(sum(w.values()) - 1) < 0.01
    assert out["fitted_to"].startswith("likeness") and "quality_fit_information_only" in out
    assert out["agreement_spearman_quality"]["rhythm"]["rho"] < 0                  # quality = the reverse here
    assert out["loo_rmse"]["human_weights"] < out["loo_rmse"]["equal_weights"]
    assert out["n"] == 40 and out["agreement_spearman"]["rhythm"]["rho"] > 0.6
    assert out["agreement_spearman"]["door"]["rho"] is None                    # constant judge: no ranking
    assert "h04" in " ".join(out["notes_by_judge"]["rhythm"])
    # the pack gains judge_weights and nothing else; the real pack is untouched
    assert human.PACK.read_bytes() == real
    old, new = json.loads(real), json.loads(pack.read_text())
    drop = lambda C: {k: v for k, v in C.items() if k != "judge_weights"}  # noqa: E731
    assert drop(new) == drop(old)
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
    fake = [{"id": r["id"], "likeness": 6 if r["source"].startswith("round2") else 3, "quality": 4, "note": ""}
            for r in sample]
    write_csv(tmp_path / "simulated_ratings_round2.csv", fake)
    c = human.compare(tmp_path, tmp_path / "simulated_ratings_round2.csv")
    assert c["pairs"] == 2 and c["likeness"]["round2_median"] == 6 and c["likeness"]["better"] == 2
    assert c["quality"]["better"] == 0 and c["quality"]["p"] == 1.0
    assert c["ranking"]["better"] == 2 and c["marks"] == {"rated": 4, "best": 0, "worst": 0, "no_ranking": False}


def test_rate_server_writes_csv(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("rate_server", ROOT / "tools" / "rate_server.py")
    rs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rs)
    rs.Handler.results, rs.Handler.feedback = tmp_path, False
    real = ROOT / "results" / "human_ratings_barcelona_round1.csv"
    before = real.read_bytes() if real.exists() else None
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(rs.Handler, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{httpd.server_port}"
    ids = [it["id"] for it in json.loads((ROOT / "tools/viewer/rate/round1/index.json").read_text())["items"]]
    body = f'id,type,likeness,quality,note\n{ids[0]},house,7,5,"nice, but ""flat"""\n{ids[1]},house,3,2,\n'.encode()
    post = lambda path, b: urllib.request.urlopen(urllib.request.Request(f"{url}{path}", b, method="POST"))  # noqa: E731
    try:
        r = post("/ratings?set=round1", body)                     # the older CSV (no best_worst): still accepted
        assert json.loads(r.read())["n"] == 2
        rows = list(csv.DictReader((tmp_path / "human_ratings_barcelona_round1.csv").open()))
        assert rows[0]["note"] == 'nice, but "flat"' and rows[1]["likeness"] == "3" and rows[1]["quality"] == "2"
        assert rows[0]["best_worst"] == "0"
        # the grid page: overall notes first, then the CSV with best_worst
        notes = "# Overall notes, Barcelona, set round1\n\n## all\n\nresolution too small\n"
        assert json.loads(post("/notes?set=round1", notes.encode()).read())["written"]
        assert (tmp_path / "human_notes_barcelona_round1.md").read_text() == notes
        post("/ratings?set=round1", f"id,type,likeness,quality,best_worst,note\n{ids[0]},house,4,4,1,\n"
             f"{ids[1]},house,4,4,-1,x\n{ids[2]},house,4,4,0,\n".encode())
        rows = list(csv.DictReader((tmp_path / "human_ratings_barcelona_round1.csv").open()))
        assert [r["best_worst"] for r in rows] == ["1", "-1", "0"]
        post("/notes?set=round1", b"")                            # notes cleared on the page: file removed
        assert not (tmp_path / "human_notes_barcelona_round1.md").exists()
        for b in (b"id,likeness,quality\nnope,5,5\n", f"id,likeness,quality\n{ids[0]},8,5\n".encode(),
                  f"id,likeness,quality,best_worst\n{ids[0]},4,4,2\n".encode()):
            with pytest.raises(urllib.error.HTTPError):
                urllib.request.urlopen(urllib.request.Request(f"{url}/ratings?set=round1", b, method="POST"))
        assert json.loads(urllib.request.urlopen(f"{url}/status").read())["state"] == "idle"
        assert urllib.request.urlopen(f"{url}/tools/viewer/rate.html").status == 200
    finally:
        httpd.shutdown()
    assert (real.read_bytes() if real.exists() else None) == before


def test_elements_summary(tmp_path):
    """Other parts: per-kind medians and counts, Spearman with the program measure and a 'what to change' list."""
    rows = [{"id": f"e{i:02d}", "type": t, "map": "toy", "seed": 0, "x0": 0, "x1": 1, "z0": 0, "z1": 1,
             "measure": human.KINDS[t], "value": v} for i, (t, v) in enumerate(
        [("bridge", s) for s in (8, 12, 16, 20, 24)] + [("square", 300), ("square", 500)])]
    write_csv(tmp_path / "sample.csv", rows)
    fake = [{"id": r["id"], "likeness": r["value"] // 4 if r["type"] == "bridge" else 5, "quality": 4,
             "note": "too narrow" if r["id"] == "e00" else ""} for r in rows]
    write_csv(tmp_path / "simulated_ratings_elements.csv", fake)
    out = human.elements(tmp_path, tmp_path / "simulated_ratings_elements.csv", tmp_path / "sample.csv")
    b = out["kinds"]["bridge"]
    assert b["n"] == 5 and b["likeness"]["spearman_with_measure"]["rho"] == 1.0 and b["lowest"][0]["id"] == "e00"
    assert b["likeness"]["median"] == 4 and b["likeness"]["counts"]["2"] == 1 and b["quality"]["counts"]["4"] == 5
    md = (tmp_path / "human_ratings_barcelona_elements.md").read_text()
    assert "try larger values" in md and "too narrow" in md


@pytest.mark.slow
def test_feedback_cli_simulated(tmp_path):
    """The real round-1 sample, rated by a simulated person, through `human.py feedback` on a short setting:
    weights saved to a copy of the pack, round 2 on two unseen maps; nothing written under results/."""
    sample = list(csv.DictReader((ROOT / "results" / "human_sample_barcelona_round1.csv").open()))
    shutil.copy(ROOT / "results" / "human_sample_barcelona_round1.csv", tmp_path)
    rng = np.random.default_rng(1)
    fake = []
    for r in sample:
        res = {k: {"score": float(r[k])} for k in ("door", "walk", "earth", *human.QUALITY)}
        y = float(mean_score(res, TRUE) + rng.normal(0, 0.3))
        fake.append({"id": r["id"], "likeness": likert(y), "quality": likert(y), "note": ""})
    write_csv(tmp_path / "simulated_ratings_round1.csv", fake)
    pack = tmp_path / "city.json"
    shutil.copy(human.PACK, pack)
    before = sorted(p.name for p in (ROOT / "results").iterdir())
    human.main(["feedback", "--ratings", str(tmp_path / "simulated_ratings_round1.csv"), "--results", str(tmp_path),
                "--pages", str(tmp_path / "pages"), "--pack", str(pack), "--seeds", "0", "--generations", "2",
                "--pop", "4", "--maps", "gdmc21v_a", "gdmc22m_02"])
    w = json.loads(pack.read_text())["judge_weights"]
    assert max(w, key=w.get) == "rhythm"
    r2 = json.loads((tmp_path / "human_round2_barcelona.json").read_text())
    assert r2["plots"] == 6 and r2["weights"] == w
    n = len(json.loads((tmp_path / "pages" / "round2" / "index.json").read_text())["items"])
    assert 0 < n <= 20 and n % 2 == 0                   # pairs on plots the round-1 set did not show
    assert sorted(p.name for p in (ROOT / "results").iterdir()) == before


def bulk_rated(rows, marks=5, seed=0):
    """The grid page used as the student did: every item bulk-set to 4/4, then the `marks` best and worst of a
    simulated person (who follows the rhythm judge) marked +1 / -1."""
    rng = np.random.default_rng(seed)
    true = [mean_score({k: {"score": float(r[k])} for k in ("door", "walk", "earth", *human.QUALITY)}, TRUE)
            + rng.normal(0, 0.1) for r in rows]
    order = np.argsort(true)
    bw = {int(i): -1 for i in order[:marks]} | {int(i): 1 for i in order[-marks:]}
    return [{"id": r["id"], "type": "house", "likeness": 4, "quality": 4, "best_worst": bw.get(i, 0),
             "note": ""} for i, r in enumerate(rows)]


def test_fit_bulk_with_best_worst(tmp_path):
    """Constant Likert answers: no ranking information without marks; with best/worst marks the ranking follows the
    judge the person follows. Overall notes appear in the summary."""
    rows, _ = simulated()
    write_csv(tmp_path / "sample.csv", rows)
    pack = tmp_path / "city.json"
    shutil.copy(human.PACK, pack)
    flat = [{**r, "best_worst": 0} for r in bulk_rated(rows)]
    write_csv(tmp_path / "simulated_flat.csv", flat)
    out = human.fit(tmp_path, pack, tmp_path / "simulated_flat.csv", tmp_path / "sample.csv", save=False)
    assert out["ranking"] == {"rated": 40, "best": 0, "worst": 0, "no_ranking": True}
    assert "No ranking information" in (tmp_path / "human_check_barcelona.md").read_text()
    (tmp_path / "human_notes_barcelona_round1.md").write_text("# Overall notes\n\n## all\n\nsquares not square\n")
    write_csv(tmp_path / "simulated_bw.csv", bulk_rated(rows))
    out = human.fit(tmp_path, pack, tmp_path / "simulated_bw.csv", tmp_path / "sample.csv", save=False)
    assert out["ranking"] == {"rated": 40, "best": 5, "worst": 5, "no_ranking": False}
    assert out["agreement_spearman"]["rhythm"]["rho"] > 0.4
    assert max(out["weights"], key=out["weights"].get) == "rhythm"
    md = (tmp_path / "human_check_barcelona.md").read_text()
    assert "No ranking information" not in md and "### all" in md and "squares not square" in md
    assert out["overall_notes"].endswith("squares not square")


def test_elements_best_worst(tmp_path):
    """Elements: bulk 1/1 with best/worst marks -> per-kind counts and a ranking against the measure."""
    rows = [{"id": f"e{i:02d}", "type": t, "map": "toy", "seed": 0, "x0": 0, "x1": 1, "z0": 0, "z1": 1,
             "measure": human.KINDS[t], "value": v} for i, (t, v) in enumerate(
        [("bridge", s) for s in (8, 12, 16, 20, 24)] + [("wall", h) for h in (5, 10, 15, 20)])]
    write_csv(tmp_path / "sample.csv", rows)
    fake = [{"id": r["id"], "type": r["type"], "likeness": 1, "quality": 1,
             "best_worst": (1 if r["value"] == 24 else -1 if r["value"] == 8 else 0), "note": ""} for r in rows]
    write_csv(tmp_path / "simulated_ratings_elements.csv", fake)
    (tmp_path / "human_notes_barcelona_elements.md").write_text("# n\n\n## wall\n\nwalls need a walkway\n")
    out = human.elements(tmp_path, tmp_path / "simulated_ratings_elements.csv", tmp_path / "sample.csv")
    b, w = out["kinds"]["bridge"], out["kinds"]["wall"]
    assert (b["best"], b["worst"], b["no_ranking"]) == (1, 1, False)
    assert b["ranking"]["spearman_with_measure"]["rho"] > 0.8
    assert b["likeness"]["spearman_with_measure"]["rho"] is None and b["lowest"][0]["id"] == "e00"
    assert w["no_ranking"] and w["best"] == 0
    md = (tmp_path / "human_ratings_barcelona_elements.md").read_text()
    assert "| wall | 4 | 0 / 0 |" in md and "no ranking information" in md and "walls need a walkway" in md


def test_round4_crop_export_round_trip(tmp_path):
    """MSCAI-34: a window of a viewer export written by crop_export/write_export reads back with export_viewer.load,
    blocks shifted into the window, columns sliced, the rest kept out."""
    from export_viewer import load
    W, D = 6, 5
    a = {"x": np.array([0, 2, 4, 5], "<u2"), "z": np.array([0, 1, 3, 4], "<u2"),
         "y": np.array([10, 11, 12, 13], np.uint8), "c": np.array([0, 1, 0, 1], np.uint8),
         "h": np.arange(W * D, dtype=np.uint8),
         "tc": np.zeros(W * D, np.uint8), "cut": np.arange(W * D, dtype=np.uint8), "hw": np.zeros(W * D, np.uint8),
         "cut_at": np.zeros(W * D, np.uint32)}
    meta = {"W": W, "D": D, "n": 4, "version": 3, "palette": [["ffffff", 1, 0], ["000000", 1, 0]],
            "shapes": [[[0, 0, 0, 16, 16, 16]]], "stages": [], "core": [0, 0, W, D]}
    m2, b = human.crop_export(meta, a, 2, 5, 1, 4, keep=np.array([True, True, False, True]))
    human.write_export(m2, b, tmp_path / "e.json")
    m3, a3 = load(tmp_path / "e.json")
    assert (m3["W"], m3["D"], m3["n"]) == (3, 3, 1)
    assert (a3["x"].tolist(), a3["z"].tolist(), a3["y"].tolist()) == ([0], [0], [11])
    assert a3["h"].reshape(3, 3)[0].tolist() == [2 * D + 1, 2 * D + 2, 2 * D + 3]


def test_round4_report(tmp_path):
    """Round 4 (houses at bpm 2): start against evolved paired by plot, Mann-Whitney unpaired, Spearman (panel v2)."""
    rows, fake = [], []
    for i in range(12):
        typ, style = ("old_house_2x", "old_town") if i < 6 else ("later_house_2x", "later_town")
        for k, src in enumerate(("start", "evolved_2x_seed0")):
            rid = f"h{2 * i + k + 1:02d}"
            rows.append({"id": rid, "type": typ, "style": style, "map": "toy", "plan_seed": 0, "plot": i, "floors": 3,
                         "source": src, "panel_v2": 4 + k + i / 100, "genome": "{}"})
            fake.append({"id": rid, "type": typ, "likeness": 3 + 2 * k, "quality": 4,
                         "best_worst": 1 if k and i < 3 else 0, "note": "better" if rid == "h02" else ""})
    write_csv(tmp_path / "sample.csv", rows)
    write_csv(tmp_path / "ratings.csv", fake)
    out = human.round4_report(tmp_path, tmp_path / "ratings.csv", tmp_path / "sample.csv")
    a = out["groups"]["all"]
    assert a["start"]["likeness_median"] == 3 and a["evolved"]["likeness_median"] == 5 and a["evolved"]["best"] == 3
    assert a["paired"]["likeness"]["better"] == 12 and a["paired"]["likeness"]["p"] < 0.01
    assert a["unpaired"]["likeness"]["rank_biserial"] == 1.0 and a["spearman_score_panel_v2"]["rho"] > 0.7
    assert out["groups"]["old_house_2x"]["paired"]["quality"]["p"] == 1.0
    assert "h02 (old_house_2x, evolved): better" in (tmp_path / "human_round4_houses_barcelona.md").read_text()
