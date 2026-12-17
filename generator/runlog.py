"""One CSV row per experiment run (P0).

    from runlog import log_run
    log_run("results/runs.csv", map="river", seed=3, method="proxy", road_cost=812.0)

The first call writes the header. Later calls must use the same columns,
so a changed experiment cannot silently mix with old rows: start a new file.
"""

import csv
import time
from pathlib import Path


def log_run(path, **row):
    path = Path(path)
    row = {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"), **row}
    if path.exists() and path.stat().st_size:
        with path.open(newline="") as f:
            header = next(csv.reader(f))
        if header != list(row):
            raise ValueError(f"{path} has columns {header}, got {list(row)}; use a new file")
        new = False
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        new = True
    with path.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)


if __name__ == "__main__":
    import tempfile

    p = Path(tempfile.mkdtemp()) / "runs.csv"
    log_run(p, map="flat", seed=1, cost=1.5)
    log_run(p, map="flat", seed=2, cost=2.5)
    rows = list(csv.DictReader(p.open()))
    assert [r["seed"] for r in rows] == ["1", "2"]
    try:
        log_run(p, map="flat", seed=3)
        raise AssertionError("column mismatch not caught")
    except ValueError:
        pass
    print("runlog selftest ok")
