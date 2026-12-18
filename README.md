# Procedurally Generated Medieval Cities in Minecraft

Give the program photographs of a real medieval city and any Minecraft map; it finds a suitable site and builds a new city in that style, without any hand placement: a walled Roman core, streets, houses, squares, churches, stone bridges and an aqueduct.

MSc Artificial Intelligence, University of Hertfordshire, module 7WCM2001 (Artificial Intelligence Programming), selective project. Framework: GDMC Minecraft (the Generative Design in Minecraft settlement challenge). Supervisor: Dr Christoph Salge.

- **Development cities:** Barcelona (Gothic Quarter) and Florence.
- **Unseen test city:** Split. Its photographs are used only in the final test.

## How it works (short)

1. Choose a site by scoring candidate places on the map (informed search).
2. Lay out the Roman town: walled grid, forum, gates and towers.
3. Route streets, stone bridges and the aqueduct by least-cost search (Dijkstra, A*).
4. Fill the blocks with plots, houses, squares and churches from the city's style settings.
5. Learn the style settings from photographs with a genetic algorithm in which a language model proposes the changes.
6. Score each city with a panel of judges: the four GDMC criteria plus likeness to the photographs.

## Repository

| Folder | Contents |
|---|---|
| `generator/` | the city generator (Python scripts; moved from the coursework journal, file names unchanged) |
| `generator/layers/`, `generator/profiles/`, `generator/results/` | terrain layers of the test maps, town profiles, recorded results |
| `tests/` | tests; run `python -m pytest -q` (add `-m slow` for the slower self-tests) |
| `report/` | the six-page final report (LaTeX) and `check_report.py` |
| `docs/` | the assignment brief and rubric, design notes |
| `docs/architecture.md` | how the generator works: pipeline, algorithms, every module, dependency diagram, frozen files, planned parts |
| `requirements.txt`, `requirements-amulet.txt` | main environment (Python 3.11) and world-writing environment (Python 3.8, Amulet) |
| `.claude/skills/` | working rules: `city-dev` (code) and `city-report` (report) |

## How to run

```
pip install -r requirements.txt                      # Python 3.11
mkdir -p generator/images                            # the --figure options expect it
python generator/make_city.py --city barcelona --map gotic256 --seed 0   # build the city (Roman town first, then the whole map)
python generator/gotic.py --selftest                 # plan the Gothic Quarter on the test map
python generator/city.py --figure hills256 naples 0  # a plan for another town and map -> generator/images/
python generator/city_build.py hills256 marseille 0  # block model -> generator/builds/
python generator/demo.py                             # pygame window that shows a plan being laid out
```

Writing a Minecraft world needs a second environment (Python 3.8, `pip install -r requirements-amulet.txt`) and `generator/write_world.py`. Renders need Java and Chunky 2.4.6. Details, and the paths that still point at the coursework folder, are in `docs/architecture.md`.

## Working rules

Everything is in Git and pushed to GitHub. `ruff check .` and `pytest -q` must pass before every commit. Work is tracked in Jira (project MSCAI). See `.claude/skills/city-dev/SKILL.md`.

## Licences

Code: to be decided by the author. Photographs: Wikimedia Commons, under the licence recorded for each file in the city's `assets.csv`. Map data © OpenStreetMap contributors (ODbL).

## Watch a city being built

Online (GitHub Pages, once enabled): https://reayd-herts.github.io/medieval-cities-minecraft/tools/viewer/ (pick a city and a map at the top; `#florence/gdmc23_04` in the address opens Florence on gdmc23_04, `#florence` alone opens it on gotic256) and the results gallery: https://reayd-herts.github.io/medieval-cities-minecraft/tools/viewer/gallery.html

A browser viewer plays a generated city back block by block (the Roman town first: earthworks, streets, wall, houses; then the medieval city filling the map, squares, bridges, the aqueduct and street furniture), with a free camera and a gallery of all result figures. No Minecraft needed.

```
python3 tools/export_viewer.py --all    # every city on every map (seed 0), 6 processes -> tools/viewer/data/
                                        # (<city>_<map>_s0.json and .bin.gz, index.json, thumbs/); about 25 min
python3 tools/export_viewer.py          # one build only: barcelona, gotic256, seed 0 (30 s)
python3 -m http.server 8000             # from the repository root; open http://localhost:8000/tools/viewer/
```

Maps the build fails on are listed in `index.json` with the error, marked "(failed)" in the map picker and in the gallery. `full` (576 × 464) is not exported: block coordinates are stored as one byte.

Drag to rotate, right-drag to pan, wheel to zoom; Play, speed, the timeline and the stage buttons control the build. `gallery.html` (linked from the viewer) shows every figure in `docs/img/`, a top-down picture of every city on every map (each opens that build in the viewer) and the page 5 results. Other builds: `python3 tools/export_viewer.py CITY MAP SEED`, then open `index.html?data=CITY_MAP_sSEED`.
