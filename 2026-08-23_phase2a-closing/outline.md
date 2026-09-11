---
title: "Phase 2a — Closing: The Case for Metaheuristics — outline"
tags: [thesis, presentation, supervisor-meeting]
created: 2026-08-23
phase: 2a
status: draft
---

# Phase 2a — Closing: The Case for Metaheuristics — outline

---

## The one thing

**Exact solution of this MILP fails at eight module types — one twenty-seventh
of the real structure — and it fails for reasons that survive every obvious
objection, so Phase 2b with metaheuristics is the correct next step.**

---

## Decisions I need from them

Each is a fork with named branches, not a discussion topic.

1. **Is Phase 2a closed?**
   (a) Accept the evidence as sufficient and open Phase 2b now.
   (b) Name a specific additional experiment that would change your mind, and
   I run it first.

2. **Is CBC-only acceptable, or does the thesis need a commercial-solver
   control?**
   (a) CBC only — argue the limitation in *Threats to Validity* and move on.
   (b) Obtain a Gurobi/CPLEX academic licence and re-run the seven-instance
   ladder before closing the phase. Cost: roughly one week, and the
   budget-insensitivity result suggests the frontier moves by a constant
   factor at best.

3. **How much weight should the bound-attainment finding carry?**
   (a) Report it as an observed mechanism in *Results* and leave it.
   (b) Treat it as a research contribution and design the controlled
   experiment that would establish it (vary optimum-to-bound distance
   deliberately). Adds scope; may be the more publishable half of the phase.

---

## Scope of this deck

**Comprehensive, by request** — the full Phase 2a record, not a meeting delta
and not the 6–10 slide supervisor format. It carries the problem, the model,
both formulation variants, every comparison table, every figure, the negative
result, and the conclusion. ~25 content slides.

The trade-off is stated plainly: past ~12 slides a deck reports rather than
argues, and the audience's attention is the scarce resource. Slides 29–32 (the
closed chain, limitations, decisions, plan) are the argument; everything before
them is evidence. If the meeting runs short, present the title, section 6
(budget sensitivity) and section 7 onward — that path alone carries the claim.

Completed in this phase:

- [x] MOD-11 strengthening implemented and measured against the baseline
- [x] Scaling ladder: 9 instances, 2–14 module types, 47 logged runs
- [x] Budget-sensitivity experiment (600 s vs 1200 s) — **new**
- [x] Precedence-depth controlled test — **new, hypothesis refuted**
- [x] All scalarization machinery (weighted sum, AUGMECON) removed; front
      approximation deferred to Phase 2b
- [x] Phase 2a closing report written (`report/phase2a_report.pdf`, 9 pp.)

---

## Evidence

Every claim below has an artifact behind it. Anything without one is labelled
opinion on the slide itself.

| Claim | Figure / table | Source |
|---|---|---|
| Strengthening works: F₁ bound 5 743.7 → 9 200.0 at M8/L4 | table, 7 rows | `results/experiment_log.jsonl` |
| Strengthened bound EQUALS the analytic bound from M6/L3 on | same table | `src/bounds.py` + log |
| Proven optimality stops at 4 module types | scaling table + figure | `..._F1_scaling_mip_gap_final_vs_nvariables.png` |
| Doubling the budget changes nothing (identical LB, incumbent, gap) | table + figure | `..._F1_budget_sensitivity_gap.png` |
| Solutions within 0.06–0.10 % of a provable floor | derived | `analytic_lb` vs `obj_upper_bound` |
| Precedence depth is **not** the driver — refuted | level-test table + figure | `..._level_test_F1_tight.png` |
| Two distinct pathologies both read as a 100 % gap | annotated on gap figures | log `obj_lower_bound` / `obj_upper_bound` |

**Provenance.** `pull_figures.py` runs before the deck is built, so
`figures/SOURCES.md` carries the repo SHA. ⚠️ The code repo working tree is
currently **dirty** (the Pareto removal is uncommitted) — commit it first, or
`SOURCES.md` records an unreproducible state.

---

## Open questions and risks

- **One solver.** All results are CBC. A commercial solver would very likely
  move the frontier. The counter — that it would need to move it 27× in
  module count, and that zero progress between 600 s and 1200 s suggests the
  obstacle is not constant-factor — is honest but is not proof. Goes on the
  limitations slide, not buried.
- **Nine instances, one seed each.** The bound-attainment mechanism explains
  all of them and is contradicted by none, but is not established.
  `[OPEN QUESTION]` on the slide.
- **Synthetic data.** Real schema and structural shape, not the real numerical
  character. Difficulty on real data may differ.
- **One invalid record found and quarantined.** M14/L5 F₁ baseline logged
  `f1 = 7338.42` against an analytic lower bound of 13 700 — impossible, read
  from an unfinished relaxation. Now detected automatically. Worth one line:
  it is the verification layer earning its keep.
- **Decision Log gap.** Removing the scalarization route is a locked scope
  decision made today and is **not yet a row in**
  `20 Model\Decision Log.md`. That belongs in a vault session, not this one.

---

## Next-period plan

1. Encode the schedule for pymoo (NSGA-II); constraints by repair or penalty.
2. Calibrate against the four instances whose optimum is **proven** — M2/L2,
   M3/L3, M4/L2, M8/L2. This is the direct payoff of Phase 2a and the reason
   the exact phase was worth running.
3. Scale toward 216 modules; report the front against analytic bounds, which
   stay valid at any size.

---

## Slide plan

Every `<h2>` states a claim, not a filing label. Section dividers carry no
number.

| # | Slide | Type | Carries |
|---|---|---|---|
| — | Title | `slide--title` | — |
| 2 | Five stages, 216 module types, two objectives | bullets + callout | the problem |
| 3 | The model is a MILP with 31 constraint families | 2-col bullets | sets, variables, constraints |
| 4 | Two objectives, solved separately in this phase | 2-col + callout | F₁, F₂, no scalarisation |
| — | *Section:* How the question was tested | `slide--section` | — |
| 5 | Phase 2a asked one question, and the answer is no | bullets + 3 stats | design: 9 instances, 47 runs |
| 6 | Four optimum-preserving changes define the strengthened model | bullets + callout | what MOD-11 does |
| — | *Section:* Results | `slide--section` | — |
| 7 | The strengthening works — the bound rises 60 % | table, 7 rows | MOD-11 effect |
| 8 | Proven optimality stops at four module types (F₁) | table, 7 rows | F₁ frontier |
| 9 | F₂ transitions at six module types | table, 7 rows | F₂ frontier |
| 10 | The strengthened model sits at the answer, unable to certify it | figure | F₁ gap |
| 11 | Solve time is the budget, not a measurement | figure | F₁ time |
| 12 | The baseline's duration bound collapses to zero | figure | F₂ gap |
| 13 | F₂ hardness tracks size, not depth | figure | F₂ time |
| — | *Section:* Does more time help? | `slide--section` | — |
| 14 | Doubling the budget changed the result by nothing | table, 8 rows | the decisive experiment |
| 15 | A short arrow means the extra budget bought nothing | figure | F₁ budget |
| 16 | The same holds for the duration objective | figure | F₂ budget |
| 17 | The plateau grows combinatorially; the budget grows linearly | bullets + callout | the mechanism |
| — | *Section:* What makes an instance hard | `slide--section` | — |
| 18 | What I got wrong: precedence depth is not the driver | table + caution | refuted hypothesis |
| 19 | Same modules, fewer levels — one flipped, one did not | figure | level test |
| 20 | Re-plotted against depth, the split does not survive | figure | gap vs levels |
| — | *Section:* Quality and integrity | `slide--section` | — |
| 21 | The schedules are within 0.06 % of a provable floor | 3 stats + bullets | only the certificate is missing |
| 22 | Two different failures both read as a 100 % gap | 2-col + negative callout | data integrity |
| — | *Section:* Conclusion | `slide--section` | — |
| 23 | The argument is a closed chain | 4 numbered items | the case |
| 24 | What the argument does not cover | bullets + caution | limitations |
| 25 | Three decisions I need | numbered + callout | the ask |
| 26 | Phase 2b, and why Phase 2a was worth running | bullets + positive callout | the plan |

---

## Links

- Phase 2a report: `file:///D:/My_Python_Projects/Thesis/report/phase2a_report.pdf`
- Model decisions: `D:\thesis-vault\20 Model\Decision Log.md`
- MOD-11 note: `D:\thesis-vault\20 Model\MOD-11 Model Strengthening.md`
- Formulation: `file:///D:/My_Python_Projects/Thesis/formulation/main.tex`
- Figure provenance: `figures/SOURCES.md` (written by `pull_figures.py`)
