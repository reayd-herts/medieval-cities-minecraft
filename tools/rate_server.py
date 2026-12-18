"""Serve the repository for the rating page and save the ratings (MSCAI-26).

    python3 tools/rate_server.py            # open http://localhost:8000/tools/viewer/rate.html
    python3 tools/rate_server.py --port 8001 --results /tmp/r --no-feedback      # tests: another folder, no run
    python3 tools/rate_server.py --results /tmp/r --human-args "--pack /tmp/city.json --pages /tmp/p --seeds 0 \
        --generations 2 --pop 4 --maps gdmc21v_a"                                 # tests: short feedback step

GET serves files from the repository root (as python3 -m http.server). POST /ratings?set=round1|round2|elements
with the page's CSV (id,type,score,note) checks every id against tools/viewer/rate/<set>/index.json and every
score against 0-10, writes <results>/human_ratings_barcelona_<set>.csv and runs the next step of
generator/judging/human.py (round1: feedback; round2: compare; elements: elements); its printed summary is sent
back to the page. Listens on 127.0.0.1 only.
"""

import argparse
import csv
import io
import json
import shlex
import subprocess
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
HUMAN = ROOT / "generator" / "judging" / "human.py"
STEP = {"round1": "feedback", "round2": "compare", "elements": "elements"}


def check(text, ids):
    """Rows of a ratings CSV, checked; raises ValueError with the reason."""
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows or not {"id", "score"} <= set(rows[0]):
        raise ValueError("expected a CSV with columns id,score,note")
    for r in rows:
        if r["id"] not in ids:
            raise ValueError(f"unknown id {r['id']!r}")
        if not 0 <= float(r["score"]) <= 10:
            raise ValueError(f"score {r['score']} for {r['id']} is outside 0-10")
    return rows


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

    def do_POST(self):
        u = urlparse(self.path)
        rnd = parse_qs(u.query).get("set", ["round1"])[0]
        if u.path != "/ratings" or rnd not in STEP:
            return self.reply(404, "unknown address or set", "text/plain")
        size = int(self.headers.get("Content-Length", 0))
        if size > 1_000_000:
            return self.reply(413, "too large", "text/plain")
        try:
            index = json.loads((ROOT / "tools" / "viewer" / "rate" / rnd / "index.json").read_text())
            rows = check(self.rfile.read(size).decode("utf-8"), {it["id"] for it in index["items"]})
        except (OSError, ValueError, KeyError) as e:
            return self.reply(400, f"ratings not saved: {e}", "text/plain")
        out = Path(self.results) / f"human_ratings_barcelona_{rnd}.csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, ["id", "type", "score", "note"], extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
        summary = ""
        if self.feedback:
            p = subprocess.run([sys.executable, str(HUMAN), STEP[rnd], "--results", str(self.results), *self.extra],
                               capture_output=True, text=True, cwd=ROOT)
            summary = p.stdout[-6000:] + (f"\nFAILED:\n{p.stderr[-3000:]}" if p.returncode else "")
        self.reply(200, json.dumps({"written": str(out), "n": len(rows), "summary": summary}))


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
