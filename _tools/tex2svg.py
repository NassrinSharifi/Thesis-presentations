"""Render a LaTeX math snippet to SVG for use in an HTML deck.

    python _tools/tex2svg.py 2026-09-11_lab-seminar obj1 "\\min \\; C = \\sum_{p \\in \\set{P}} c_p x_p"
    python _tools/tex2svg.py 2026-09-11_lab-seminar c14 --file snippet.tex --display

Writes <deck>/figures/math-<name>.svg, then place it in the deck:

    <span class="math-block"><img src="figures/math-obj1.svg" alt="min C = ..."></span>

WHY THIS EXISTS: a published Artifact runs under a strict CSP that blocks
every external request, so KaTeX and MathJax from a CDN cannot load. Simple
inline math (x_i, ≤, ∈, Σ) is fine as Unicode in a <span class="math">.
Anything with a real structure -- fractions, big operators, multi-line
alignment -- must be rendered ahead of time. This does that, using the same
MiKTeX that builds your formulation, so the symbols match main.tex exactly.

The preamble mirrors formulation/main.tex: amsmath, mathtools, bm, and the
\\set / \\vect / \\abs / \\obj / \\con commands. Equations paste across
without edits.

SVG for the HTML lane: it stays sharp when projected and when printed to
PDF, and it inherits nothing from the page so it cannot be broken by
deck.css.

A PNG sibling is written at the same time, at 600 dpi on a transparent
ground. PowerPoint cannot take the SVG through python-pptx, so to_pptx.py
looks for math-<name>.png next to the SVG. Rendering both here means the
PowerPoint lane needs no second command and cannot fall behind the HTML.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# How much larger than its natural TeX size an equation is drawn. Both lanes
# read it: dvisvgm scales the SVG by it, and to_pptx.py sizes the PNG by it,
# so the same equation is the same size in the HTML deck and in the .pptx.
SVG_SCALE = 1.6

# The PNG sibling's resolution. dvipng does not tag the file with it, so
# to_pptx.py reads it from here to know how large the equation really is.
PNG_DPI = 600

# varwidth is load-bearing, not decoration. Plain `standalone` typesets its
# body in a horizontal box, and a multi-line display environment -- align,
# gather, cases -- cannot live in one: LaTeX fails with "Missing \endgroup
# inserted" and writes no pages. varwidth=\maxdimen puts the body in a
# vertical box that still shrinks to its natural width, so single inline
# equations render exactly as before and align now works.
PREAMBLE = r"""\documentclass[12pt,varwidth=\maxdimen]{standalone}
\usepackage{amsmath, amssymb, amsthm}
\usepackage{mathtools}
\usepackage{bm}
\usepackage[T1]{fontenc}
\usepackage{lmodern}
\usepackage{xcolor}
% mirrors formulation/main.tex
\newcommand{\set}[1]{\mathcal{#1}}
\newcommand{\vect}[1]{\mathbf{#1}}
\newcommand{\abs}[1]{\left|#1\right|}
\newcommand{\obj}[1]{\text{(Obj.#1)}}
\newcommand{\con}[1]{\text{(C#1)}}
\definecolor{ink}{HTML}{16191F}
\begin{document}
\color{ink}
%%BODY%%
\end{document}
"""


def show(p: Path) -> str:
    try:
        return str(p.relative_to(ROOT))
    except ValueError:
        return str(p)


def need(tool: str) -> str:
    p = shutil.which(tool)
    if not p:
        sys.exit(f"error: {tool} not on PATH. It ships with MiKTeX — check your TeX install.")
    return p


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("deck", help="deck folder name")
    ap.add_argument("name", help="output name, becomes figures/math-<name>.svg")
    ap.add_argument("tex", nargs="?", help="LaTeX body (math mode implied unless --raw)")
    ap.add_argument("--file", help="read the LaTeX body from a file instead")
    ap.add_argument("--display", action="store_true", help="display style (\\displaystyle, big operators)")
    ap.add_argument("--raw", action="store_true", help="body is full LaTeX, do not wrap in $...$")
    args = ap.parse_args()

    need("latex")
    need("dvisvgm")
    dvipng = shutil.which("dvipng")   # optional: only the PowerPoint lane needs it

    deck = ROOT / args.deck
    if not deck.is_dir():
        sys.exit(f"error: deck folder {args.deck!r} not found under {ROOT}")

    if args.file:
        body_src = Path(args.file)
        if not body_src.is_absolute():
            body_src = deck / args.file
        body = body_src.read_text(encoding="utf-8")
    elif args.tex:
        body = args.tex
    else:
        sys.exit("error: give the LaTeX inline or with --file")

    if not args.raw:
        body = f"$\\displaystyle {body}$" if args.display else f"${body}$"

    out = deck / "figures" / f"math-{args.name}.svg"
    png = out.with_suffix(".png")
    tex = out.with_suffix(".tex")
    out.parent.mkdir(exist_ok=True)

    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        (tdp / "eq.tex").write_text(PREAMBLE.replace("%%BODY%%", body), encoding="utf-8")

        r = subprocess.run(
            ["latex", "-interaction=nonstopmode", "-halt-on-error", "eq.tex"],
            cwd=tdp, capture_output=True, text=True,
        )
        if r.returncode != 0 or not (tdp / "eq.dvi").exists():
            log = (tdp / "eq.log")
            tail = log.read_text(encoding="utf-8", errors="replace").splitlines()[-30:] if log.exists() else []
            print("LaTeX failed:\n  " + "\n  ".join(tail), file=sys.stderr)
            return 1

        r = subprocess.run(
            ["dvisvgm", "--no-fonts", "--exact-bbox", f"--scale={SVG_SCALE}",
             "--output=" + str(out), "eq.dvi"],
            cwd=tdp, capture_output=True, text=True,
        )
        if r.returncode != 0:
            print("dvisvgm failed:\n" + r.stderr, file=sys.stderr)
            return 1

        if dvipng:
            r = subprocess.run(
                [dvipng, "-D", str(PNG_DPI), "-T", "tight", "-bg", "Transparent",
                 "-q", "--strict", "-o", str(png), "eq.dvi"],
                cwd=tdp, capture_output=True, text=True,
            )
            if r.returncode != 0:
                print("dvipng failed (SVG is fine, PowerPoint math will be "
                      "missing):\n" + r.stderr, file=sys.stderr)

    # Keep the snippet. A rendered equation is a dead end otherwise: you
    # cannot re-cut it for another lane, fix a typo, or answer "where did
    # this come from?" six months later. Figures carry SOURCES.md for the
    # same reason.
    tex.write_text(body + "\n", encoding="utf-8")

    alt = " ".join(body.replace("$", "").split())[:120]
    print(f"  wrote {show(out)}  ({out.stat().st_size:,} bytes)")
    if png.is_file():
        print(f"  wrote {show(png)}  ({png.stat().st_size:,} bytes)"
              f"   [PowerPoint lane]")
    else:
        print("  no PNG: dvipng not on PATH, so this equation will be missing "
              "from deck.pptx")
    print(f"  wrote {show(tex)}   [source, so this stays reproducible]")
    print("\n  paste into the deck:")
    print(f'    <span class="math-block"><img src="figures/math-{args.name}.svg" alt="{alt}"></span>')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
