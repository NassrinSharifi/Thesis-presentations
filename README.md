# Thesis Presentations

Presentations for the bi-objective gridshell construction optimization thesis.
Three output lanes, one fixed design system, one folder per presentation.

Every deck ships as **both** a published HTML artifact and an editable
`deck.pptx`. The HTML is what you send; the PowerPoint is what you change.

```
D:\thesis presentations\
├── _design-system\     tokens.json is the single source of truth
├── _templates\         academic-talk (HTML) · academic-beamer (its LaTeX twin) · formal-beamer
├── _tools\             six scripts, described below
├── _assets\            logos, shared images
├── CLAUDE.md           working rules for Claude Code
└── YYYY-MM-DD_<slug>\  one per presentation, immutable after delivery
```

Connected read-only to:

- `D:\thesis-vault` — Obsidian notes
- `D:\My_Python_Projects\Thesis` — code, formulation, results

Both are wired into `.claude/settings.json`, so Claude Code can read them the
moment you start a session **in this folder**. No `/add-dir` needed.

---

## Quick start

```bash
cd "D:\thesis presentations"
claude
```

Then either drive it yourself:

```bash
python _tools/new_deck.py academic-talk --slug lab-seminar
python _tools/pull_figures.py 2026-08-17_phase2a-status --pick pareto
python _tools/bundle.py 2026-08-17_phase2a-status
python _tools/to_pptx.py 2026-08-17_phase2a-status
```

Or use the slash commands:

| Command | Does |
|---|---|
| `/new-deck academic-talk <focus>` | Reads the vault + repo, scaffolds the folder, drafts `outline.md`, stops for review |
| `/build-deck <folder>` | Builds slides from the approved outline |
| `/publish-deck <folder>` | Bundles and publishes as a private Artifact |
| `/pptx-deck <folder>` | Generates (or re-syncs) the editable `deck.pptx` |

The split is deliberate: **the outline is reviewed before any slide is built.**

---

## The three lanes

| | HTML | PowerPoint | Beamer |
|---|---|---|---|
| Template | `academic-talk` | generated from the HTML | `academic-beamer` |
| Use for | Supervisor meetings, working sessions | Anything you want to edit yourself | Progress reviews, committee, defense |
| Math | Unicode, or SVG from `tex2svg.py` | Native, editable PowerPoint equations | Native LaTeX |
| Output | Artifact URL, or Ctrl+P → PDF | `deck.pptx` | `deck.pdf` via `latexmk` (XeLaTeX) |

All three consume the same `tokens.json`, so they look like siblings.

**Equations in PowerPoint are real equations.** `tex2svg.py` keeps each
equation's LaTeX as `figures/math-<name>.tex`; `to_pptx.py` turns it into a
native PowerPoint equation (via `tex2omml.py`), so clicking one opens the
equation editor. An equation changed in PowerPoint cannot be read back into
LaTeX — `--pull-text` lists each one with its `.tex` file, so the change can
be carried over before the next export.

**The Beamer lane is the HTML deck in PDF.** `academic-beamer` has the same
title slide, contents slide, section rail, dividers and components, on the
same 13.33 × 7.5 in page, in Segoe UI. Any of the five palettes:
`\usetheme[palette=blueprint]{thesis}`. Build with `latexmk deck.tex`.
(`formal-beamer` is the older Beamer template; it still builds on the new
theme.)

---

## Editing a deck yourself

You do not have to touch HTML. Every deck has a `deck.pptx` next to it, and
it is a real PowerPoint file: real text boxes, real placeholders, the thesis
palette loaded into the theme. Open it, change what you like, save.

```bash
python _tools/to_pptx.py 2026-08-17_phase2a-status              # generate it
#   ... you edit deck.pptx in PowerPoint ...
python _tools/to_pptx.py 2026-08-17_phase2a-status --pull-text  # bring edits home
```

`--pull-text` reads your changed wording, your reordered slides and your
deletions back into `deck.html`, renumbers the slides, and regenerates the
.pptx so the two files agree again.

Two things worth knowing:

- **Re-exporting will not clobber your edits.** The tool hashes the .pptx. If
  you have touched it, the export stops and tells you to pull first.
- **Layout changes do not travel back.** Moving a box or restyling a shape
  lives in the .pptx only, and `--pull-text` lists exactly what it could not
  carry. Wording, order and deletions do travel.

Because the .pptx is generated from design-system components, a slide built
with a one-off inline `<style>` will not survive the trip. That is the
practical reason the design system is not optional.

**What PowerPoint gives you that the HTML does not:** Outline view for
reordering by dragging, the slide sorter, comments, and a file you can email
to someone who will not open a link.

---

## The design system

```
_design-system/tokens.json          ← edit ONLY this
        │
        ├── deck.css                   HTML decks
        ├── beamercolorthemethesis.sty Beamer decks (all five palettes)
        ├── thesistokens.sty           Beamer decks (type, space, shape)
        ├── thesis-theme.pptx          PowerPoint decks
        └── thesis_slides.mplstyle     matplotlib figures
```

```bash
python _tools/build_tokens.py     # after every tokens.json edit
```

Open `_design-system/preview.html` in a browser to see every component.

**Making your figures match the slides.** In the code repo:

```python
import matplotlib.pyplot as plt
plt.style.use(r"D:/thesis presentations/_design-system/thesis_slides.mplstyle")
```

Your result PNGs then land in the deck already using the deck's palette,
type, and grid — no recoloring, no visual seam between figure and slide.

---

## Tools

| Script | Does |
|---|---|
| `build_tokens.py` | `tokens.json` → CSS + Beamer palettes and tokens + PowerPoint theme + mplstyle |
| `new_deck.py` | Scaffolds `YYYY-MM-DD_<slug>/` from a template |
| `pull_figures.py` | Copies figures from `results/` **with SHA provenance** |
| `bundle.py` | Flattens an HTML deck into one publishable file |
| `to_pptx.py` | `deck.html` → editable `deck.pptx`, and wording back again |
| `tex2svg.py` | LaTeX math → SVG (HTML lane) + PNG + the `.tex` source it keeps |
| `tex2omml.py` | LaTeX math → native PowerPoint equation (called by `to_pptx.py`) |
| `make_motif.py` | Gridshell ornaments as SVG (HTML) and TikZ (Beamer), and the white seal |

All take `--help`.

---

## Keyboard, in an HTML deck

| Key | |
|---|---|
| `→` `space` / `←` | next / previous slide |
| `P` | present mode (one slide fills the screen) |
| `F` | fullscreen |
| `Esc` | leave present mode |
| `Ctrl+P` | print → PDF (landscape, margins none, background graphics **on**) |

---

## Three rules worth stating plainly

**Dated folders are immutable after delivery.** A deck records what you
claimed on a date. A revised version is a new folder.

**`deck.html` is the source; `deck.pptx` is yours.** Claude writes the HTML.
You edit the PowerPoint. `--pull-text` is what keeps that from becoming two
decks that disagree.

**Figures carry provenance.** `pull_figures.py` writes `figures/SOURCES.md`
with the repo commit SHA and warns if the working tree was dirty. When someone
asks "which run produced this?", that file is the answer.
