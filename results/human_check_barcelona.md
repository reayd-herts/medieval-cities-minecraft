# Human check of the judging panel, Barcelona (MSCAI-26)

One person rated 40 houses blind on two 7-point Likert scales: likeness (how much it looks like the Barcelona in the photographs) and quality (how well made as part of a city). Spearman rank correlation with the panel and each judge, 95% bootstrap interval (2000 resamples):

| Judge | likeness: rho [95% CI] | quality: rho [95% CI] |
|---|---|---|
| panel | constant (no ranking) | -0.04 [-0.16, +0.06] |
| proportion | constant (no ranking) | -0.01 [-0.12, +0.10] |
| rhythm | constant (no ranking) | +0.17 [+0.10, +0.34] |
| features | constant (no ranking) | +0.05 [-0.04, +0.18] |
| light | constant (no ranking) | -0.26 [-0.49, -0.24] |
| door | constant (no ranking) | constant (no ranking) |
| walk | constant (no ranking) | -0.10 [-0.19, -0.07] |
| earth | constant (no ranking) | +0.02 [-0.09, +0.12] |

## Weights fitted to the ratings

Fitted to the likeness score (the judges measure likeness to the photographs' targets); these weights drive round 2. Non-negative least squares on gate x judge score with a free intercept, normalised to sum 1. Leave-one-out RMSE (Likert points):

| | proportion | rhythm | features | light | LOO RMSE |
|---|---|---|---|---|---|
| equal (panel) | 0.25 | 0.25 | 0.25 | 0.25 | 0.00 |
| fitted | 0.25 | 0.25 | 0.25 | 0.25 | 0.00 |

| fitted to quality (information only) | 0.00 | 1.00 | 0.00 | 0.00 | 0.32 |

Human-weighted panel against the likeness ratings: rho constant (no ranking).

**The ratings follow none of the quality judges: weights left equal.**

## Targets to check (not changed automatically)

- none flagged
- notes about rhythm: h02: Windowsa and balconies too simple; h03: Windowsa and balconies too simple; h04: Windowsa and balconies too simple; h05: Windowsa and balconies too simple; h06: Windowsa and balconies too simple; h07: Windowsa and balconies too simple colours too saturated; h08: Windowsa and balconies too simple; h09: Windowsa and balconies too simple; h10: Windowsa and balconies too simple; h11: Windowsa and balconies too simple; h12: Windowsa and balconies too simple; h13: Windowsa and balconies too simple colours too saturated; h14: Windowsa and balconies too simple colours too saturated; h15: Windowsa and balconies too simple colours too saturated; h16: Windowsa and balconies too simple colours too saturated; h17: Windowsa and balconies too simple colours too saturated; h18: Windowsa and balconies too simple colours too saturated; h19: Windowsa and balconies too simple colours too saturated; h20: Windowsa and balconies too simple colours too saturated; h21: Windowsa and balconies too simple colours too saturated; h22: Windowsa and balconies too simple colours too saturated; h23: Windowsa and balconies too simple colours too saturated; h24: Windowsa and balconies too simple colours too saturated; h25: Windowsa and balconies too simple colours too saturated; h26: Windowsa and balconies too simple colours too saturated; h27: Windowsa and balconies too simple colours too saturated; h28: Windowsa and balconies too simple colours too saturated; h29: Windowsa and balconies too simple colours too saturated; h30: Windowsa and balconies too simple colours too saturated; h31: Windowsa and balconies too simple colours too saturated; h32: Windowsa and balconies too simple colours too saturated; h33: Windowsa and balconies too simple colours too saturated; h34: Windowsa and balconies too simple colours too saturated; h35: Windowsa and balconies too simple colours too saturated; h36: Windowsa and balconies too simple colours too saturated; h37: Windowsa and balconies too simple colours too saturated; h38: Windowsa and balconies too simple colours too saturated; h39: Windowsa and balconies too simple colours too saturated; h40: Windowsa and balconies too simple colours too saturated
- notes about features: h01: Colours too saturated. Balconies too simple. Seems like the scale is off.; h02: Windowsa and balconies too simple; h03: Windowsa and balconies too simple; h04: Windowsa and balconies too simple; h05: Windowsa and balconies too simple; h06: Windowsa and balconies too simple; h07: Windowsa and balconies too simple colours too saturated; h08: Windowsa and balconies too simple; h09: Windowsa and balconies too simple; h10: Windowsa and balconies too simple; h11: Windowsa and balconies too simple; h12: Windowsa and balconies too simple; h13: Windowsa and balconies too simple colours too saturated; h14: Windowsa and balconies too simple colours too saturated; h15: Windowsa and balconies too simple colours too saturated; h16: Windowsa and balconies too simple colours too saturated; h17: Windowsa and balconies too simple colours too saturated; h18: Windowsa and balconies too simple colours too saturated; h19: Windowsa and balconies too simple colours too saturated; h20: Windowsa and balconies too simple colours too saturated; h21: Windowsa and balconies too simple colours too saturated; h22: Windowsa and balconies too simple colours too saturated; h23: Windowsa and balconies too simple colours too saturated; h24: Windowsa and balconies too simple colours too saturated; h25: Windowsa and balconies too simple colours too saturated; h26: Windowsa and balconies too simple colours too saturated; h27: Windowsa and balconies too simple colours too saturated; h28: Windowsa and balconies too simple colours too saturated; h29: Windowsa and balconies too simple colours too saturated; h30: Windowsa and balconies too simple colours too saturated; h31: Windowsa and balconies too simple colours too saturated; h32: Windowsa and balconies too simple colours too saturated; h33: Windowsa and balconies too simple colours too saturated; h34: Windowsa and balconies too simple colours too saturated; h35: Windowsa and balconies too simple colours too saturated; h36: Windowsa and balconies too simple colours too saturated; h37: Windowsa and balconies too simple colours too saturated; h38: Windowsa and balconies too simple colours too saturated; h39: Windowsa and balconies too simple colours too saturated; h40: Windowsa and balconies too simple colours too saturated
