# Outline — 10 October 2026 · thesis progress presentation

**Slot:** ~50 min · **Audience:** supervisor + lab group
**Title:** *Scheduling the Construction of a Prefabricated Steel Gridshell*
**Revised from:** the 11 September draft (never presented). That folder is
kept as it was; this one is the deck that is delivered.

---

## The argument in one paragraph

The construction of a prefabricated steel gridshell is one coupled
supply chain — cutting, welding, two truck legs, three inventories and a
precedence-bound site assembly — and it can be written exactly as a
bi-objective MILP. This talk states that model in full, shows the real
structure it was built for, and then reports the measurement that decides
the next step: with the formulation strengthened as far as analysis can
take it, branch-and-cut certifies a **12-module** instance for duration,
**8** for both objectives, and the **216-module** structure not at all.
Each module type added multiplies solve time by **×1.40 to ×1.45** — the
same rate for the fastest and the slowest seed at each size. That is a
measurement of *one solving mechanism*. So the next step is not yet a
heuristic: it is a **constraint-programming model** of the same problem,
a second exact method that reasons about precedence and logic directly
instead of through a relaxation. The verdict rule is fixed in advance: if
it moves the frontier, it becomes the method at full scale with a reported
gap; if it does not, a heuristic method follows (a genetic algorithm or
another population-based search).

**The claim each section has to earn**

| § | The claim | The evidence |
|---|---|---|
| 1 | The problem is one coupled chain, not five separable ones | Structure + chain illustrations; the objectives conflict through inventory |
| 2 | It can be written exactly, and linearly | The formulation, stated in full |
| 3 | The instance is real and its shape is validated | 216 / 864 / 237, the installation order, closed-system checks |
| 4 | The implementation is the model, not an approximation of it | 26 independent constraint checks; solver choice justified |
| 5 | Branch-and-cut stops well below target scale | Controlled growth study, 63 runs, the F2 and F1 band plots |
| 6 | Before giving up exactness, test a second exact method | Follows from §5 being one mechanism; decision rule fixed in advance |

---

## What changed from the 11 September draft

| Change | Why |
|---|---|
| Date → 10 October 2026; eyebrow → "Thesis progress presentation" | Requested |
| Slide 8 (two published models and the gap) removed | Requested. The contributions slide was retitled so it no longer leans on it |
| Six generated illustrations added | Title cover, the shell by level, the chain, the index-set nesting, one module exploded, the installation order |
| §5 rebuilt on the two new plots (F2 and F1, linear, min/max band) | The supplied plots replace the old pair. The semi-log slide and its ×1.47 headline went with them; ×1.47 survives in a speaker note |
| Censoring caveat corrected | The draft said censoring makes the F2 slope a lower bound. The run log says every F2 instance converged (3 via uncapped re-runs); censoring applies to F1 only |
| §6 rewritten: CP model first, heuristics only if it fails | Requested. No heuristic details beyond "GA or population-based" |
| CP-SAT row added to the solver table | Foreshadows §6 from §4 |

---

## Structure — 51 slides (45 content + 6 dividers)

### Front matter — 2 slides
1. **Title** — seal, institution, department, title, subtitle, supervisor /
   presenter / date (10 October 2026), cover drawing behind
2. **Contents**

### § 1 · Introduction — divider + 5
| # | Subsection | Claim |
|---|---|---|
| 1.1 | The structure | Built level by level; the order is not free *(levels illustration)* |
| 1.2 | The supply chain | One problem, not five *(chain strip)* |
| 1.3 | The decisions | Every arrow is a daily quantity |
| 1.4 | The objectives | Cost and duration disagree through inventory |
| 1.5 | The question | Can it be solved exactly at this size? §5: no, with branch-and-cut; §6: does a second method change that? |

### § 2 · The optimization model — divider + 20
Unchanged from the draft except: the index-set nesting strip on 2.1, and
the contributions slide retitled ("…that standard construction scheduling
does not").

### § 3 · The case study data — divider + 4
| # | Subsection | Content |
|---|---|---|
| 3.1 | The dataset | 216 / 864 / 237 / 432 / 250.0 m³ *(exploded module)* |
| 3.2 | Levels | The order of installation *(five assembly states)* |
| 3.3 | Validation | zero violations |
| 3.4 | Model size | 913 binaries per day |

### § 4 · Verifying the model — divider + 4 (CP-SAT row added to 4.3)

### § 5 · Where exact solution stops — divider + 5
| # | Subsection | Content |
|---|---|---|
| 5.1 | Design | One dimension varies; censoring stated per objective |
| 5.2 | Duration objective | **F2 band plot** — ×1.40 to ×1.45 per module type at both edges |
| 5.3 | Reading it | What the curve does and does not prove; three caveats |
| 5.4 | Cost objective | **F1 band plot** — no signal (R² ≤ 0.46), nothing certified above 8 |
| 5.5 | The frontier | 12 / 8 / 216; the 190-year illustration |

### § 6 · What comes next — divider + 4
| # | Subsection | Claim |
|---|---|---|
| 6.1 | Why test again | Branch-and-cut has run out; exactness as such has not been tested |
| 6.2 | Constraint programming | It reasons directly about the structure branch-and-cut handles worst — an expectation, labelled as one |
| 6.3 | The decision rule | Model → validate → measure → decide, verdict written down before the first run |
| 6.4 | Threats | One method (now the next step), synthetic instances, a different formulation, budget |

**Close** — three sentences.

---

## Numbers used, and where each comes from

| Claim | Value | Source |
|---|---|---|
| Module types / instances / levels | 216 / 432 / 12 × 18 | structure data file (unchanged from the draft) |
| Plates / plate groups | 864 / 237 | structure data file |
| Growth study runs | 63 = 10 sizes × 3 seeds × 2 objectives + 3 uncapped re-runs | run log, controlled family |
| Terminated on gap rule / hit cap | 51 / 12 (9 cost, 3 duration) | run log |
| F2 converged | 30 of 30, every final gap exactly 0 | run log |
| F1 converged | 21 of 30 — 6 at gap 0, 15 within 0.1 %; none at 9, 10, 12 | run log |
| F2 band edges | 20.81 e^0.338x and 48.84 e^0.374x, R² = 0.912 / 0.911 | F2 plot |
| F2 all-runs fit | 31.20 e^0.367x, R² = 0.632 | F2 plot |
| Growth per module type | ×1.40 – ×1.45; doubling every 1.9 – 2.1 | e^b and ln 2 / b from the band edges |
| F2 log-space fit (notes only) | ×1.47 per module type, R² = 0.833 | semi-log companion plot, not shown |
| F1 fits | R² = 0.198 / 0.073 / 0.457 | F1 plot |
| F1 at 8 module types | 9.6 s, 62.1 s, 302.7 s | run log |
| F2 seed scatter at 9 | 438.4 s vs 2,427.1 s | run log |
| Slowest certified run | 4,382 s = 73 min, 12 module types | run log |
| "Nearly five times slower" | 10 / 2.05 = 4.9 | arithmetic on the gentlest band edge |
| 190 years | 2^20.4 × 73 min | arithmetic, labelled an illustration |

---

## Things to say honestly, and the wording for each

1. **The growth claim.** Say: "Each module type added multiplies solve
   time by about 1.4, at both the fast and the slow edge of the band."
   Do **not** say: "Growth is exponential with rate 0.367." Ten sizes
   cannot separate an exponential from other fast-growing forms.
2. **Censoring cuts one way only.** The duration curve is complete; the
   cost curve lost its 9 slowest instances, so it can only flatter the
   solver.
3. **The CP model has not been run.** Every statement about why it might
   do better is an argument from mechanism, and the slide says so.
4. **The decision threshold is not set yet.** Say that it will be set
   before the first run — not what it is.
5. **The GLPK comparison has no artifact** (unchanged from the draft).

---

## What this deck deliberately does not contain

- No repository paths, function names, internal change tags or phase
  labels.
- No Pareto front, and no detail of the heuristic method beyond "a genetic
  algorithm or another population-based search".
- No claim that the model, or the CP model, has been run on the real
  216-module instance.
- No literature-positioning slide.
