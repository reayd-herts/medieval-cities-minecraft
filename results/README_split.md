# Split: held-out test of the frozen method (MSCAI-16)

Split is the held-out test city. Until this run no Split data was used to choose any setting. The method was frozen at git tag **`method-freeze`** (commit 72e6b1f) before any Split data was measured or judged.

## Protocol (stated before the run)

The same pipeline as Barcelona and Florence, applied to a new city. Nothing in the method was changed:

- **Not changed:** the judges, the genome and its mutation, the search settings (population 12, 2 elites, 20 generations, search seeds 0, 1, 2, build seed 0), the plot rule (`select_plots`), the training plans (gotic256 seeds 0, 1, 2, gdmc22m_01, gdmc23_01, gdmc24_b), the test maps (every other GDMC map, plan seed 0, up to 3 plots each), the profile rule (`city_stats.derive`) and the frozen files.
- **Added (Split data only):**
  - the OpenStreetMap extract `style_reference/med_towns/split/osm.json` (one Overpass call, ODbL, `query.txt`);
  - Split in `city_stats.TOWNS` (centre the Peristyle, 43.5083 N, 16.4402 E; 400 m window by the TOWNS rule: the old town is narrower than 600 m and the harbour lies within 300 m);
  - its descriptive materials and pitched-roof share (`STYLE`);
  - `generator/profiles/split.json` and the pack's `layout`, derived by the unchanged rule;
  - the pack's `house_targets`, read by eye from nine photographs as for the other cities;
  - the pack's Roman wall settings (`build`).
- **Guard kept.** `citypack.load("split", for_tuning=True)` still raises. `page5.py` reads the held-out pack only with `--final` (`for_tuning=False`); without it Split is refused.
- **Added outputs:** the `_split` result files, `cross_city_3.*` and the figures. The Barcelona and Florence result files are not changed.

**Hypothesis, stated before the run:** as for Barcelona and Florence, the evolved house style scores a higher panel score than the starting settings on unseen plots planned with Split's profile and judged against Split's targets (paired Wilcoxon, per plot and per map). In the 3 × 3 cross-city check, each city's evolved genomes score highest against that city's own targets on its own plots. Expected for Split: few or no balconies, low ground floor and storey.

## Commands

```
python3 generator/city_stats.py fetch split                          # one Overpass call (done once, 18 Dec)
python3 generator/make_city.py --city split --map gotic256 --seed 0
python3 generator/make_city.py --city split --map gdmc23_04 --seed 0
python3 generator/make_city.py --city split --map gotic256 --figure  # docs/img/roman_first_split_gotic256.png
python3 generator/judging/page5.py --city split --final              # results/*_split.*
python3 generator/judging/page5.py --cross --final --cities barcelona,florence,split   # cross_city_3.*
python3 generator/judging/figures.py three_cities                    # docs/img/three_cities.png, cross_city_3.png
```

## Results

To be filled in from the result files after the run.
