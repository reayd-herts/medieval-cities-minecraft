# City mode: Mediterranean old towns on any map

City mode is a profile-driven copy of the Gothic generator. `gotic.py` stays frozen. With
`profiles/barcelona.json` and a core that fits at full size, `city.plan` gives exactly the plan that
`gotic.plan` gives. The self-test checks this on gotic256 seeds 0, 10 and 14.

| File | Role |
|---|---|
| `city.py` | Builds the plan from a profile. It shrinks the walled core to fit the flat land, and offers an optional organic core (a market square). |
| `city_stats.py` | Fetches the OSM data, measures the seven real statistics (`real()`, which is `gotic_stats.real` with arguments) and derives the profiles. |
| `city_runs.py` | Runs every profile on every map with seeds 0 and 1 (seeds 0 to 2 before D78), and writes `results/maps_runs.json` and `images/city_<map>_<profile>_s<seed>.png`. |
| `city_build.py` | Thin wrapper around `gotic_build.build`. It writes the build to `builds/city_<map>_<profile>_s<seed>/` and can render a Chunky aerial view with 8 threads. |
| `profiles/*.json` | One profile per town. |
| `gallery.py` | Draws one contact sheet per map (`images/gallery/map_<map>.png`, seed 0, six profiles) and `images/gallery/index.png`, with one plan per map. |
| `angle_photos.py` | Renders four Chunky views of a built city: aerial from the SW, aerial from the NE, a low oblique view and a street view. It writes `images/angles/<map>_<profile>_s<seed>_<view>.png` and the contact sheets. |
| `gdmc_survey.py`, `gdmc_windows.py` | `gdmc_survey.py` surveys a 1.16+ world from its chunk heightmaps. `gdmc_windows.py` chooses 256 × 256 windows by terrain class (see `layers/README.md`). |
| `results/city_real.json` | The real statistics of each town. |
| `layers/README.md` | The maps, with their sources and licences. |

## Terrain robustness
- **Walled core.** The core is first tried at full size, with the same candidate search as `gotic.place_core`. If no site exists, the core is shrunk in steps of 10% down to `core_min` (default 0.5, that is 48 × 40). The forum shrinks with it. If even the smallest core has no site, the run fails, and the failure is recorded.
- **Organic core (`"roman": false`).** The core is a market square of size `forum`, placed on the flattest central site, with a street stub on each side. The gate lanes leave from these stubs. There is no wall, tower or grid. The market square shrinks in the same way.
- **When a run counts as a success.** A run succeeds only if `plan()` returns and `city.check()` passes. `city.check()` requires one connected street network, a street frontage for every plot, every block outside the core within `block_t[1]`, and the forum on the network.

## How to add a city
1. **Add the town to `TOWNS` in `city_stats.py`.** Give its centre (latitude and longitude of a named square), the side of the block window in metres, and `roman`. Use 600 m, as for Barcelona, unless the old quarter is narrower or water lies within 300 m. Add its materials and pitched-roof share to `STYLE`. Materials must be keys of `gotic_build.WALLS`; repeat a material to weight it.
2. **Fetch the OSM data.** Run `../../.venv/bin/python city_stats.py fetch <city>`. This saves `style_reference/med_towns/<city>/osm.json` and `query.txt`. If Overpass returns 502 or 504, set `OVERPASS=https://overpass.private.coffee/api/interpreter`.
3. **Measure the real statistics.** Run `city_stats.py real`, then check n:
   - if fewer than about 100 building outlines are present, list the town in `THIN` (Girona's Barri Vell had 31);
   - if fewer than 50 buildings carry level tags, the town keeps Barcelona's floors;
   - if there are fewer than 5 squares, it keeps Barcelona's square sizes.
4. **Derive the profile.** Run `city_stats.py profiles`. Each size parameter is Barcelona's constant times the ratio of the town's real median to Barcelona's real median. The floor shares are the town's own, over the contiguous run of levels around the modal level whose shares are at least 3% (this rule gives Barcelona's own 4–8 floors). **Do not edit the numbers by hand.** If you ever fit parameters, fit them on stated seeds and report held-out seeds.
5. **Run it.**
   - Plan figure: `city.py --figure MAP CITY SEED`
   - All maps: `city_runs.py`
   - Build: `city_build.py MAP CITY SEED`, then `write_world.py`, then `render.py builds/city_...` or `angle_photos.py MAP CITY SEED`. `write_world.py` writes 1.12.2 names and works on any map's world: since D78, Amulet translates the names for the GDMC 1.16, 1.19 and 1.20 worlds.

## Profiles (real statistics from OSM, seven-statistic targets)
The values below are from `results/city_real.json`. "Floors n" is the number of buildings with a level tag.

| Town | Roman | Block area median | Footprint short median | Footprint long median | Floors median (n) | Square area median (n) | Street share | Direction entropy |
|---|---|---|---|---|---|---|---|---|
| Barcelona, Barri Gòtic | yes | 1732 | 10.4 | 19.7 | 6 (785) | 519 (33) | 0.143 | 3.49 |
| Valencia, Ciutat Vella (la Seu) | yes | 836 | 13.2 | 19.4 | 5 (226) | 428 (31) | 0.185 | 3.77 |
| Marseille, Le Panier | no | 705 | 6.3 | 11.5 | 4 (171) | 532 (24) | 0.211 | 3.76 |
| Genoa, centro storico | yes | 581 | 14.8 | 22.2 | 6 (180) | 170 (72) | 0.272 | 3.99 |
| Naples, centro storico | yes | 4485 | 13.7 | 21.6 | 4 (11, Barcelona's floors used) | 155 (10) | 0.115 | 2.09 |
| Palma, old town | no | 1498 | 12.7 | 19.4 | 4 (17, Barcelona's floors used) | 634 (17) | 0.157 | 4.06 |

Naples has the lowest direction entropy: the decumani give a single dominant grid.

## Known limits
- **Roman core size.** Every Roman profile uses Barcelona's 96 × 80 core and its 50% grid drop. Real Roman cores differ in size; Naples' Neapolis, for example, is far larger.
- **Materials and roof shares.** These are descriptive choices, not measured values. OSM `roof:shape` tags are too sparse, at 3 to 38 per town; the counts are in `city_real.json`.
- **Building outlines.** The OSM window includes every building outline, including modern infill.

## Results (LOG.md D70–D73)
- **Runs.** 190 of 216 runs succeeded: 6 profiles × 12 maps × seeds 0–2, in `results/maps_runs.json`.
- **Failures.** On `steep` and `gdmc24_a` (coast), no Roman core fits even at 50%, so only the organic profiles (Marseille, Palma) succeed there. Two other runs failed the connected-network check.
- **Built city.** The Marseille profile on hills256, seed 0, was built into `worlds/city_hills256_marseille_s0`. Images:
  - `images/build_city_hills256_marseille_s0_{iso,top}.png`
  - `images/photo_city_hills256_marseille_s0_aerial.png`
  - `images/city_showcase.png` (3 profiles × 2 maps)

## Results with the GDMC maps (LOG.md D78–D80)
- **Maps.** 35 maps: the 12 above plus 23 windows from GDMC competition worlds. These are gdmc24_01–11 (2024 blank map), gdmc23_01/03/04/05 (2023), gdmc22m_01–03 and gdmc22v_01–04 (2022), and gdmc21v_a (2021). The windows were chosen by terrain class from a heightmap survey (`gdmc_survey.py`, `gdmc_windows.py`). Sources, licences and rejected windows are in `layers/README.md`.
- **Runs (seeds 0–1).** 398 of 420 runs succeed; on the 23 new maps, 271 of 276 succeed. The failures on new maps are all `city.check` failures:
  - gdmc24_07: a block outside the core is too large, ×3;
  - gdmc24_11: the street network is in two pieces, ×2.
- **Gallery.**
  - `images/gallery/map_<map>.png` is one sheet per map: seed 0, six profiles.
  - `images/gallery/index.png` shows one plan per map, chosen by the rule in `gallery.py`.
- **Eight cities, four views each** (`angle_photos.py`; worlds in `worlds/city_<map>_<profile>_s0`):

| City | Map (terrain) | Why chosen |
|---|---|---|
| gotic256_barcelona_s0 | M1Original, the held-out Gothic map | the home profile on the home map |
| lakes256_naples_s0 | M1Original, lakes | Naples' single grid by water |
| gdmc24_05_genoa_s0 | GDMC 2024, coast | a port town on a coast |
| gdmc24_08_valencia_s0 | GDMC 2024, savanna plateau | a Roman core on high ground |
| gdmc24_04_palma_s0 | GDMC 2024, badlands | an organic core on rough terrain |
| gdmc23_04_marseille_s0 | GDMC 2023, river valley | Le Panier's lanes across a river |
| gdmc22v_04_barcelona_s0 | GDMC 2022, forest | the grid in a cleared forest |
| gdmc21v_a_marseille_s0 | GDMC 2021, sand and grass | the oldest competition map |

  - **Selection rule.** Eight different maps covering all five source worlds and eight terrain classes, with every profile used at least once. All runs are seed 0.
  - **Images.** `images/angles/<city>_{aerial_sw,aerial_ne,oblique,street}.png`, with `images/angles/<city>_sheet.png` per city and `images/angles/all_cities_sheet.png` for all eight.
  - **Street frames.** Those of the Roman-core towns are shaded (mean grey 41–47), because their squares are walled by 6–8-floor fronts.
