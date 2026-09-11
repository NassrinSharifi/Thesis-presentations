"""Flatten an HTML deck into one self-contained file, ready to publish.

    python _tools/bundle.py 2026-09-11_lab-seminar

Reads <deck>/deck.html and writes <deck>/deck.build.html with:

  * ../_design-system/deck.css  inlined into a <style> block
  * every local <img src="figures/...">  replaced by a base64 data: URI
  * a build stamp comment at the top

This step is required, not cosmetic. A published Artifact runs under a
strict CSP that blocks every external request -- a relative <img src> or
<link rel=stylesheet> resolves to nothing and the deck renders blank. Only
deck.build.html is publishable.

Keep editing deck.html. deck.build.html is generated output; it is in
.gitignore and is overwritten on every run.
"""

from __future__ import annotations

import argparse
import base64
import mimetypes
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS = ROOT / "_design-system" / "deck.css"

MAX_MB = 16  # Artifact hard limit, data: URIs included


def inline_css(html: str, css_text: str) -> tuple[str, int]:
    pattern = re.compile(
        r'<link[^>]+rel=["\']stylesheet["\'][^>]*href=["\'][^"\']*deck\.css["\'][^>]*>'
        r'|<link[^>]+href=["\'][^"\']*deck\.css["\'][^>]*rel=["\']stylesheet["\'][^>]*>',
        re.I,
    )
    block = f"<style>\n{css_text}\n</style>"
    html, n = pattern.subn(lambda _m: block, html)
    if n == 0:
        # No <link> found -- inject before </head> so the deck still styles.
        html = html.replace("</head>", f"{block}\n</head>", 1)
        n = 1
    return html, n


def inline_images(html: str, deck: Path) -> tuple[str, int, list[str]]:
    missing: list[str] = []
    count = 0

    def repl(m: re.Match) -> str:
        nonlocal count
        prefix, src, suffix = m.group(1), m.group(2), m.group(3)
        if src.startswith(("data:", "http://", "https://", "//")):
            return m.group(0)
        p = (deck / src).resolve()
        if not p.is_file():
            missing.append(src)
            return m.group(0)
        mime = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        b64 = base64.b64encode(p.read_bytes()).decode("ascii")
        count += 1
        return f'{prefix}data:{mime};base64,{b64}{suffix}'

    html = re.sub(r'(<img[^>]*\ssrc=")([^"]+)(")', repl, html, flags=re.I)
    return html, count, missing


def strip_document_shell(html: str) -> tuple[str, list[str]]:
    """Reduce a full HTML document to the fragment an Artifact expects.

    The Artifact host wraps whatever it is given in its own
    <!doctype html><head>...</head><body>. Handing it a second complete
    document nests html/head/body inside that body. Browsers recover from
    it, but the recovery is undefined behaviour we do not need to rely on,
    and the host's own <head> is the one that must win.

    Kept: <title> (the host scans the first 8 KB for it), every <style>,
    and the entire body content. Dropped: the doctype, the html wrapper,
    the head wrapper, and the charset/viewport metas the host already
    supplies.

    Every pattern below is anchored to a document edge. An unanchored
    `</?html\b[^>]*>` looks equivalent and is not: deck.css documents the
    theme switch with the words "set on <html>" inside a CSS comment, and
    an unanchored strip silently ate it. A rule that edits the whole file
    to remove four tags at its edges will eventually edit content.
    """
    dropped: list[str] = []

    def once(pattern: str, label: str, text: str, start: int = 0) -> str:
        head, tail = text[:start], text[start:]
        tail, n = re.subn(pattern, "", tail, count=1, flags=re.I | re.S)
        if n:
            dropped.append(label)
        return head + tail

    html = once(r"^\s*<!doctype[^>]*>\s*", "doctype", html)
    html = once(r"^\s*<html\b[^>]*>\s*", "<html>", html)
    html = once(r"\s*</html\s*>\s*$", "</html>", html)

    # Lift <title> and every <style> out of <head>, then drop the wrapper.
    # The charset and viewport metas go with it -- the host supplies both.
    body_from = 0
    m = re.search(r"<head\b[^>]*>.*?</head>", html, re.I | re.S)
    if m:
        keep = re.findall(r"<title\b[^>]*>.*?</title>|<style\b[^>]*>.*?</style>",
                          m.group(0), re.I | re.S)
        kept = "\n".join(keep)
        html = html[:m.start()] + kept + html[m.end():]
        body_from = m.start() + len(kept)
        dropped.append("<head>")

    # Searched only from where <head> ended, so a "<body" appearing earlier
    # -- in a comment, or in the inlined CSS -- can never be the match.
    html = once(r"\s*<body\b[^>]*>\s*", "<body>", html, body_from)
    html = once(r"\s*</body\s*>\s*$", "</body>", html, body_from)

    return html.strip() + "\n", dropped


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("deck", help="deck folder name")
    ap.add_argument("--in", dest="src", default="deck.html")
    ap.add_argument("--out", dest="dst", default="deck.build.html")
    args = ap.parse_args()

    deck = ROOT / args.deck
    src = deck / args.src
    if not src.is_file():
        sys.exit(f"error: {src} not found")
    if not CSS.is_file():
        sys.exit(f"error: {CSS} not found — run: python _tools/build_tokens.py")

    html = src.read_text(encoding="utf-8")
    html, n_css = inline_css(html, CSS.read_text(encoding="utf-8"))
    html, n_img, missing = inline_images(html, deck)
    html, dropped = strip_document_shell(html)

    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    html = (
        f"<!-- built from {args.src} by _tools/bundle.py at {stamp} — do not edit -->\n"
        + html
    )

    out = deck / args.dst
    out.write_text(html, encoding="utf-8")
    size_mb = out.stat().st_size / 1_048_576

    print(f"  css inlined      {n_css}")
    print(f"  shell stripped   {', '.join(dropped) or 'nothing'}")
    print(f"  images embedded  {n_img}")
    print(f"  output           {out.relative_to(ROOT)}  ({size_mb:.2f} MB)")

    ok = True
    if missing:
        ok = False
        print(f"\n  MISSING {len(missing)} image(s) — these will render broken:")
        for s in missing:
            print(f"    {s}")
        print("  fix: python _tools/pull_figures.py " + args.deck + " --list")
    if size_mb > MAX_MB:
        ok = False
        print(f"\n  TOO LARGE: {size_mb:.1f} MB exceeds the {MAX_MB} MB Artifact limit.")
        print("  fix: downsample the PNGs in figures/ (200 dpi is plenty for a slide).")

    if ok:
        print("\n  ready to publish. Ask Claude Code: \"publish this deck as an artifact\"")

    # Every deck ships in both lanes. Say so here rather than discovering it
    # the evening before the meeting.
    pptx = deck / "deck.pptx"
    if not pptx.is_file():
        print("\n  no deck.pptx yet — generate the editable copy:")
        print(f"    python _tools/to_pptx.py {args.deck}")
    elif pptx.stat().st_mtime < src.stat().st_mtime:
        print("\n  deck.pptx is older than deck.html. If you have not edited it:")
        print(f"    python _tools/to_pptx.py {args.deck}")
        print("  if you HAVE edited it, pull those edits first:")
        print(f"    python _tools/to_pptx.py {args.deck} --pull-text")

    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
