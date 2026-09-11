# Figure provenance — 2026-09-11

Copied, never linked. Re-running the analysis must not silently change a
slide that has already been presented.

| File | Produced by | Source data | Repo state |
|---|---|---|---|
| `f2-growth-linear.png` | analysis notebook, growth-fit cell, plot 1 | controlled scaling run log, `2026-08-27_0848` | `adce6a4` — **working tree dirty** |
| `f2-growth-semilog.png` | same cell, plot 2 | same | `adce6a4` — **working tree dirty** |

> **Dirty tree.** The code repository had uncommitted changes when these
> figures were taken. The SHA above identifies the last commit, not the
> exact code that drew the plots. Both figures were supplied directly and
> are reproduced here unmodified.

## What the underlying run set is

63 rows: 60 runs of the controlled growth sweep plus 3 re-runs of censored
instances with the time cap removed.

- Sizes: 2, 3, 4, 5, 6, 7, 8, 9, 10, 12 module types
- Replication: 3 instance seeds per size
- Held fixed across every run: 2 installation levels, 2 slices, a 16-day
  horizon, the strengthened formulation, one solver
- Stopping rule: terminate at a 0.1 % optimality gap; 30-minute cap
- The three uncapped re-runs all closed the gap to zero

## Values printed on the figures

Read from the analysis output, not re-derived here.

**Objective F2 — 30 converged runs, sizes 2–12; 3 runs hit the cap (at 9 and 12)**

| Fit | Form | R² |
|---|---|---|
| exponential, to per-size geometric means | `y = 26.423 e^{0.3694x}` | 0.9457 |
| exponential, to all converged points | `y = 31.196 e^{0.3667x}` | 0.6322 |
| straight line in ln space, geometric means | `ln y = 0.3862x + 3.1449` | 0.9413 |
| straight line in ln space, all points | *the same line* | 0.8331 |

The two ln-space lines coincide **exactly** because every size has the
same number of converged runs, which makes the per-size geometric mean
equal to the exponential of the mean log. Only R² differs — the
all-points figure is additionally charged for the scatter within each
size. This is stated in the analysis output and is not a plotting error.

Growth implied by the geometric-mean line: **×1.471 per module type**,
equivalently ×2 every 1.79 and ×10 every 5.96 module types.

**Objective F1 — 21 converged runs, sizes 2–8 only.** Nine runs hit the
cap, and at 9, 10 and 12 module types *no* run converged. Any fit over
2–8 is interpolation, and R² is 0.18: F1 solve time is erratic at small
sizes and then stops converging altogether. F1 is not plotted, and the
deck says why rather than omitting it silently.

## Caveats that belong in the caption

1. The fit uses converged runs only. Censoring removes precisely the
   slowest instances, so the fitted slope is a **lower bound** on the true
   growth rate — the plot understates the problem.
2. A straight line over ten sizes is *consistent with* exponential growth,
   not proof of it. Over a bounded range, several faster-than-polynomial
   forms are hard to separate.
3. "Optimal runs" means the run terminated on the 0.1 % rule. 36 of the 51
   terminating runs closed the gap to zero; the rest stopped at ≤ 0.1 %.
