# Gridshell illustrations

Drawings of the thesis structure for use on slides, in all five palettes and
all three lanes. Open **`illustrations/index.html`** to browse them: every
drawing is shown live, and the swatches (or `T`) switch palette.

```bash
python pictures/make_illustrations.py              # everything (~1 min)
python pictures/make_illustrations.py levels dome  # names starting so
python pictures/make_illustrations.py --themes azure --fast   # quick look
python pictures/make_illustrations.py --list
```

Everything under `illustrations/` is generated. Never edit it by hand: change
the script, or `_design-system/tokens.json` for colour, and re-run.

## What was drawn from

The WhatsApp images and the AutoCAD screenshot of the case-study shell, the
four papers in this folder (principal / asymptotic networks, TOS voxel
assembly, staged assembly sequences), and the structure data for the one
fact the drawings had to get right: installation levels are *courses*,
level 0 on the ground and level 11 either side of the crown.

**The geometry is schematic.** The shell is an idealised semi-ellipsoid with
its polar axis on the ground, which is the case study's type: the poles
sit at the springing, meridians run pole to pole, parallels stand as
arches, and the plane of the equator is the plane of symmetry. The topology
matches: 9 arch bands x 24 courses per half-slice, 12 levels, slice 2 after
slice 1. Proportions, spacing and plate depth are invented. No dimension,
area or label from the project data appears. The motifs in `_assets/motifs/`
were drawn abstract deliberately, because the real geometry was treated as
confidential. These drawings show the real *type*, so confirm that is
acceptable before a talk outside the lab.

## Formats: which file for which lane

| File | Lane | How |
|---|---|---|
| `illustrations/themeable/<name>.svg` | HTML, theme switching | Paste the file's contents inline in the slide. Colours are `var(--c-*)`, so it follows `T`. Its `<style>` is scoped to `.illus--<name>` and cannot restyle the deck. |
| `illustrations/<theme>/<name>.svg` + `.png` | HTML **and** PowerPoint | Copy both into the deck's `figures/`, then `<figure><img src="figures/<name>.svg" alt="..."></figure>`. `to_pptx.py` places the `.png` sibling. |
| `illustrations/<theme>/<name>.png` | PowerPoint by hand | Insert > Pictures. Transparent, 2x slide size (icons 4x), tagged so its natural size is its slide size. |
| `illustrations/<theme>/<name>.svg` | PowerPoint, editable | Insert > Pictures, then *Convert to Shape* to recolour or take it apart. |
| `illustrations/<theme>/<name>.pdf` | Beamer | `\includegraphics[width=...]{figures/<name>.pdf}`. Vector, text as outlines. |

Two rules carry over from the deck workflow:

- **Copy, never link.** A delivered deck must not change when this folder is
  regenerated, so copy the files you use into that deck's `figures/`.
- **An inline SVG does not reach PowerPoint.** The exporter reads
  design-system classes only and treats anything else as a paragraph. A
  slide that has to exist in both lanes uses the `<img>` route above. To let
  inline illustrations cross over, `to_pptx.py` would need to learn
  `svg.illus`. That is a design-system change and has not been made.

`-bare` variants are the same drawing without labels, for slides that set
their own text.

## Catalogue

| Name | Shows | Suggested slide |
|---|---|---|
| `dome` | The shell: box modules, plates with depth, glass | The structure; any slide that needs the object |
| `dome-plan` | Plan: the two half-slices and the plane of symmetry | Introducing *k* |
| `half-slices` | The halves drawn apart at the plane of symmetry | Introducing *k*; symmetric instances (m, k) |
| `levels` | Half-slice 1 coloured by level, half-slice 2 ghosted, with legend | Within-slice level precedence and inter-slice precedence. Truer than the quarter-vault motif |
| `levels-plan` | The same in plan | The same, with no hidden side |
| `assembly-stages` | Five states on a time axis: k = 1 to level 3, 7 and 11; k = 2 to level 5 and 11 | The site stage; the precedence floor |
| `assembly-stage-1` ... `-5` | One frame per state | A build-up across consecutive slides |
| `module-exploded` | One module: plates A-D and the glass panel, assembled and exploded | What a module is; plate groups |
| `hierarchy` | plate > module > level > half-slice > structure | The index sets (P, M, L, K) in one line |
| `chain-strip` | The nine chain stages as pictograms | The supply-chain slide |
| `icon-*` | cutting, plate-store, welding, module-buffer, truck, warehouse, site-store, crane, module, dome | One per card on the chain slide |
| `cover-16x9` | Full-slide line drawing, dome at the right, left half clear | Title slide, as the background layer |
| `dome-hero` | The dome as line art for the hero ground | Title or divider ornament (a truer `motif-dome`) |
| `band` | Horizon line with the shell standing on it | Foot of title and divider slides (a truer `motif-band`) |
| `pattern-plan` | The plan as a line pattern | Watermark on a divider |
| `gridshell-types` | Elastic lattice, single-layer grid, modular box shell | Introduction: where this structure sits |
| `type-*` | The three types one at a time | The same, split |

Line drawings (`cover-16x9`, `dome-hero`, `band`, `pattern-plan`) are drawn in
`motif` / `hero_ink` for the hero ground. Everything else is drawn for the
paper ground.

## Notes

- The stage frames show states *at level boundaries*. Those states are
  consistent with the precedence constraints. They are not a schedule: they
  say nothing about days.
- In the full-shell drawings, two adjacent modules' plates on a shared edge
  are drawn as one plate. The exploded module shows the real arrangement:
  each module owns its four plates.
- Shading is a mix of `ink` and `paper`, so it inverts in the dark
  `blueprint` palette, where the level ramp runs bright to dark. That is
  intended: contrast stays with the structure.
