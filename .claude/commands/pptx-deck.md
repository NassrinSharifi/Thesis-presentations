---
description: Generate the editable PowerPoint copy of a deck, or pull PowerPoint edits back into the HTML
argument-hint: <deck-folder-name>
allowed-tools: Bash(python _tools/*), Read, Grep, Glob, Edit
---

Sync the PowerPoint lane for deck `$ARGUMENTS`.

`deck.html` is the source. `deck.pptx` is the copy Nassrin edits by hand.
This command moves work between them; it never picks a winner silently.

**1. Look before you generate.**

```bash
python _tools/to_pptx.py $ARGUMENTS
```

Three outcomes, and they mean different things:

- **It exports.** Report the slide count and every warning. Done.
- **It refuses**, saying the .pptx has been edited since it was generated.
  This is the tool working, not failing. Do **not** rerun with `--force`
  unless the user has explicitly said to discard their PowerPoint edits.
  Go to step 2.
- **A missing-image or SVG warning.** Fix the cause: `pull_figures.py` for a
  missing figure, `tex2svg.py` for an equation with no PNG sibling. Do not
  ship a deck with a grey box where a figure belongs.

**2. If it refused, pull the edits home.**

```bash
python _tools/to_pptx.py $ARGUMENTS --pull-text
```

This applies the user's wording, slide order and deletions to `deck.html`,
renumbers `data-n` and the slide banners, then re-exports so both files
agree.

Then **read its report and act on it**, rather than just relaying it:

- *"edit(s) could not be attributed to one piece of markup"* — the change
  crossed a `<strong>`/`<span>` boundary, so it was not guessed at. Open
  `deck.html`, apply those by hand, and say which slides you touched.
- *"equation(s) were changed in PowerPoint"* — equations are native and
  editable, but an edit cannot be read back into LaTeX. Tell the user each
  slide and `.tex` file; the re-export rebuilds equations from source, so the
  change has to go into the `.tex` (and `render_math.py`) first.
- *"text shape(s) you added in PowerPoint have no source"* — slides or boxes
  that exist only in the .pptx. Tell the user which ones, and that they will
  not survive a future regeneration unless added to `deck.html`.

**3. If the HTML also changed**, the pull stops rather than applying old
PowerPoint text onto newer HTML. Say so and ask which side wins — that is the
user's call, never yours.

**4. Report** the slide count, what came back, what did not, and any warning.
Never claim the two files agree unless the final export actually ran.
