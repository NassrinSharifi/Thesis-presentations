---
description: Scaffold a dated presentation folder and draft its outline from the vault and repo
argument-hint: [academic-talk|academic-beamer|formal-beamer] [topic or focus]
allowed-tools: Bash(python _tools/*), Read, Grep, Glob, Edit, Write
---

Create a new presentation and draft its argument. Arguments: `$ARGUMENTS`
(first token is the template, the rest describes the focus).

Work in this order and do not skip ahead to slides.

**1. Orient before writing anything.**

Read, in this order:
- `D:\My_Python_Projects\Thesis\CLAUDE.md` — current phase, locked-in
  decisions, current to-do, do-not-do list. This is the authority on where
  the project actually is.
- The most recent note in `D:\thesis-vault\60 Meetings\` — a supervisor deck
  is a *delta* against this, not a fresh status report.
- `D:\thesis-vault\20 Model\Decision Log.md` — for anything the deck asserts
  about the model.
- `D:\thesis-vault\90 Meta\Glossary.md` — use its exact terms on slides.

**2. Scaffold the folder.**

```bash
python _tools/new_deck.py <template> --slug <short-slug>
```

Default the template to `academic-talk` if the arguments do not name one.
Derive the slug from the focus, not from the date.

**3. See what evidence exists.**

```bash
python _tools/pull_figures.py --list
```

Note which figures are recent enough to be relevant. Do not copy them yet.

**4. Draft `outline.md`, and stop there.**

Fill in the template's sections from what you read. Specifically:

- **The one thing** — one sentence. If the sources do not support a single
  clear claim, say so rather than inventing one.
- **Since last time** — the actual delta against the last meeting note.
- **Evidence** — map each claim to a named file in `results/`. Any claim with
  no artifact behind it gets flagged in the outline as an assumption.
- **Decisions needed** — forks with named branches, not topics to discuss.
- **Slide plan** — 6–10 content slides for a supervisor meeting.

**5. Report back and wait.**

Show the outline. State plainly:
- which claims are backed by an artifact and which are not
- anything in the sources that contradicts the intended argument
- where the argument has a hole

Do not build `deck.html` or `deck.tex` in this command. The user reviews the
outline first. Building slides against an unchecked argument wastes the
expensive half of the work.
