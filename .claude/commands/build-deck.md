---
description: Build slides from an approved outline, using only design-system components
argument-hint: <deck-folder-name>
allowed-tools: Bash(python _tools/*), Bash(latexmk:*), Read, Grep, Glob, Edit, Write
---

Build the slides for deck `$ARGUMENTS` from its approved `outline.md`.

**Refuse to start if `outline.md` is still template placeholders.** Say so and
run `/new-deck` reasoning instead. The outline is the specification.

**1. Pull the figures the outline's evidence table names.**

```bash
python _tools/pull_figures.py $ARGUMENTS --pick <labels>
```

Then read `figures/SOURCES.md`. If it reports a DIRTY working tree, say so
before going further — figures from an uncommitted tree cannot be reproduced
from a SHA, and that is a real problem for anything the committee may ask
about.

**2. Build the slides.**

HTML lane (`deck.html`):
- One `<section class="slide" data-n="N" data-foot="...">` per slide.
- Use only components already in `_design-system/deck.css`. Never a raw hex
  color, font size, or pixel spacing — `var(--c-accent)`, `var(--fs-head)`,
  `var(--sp-s5)`.
- If a needed component does not exist, add it to `STATIC_CSS` in
  `_tools/build_tokens.py`, rerun `build_tokens.py`, and use it. Do not put a
  one-off `<style>` in the deck.
- Every `<h2>` states the claim the slide proves. A noun-phrase title is a
  filing label; rewrite it.
- Every figure keeps its provenance line in the `figcaption`.
- Heavy math → `python _tools/tex2svg.py $ARGUMENTS <name> "<latex>" --display`.
  Light math → Unicode in `<span class="math">`. Never a math CDN.
- Speaker notes go in `.notes` divs between slides.

Beamer lane (`deck.tex`):
- Math comes from `formulation/main.tex` verbatim — `\set`, `\vect`, `\abs`,
  `\obj`, `\con` are all available.
- Colors come from the generated theme (`tsaccent`, `tsinkmuted`, …). Never
  `\definecolor` in the deck.
- Build with `latexmk deck.tex` (the deck's latexmkrc picks XeLaTeX; `-pdf`
  would force pdfLaTeX) and report any warning that would change the output.
  An `Overfull \vbox` means a slide runs past its safe area.
- Build slides from the theme's components (`cols`, `callout`, `card`,
  `stats`, `notation`, `datatable`, `flow`, `mathfit`); they are listed at
  the top of `_templates/academic-beamer/deck.tex`.

**3. Never invent a number.** If the outline's evidence table has a blank,
leave a visible `---` or `REPLACE_` and list every one of them in your report.
A placeholder that reaches the projector is bad; a fabricated number that
reaches the committee is worse.

**4. Generate the PowerPoint copy.** Every deck ships in both lanes.

```bash
python _tools/to_pptx.py $ARGUMENTS
```

If it refuses because the .pptx has been hand-edited, stop and run
`/pptx-deck $ARGUMENTS` instead — do not `--force` over someone's edits.

This step also audits the HTML: the exporter only understands design-system
components, so anything it warns about is a slide that drifted off the system.

**5. Verify, then report.**

- HTML: run `python _tools/bundle.py $ARGUMENTS` and confirm zero missing
  images and a size under 16 MB.
- PowerPoint: confirm `deck.pptx` exists and its slide count matches the HTML.
- Beamer: confirm `deck.pdf` built and the page count matches the slide plan.

Report: slide count against the plan, every unfilled placeholder, every claim
still lacking an artifact, and anything you cut and why.
