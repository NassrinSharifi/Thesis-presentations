"""Copy result figures out of the code repo into a deck, with provenance.

    python _tools/pull_figures.py 2026-09-11_lab-seminar --since 2026-08-01
    python _tools/pull_figures.py 2026-09-11_lab-seminar --pick pareto,gantt
    python _tools/pull_figures.py --list

Figures in the repo are named `YYYY-MM-DD[_HHMM]_<what>.png`. This copies
the ones you ask for into <deck>/figures/ and writes figures/SOURCES.md
recording, for each file, the repo commit SHA at copy time and whether the
working tree was dirty.

Why the provenance file matters: a figure on a slide is a claim. Six months
later, "which run produced this?" has to have an answer, and the file's
mtime is not one. SOURCES.md is that answer, and it is what you cite when a
supervisor asks you to reproduce a number.

Figures are COPIED, never linked. A deck is a frozen artifact -- re-running
the pipeline must not silently change a slide you already presented.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = Path(r"D:\My_Python_Projects\Thesis")
RESULTS = REPO / "results"

DATED = re.compile(r"^(\d{4}-\d{2}-\d{2})(?:_(\d{4}))?_(.+)\.(png|pdf|svg|jpg|jpeg)$", re.I)


def git(*args: str) -> str:
    try:
        out = subprocess.run(
            ["git", "-C", str(REPO), *args],
            capture_output=True, text=True, timeout=20,
        )
        return out.stdout.strip() if out.returncode == 0 else ""
    except Exception:
        return ""


def repo_state() -> tuple[str, bool, str]:
    sha = git("rev-parse", "HEAD") or "(not a git repo)"
    dirty = bool(git("status", "--porcelain"))
    remote = git("remote", "get-url", "origin")
    return sha, dirty, remote


def discover() -> list[tuple[str, str, Path]]:
    """-> [(date, label, path)] sorted newest first."""
    if not RESULTS.exists():
        sys.exit(f"error: {RESULTS} not found")
    found = []
    for p in RESULTS.iterdir():
        m = DATED.match(p.name)
        if m:
            found.append((m.group(1), m.group(3), p))
    return sorted(found, key=lambda r: (r[0], r[2].name), reverse=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("deck", nargs="?", help="deck folder name, e.g. 2026-09-11_lab-seminar")
    ap.add_argument("--since", help="only figures dated on/after YYYY-MM-DD")
    ap.add_argument("--pick", help="comma-separated substrings to match against the label")
    ap.add_argument("--list", action="store_true", help="list available figures and exit")
    args = ap.parse_args()

    figs = discover()

    if args.list or not args.deck:
        print(f"{len(figs)} figures in {RESULTS}\n")
        for d, label, p in figs:
            print(f"  {d}  {label:<38} {p.name}")
        return 0

    deck = ROOT / args.deck
    if not deck.is_dir():
        sys.exit(f"error: deck folder {args.deck!r} not found under {ROOT}")

    sel = figs
    if args.since:
        sel = [f for f in sel if f[0] >= args.since]
    if args.pick:
        needles = [n.strip().lower() for n in args.pick.split(",") if n.strip()]
        sel = [f for f in sel if any(n in f[1].lower() or n in f[2].name.lower() for n in needles)]

    if not sel:
        print("no figures matched. run with --list to see what is available.")
        return 1

    out = deck / "figures"
    out.mkdir(exist_ok=True)
    sha, dirty, remote = repo_state()

    rows = []
    for d, label, p in sel:
        shutil.copy2(p, out / p.name)
        rows.append((p.name, d, label))
        print(f"  copied {p.name}")

    short = sha[:12] if len(sha) >= 12 else sha
    lines = [
        "---",
        f"title: Figure provenance — {args.deck}",
        "tags: [thesis, presentation, provenance]",
        f"created: {date.today().isoformat()}",
        f"repo: {remote or REPO}",
        f"commit: {sha}",
        "---",
        "",
        f"# Figure provenance — `{args.deck}`",
        "",
        f"Pulled from `{RESULTS}` on {date.today().isoformat()}.",
        "",
        f"- **Commit at copy time:** `{short}`",
        f"- **Working tree:** {'DIRTY — figures may not be reproducible from this SHA' if dirty else 'clean'}",
        "",
    ]
    if dirty:
        lines += [
            "> [!warning] Uncommitted changes in the code repo when these figures were copied.",
            "> Commit the repo and re-run this script before presenting anything you will be",
            "> asked to reproduce.",
            "",
        ]
    lines += [
        "| File | Run date | What |",
        "|---|---|---|",
    ]
    for name, d, label in rows:
        lines.append(f"| `{name}` | {d} | {label.replace('_', ' ')} |")

    if remote.startswith("http") and not dirty:
        base = remote.removesuffix(".git")
        lines += ["", f"Code at that commit: {base}/tree/{sha}"]

    (out / "SOURCES.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n{len(rows)} figures -> {out}")
    print(f"provenance -> {out / 'SOURCES.md'}  (commit {short}{', DIRTY' if dirty else ''})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
