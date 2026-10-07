"""Scaffold a new dated presentation folder from a template.

    python _tools/new_deck.py academic-talk
    python _tools/new_deck.py formal-beamer --slug phase2a-review
    python _tools/new_deck.py academic-talk --date 2026-09-03

Creates  YYYY-MM-DD_<slug>/  at the repo root, copies the template in,
substitutes the placeholder fields, and creates figures/ ready for
pull_figures.py.

Folder naming matches the vault convention for `40 Experiments` and
`60 Meetings`: the date sorts first, always.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "_templates"
MOTIFS = ROOT / "_assets" / "motifs"

AUTHOR = "Nassrin Sharifi"
SUPERVISOR = "Prof. Shafahi"
INSTITUTION = "Sharif University of Technology"
DEPARTMENT = "Department of Civil Engineering"
SHORT_TITLE = "Gridshell MO-MILP"


def inject_motifs(text: str) -> tuple[str, int]:
    """Replace <!--MOTIF:name--> with the current SVG from _assets/motifs/.

    The ornaments have to be inline, not <img src>, or they stop following
    the active theme -- an <img> cannot read a CSS variable. Injecting at
    scaffold time rather than storing them in the template means
    regenerating a motif reaches the next deck without a template edit.
    """
    n = 0
    for svg in sorted(MOTIFS.glob("motif-*.svg")):
        marker = f"<!--MOTIF:{svg.stem.removeprefix('motif-')}-->"
        if marker in text:
            text = text.replace(marker, svg.read_text(encoding="utf-8"))
            n += 1
    return text, n


def slugify(s: str) -> str:
    s = s.strip().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


def main() -> int:
    # A leading underscore retires a template: kept on disk so an old deck
    # stays explicable, hidden from the list so nobody starts from it.
    templates = sorted(p.name for p in TEMPLATES.iterdir()
                       if p.is_dir() and not p.name.startswith("_"))

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("template", nargs="?", choices=templates, help=f"one of: {', '.join(templates)}")
    ap.add_argument("--slug", help="folder suffix (default: the template name)")
    ap.add_argument("--date", dest="on", help="YYYY-MM-DD (default: today)")
    ap.add_argument("--title", help="deck title (default: derived from the slug)")
    args = ap.parse_args()

    if not args.template:
        ap.print_help()
        print(f"\navailable templates: {', '.join(templates)}")
        return 1

    src = TEMPLATES / args.template
    on = args.on or date.today().isoformat()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", on):
        sys.exit(f"error: --date must be YYYY-MM-DD, got {on!r}")

    slug = slugify(args.slug or args.template)
    dest = ROOT / f"{on}_{slug}"

    if dest.exists():
        sys.exit(f"error: {dest.name} already exists. Pass a different --slug.")

    title = args.title or slug.replace("-", " ").title()

    shutil.copytree(src, dest)
    (dest / "figures").mkdir(exist_ok=True)
    (dest / "figures" / ".gitkeep").touch()

    subs = {
        "{{TITLE}}": title,
        "{{DATE}}": on,
        "{{DATE_LONG}}": date.fromisoformat(on).strftime("%d %B %Y"),
        "{{AUTHOR}}": AUTHOR,
        "{{SUPERVISOR}}": SUPERVISOR,
        "{{INSTITUTION}}": INSTITUTION,
        "{{DEPARTMENT}}": DEPARTMENT,
        "{{SHORT_TITLE}}": SHORT_TITLE,
        "{{SLUG}}": slug,
    }

    touched, motifs = 0, 0
    for f in dest.rglob("*"):
        if not f.is_file() or f.suffix.lower() not in {".html", ".tex", ".md", ".json", ".yml"}:
            continue
        text = f.read_text(encoding="utf-8")
        new = text
        for k, v in subs.items():
            new = new.replace(k, v)
        if f.suffix.lower() == ".html":
            new, n = inject_motifs(new)
            motifs += n
        if new != text:
            f.write_text(new, encoding="utf-8")
            touched += 1

    print(f"created  {dest.name}/  from template '{args.template}'  "
          f"({touched} files filled in, {motifs} motif(s) inlined)")
    print("\nnext:")
    print(f"  1. draft the argument in   {dest.name}/outline.md")
    print(f"  2. pull figures            python _tools/pull_figures.py {dest.name} --since {on}")
    if args.template.endswith("beamer"):
        # plain `latexmk`: the deck's latexmkrc picks the engine (XeLaTeX),
        # and -pdf would override it with pdfLaTeX
        print(f"  3. build                   cd \"{dest.name}\" && latexmk deck.tex")
    else:
        print(f"  3. bundle for publishing   python _tools/bundle.py {dest.name}")
        print(f"  4. editable PowerPoint     python _tools/to_pptx.py {dest.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
