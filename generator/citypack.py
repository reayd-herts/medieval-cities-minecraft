"""City packs: one folder per city, cities/<city>/city.json (architecture.md section 10).

    import citypack
    C = citypack.load("barcelona", for_tuning=True)
    C["layout"], C["build"], C["outer_wall"]
    C["photos"]("09")              # [{"path": ..., "caption": ..., "author": ..., "licence": ..., "source": ...}, ...]
    P = city.plan("gotic256", 0, citypack.profile("barcelona"))

The photographs stay outside the repository for now. city.json holds the folder relative to the
photo root, which is $CITY_PHOTOS or, by default, the coursework style_reference folder.
Split is the held-out test city: load(..., for_tuning=True) refuses it (city-dev skill).
"""

import csv
import json
import os
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent / "cities"
PHOTOS = ("/home/reayd/Projects/davidcreay/msc_ai/journal/Artificial Intelligence Programming/"
          "Project_GothicQuarter/style_reference")


def cities():
    return sorted(p.parent.name for p in ROOT.glob("*/city.json"))


def photo_root():
    return Path(os.environ.get("CITY_PHOTOS", PHOTOS))


def photos(folder, asset_id):
    """Photos of one asset ("09", "9", "09_facades" or "20a") with their credits from assets.csv."""
    key = str(asset_id).split("_")[0]
    key = key.zfill(2) if key.isdigit() else key
    with open(folder / "assets.csv", newline="", encoding="utf-8") as f:
        return [{"path": folder / r["file"], **{k: r[k] for k in ("caption", "author", "licence", "date", "source")}}
                for r in csv.DictReader(f) if r["asset_id"] == key]


def load(city, for_tuning=False):
    """The city's pack as a dict; raises for a held-out city when the caller tunes or evolves settings."""
    C = json.loads((ROOT / city / "city.json").read_text(encoding="utf-8"))
    if for_tuning and C.get("held_out"):
        raise PermissionError(f"{city} is the held-out test city: its pack is not used for tuning")
    folder = photo_root() / C["photos"]
    C["photo_dir"] = folder
    C["photos"] = lambda asset_id: photos(folder, asset_id)
    return C


def profile(city, for_tuning=False):
    """A profile for city.plan (a SimpleNamespace, as city.profile returns), from the pack's layout."""
    C = load(city, for_tuning)
    if not isinstance(C.get("layout"), dict):
        raise ValueError(f"{city}: layout is {C.get('layout')!r}; measure it with city_stats.py first")
    p = dict(C["layout"], name=C["name"], title=C["title"], roman=C["roman"])
    p["floors"] = {int(k): v for k, v in p["floors"].items()}
    return SimpleNamespace(**p)
