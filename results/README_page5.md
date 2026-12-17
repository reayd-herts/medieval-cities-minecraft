# Page 5 experiment: evolved against starting house settings on unseen maps (MSCAI-14)

Success criterion 4: evolved settings score higher with the judging panel than the starting settings, on maps not used during evolution.

**Hypothesis, stated before the test run:** the evolved house style scores a higher panel score than the starting settings (`style.DEFAULT_BUILD`, via `elements.default_genome`) on plots from maps not used in evolution.

## What was run

```
python3 generator/judging/page5.py          # about 3.5 minutes; writes every file below
python3 report/fig_data_analysis.py docs/img/data_analysis_real.png
```

- **Element:** one Barcelona house, built alone on its plot (`judging/elements.build_house`), judged by the program judges in `judging/judges.py`. Panel score = mean of the quality judges (proportion, rhythm, features, light) times score/10 of each gate judge (door, walk, earth). The likeness judge is a stub and does not score.
- **Plots:** chosen by one rule for training and test (`page5.select_plots`), which looks only at the plan, never at a score: a straight street front of at least 6 cells and a ground rise of 2 to 8 blocks over the plot; longest front first, then steeper. All cities planned with the Barcelona profile (`citypack.profile("barcelona")`).
- **Training (development maps only):** one plot from each of gotic256 plan seeds 0, 1, 2, gdmc22m_01, gdmc23_01 and gdmc24_b (6 plots; fronts 14 to 17 cells, rise 2 to 7 blocks). Fitness of a genome = mean panel score over the 6 plots (`loop.evaluate_plots`; one genome = one house style on every plot).
- **Each plot keeps its planned number of floors** in both settings, so the floors gene is inert and floors are not a confound.
- **Search:** `loop.run` with `RandomMutation` (rate 0.3), population 12, 2 elites, 20 generations, search seeds 0, 1, 2; build seed 0.
- **Test:** every other GDMC map in `generator/layers/` (23 maps), plan seed 0, the 3 plots each that the rule picks: 69 plots. gdmc24_a was skipped: the planner found no site for the Roman core. On each plot the default genome and each seed's best genome were built and judged. Per plot, the evolved score is the mean over the three seeds' genomes.
- **Split:** not judged. Its pack has no layout profile and no `house_targets`, and every quality judge compares a house with those targets, so no panel score can be computed. Scoring houses against Barcelona's targets under a Split label would not test Split. Split's photographs, maps and statistics were not used anywhere.

## Files

| File | Contents |
|---|---|
| `page5_plots.csv` | the plots used (role, map, plan seed, plot id, longest front, rise, floors) and the skipped map |
| `evolution_seeds.csv` | per seed and generation: best, mean, default, best genome and its judge scores |
| `evolution.csv` | mean over the three seeds of best, mean and default per generation (read by the figure) |
| `unseen_plots.csv` | raw test results: one row per plot, setting and search seed, every judge and the panel |
| `unseen.csv` | per judge and setting: mean, SD and n over the 69 plots (read by the figure) |
| `unseen_stats.json` | Wilcoxon signed-rank tests, effect sizes, the three evolved genomes, the Split note |

## Final results (rerun 17 Dec after the balcony-bracket fix)

The first run (kept below for the record) was made while `gotic_build` still let a balcony bracket replace the street torch, which made the starting settings look darker than they are. The fix keeps the torch (11 to 39 torches per map restored; nothing else in the unfurnished build changes). The whole experiment was then rerun with the same command, seeds and plots. **These are the numbers to report.**

**Training curve** (mean over three seeds): starting settings 3.36 on the training plots; best 4.91 in generation 0, 6.34 in generation 19; population mean 3.70 to 5.51. Final best per seed: 6.31, 6.91, 5.80.

**Unseen plots** (69 plots on 23 maps; mean (SD) over plots):

| Judge | Start | Evolved | Change |
|---|---|---|---|
| Proportion | 6.74 (0.58) | 6.74 (0.58) | 0.00 |
| Rhythm | 5.79 (1.05) | 8.30 (0.71) | +2.51 |
| Features | 6.14 (0.24) | 6.34 (0.21) | +0.21 |
| Light | 6.41 (1.42) | 8.51 (0.66) | +2.10 |
| Door (gate) | 10.00 | 10.00 | 0.00 |
| Walk (gate) | 9.84 | 9.97 | +0.13 |
| Earth (gate) | 6.78 (2.20) | 8.22 (1.57) | +1.44 |
| **Panel** | **4.18 (1.40)** | **6.13 (1.20)** | **+1.95** |
| Panel without light | 4.17 (1.42) | 5.85 (1.16) | +1.68 |

**Paired Wilcoxon signed-rank tests on panel score:**
- per plot (n = 69): evolved higher on 67, lower on 2; median gain 1.78; p = 6.5e-13; rank-biserial r = 0.996; Cohen's dz = 1.73;
- per map (n = 23, plots averaged within a map): higher on all 23; p = 2.4e-7;
- each seed's genome alone (n = 69): gains 1.96, 2.64 and 1.24; p from 7e-13 to 1e-10 (seed 2 lower on 9 plots);
- without the light judge: gain 1.68, p = 8.8e-13, so light now carries about 14% of the gain (30% before the fix).

**Evolved genomes.** All three use three terraces and shutters. Seed 1 (the best on unseen plots) has balconies on every window, a long first-floor balcony, a shop front and a plinth: close to the Barcelona photographs. Seeds 0 and 2 have balconies on almost no windows (0.02 and 0.06, against a target of 0.85) and still score well, because rhythm rewards repeated floors and the features judge weighs shop fronts and shutters too. This is the kind of judge satisfaction the QDAIF authors warn about; the human check is meant to catch it, and the features judge may need a larger weight on balconies.

## First run (before the bracket fix; superseded)


**Training curve** (mean over the three seeds): default genome 2.98 on the training plots; best 4.71 in generation 0, 6.39 in generation 19; population mean 3.45 to 5.36. Per seed, the final best is 7.24, 5.97 and 5.97: seeds 1 and 2 stopped at a lower point than seed 0, and the curve is flat from generation 13.

**Unseen plots** (69 plots on 23 maps; mean and SD over plots):

| Judge | Start | Evolved | Change |
|---|---|---|---|
| Proportion | 6.74 (0.58) | 6.29 (0.58) | -0.45 (worse on all 69 plots) |
| Rhythm | 5.79 (1.05) | 8.75 (0.94) | +2.97 |
| Features | 6.14 (0.24) | 6.48 (0.19) | +0.34 |
| Light | 3.59 (3.54) | 8.50 (0.55) | +4.91 |
| Door (gate) | 10.00 (0) | 10.00 (0) | 0 |
| Walk (gate) | 9.83 (0.38) | 9.95 (0.18) | +0.12 |
| Earth (gate) | 6.78 (2.20) | 8.34 (1.62) | +1.56 |
| **Panel** | **3.69 (1.30)** | **6.23 (1.25)** | **+2.53** |
| Panel without the light judge | 4.17 (1.43) | 5.96 (1.22) | +1.79 |

**Paired test on panel score** (Wilcoxon signed-rank, two-sided):

- Per plot (n = 69): evolved higher on 68, lower on 1; median gain 2.51; p = 5.7e-13; matched-pairs rank-biserial r = 1.00; Cohen's dz = 2.09.
- Per map (n = 23, plots averaged within a map, since plots on one map are not independent): higher on all 23; p = 2.4e-7.
- Each seed's genome alone against the default (n = 69): gains 3.31, 2.16, 2.14; all p < 1e-12.
- Without the light judge (n = 69): gain 1.79, higher on 66 of 69, p = 7.4e-13.

The data support the hypothesis: the evolved styles score higher than the starting settings on every unseen map, and the gain on unseen plots (2.53) is close to the gain on the training plots (6.39 - 2.98 = 3.41 for the best genome, averaged over seeds), so the style was not fitted to the six training plots alone.

**Where the gain comes from.** The evolved genomes all use a bay of 3 (the target), three terraces (`plot_levels` 3), shop fronts and shutters, and two of three use a plinth foundation and a torch every 2 cells. The default also has a bay of 3, so rhythm gains through variety: with balconies on 60% of windows at random, every upper floor of the default house has a different layout (5 of 5 on gdmc24_07 plots 17 and 94), against a target of half; the evolved styles (all balconies, none, or few, plus a long first-floor balcony) repeat the middle floors. Light gains because the default house often has no torch at all: on those two plots its only torch is replaced by a balcony bracket, the known `gotic_build.building` fault (architecture.md section 12), and with `lamp_every` 8 a front gets at most one or two torches. Earth gains because terraces and a plinth move less earth on slopes. Proportion falls slightly because seed 2's genome has a 7-block ground floor (target 5.5).

## Limitations

- **Program judges only.** The panel measures the block model against numbers. No person and no vision model has looked at the evolved houses; the likeness judge does not score. A higher panel score is evidence of matching the targets, not of looking like Barcelona.
- **Targets from five photographs.** The house targets (bay 3, balconies on 85% of windows, light level 8, and the rest) were read by eye from five photographs of one asset. Evolution optimises towards these estimates, so any error in them is built into the evolved style.
- **Light carries about 30% of the gain.** Without the light judge the panel gain falls from 2.53 to 1.79. Light is a simple measure of torches near the front, and on many plots the default house loses its torch to the balcony-bracket fault in `gotic_build`, so part of the result is "more torches" and part is working round a build fault that should be fixed instead.
- **Reward hacking risk.** Two genomes chose a torch every 2 cells, the smallest allowed. The light judge penalises torches closer than 4 cells, but torches are not placed on bay cells, so the real spacing is about 3 to 4 cells and the penalty is small. Seed 1's genome has no balconies (balcony 0.0) although the target is 85%, and still scores well because the features judge weighs other features. These are signs that the judges can be satisfied in ways a person would not choose.
- **Gates matter.** The earth gate (+1.56) multiplies the panel score, so on sloped plots part of the gain comes from terraces and plinths rather than from the four quality judges shown in the figure.
- **One city style, one element.** Only Barcelona houses on plots with long, sloped fronts were tested; streets, squares and whole cities were not. Plots on one map share a plan, so the per-map test (n = 23) is the more cautious one.
- **Search.** Random mutation, small population, 20 generations; two of three seeds stopped at a lower score (5.97 against 7.24), so the search has not found a single optimum.
- **Split not tested.** The held-out city cannot be judged until its layout and house targets are measured.
