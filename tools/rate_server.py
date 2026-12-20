"""Serve the repository for the rating page and save the ratings (MSCAI-26).

    python3 tools/rate_server.py            # open http://localhost:8000/tools/viewer/rate.html
    python3 tools/rate_server.py --port 8001 --results /tmp/r --no-feedback      # tests: another folder, no run
    python3 tools/rate_server.py --results /tmp/r --human-args "--pack /tmp/city.json --pages /tmp/p --seeds 0 \
        --generations 2 --pop 4 --maps gdmc21v_a"                                 # tests: short feedback step

GET serves files from the repository root (as python3 -m http.server). POST /notes?set=<set> with the page's
overall notes (Markdown; empty = none) writes <results>/human_notes_barcelona_<set>.md; the page sends it before
the ratings. POST /ratings?set=round1|round2|elements
with the page's CSV (id,type,likeness,quality,best_worst,note; two 7-point Likert answers, best_worst +1 best,
-1 worst, 0 or empty neither; the older CSV without best_worst is accepted) checks every id against
tools/viewer/rate/<set>/index.json and every answer, writes <results>/human_ratings_barcelona_<set>.csv
and starts the next step of generator/judging/human.py in the background (round1: feedback; round2: compare;
elements: elements). GET /status gives {"state": idle|running|done|failed, "summary": its printed output}; the
page polls it. Listens on 127.0.0.1 only.
"""

import argparse
import csv
import io
import json
import shlex
import subprocess
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
HUMAN = ROOT / "generator" / "judging" / "human.py"
STEP = {"round1": "feedback", "round2": "compare", "elements": "elements",
        "round3_houses": "round3-report-houses", "round3_elements": "round3-report-elements",   # MSCAI-29
        "round4_elements": "round4-report-elements",                                               # MSCAI-34
        "round5_elements": "round5-report-elements",                                               # MSCAI-36
        "round4_houses": "round4-report-houses"}                                                 # MSCAI-35


def check(text, ids):
    """Rows of a ratings CSV (two 7-point Likert answers per item), checked; raises ValueError with the reason."""
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows or not {"id", "likeness", "quality"} <= set(rows[0]):
        raise ValueError("expected a CSV with columns id,type,likeness,quality,best_worst,note")
    for r in rows:
        if r["id"] not in ids:
            raise ValueError(f"unknown id {r['id']!r}")
        for k in ("likeness", "quality"):
            if r[k] not in {str(i) for i in range(1, 8)}:
                raise ValueError(f"{k} {r[k]!r} for {r['id']} is not 1-7")
        r["best_worst"] = r.get("best_worst") or "0"
        if r["best_worst"] not in {"-1", "0", "1"}:
            raise ValueError(f"best_worst {r['best_worst']!r} for {r['id']} is not -1, 0 or 1")
    return rows


JOB = {"state": "idle", "summary": "", "set": ""}       # the one feedback run at a time (GET /status)
LOCK = threading.Lock()


def run_step(cmd, rnd):
    p = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
    with LOCK:
        JOB.update(state="failed" if p.returncode else "done", set=rnd,
                   summary=p.stdout[-6000:] + (f"\nFAILED:\n{p.stderr[-3000:]}" if p.returncode else ""))


class Handler(SimpleHTTPRequestHandler):
    results = ROOT / "results"
    feedback = True
    extra = []

    def reply(self, code, body, kind="application/json"):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if urlparse(self.path).path == "/status":
            with LOCK:
                return self.reply(200, json.dumps(JOB))
        return super().do_GET()

    def do_POST(self):
        u = urlparse(self.path)
        rnd = parse_qs(u.query).get("set", ["round1"])[0]
        if u.path not in ("/ratings", "/notes") or rnd not in STEP:
            return self.reply(404, "unknown address or set", "text/plain")
        size = int(self.headers.get("Content-Length", 0))
        if size > 1_000_000:
            return self.reply(413, "too large", "text/plain")
        if u.path == "/notes":
            text = self.rfile.read(size).decode("utf-8")
            out = Path(self.results) / f"human_notes_barcelona_{rnd}.md"
            if text.strip():
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(text, encoding="utf-8")
            elif out.exists():
                out.unlink()                      # notes cleared on the page
            return self.reply(200, json.dumps({"written": str(out) if text.strip() else ""}))
        try:
            index = json.loads((ROOT / "tools" / "viewer" / "rate" / rnd / "index.json").read_text())
            rows = check(self.rfile.read(size).decode("utf-8"), {it["id"] for it in index["items"]})
        except (OSError, ValueError, KeyError) as e:
            return self.reply(400, f"ratings not saved: {e}", "text/plain")
        with LOCK:
            if JOB["state"] == "running":
                return self.reply(409, "the feedback step is still running: wait for it", "text/plain")
        out = Path(self.results) / f"human_ratings_barcelona_{rnd}.csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, ["id", "type", "likeness", "quality", "best_worst", "note"], extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
        running = False
        if self.feedback:                 # in the background: the page polls GET /status
            with LOCK:
                JOB.update(state="running", set=rnd, summary="")
            cmd = [sys.executable, str(HUMAN), STEP[rnd], "--results", str(self.results), *self.extra]
            threading.Thread(target=run_step, args=(cmd, rnd), daemon=True).start()
            running = True
        self.reply(200, json.dumps({"written": str(out), "n": len(rows), "running": running}))


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--port", type=int, default=8000)
    a.add_argument("--results", default=str(ROOT / "results"), help="folder for the ratings and the step's outputs")
    a.add_argument("--no-feedback", action="store_true", help="only write the ratings")
    a.add_argument("--human-args", default="", help="extra arguments for human.py, e.g. \"--pack /tmp/city.json "
                   "--pages /tmp/p --generations 2\" (tests)")
    o = a.parse_args(argv)
    Handler.results, Handler.feedback, Handler.extra = Path(o.results), not o.no_feedback, shlex.split(o.human_args)
    httpd = ThreadingHTTPServer(("127.0.0.1", o.port), partial(Handler, directory=str(ROOT)))
    print(f"http://localhost:{o.port}/tools/viewer/rate.html  (ratings -> {o.results}; Ctrl+C stops)")
    httpd.serve_forever()


if __name__ == "__main__":
    main()
