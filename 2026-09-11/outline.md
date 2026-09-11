# Outline — 11 September 2026 · lab seminar

**Slot:** ~50 min · **Audience:** supervisor + lab group
**Title:** *From a Mathematical Model to Its Limits: Scheduling the
Construction of a Prefabricated Steel Gridshell*

---

## The argument in one paragraph

The construction of a prefabricated steel gridshell is one coupled
supply chain — cutting, welding, two truck legs, three inventories and a
precedence-bound site assembly — and it can be written exactly as a
bi-objective MILP. This talk states that model in full, shows the real
structure it was built for, and then reports the measurement that decides
the next phase: with the formulation strengthened as far as analysis can
take it, an exact solver certifies a **12-module** instance in about an
hour and a **216-module** structure not at all. Solve time grows by a
factor of **1.47 for every module type added**. The conclusion is not that
the model is wrong; it is that exactness is the wrong tool at target scale.

**The claim each section has to earn**

| § | The claim | The evidence |
|---|---|---|
| 1 | The problem is one coupled chain, not five separable ones | Structure + flow diagram; the objectives conflict through inventory |
| 2 | It can be written exactly, and linearly | The formulation, stated in full |
| 3 | The instance is real and its shape is validated | 216 / 864 / 237, closed-system checks |
| 4 | The implementation is the model, not an approximation of it | 26 independent constraint checks; solver choice justified |
| 5 | Exact solution stops well below target scale | Controlled growth study, 63 runs, the two F2 plots |
| 6 | Therefore metaheuristics | Follows from §5, not from preference |

---

## Structure

Six sections. Every content slide carries the section rail and a
subsection breadcrumb; each section opens on a divider that re-shows the
contents with the current section lit.

### Front matter — 2 slides
1. **Title** — Sharif seal, Department of Civil Engineering, title,
   Supervisor: Prof. Shafahi, Nassrin Sharifi, 11 September 2026
2. **Contents** — the six sections with their subsections

---

### § 1 · Introduction — 7 slides + divider

| # | Subsection | Claim on the slide |
|---|---|---|
| 1.1 | The structure | A gridshell is assembled level by level; order is not free |
| 1.2 | The supply chain | Eight stages, three inventories, two truck legs — one chain |
| 1.3 | What has to be decided | Every arrow in the chain is a daily quantity decision |
| 1.4 | Two objectives that disagree | Cost and duration trade through inventory and crew |
| 1.5 | Where this sits | Two published models come close; neither couples plate-level production to a precedence-bound site |
| 1.6 | The question | Can this be solved exactly at the size the project actually has? |

*Cuttable if short: 1.5.*

### § 2 · The optimization model — 17 slides + divider

| # | Subsection | Content |
|---|---|---|
| 2.1 | Sets and indices | `T, M, K, P, L, M_l, A` — sizes stated |
| 2.2a | Parameters — structural | `a_mp, l(m), N_m, v_mod, v_pl, theta, D_p` |
| 2.2b | Parameters — operational & economic | capacities, efforts, costs, holding, weights, `T_max` |
| 2.3a | Variables — the physical flow | cutting, inventories, shipments, assembly |
| 2.3b | Variables — timing and indicators | `w, u, zeta, c_mk, Gamma, S/F/Delta` |
| 2.4a | Objective 1 — cost | nine priced terms |
| 2.4b | Objective 2 — weighted duration | three stage spans, weights are parameters |
| 2.5a | Constraints — cutting and plate inventory | C1–C4, CS1–CS3 |
| 2.5b | Constraints — factory assembly | C5–C7, the effort pool |
| 2.5c | Constraints — transport and inventories | C8–C16, both legs |
| 2.5d | Constraints — site assembly and precedence | C17–C24 — the heart of the model |
| 2.5e | Constraints — crane and stage durations | C25–C30 |
| 2.5f | Constraints — domains, and what the model weighs | C31 + variable counts |
| 2.6a | Keeping it linear — indicators | how an "is it active" question stays linear |
| 2.6b | Keeping it linear — and tight | disaggregation, implied integrality, time windows, valid inequalities |
| 2.7 | Declared assumptions | nine, each with what it buys and what it costs |
| 2.8 | What is new here | three contributions, stated as claims not as tags |

*Cuttable if short: merge 2.2a+2.2b; merge 2.6a+2.6b.*

### § 3 · The case study data — 4 slides + divider

| # | Subsection | Content |
|---|---|---|
| 3.1 | The dataset | 216 module types, 864 plates, 237 group types |
| 3.2 | Levels and precedence | 12 levels × 18 module types, exactly |
| 3.3 | Validating the data | closed system, bijection, `D_p ∈ {4,8}` — zero violations |
| 3.4 | What the instance weighs | ≈2,700 variables **per day of horizon**, 913 of them binary |

### § 4 · Verifying the model — 4 slides + divider

| # | Subsection | Content |
|---|---|---|
| 4.1 | Verify before scaling | a wrong model that solves fast is worse than no model |
| 4.2 | Synthetic instances | same schema, same invariants, 2–14 module types |
| 4.3 | Choosing the solver | open-source constraint; CBC over GLPK; CPLEX unavailable |
| 4.4 | What verification established | 26 independent constraint checks; spans re-derived from raw variables |

### § 5 · Where exact solution stops — 6 slides + divider

| # | Subsection | Content |
|---|---|---|
| 5.1 | The controlled experiment | one dimension varies; everything else pinned |
| 5.2 | Solve time, linear scale | **plot 1** — the curve leaves the floor after 8 |
| 5.3 | Solve time, semi-log | **plot 2** — a straight line; ×1.47 per module type |
| 5.4 | Reading it honestly | censoring biases the slope *downward*; what the fit does not prove |
| 5.5 | Cost behaves worse, not better | F1 certifies nothing at all beyond 8 |
| 5.6 | The frontier against the target | 12 certified vs 216 required |

### § 6 · Next — 3 slides + divider

| # | Subsection | Content |
|---|---|---|
| 6.1 | Why metaheuristics follow | not a preference — the measurement leaves nothing else |
| 6.2 | The plan | NSGA-II family on the real instance, Pareto front approximation |
| 6.3 | What could still go wrong | one solver, synthetic instances, and the honest counter-argument |

**Close** — 1 slide: the three sentences to remember.

**Total: 49 slides** (43 content + 6 dividers).

---

## Numbers used, and where each comes from

Every figure below was read from the run log or the data file during
preparation. Nothing is estimated.

| Claim | Value | Source |
|---|---|---|
| Module types | 216 (M0–M215) | structure data file, Modules sheet |
| Instances per type | 2 — one per half-slice | `Total number in structure` column |
| Physical module instances | 432 | derived |
| Installation levels | 12 (0–11), **18 types each** | `installation order index`, counted |
| Plate instances | 864 | Steel Plates sheet |
| Plate group types | 237 | counted distinct |
| Groups with 4 instances / 2 | 195 / 42 → `D_p ∈ {8,4}` | counted |
| Module volume range | 0.0032 – 1.1020 m³ | computed from the volume column |
| Total steel volume | 250.01 m³ over both slices | computed |
| Modules whose 4 edges are 4 distinct groups | 216 of 216 | verified during preparation |
| Growth study runs | 63 (60 capped + 3 re-run uncapped) | run log, `controlled` family |
| Sizes tested | 2–10 and 12 module types, 3 seeds each | run log |
| Stopping rule | 0.1 % gap, 30 min cap | run log |
| F2 optimal runs | 30 | run log |
| F2 growth, geometric-mean fit | `y = 26.42 e^{0.369x}`, R² = 0.946 | plot 1 |
| F2 log-space fit | `ln y = 0.386x + 3.145`, R² = 0.941 | plot 2 |
| F2 growth rate | ×1.47 per module type; ×2 every 1.79; ×10 every 5.96 | plot 2 |
| Slowest certified run | 4 382 s at 12 module types | run log |
| F1 optimal runs | 21, none above 8 module types | run log |
| Binary variables, real instance | 913 per day of horizon | derived, formula verified against three logged runs |
| Binary variables, largest certified | 968 in total | run log |
| Precedence-forced minimum site span | 24 days (12 levels × 2 slices) | C23 + C24 |

---

## Three things to say honestly, and the wording for each

These are the slides where a well-designed claim could outrun its
evidence. The wording below is the wording to use.

1. **The exponential claim.** The fit is on converged runs only, and
   censoring removes exactly the slowest instances — so the fitted slope
   is a *lower bound* on the true growth rate.
   > Say: "Effort grows **at least** exponentially in the number of module
   > types over the range observed (R² = 0.94, fit on converged runs only)."
   > Do **not** say: "The growth is exponential with rate 0.386."

2. **"Optimal" in the plots means the 0.1 % stopping rule, not a proof of
   optimality.** Of 51 runs that terminated on the rule, 36 closed the gap
   to zero and 15 stopped at ≤ 0.1 %. The three slowest points are re-runs
   with no time cap; all three closed to zero.

3. **The GLPK comparison has no artifact.** Every one of the 110 logged
   runs is CBC. "GLPK is materially weaker on this model" is a recorded
   decision, not a logged measurement — so the slide labels it a stated
   judgement, and the speaker notes flag that an examiner may ask for the
   numbers. Same for the one-solver limitation: a commercial solver would
   very likely move the frontier, and the deck says so before anyone else
   does.

---

## What this deck deliberately does not contain

- No repository paths, function names, file names, internal change tags
  or phase labels. The audience is being shown a system of thought, not a
  working directory.
- No Pareto front. Both objectives are solved separately; front
  approximation is the next phase and is presented as such.
- No claim that the model has been run on the real 216-module instance.
  It has not.
