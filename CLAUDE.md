# Thesis Presentations — Working Rules

This directory produces presentations for the gridshell MO-MILP thesis. It
consumes two sources and never writes to either:

| Source | Path | Role |
|---|---|---|
| Obsidian vault | `D:\thesis-vault` | Notes, decisions, meeting history, glossary |
| Code repo | `D:\My_Python_Projects\Thesis` | Formulation, model, results, figures |

Both are on `additionalDirectories` in `.claude/settings.json`, so they are
readable the moment a session starts here. Both are in `permissions.deny`
for Write and Edit. **A presentation session reads research and writes
slides. It does not edit the thesis.** If a deck reveals that a note or the
model is wrong, say so and stop — the fix belongs in a session started in
that repo.

---

## Role and tone

The role rules from `D:\My_Python_Projects\Thesis\.claude\rules\01-indentity.md`
apply here in full: peer researcher, not assistant. No affirmations. If the
argument on a slide does not hold, say it does not hold and say why, before
making the slide look good. **A well-designed slide carrying a weak claim is
worse than an ugly one, because it is more persuasive.**

Slide-specific corollaries:

- If a claim on a slide has no artifact behind it, label it an assumption on
  the slide itself.
- If the deck is a status report rather than an argument, say so and propose
  the cut.
- Never invent a number. Placeholders stay visibly `---` or `REPLACE_` until
  a real value replaces them.

---

## Directory map

```
_design-system/      the fixed visual system. One source of truth.
_templates/          starting points, copied by new_deck.py
_tools/              the four scripts that do all the mechanical work
_assets/             logos, shared images
YYYY-MM-DD_<slug>/   one folder per presentation. Never edited after delivery.
```

**Dated folders are immutable after delivery.** A presentation is a record of
what you claimed on a date. Presenting an updated version means a new folder,
not an edit to the old one. This mirrors the vault rule for `40 Experiments`
and `60 Meetings`.

The one deliberate exception is `deck.pptx` *before* delivery: it exists to be
edited by hand. Once the deck has been presented and committed, the folder is
closed like any other — a later revision is a new dated folder, and the new
folder's `deck.pptx` is generated fresh from its own `deck.html`.

Naming is `YYYY-MM-DD_<slug>`, matching the vault so both sort identically.

---

## The design system is fixed

`_design-system/tokens.json` is the only file where visual decisions live.
It carries **five complete palettes** and generates four consumers:

```
tokens.json ──> deck.css                    (HTML decks — all five themes)
            ├─> beamercolorthemethesis.sty  (Beamer decks — all five, picked at build)
            ├─> thesistokens.sty            (Beamer decks — type, space, shape)
            ├─> thesis-theme.pptx           (PowerPoint decks — default theme)
            └─> thesis_slides.mplstyle      (matplotlib figures — default theme)
```

The HTML lane switches among the five at run time. The Beamer lane carries
all five too and picks one when the deck is built —
`\usetheme[palette=blueprint]{thesis}`; the default is `default_theme`. A
`.pptx` theme and a `.mplstyle` hold exactly one set of colours and are
built from `default_theme`.

`thesistokens.sty` gives the Beamer lane the HTML's own units: the Beamer
page is the HTML slide at 0.75 bp per px (960 × 540 bp — also PowerPoint's
13.33 × 7.5 in), so `\tssp{s5}` is exactly `var(--sp-s5)` and `\LARGE` is
exactly an `h2`.

| Theme | Reads as | Use it when |
|---|---|---|
| `azure` | Institutional, on the seal's own blue | Committee, defence, anything formal. The default. |
| `ember` | Cold steel against cutting-torch orange | The talk is about fabrication |
| `petrol` | Petrol teal and brass, engineering-drawing | You want it to look designed rather than generated |
| `blueprint` | **Dark.** Cyan on navy, signal yellow | Dim room, or a projector that washes out white |
| `terracotta` | Fired clay and indigo on warm paper | Long talk, tired room |

Switching: the swatches at the bottom-left of a deck, or press `T`. The
choice persists per browser. To ship a deck in a fixed theme, set
`data-theme` on `<html>` in `deck.html`. The switcher is screen-only and
never prints.

**A theme must define every colour token.** `build_tokens.py` refuses to
build if one is missing — a half-defined theme fails silently, on the one
slide that uses the token nobody filled in.

Rebuild after any edit:

```bash
python _tools/build_tokens.py
```

**Rules, not suggestions:**

- Never write a raw hex color, font size, or spacing value into a deck. Use
  the CSS variables (`var(--c-accent)`, `var(--fs-head)`, `var(--sp-s5)`) or
  the Beamer colors (`tsaccent`, `tsinkmuted`).
- Never hand-edit `deck.css`, `beamercolorthemethesis.sty`, or the
  `.mplstyle` — they carry a DO-NOT-EDIT banner and are overwritten.
- Layout CSS that is genuinely new goes in `STATIC_CSS` inside
  `_tools/build_tokens.py`, not in the deck.
- If a deck needs a component the system lacks, add it to the system so the
  next deck inherits it. One-off styles in one deck are how a design system dies.
- `beamerthemethesis.sty` is hand-written and safe to edit — it holds layout
  and geometry, never color and never a bare size. It is the Beamer twin of
  the `academic-talk` HTML: same title slide, contents slide, rail,
  dividers and components (`callout`, `card`, `stats`, `notation`,
  `datatable`, `flow`, `chip`, `cols`, `mathfit`).
- `thesis-theme.pptx` is generated too. It carries the palette into
  PowerPoint's own theme slots, so a color the user picks from the ribbon is
  a thesis color and a theme recolour stays coherent. Never hand-edit it, and
  never start a deck from a stock PowerPoint template.

---

## Three lanes

| | HTML | PowerPoint | Beamer |
|---|---|---|---|
| Template | `academic-talk` | *(generated from the HTML)* | `academic-beamer` |
| For | Supervisor meetings, working sessions, anything iterated fast | Any deck Nassrin wants to change without Claude, or hand to someone else | Progress reviews, committee, defense, conferences |
| Math | Unicode inline, or pre-rendered SVG | **native, editable PowerPoint equations**, built from the same LaTeX | Native LaTeX |
| Output | Artifact URL + browser-print PDF | `deck.pptx` | `deck.pdf` (XeLaTeX) |
| Authored in | `deck.html` | — | `deck.tex` |
| Edited by hand in | — | **`deck.pptx`** | — |

Default to HTML, and generate the PowerPoint copy alongside it. Reach for
Beamer when the talk is math-heavy or the venue expects a PDF. All three
lanes read the same tokens, so they look like siblings.

`academic-beamer` is the LaTeX twin of `academic-talk`; `formal-beamer` is
the older Beamer template, kept building on the same theme. A deck that is
wanted in both HTML and Beamer (as 2026-09-11 is) keeps the same slides in
the same order in both, so a slide number said aloud holds in either.

---

## The PowerPoint lane, and who owns which file

This is the one place in the system where a file is edited by hand *outside*
Claude Code, so the ownership rule has to be exact:

```
deck.html  ──python _tools/to_pptx.py <deck>────────>  deck.pptx
   ▲                                                       │
   └──────python _tools/to_pptx.py <deck> --pull-text ──────┘
```

- **`deck.html` is the source.** Claude writes it; every rebuild comes from it.
- **`deck.pptx` is Nassrin's.** It is native PowerPoint — real placeholders,
  real text, real shapes on the thesis theme. Not one slide is an image.
- **`deck.pptx.json` is the map** between the two: which HTML node produced
  which shape, plus a hash of both files. It is generated, and it is committed
  — without it the round trip cannot be re-established later.

Three rules follow, and none of them are optional:

1. **Never overwrite an edited `deck.pptx`.** The export refuses on its own —
   it hashes the file first — but do not reach for `--force` to get past that
   message. `--force` throws away an evening of someone else's work.
2. **When the .pptx has been edited, pull before you touch the HTML.**
   `--pull-text` brings the wording, the slide order and the deletions back
   into `deck.html`, then re-exports so both agree. Edits it cannot attribute
   to a single piece of markup are reported, not guessed at — apply those by
   hand and say that you did.
3. **What does not come back:** shapes that were moved or restyled, and slides
   added from scratch in PowerPoint. `--pull-text` says so explicitly. If that
   list is non-empty, tell the user which slides are .pptx-only rather than
   letting them discover it at the next rebuild.
4. **Equations are native but one-way.** Every equation with a kept LaTeX
   source (`figures/math-<name>.tex`) becomes a real PowerPoint equation via
   `_tools/tex2omml.py` — editable in PowerPoint's equation editor, with the
   PNG kept only as the fallback image. An equation edited in PowerPoint
   cannot be read back into LaTeX: `--pull-text` names each one and its
   `.tex` file. Carry that edit into the `.tex` (and `render_math.py`) by
   hand **before** the re-export, which rebuilds equations from source.

A component that only exists as a one-off `<style>` in a deck cannot cross
into PowerPoint — the exporter reads design-system classes, and nothing else.
This is a second, harder reason for the rule above: **a one-off style is not
just bad practice here, it silently drops out of the .pptx.**

---

## The parts of a deck that are not up for redesign

Three things are fixed. They live in the `academic-talk` template; do not
rebuild them per deck, and do not leave them out.

**1. The title slide carries six things, in this order.**
University seal, institution, department, title, subtitle, then supervisor,
presenter and date as labelled rows. Nothing else. The seal reverses to
white over the hero ground automatically — do not hand-pick a logo file per
theme.

**2. Slide two is the table of contents. Always.**
`<ol class="toc" id="toc">` on that slide is the deck's single source of
structure: the section titles, their subsection lists, and the short labels
the navigation rail uses. Every `data-sec` elsewhere points into it.

**3. Every content slide says where it is.**
A slide declares `data-sec` and `data-sub`, and nothing else. From those,
both lanes derive the section rail, the breadcrumb, the progress dots, the
slide number and the running foot — the HTML at run time, `to_pptx.py` at
export. **Never hand-write a rail, a slide number or a footer.** Hand-written
chrome drifts the moment a slide is inserted, and it drifts differently in
each lane.

Each section also opens on a divider that re-shows the contents with the
current section lit. It is the strongest orientation device available in a
long talk, and it costs one slide per section.

Keep sections between two and six: past six the rail stops being readable,
and a talk with seven top-level sections has a structure problem anyway.
Keep `data-short` labels to one or two words.

---

## Hard constraints — check these before building

**1. A published Artifact blocks every external request.**
No CDN scripts, no external stylesheets, no web fonts, no remote images.
This is why `_tools/bundle.py` exists and why only `deck.build.html` is
publishable. Publishing `deck.html` directly gives a blank white deck.

**2. KaTeX and MathJax therefore cannot load.**
- Light inline math → Unicode in `<span class="math">`: `I<sup>F</sup><sub>m,t</sub> ≥ 0`
- Anything structural (fractions, `\sum` with limits, `align`) → pre-render:
  ```bash
  python _tools/tex2svg.py <deck> obj1 "\min \; C = \sum_{p \in \set{P}} c_p x_p" --display
  ```
  The preamble mirrors `formulation/main.tex`, including `\set`, `\vect`,
  `\abs`, `\obj`, `\con` — equations paste across unmodified.
- Heavy math is the signal to use the Beamer lane instead.

**3. Every equation goes through `tex2svg.py`, even an HTML-only one.**
It writes three files: `math-<name>.svg` (the HTML), `math-<name>.tex` (the
source) and `math-<name>.png` at 600 dpi. `to_pptx.py` turns the `.tex`
into a native PowerPoint equation and uses the PNG only as its fallback and
to size it. No `.tex` → the equation goes in as a picture; no PNG either →
it is missing from the .pptx and the export warns. `dvipng` ships with
MiKTeX and is what makes the PNG. `tex2omml.py` covers the LaTeX a
formulation slide uses and **fails loudly** on anything else — the export
then falls back to the picture and says so; never ship that silently.

**4. Figures are copied, never linked.**
`pull_figures.py` copies from `results/` and writes `figures/SOURCES.md` with
the repo SHA and a dirty-tree warning. Re-running the pipeline must never
change a slide that has already been presented.

**5. Never cite the machinery. This is a hard rule.**
A slide shows a system of thought, not a working directory. The audience is
the supervisor and the lab group; they neither know nor should know how this
project is organised internally.

**Never on a slide, in a figure caption, or in a speaker note:**

| Banned | Say instead |
|---|---|
| File and folder paths | nothing — the claim stands on its own |
| Function, class or method names | what the thing *does*, in words |
| Internal change tags (`MOD-11`, and `C23` used as the name of a decision) | the constraint's meaning |
| Phase names (`Phase 2a`, `Phase 2b`) | "this stage" / "the next stage", or name the actual activity |
| Run identifiers, sweep names, log field names | the measurement, with its units |
| A repository, a branch, a commit | nothing |

The constraint tags printed *inside* a rendered equation — `(C23)`, `(VI4)`
— stay. Those number the formulation document, which a reader can be handed
and can follow. A tag used as a *label for a decision* does not: the claim
is "the model was strengthened until its relaxation matched the analytic
bound", never "MOD-11 was applied".

This rule overrides the vault's citation conventions, which govern the vault
and the thesis, not a talk. When writing there instead:
`D:\thesis-vault\90 Meta\Vault Conventions.md`.

---

## Standard workflow

```bash
# 1. new deck
python _tools/new_deck.py academic-talk

# 2. draft the ARGUMENT first — outline.md, not deck.html
#    Do not let me start building slides before this file holds together.

# 3. figures, with provenance
python _tools/pull_figures.py --list
python _tools/pull_figures.py 2026-09-11_lab-seminar --pick pareto,gantt

# 4. build
#    HTML   : edit deck.html
#    Beamer : edit deck.tex && latexmk deck.tex   (its latexmkrc picks XeLaTeX)

# 5. publish the HTML
python _tools/bundle.py 2026-09-11_lab-seminar
#    then: publish deck.build.html as an artifact

# 6. the editable copy — every deck gets one
python _tools/to_pptx.py 2026-09-11_lab-seminar
```

**Step 2 is not optional.** When asked to "make a presentation about X", write
`outline.md` first and show it. Building slides against an argument that has
not been checked wastes the expensive half of the work.

**Step 6 is not optional either.** "HTML and PowerPoint, both, for every deck"
is the standing instruction. A delivered folder holding a `deck.html` and no
`deck.pptx` is unfinished work, not a finished deck in one lane.

---

## Reading the sources

Orient before extracting. The vault has a map and a glossary; use them rather
than grepping blind:

- `90 Meta/Thesis MOC.md` — map of content, start here
- `90 Meta/Glossary.md` — terminology, use these exact terms on slides
- `20 Model/Decision Log.md` — what was decided and why; the source for any
  "assumptions" slide
- `60 Meetings/` — what was said last time; a supervisor deck is a *delta*
  against the most recent note here
- `40 Experiments/` — dated run logs; the prose behind the figures

In the code repo:

- `CLAUDE.md` — current phase, locked-in decisions, to-do, do-not-do.
  **Read this before any deck. It is the authority on where the project is.**
- `formulation/main.tex` — the formulation. Slide math comes from here verbatim.
- `results/` — figures, `experiment_log.jsonl` for run metadata
- `graphify-out/graph.json` — if present, query it before grepping source
  (the repo's own hook enforces this; it applies when reading across the boundary too)

---

## Slide craft

- **One claim per slide.** The `<h2>` states the claim; the body evidences it.
  If a title is a noun phrase ("Results"), it is a filing label, not a claim.
- **Supervisor meeting: 6–10 content slides.** Past 12, cut.
- **The figure is the argument** on a results slide. Give it the column, put
  the reading instructions beside it, and keep the caption's provenance line.
- **Assumptions get declared, not buried.** `.callout--caution` exists for this.
- **Numbers use tabular figures** and carry units. Bare "42" on a slide invites
  the question you did not want.
- **Speaker notes go in `.notes` divs** — screen-only, dropped from print and
  from present mode.

---

## Git

This folder is its own repository, separate from the code repo and the vault.
Commit each deck when delivered; the commit is the record that this is what
was presented on that date. `*.build.html` and LaTeX intermediates are ignored;
`deck.pdf`, `deck.pptx` and `deck.pptx.json` are tracked deliberately.

`deck.pptx` is a binary, so git cannot show you what changed inside it. That
is exactly why `deck.pptx.json` is committed next to it: the diff of the map
shows which slides moved and which text changed, in plain text.
