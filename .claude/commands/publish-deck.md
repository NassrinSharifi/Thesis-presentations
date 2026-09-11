---
description: Bundle an HTML deck into a self-contained file and publish it as a private Artifact
argument-hint: <deck-folder-name>
allowed-tools: Bash(python _tools/*), Read, Artifact
---

Publish HTML deck `$ARGUMENTS`.

**1. Bundle.**

```bash
python _tools/bundle.py $ARGUMENTS
```

This inlines `deck.css` and base64-embeds every figure. It is required, not
cosmetic: a published Artifact runs under a strict CSP that blocks all
external requests, so relative paths in `deck.html` resolve to nothing and
the deck renders blank.

Stop and fix before publishing if the script reports:
- **missing images** — the deck will show broken figures
- **size over 16 MB** — the publish will be rejected; downsample the PNGs in
  `figures/` first (200 dpi is ample for a projected slide)

**2. Check for placeholders.** Grep the bundle for `REPLACE_`, `TBD`, and
`---` in stat values. Anything still unfilled gets reported to the user
*before* publishing, not after.

**3. Publish `deck.build.html`** — not `deck.html`.

- Title: the deck's own `<title>`, already set by `new_deck.py`. Do not
  restate the date or the word "presentation" in it.
- Description: one sentence on what the deck argues.
- Favicon: keep it stable across redeploys of the same deck.
- Redeploying the same deck: call `Artifact` with the same `file_path` and it
  updates in place at the same URL. Publishing from a different path claims a
  new URL, which breaks the link you already sent your supervisor.
- If the deck was published in an earlier session and you do not have the URL,
  find it with `action: "list"` and pass it as `url` — do not create a
  duplicate.

**4. Report** the URL, and remind the user that artifacts are private until
they choose to share.

**5. Check the other lane.** `bundle.py` prints a reminder when `deck.pptx`
is missing or older than `deck.html`. Act on it: a published deck whose
PowerPoint copy is stale is a deck that will be edited in the wrong file.
Run `/pptx-deck <folder>` unless the .pptx has hand edits, in which case say
so and let the user decide.

**PDF instead of a link:** open `deck.build.html` in the browser, Ctrl+P,
landscape, margins none, **background graphics on**. The print stylesheet
emits one slide per page at 1280×720 and drops the speaker notes.
