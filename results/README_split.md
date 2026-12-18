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

Run on 18 Dec after the protocol above was committed. Files: `page5_plots_split.csv`, `evolution_seeds_split.csv`, `evolution_split.csv`, `unseen_plots_split.csv`, `unseen_split.csv`, `unseen_stats_split.json`, `cross_city_3.csv`, `cross_city_3.json`. Figures: `docs/img/three_cities.png`, `docs/img/cross_city_3.png`, `docs/img/roman_first_split_gotic256.png`.

### Layout measured from OpenStreetMap (400 m window)

| Measure | Barcelona | Florence | Split |
|---|---|---|---|
| Buildings (with levels) | 844 (785) | 978 (333) | 325 (55) |
| Median block area (m²) | 1,732 | 806 | 402 |
| Median footprint, short × long side (m) | 10.4 × 19.7 | 13.4 × 20.0 | 10.9 × 18.4 |
| Median floors | 6 | 5 | 4 |
| Median square area (m², n squares) | 519 (33) | 162 (34) | 541 (15) |
| Street share | 0.14 | 0.23 | 0.26 |
| Direction entropy (bits) | 3.49 | 3.69 | 3.77 |

Not thin by the THIN rule (55 buildings with levels, just over the 50 needed for measured floor shares). Derived profile: block 580 to 1,391 m², depth 15 to 22, frontage 5 to 8, squares 156 to 730 m², floors 1 to 6 (shares 0.07, 0.09, 0.27, 0.40, 0.13, 0.04). Florence's profile re-derives identically from the same rule.

### Build

| Map | Core | Roman wall | Aqueduct | Plots | Blocks |
|---|---|---|---|---|---|
| gotic256, seed 0 | full | wall 20, towers 24; 19 towers, 8 gate towers, 4 gates | no high ground far enough from the town | 504 | 666,390 |
| gdmc23_04, seed 0 | shrunk to 80% | as above; 13 towers, 8 gate towers, 4 gates | no high ground far enough from the town | 300 | 416,024 |

On gotic256 the Barcelona pack's aqueduct is built (`ok`); with Split's layout the Roman core sits elsewhere and no source is far enough away.

### Evolution and unseen plots

Training (mean of three seeds): start 4.54; best 5.64 in generation 0, 7.34 in generation 19; final best per seed 7.34, 7.43, 7.25. Test: 69 plots on 23 maps (gdmc24_a skipped: no site for the Roman core, as for the other cities); planned floors 2 (12 plots), 3 (20), 4 (29), 5 (8).

| Judge | Start | Evolved | Change | Better / worse |
|---|---|---|---|---|
| Proportion | 6.07 (0.77) | 6.04 (0.76) | −0.03 | 0 / 52 |
| Rhythm | 3.76 (0.91) | 7.33 (1.47) | +3.58 | 69 / 0 |
| Features | 9.07 (1.04) | 9.80 (0.16) | +0.73 | 38 / 5 |
| Light | 6.43 (1.45) | 8.33 (1.69) | +1.90 | 48 / 21 |
| Door (gate) | 10.00 | 10.00 | 0.00 | 0 / 0 |
| Walk (gate) | 9.92 | 9.93 | +0.02 | 9 / 5 |
| Earth (gate) | 6.60 (2.29) | 8.51 (1.63) | +1.91 | 47 / 13 |
| **Panel** | **4.17 (1.51)** | **6.66 (1.40)** | **+2.49** | 67 / 2 |
| Panel without light | 4.14 (1.48) | 6.53 (1.36) | +2.40 | 66 / 3 |

Paired Wilcoxon on panel score: per plot (n = 69) median gain 2.44, p = 7.7e-13, rank-biserial r = 0.993, Cohen's dz = 1.54; per map (n = 23) higher on all 23, p = 2.4e-7; each seed's genome alone p from 5e-13 to 1.5e-10. The data support the hypothesis. For comparison, the panel gain was +1.95 for Barcelona and +2.49 for Florence.

Evolved genomes: ground floor 4, 4, 5 (target 4.5); storey 4 in all three (target 3.5: the genome cannot express 3.5 and the proportion judge did not move); bay 4, 4, 6; balcony share 0.35, 0.15, 0.01 (target 0.05), no long balcony; shop front, shutters and plinth in all three. The expected "few or no balconies" holds for two of three seeds. Proportion is the one judge that did not improve (worse on 52 plots, by 0.03 on average).

### Cross-city check, 3 × 3

Each city's three evolved genomes built on each city's 69 test plots and scored against each city's targets (mean panel score per plot). On each city's own plots:

| Targets (and plots) | Barcelona genomes | Florence genomes | Split genomes | Own minus best other, Wilcoxon p |
|---|---|---|---|---|
| Barcelona | **6.13** | 5.60 | 5.35 | +0.53 vs Florence, p = 1.3e-8 (61 / 8) |
| Florence | 5.58 | **6.89** | 5.81 | +1.08 vs Split, p = 1.1e-12 (66 / 3) |
| Split | 5.79 | 6.45 | **6.66** | +0.21 vs Florence, p = 0.0065 (39 / 30) |

On its own plots each city's own style scores best against its own targets, including the held-out Split. Over all nine target and plot-set combinations the own genomes are best in seven: Florence's and Split's on all three plot sets; Barcelona's only on Barcelona's plots (level with Florence's on Florence's plots, 5.62 against 5.62, and below Florence's on Split's plots, 5.59 against 5.89). Split's margin over Florence is small: Split's targets (few balconies, shutters, shops) are close to Florence's.

Checks that nothing moved: the eight Barcelona and Florence cells equal `cross_city.csv` exactly, and the three diagonal cells equal the evolved panel means of each city's own run (6.13, 6.89, 6.66).

### Limitations

- Program judges and targets read by eye from nine photographs (three façades); a higher score is evidence of matching the numbers, not of looking like Split.
- Split's layout rests on 55 buildings with levels, just over the threshold.
- The 400 m window was chosen by the TOWNS rule before the data were looked at; in the extract the buildings thin out about 150 m south of the Peristyle (the harbour).
- The Roman wall settings (`wall_h` 20, `tower_h` 24) come from the palace's published height, not from a measurement; they do not affect the house experiment.
- As for Florence, the starting genome is Barcelona-flavoured (balconies on 60% of windows), so part of the gain is moving away from it.
