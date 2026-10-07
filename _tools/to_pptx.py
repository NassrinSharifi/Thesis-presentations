"""The PowerPoint lane: deck.html -> deck.pptx, and wording back again.

    python _tools/to_pptx.py 2026-09-03_supervisor-meeting
    python _tools/to_pptx.py 2026-09-03_supervisor-meeting --pull-text
    python _tools/to_pptx.py 2026-09-03_supervisor-meeting --force

deck.html stays the source you and Claude build. deck.pptx is the copy YOU
edit -- native PowerPoint shapes, real placeholders, the thesis theme in
every colour picker. Nothing here is a screenshot: every word is selectable
and every box is draggable.

The round trip
--------------
Two files holding the same deck will drift. This tool refuses to let that
happen silently:

  export       every text-bearing shape is stamped with the id of the HTML
               node it came from, in the shape's alt-text. The map, plus a
               hash of both files, is written to deck.pptx.json.

  drift check  a re-export first hashes deck.pptx. If you have touched it,
               the export STOPS rather than overwriting your evening's work.

  --pull-text  reads your PowerPoint wording changes back into deck.html,
               plus any slides you reordered or deleted. Edits it cannot
               attribute to a single piece of source markup are reported,
               never guessed at. Then the export runs and both files agree.

What does not round-trip: shapes you move or restyle, and slides you add
from scratch. Those live in the .pptx only, and --pull-text says so instead
of pretending otherwise.

Equations
---------
An equation the HTML shows as a pre-rendered SVG goes into the .pptx as a
native PowerPoint equation, built from the LaTeX that tex2svg.py keeps
beside it (figures/math-<name>.tex) by tex2omml.py. Click it and the
equation editor opens; nothing is a picture. The 600-dpi PNG rides along
only as the fallback that non-Office viewers show.

An edited equation cannot be turned back into LaTeX, so --pull-text does
not try: it names every equation you changed in PowerPoint and the .tex
file it came from, so the edit can be carried to the source by hand.
"""

from __future__ import annotations

import argparse
import copy
import difflib
import hashlib
import json
import re
import sys
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lxml import html as LH  # noqa: E402
from pptx import Presentation  # noqa: E402
from pptx.dml.color import RGBColor  # noqa: E402
from pptx.enum.dml import MSO_THEME_COLOR  # noqa: E402
from pptx.enum.shapes import MSO_SHAPE  # noqa: E402
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN  # noqa: E402
from pptx.oxml.ns import qn  # noqa: E402
from pptx.util import Emu, Pt  # noqa: E402

from pptx_theme import THEME_PPTX, Grid, load_tokens, px  # noqa: E402
from tex2omml import TexMathError, plain_text, to_omml  # noqa: E402
from tex2svg import PNG_DPI, SVG_SCALE  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

# Namespaces a native equation is written in. PowerPoint stores one as an
# mc:AlternateContent: an a14:m text body for Office 2010+, and a picture
# of the same equation for anything older.
URI_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
URI_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
URI_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
URI_A14 = "http://schemas.microsoft.com/office/drawing/2010/main"
URI_MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"

# alt-text of a shape the exporter owns outright (rail, section number...)
CHROME = "ts:chrome"

SLOT_TO_MSO = {
    "dk1": MSO_THEME_COLOR.TEXT_1,
    "lt1": MSO_THEME_COLOR.BACKGROUND_1,
    "dk2": MSO_THEME_COLOR.TEXT_2,
    "lt2": MSO_THEME_COLOR.BACKGROUND_2,
    "accent1": MSO_THEME_COLOR.ACCENT_1,
    "accent2": MSO_THEME_COLOR.ACCENT_2,
    "accent3": MSO_THEME_COLOR.ACCENT_3,
    "accent4": MSO_THEME_COLOR.ACCENT_4,
    "accent5": MSO_THEME_COLOR.ACCENT_5,
    "accent6": MSO_THEME_COLOR.ACCENT_6,
    "hlink": MSO_THEME_COLOR.HYPERLINK,
}

LAYOUT = {
    "title": 0, "section": 1, "claim": 2, "2": 3,
    "3-2": 4, "2-3": 5, "3": 6, "full": 7, "closing": 8,
    "titleonly": 9, "blank": 10,
}


# ====================================================================== #
#  Text measurement
#
#  PowerPoint does the real typesetting; we only need to know how tall a
#  block will be so the next one starts below it. These per-character
#  widths are a fit to Segoe UI and are good to a few percent -- close
#  enough to lay out a slide, and every text frame carries normAutofit so
#  PowerPoint corrects the remainder.
# ====================================================================== #

LINE_BOX = 1.33   # Segoe UI (ascent+descent)/em -- see line_spacing below

_NARROW = set("ijltfIr.,;:!'|()[]{}/\\ ")
_WIDE = set("mwMW@%—–")
_CAP = set("ABCDEFGHJKLNOPQRSTUVXYZ")


def _char_w(c: str) -> float:
    if c in _NARROW:
        return 0.30 if c != " " else 0.27
    if c in _WIDE:
        return 0.88
    if c in _CAP:
        return 0.63
    if c.isdigit():
        return 0.55
    return 0.52


def text_w(s: str, size: float, bold: bool = False) -> float:
    w = sum(_char_w(c) for c in s) * size
    return w * (1.055 if bold else 1.0)


def wrapped_lines(segments: list[tuple[str, float, bool]], width: float) -> int:
    """Greedy word wrap over (text, size, bold) runs. Returns line count."""
    words: list[tuple[str, float]] = []
    for text, size, bold in segments:
        for i, w in enumerate(text.split(" ")):
            if w == "" and i:
                continue
            words.append((w, text_w(w + " ", size, bold)))
    if not words:
        return 1
    lines, cur = 1, 0.0
    for _w, ww in words:
        if cur > 0 and cur + ww > width:
            lines += 1
            cur = ww
        else:
            cur += ww
    return lines


# ====================================================================== #
#  Inline model
# ====================================================================== #


@dataclass
class Style:
    size: float
    bold: bool = False
    italic: bool = False
    mono: bool = False
    serif: bool = False
    math: bool = False
    color: str = "ink"
    baseline: int = 0
    highlight: str | None = None
    align: str = "l"


@dataclass
class Seg:
    """One run of text plus the exact HTML slot it was read from."""
    text: str
    style: Style
    path: str = ""
    fieldname: str = "text"   # 'text' or 'tail'


def norm(s: str | None) -> str:
    if not s:
        return ""
    lead = " " if s[:1].isspace() else ""
    trail = " " if s[-1:].isspace() and s.strip() else ""
    return lead + " ".join(s.split()) + trail


class Inline:
    """Turns an element's inline children into styled, source-tracked runs."""

    def __init__(self, t):
        self.t = t

    def _restyle(self, el, st: Style) -> Style:
        cls = set((el.get("class") or "").split())
        tag = el.tag
        out = replace(st)
        if tag in ("strong", "b"):
            out.bold = True
        if tag in ("em", "i"):
            out.italic = True
        if tag == "code":
            out.mono, out.highlight = True, "paper_alt"
        if tag == "sup":
            out.baseline, out.size = 30000, st.size * 0.72
        if tag == "sub":
            out.baseline, out.size = -25000, st.size * 0.72
        if tag == "a":
            out.color = "accent"
        if "math" in cls:
            out.math, out.italic = True, True
        if "mono" in cls:
            out.mono = True
        if "serif" in cls:
            out.serif = True
        if "accent" in cls:
            out.color = "accent"
        if "muted" in cls:
            out.color = "ink_muted"
        if "faint" in cls:
            out.color = "ink_faint"
        if "hl" in cls:
            out.highlight = "accent_soft"
        if "src" in cls:                      # figcaption provenance line
            out.mono, out.color = True, "ink_faint"
        if "hint" in cls:                     # screen-only nudge; never printed
            out.color = "ink_faint"
        if "sm" in cls:
            out.size = self.t.fs["sm"]
        if "xs" in cls:
            out.size = self.t.fs["xs"]
        if "center" in cls:
            out.align = "ctr"
        return out

    def segs(self, el, st: Style, skip: set | None = None) -> list[Seg]:
        skip = skip or set()
        path = tree_path(el)
        out: list[Seg] = []
        if norm(el.text):
            out.append(Seg(norm(el.text), st, path, "text"))
        for child in el:
            if not isinstance(child.tag, str):
                continue
            if child in skip:
                if norm(child.tail):
                    out.append(Seg(norm(child.tail), st, tree_path(child), "tail"))
                continue
            if child.tag == "br":
                out.append(Seg("\n", st))
            else:
                out.extend(self.segs(child, self._restyle(child, st)))
            if norm(child.tail):
                out.append(Seg(norm(child.tail), st, tree_path(child), "tail"))
        return out


def svg_to_png(svg: Path) -> Path | None:
    """Rasterise an SVG that has no PNG sibling, once, next to it.

    Decks built before the PowerPoint lane existed (and any machine without
    dvipng) have SVG-only math. python-pptx cannot place an SVG, and the
    original LaTeX may not have been kept, so re-rendering from source is
    not always an option -- but rasterising what was actually presented
    always is, and it cannot change the equation.

    Optional: needs pymupdf. Without it the caller warns and moves on.
    """
    png = svg.with_suffix(".png")
    if png.is_file():
        return png
    try:
        import pymupdf
    except ImportError:
        return None
    try:
        doc = pymupdf.open(svg)
        pix = doc[0].get_pixmap(dpi=600, alpha=True)
        # dvisvgm already baked SVG_SCALE into the SVG's own dimensions, so
        # tag the PNG at a dpi that divides it back out -- otherwise
        # natural_size() would report a figure 1.6x too large and to_pptx
        # would scale it a second time.
        pix.set_dpi(int(600 * SVG_SCALE), int(600 * SVG_SCALE))
        pix.save(png)
        doc.close()
        return png
    except Exception:
        return None


def natural_size(path: Path) -> tuple[float, float]:
    """Image size in CSS px, honouring the file's own dpi.

    A matplotlib figure saved at 200 dpi and an equation rendered at 600 dpi
    are both physically small; without this they would be treated as
    enormous and scaled by wildly different amounts.
    """
    from PIL import Image as PILImage
    try:
        with PILImage.open(path) as im:
            iw, ih = im.size
            dpi = im.info.get("dpi")
            d = float(dpi[0]) if dpi and dpi[0] else 96.0
    except Exception:
        return 640.0, 360.0
    if d <= 1:
        d = 96.0
    return iw * 96.0 / d, ih * 96.0 / d


def tree_path(el) -> str:
    return el.getroottree().getpath(el)


# ====================================================================== #
#  Blocks -- one emitted PowerPoint shape each
# ====================================================================== #


def trim_edges(segs: list[Seg]) -> list[Seg]:
    out = list(segs)
    lead = [i for i, s in enumerate(out) if s.text != "\n"]
    for i in lead:
        if out[i].text.strip():
            out[i] = replace(out[i], text=out[i].text.lstrip())
            break
        out[i] = replace(out[i], text="")
    for i in reversed(lead):
        if out[i].text.strip():
            out[i] = replace(out[i], text=out[i].text.rstrip())
            break
        out[i] = replace(out[i], text="")
    return [s for s in out if s.text]


@dataclass
class Para:
    segs: list[Seg]
    level: int = 0
    bullet: bool = True
    space_before: float = 0.0
    leading: float | None = None      # None -> the body leading

    def __post_init__(self):
        self.segs = trim_edges(self.segs)
    size: float = 20.0
    align: str = "l"


def expand_breaks(paras: list[Para]) -> list[Para]:
    """One Para per rendered paragraph: <br> ends a paragraph."""
    out: list[Para] = []
    for para in paras:
        if not any(s.text == "\n" for s in para.segs):
            out.append(para)
            continue
        chunk: list[Seg] = []
        first = True
        for seg in para.segs:
            if seg.text == "\n":
                out.append(replace(para, segs=chunk,
                                   space_before=para.space_before if first else 0.0))
                chunk, first = [], False
            else:
                chunk.append(seg)
        out.append(replace(para, segs=chunk,
                           space_before=para.space_before if first else 0.0))
    return [q for q in out if q.segs]


@dataclass
class Block:
    kind: str
    el: object = None
    paras: list[Para] = field(default_factory=list)
    height: float = 0.0
    elastic: bool = False
    meta: dict = field(default_factory=dict)


CONTAINER_CLASSES = {"stack", "stack-s", "fill", "body", "spread", "cols"}


class Reader:
    """deck.html -> a list of Blocks per column. No PowerPoint here."""

    def __init__(self, t, grid: Grid, deck_dir: Path):
        self.t = t
        self.g = grid
        self.dir = deck_dir
        self.inline = Inline(t)

    # ---------------------------------------------------------- helpers
    def cls(self, el) -> set:
        return set((el.get("class") or "").split())

    def blocks(self, container, width: float) -> list[Block]:
        out: list[Block] = []
        for el in container:
            if not isinstance(el.tag, str) or el.tag is LH.etree.Comment:
                continue
            out.extend(self.block(el, width))
        return out

    def block(self, el, width: float) -> list[Block]:
        cls, tag = self.cls(el), el.tag
        base = Style(self.t.fs["body"])

        if "notes" in cls:
            return []
        if tag == "dl" and "notation" in cls:
            return [self.notation(el, width)]
        if tag == "div" and "cols" in cls:
            return [self.cols(el, width)]
        if "card" in cls:
            return [self.card(el, width)]
        if "flow" in cls:
            return [self.flow(el, width)]
        if tag == "figure":
            return [self.figure(el, width)]
        if tag == "img":
            return [self.image(el, width)]
        if tag == "table":
            return [self.table(el, width)]
        if "tbl-wrap" in cls:
            return self.blocks(el, width)
        if tag == "pre":
            return [self.code(el, width)]
        if "callout" in cls:
            return [self.callout(el, width)]
        if "stats" in cls:
            return [self.stats(el, width)]
        if "row" in cls and el.find(".//span[@class]") is not None and any(
            "chip" in self.cls(c) for c in el
        ):
            return [self.chips(el, width)]
        if tag in ("ul", "ol"):
            return [self.bullets(el, width)]
        if tag in ("h3", "h4"):
            return [self.heading(el, width, tag)]
        if tag == "p":
            return [self.para(el, width, base)]
        if "math-block" in cls:
            img = el.find(".//img")
            eq = self.equation(img, width) if img is not None else None
            if eq is not None:
                eq.elastic = False
                eq.height = min(eq.meta["natural"][1] * SVG_SCALE, self.g.body_h * 0.55)
                return [eq]
            if img is not None:
                b = self.image(img, width)
                b.elastic = False          # an equation has a natural size
                b.meta["center"] = True
                b.meta["scale"] = SVG_SCALE
                src = b.meta.get("src")
                path = (self.dir / src) if src else None
                if path and path.suffix.lower() == ".svg":
                    path = svg_to_png(path) or path
                if path and path.is_file():
                    nw, nh = natural_size(path)
                    fit = min(width / (nw * SVG_SCALE), 1.0)
                    b.height = nh * SVG_SCALE * fit
                b.height = min(b.height, self.g.body_h * 0.55)
                return [b]
            return [self.para(el, width, replace(base, serif=True, align="ctr"))]
        if tag == "div" and (cls & CONTAINER_CLASSES or not cls):
            return self.blocks(el, width)
        # anything else: treat as a paragraph so no content is silently lost
        return [self.para(el, width, base)]

    # ----------------------------------------------------------- blocks
    def _measure(self, paras: list[Para], width: float, pad: float = 0.0) -> float:
        h = pad
        for p in paras:
            segs = [(s.text, s.style.size, s.style.bold) for s in p.segs] or [("", p.size, False)]
            indent = self.t.sp["s5"] if p.bullet and p.level == 0 else 0
            n = wrapped_lines(segs, max(width - indent - pad, 40))
            lead = self.t.leading["normal"]
            h += p.space_before + n * p.size * lead
        return h

    def heading(self, el, width, tag) -> Block:
        size = self.t.fs["head"] if tag == "h3" else self.t.fs["sub"]
        color = "ink" if tag == "h3" else "ink_muted"
        st = Style(size, bold=True, color=color)
        p = Para(self.inline.segs(el, st), bullet=False, size=size,
                 space_before=0, leading=self.t.leading["tight"])
        b = Block("text", el, [p])
        b.height = self._measure([p], width) + self.t.sp["s2"]
        return b

    def para(self, el, width, base: Style) -> Block:
        cls = self.cls(el)
        st = replace(base)
        if "lede" in cls:
            st.size, st.color = self.t.fs["sub"], "ink_muted"
        if "eyebrow" in cls:
            st.size, st.color, st.bold = self.t.fs["xs"], "accent", True
        st = self.inline._restyle(el, st)
        p = Para(self.inline.segs(el, st), bullet=False, size=st.size, align=st.align)
        b = Block("text", el, [p])
        b.height = self._measure([p], width)
        return b

    def bullets(self, el, width) -> Block:
        # .sm on the list, or on a container (.legend is .sm by definition)
        small = "sm" in self.cls(el) or any(
            {"sm", "legend"} & self.cls(a) for a in el.iterancestors()
            if isinstance(a.tag, str))
        base = Style(self.t.fs["sm"] if small else self.t.fs["body"])
        paras: list[Para] = []
        # .legend li { margin-bottom: 8px }; everywhere else 16px
        step = self.t.sp["s2"] if any("legend" in self.cls(a) for a in el.iterancestors()
                                     if isinstance(a.tag, str)) else self.t.sp["s4"]
        for li in el.findall("li"):
            subs = [c for c in li if "sub" in self.cls(c)]
            main = self.inline.segs(li, base, skip=set(subs))
            paras.append(Para(main, level=0, bullet=True, size=base.size,
                              space_before=step if paras else 0))
            for sub in subs:
                sst = replace(base, size=self.t.fs["sm"], color="ink_muted")
                paras.append(Para(self.inline.segs(sub, sst), level=1, bullet=False,
                                  size=sst.size, space_before=self.t.sp["s1"]))
        b = Block("text", el, paras)
        b.height = self._measure(paras, width)
        return b

    def callout(self, el, width) -> Block:
        cls = self.cls(el)
        tone = "accent"
        for name in ("positive", "caution", "negative"):
            if f"callout--{name}" in cls:
                tone = name
        pad_x, pad_y = self.t.sp["s5"], self.t.sp["s4"]
        paras: list[Para] = []
        label = el.find(".//span[@class='label']")
        for child in el:
            if child is label:
                continue
        if label is not None:
            st = Style(self.t.fs["xs"], bold=True, color=tone)
            segs = self.inline.segs(label, st)
            for s in segs:
                s.text = s.text.upper()
            paras.append(Para(segs, bullet=False, size=st.size))
        body_st = Style(self.t.fs["sm"], color="ink")
        segs = self.inline.segs(el, body_st, skip={label} if label is not None else set())
        if segs:
            paras.append(Para(segs, bullet=False, size=body_st.size,
                              space_before=self.t.sp["s2"] if paras else 0))
        b = Block("callout", el, paras, meta={"tone": tone})
        b.height = self._measure(paras, width - 2 * pad_x) + 2 * pad_y
        return b

    def stats(self, el, width) -> Block:
        tiles = []
        for tile in el:
            cls = self.cls(tile)
            tone = "accent"
            for name in ("positive", "caution", "negative"):
                if f"stat--{name}" in cls:
                    tone = name
            value = tile.find(".//span[@class='value']")
            label = tile.find(".//span[@class='label']")
            tiles.append({"tone": tone, "value": value, "label": label})
        b = Block("stats", el, meta={"tiles": tiles})
        b.height = (self.t.fs["title"] * self.t.leading["tight"]
                    + self.t.sp["s3"] + self.t.shape["rule_accent"]
                    + self.t.fs["sm"] * 2.6)
        return b

    def chips(self, el, width) -> Block:
        b = Block("chips", el, meta={"chips": [c for c in el if "chip" in self.cls(c)]})
        b.height = self.t.fs["xs"] * 2.6
        return b

    def equation(self, img, width) -> Block | None:
        """A pre-rendered equation whose LaTeX was kept: a native equation.

        tex2svg.py writes math-<name>.tex beside every SVG it renders, so
        the source is always there for decks built with it. Without it the
        equation stays a picture -- the old behaviour, and still correct.
        """
        src = img.get("src") or ""
        path = self.dir / src
        if not path.stem.startswith("math-"):
            return None
        tex = path.with_suffix(".tex")
        if not tex.is_file():
            return None
        png = path.with_suffix(".png")
        natural = (640.0, 120.0)
        if png.is_file():
            from PIL import Image as PILImage
            with PILImage.open(png) as im:
                iw, ih = im.size
            # the equation at the 12pt it was typeset in, in CSS px
            natural = (iw * 96.0 / PNG_DPI, ih * 96.0 / PNG_DPI)
        b = Block("equation", img, [], meta={
            "tex": tex, "png": png if png.is_file() else None,
            "alt": img.get("alt") or "", "natural": natural, "caption_h": 0.0})
        b.elastic = True
        b.height = natural[1] * SVG_SCALE
        return b

    def cols(self, el, width) -> Block:
        """A .cols row nested inside the body -- cards under an equation."""
        cls = self.cls(el)
        ratio = next((r for r in ("3-2", "2-3", "3", "2") if f"cols--{r}" in cls), "2")
        kids = [c for c in el if isinstance(c.tag, str) and c.tag is not LH.etree.Comment]
        parts = {"2": [1, 1], "3": [1, 1, 1], "3-2": [3, 2], "2-3": [2, 3]}[ratio]
        if len(parts) != len(kids):
            parts = [1] * len(kids)
        avail = width - self.g.gap * (len(parts) - 1)
        widths = [avail * p / sum(parts) for p in parts]
        columns = [self.block(k, cw) for k, cw in zip(kids, widths)]
        gap = self.t.sp["s4"]
        b = Block("cols", el, meta={"widths": widths, "columns": columns})
        b.height = max((sum(c.height for c in col) + gap * max(len(col) - 1, 0)
                        for col in columns), default=0.0)
        return b

    def notation(self, el, width) -> Block:
        """dl.notation: symbol | meaning | unit, one row per <dt>.

        In a narrow column (a card in a row of three) the list sets the
        symbol at .sm and the meaning at .xs, as the Beamer lane's
        notation[compact] does -- at full size it cannot fit the slide.
        """
        rows: list[list] = []
        for child in el:
            if not isinstance(child.tag, str):
                continue
            if child.tag == "dt":
                rows.append([child, None, None])
            elif child.tag == "dd" and rows:
                rows[-1][2 if "unit" in self.cls(child) else 1] = child
        fs = self.t.fs
        compact = width < 400
        sym_fs, mean_fs = (fs["sm"], fs["xs"]) if compact else (fs["body"], fs["sm"])
        row_gap = self.t.sp["s1"] if compact else self.t.sp["s2"]
        # Cambria Math italic and Consolas run wider than the Segoe UI fit
        sym_w = max((text_w(norm(r[0].text_content()), sym_fs) for r in rows),
                    default=40.0) * 1.5 + self.t.sp["s3"]
        unit_w = max((text_w(norm(r[2].text_content()), fs["xs"]) * 1.35
                      for r in rows if r[2] is not None), default=0.0)
        unit_w = unit_w + self.t.sp["s4"] if unit_w else 0.0
        sym_w = min(sym_w, width * 0.45)
        mean_w = max(width - sym_w - unit_w, 80.0)
        heights = []
        for dt, dd, _unit in rows:
            n = wrapped_lines([(norm(dd.text_content()), mean_fs, False)], mean_w) if dd is not None else 1
            heights.append(max(n * mean_fs * self.t.leading["normal"],
                               sym_fs * self.t.leading["normal"]) + row_gap)
        b = Block("notation", el, meta={"rows": rows, "widths": (sym_w, mean_w, unit_w),
                                        "heights": heights,
                                        "sizes": (sym_fs, mean_fs, row_gap)})
        b.height = sum(heights)
        return b

    def card(self, el, width) -> Block:
        """.card: a bordered box holding a label and ordinary blocks."""
        cls = self.cls(el)
        variant = ("accent" if "card--accent" in cls
                   else "fill" if "card--fill" in cls else "plain")
        pad_x, pad_y = self.t.sp["s5"], self.t.sp["s4"]
        inner = width - 2 * pad_x
        children: list[Block] = []
        label = next((c for c in el if isinstance(c.tag, str)
                      and "label" in self.cls(c)), None)
        if label is not None:
            st = Style(self.t.fs["xs"], bold=True,
                       color="accent" if variant == "accent" else "ink_muted")
            segs = self.inline.segs(label, st)
            for s in segs:
                s.text = s.text.upper()
            p = Para(segs, bullet=False, size=st.size)
            lb = Block("text", label, [p])
            lb.height = self._measure([p], inner)
            children.append(lb)
        for child in el:
            if child is label or not isinstance(child.tag, str) or child.tag is LH.etree.Comment:
                continue
            children.extend(self.block(child, inner))
        for c in children:
            c.elastic = False
        gaps = [self.t.sp["s2"] if (i == 0 and label is not None) else self.t.sp["s4"]
                for i in range(len(children) - 1)]
        b = Block("card", el, meta={"variant": variant, "children": children, "gaps": gaps})
        b.height = 2 * pad_y + sum(c.height for c in children) + sum(gaps)
        return b

    def flow(self, el, width) -> Block:
        """.flow: stages in a row, joined by arrows."""
        steps = [c for c in el if isinstance(c.tag, str) and "flow-step" in self.cls(c)]
        gap = self.t.sp["s5"]
        sw = (width - gap * (len(steps) - 1)) / max(len(steps), 1)
        inner = sw - self.t.sp["s5"] - self.t.sp["s4"]
        fs, lead = self.t.fs, self.t.leading["normal"]
        tallest = 0.0
        for st in steps:
            h = 0.0
            for part, size, bold in (("k", fs["xs"], True), ("t", fs["sm"], True),
                                     ("d", fs["xs"], False)):
                span = st.find(f".//span[@class='{part}']")
                if span is not None:
                    h += wrapped_lines([(norm(span.text_content()), size, bold)],
                                       inner) * size * lead + 3
            tallest = max(tallest, h)
        b = Block("flow", el, meta={"steps": steps, "step_w": sw})
        b.height = tallest + 2 * self.t.sp["s4"]
        return b

    def figure(self, el, width) -> Block:
        img = el.find(".//img")
        cap = el.find(".//figcaption")
        if img is not None and cap is None:
            eq = self.equation(img, width)
            if eq is not None:
                return eq
        paras: list[Para] = []
        if cap is not None:
            st = Style(self.t.fs["xs"], color="ink_muted")
            paras.append(Para(self.inline.segs(cap, st), bullet=False, size=st.size))
        b = Block("figure", el, paras,
                  meta={"src": img.get("src") if img is not None else None,
                        "alt": (img.get("alt") if img is not None else "") or ""})
        b.meta["caption_h"] = self._measure(paras, width) + (self.t.sp["s3"] if paras else 0)
        b.elastic = True
        b.height = 240 + b.meta["caption_h"]
        # figure--strip: its own height at full width, capped as deck.css
        # caps it (max-height: 160px), never stretched to fill the column
        if "figure--strip" in self.cls(el) and img is not None and img.get("src"):
            path = self.dir / img.get("src")
            if path.suffix.lower() == ".svg":
                path = svg_to_png(path) or path
            if path.is_file():
                nw, nh = natural_size(path)
                b.elastic = False
                b.height = min(width * nh / nw, self.STRIP_MAX_H) + b.meta["caption_h"]
        return b

    STRIP_MAX_H = 160.0

    def image(self, el, width) -> Block:
        b = Block("figure", el, [], meta={"src": el.get("src"),
                                          "alt": el.get("alt") or "",
                                          "caption_h": 0.0})
        b.elastic = True
        b.height = 200
        return b

    def code(self, el, width) -> Block:
        st = Style(self.t.fs["sm"], mono=True)
        text = el.text_content()
        paras = [Para([Seg(line, st)], bullet=False, size=st.size)
                 for line in text.strip("\n").split("\n")]
        b = Block("code", el, paras)
        b.height = len(paras) * st.size * self.t.leading["normal"] + 2 * self.t.sp["s4"]
        return b

    def table(self, el, width) -> Block:
        head = [th for th in el.findall(".//thead/tr/th")]
        rows = []
        for tr in el.findall(".//tbody/tr"):
            rows.append({"key": "is-key" in self.cls(tr),
                         "cells": tr.findall("td")})
        if not head and not rows:
            for tr in el.findall(".//tr"):
                rows.append({"key": False, "cells": tr.findall("td") or tr.findall("th")})
        # A PowerPoint table never shrinks below its content, so the
        # estimate has to be the real thing: padding + one rendered line.
        pad = 2 * self.t.sp["s2"]
        head_h = self.t.fs["xs"] * self.t.leading["normal"] + pad
        row_h = self.t.fs["sm"] * self.t.leading["normal"] + pad
        b = Block("table", el, meta={"head": head, "rows": rows,
                                     "head_h": head_h, "row_h": row_h})
        b.height = (head_h if head else 0) + len(rows) * row_h
        return b


# ====================================================================== #
#  Writer -- Blocks -> PowerPoint shapes
# ====================================================================== #


class Writer:
    def __init__(self, prs, t, grid: Grid, deck_dir: Path, warn):
        self.prs = prs
        self.t = t
        self.g = grid
        self.dir = deck_dir
        self.warn = warn
        self.map: dict[str, list] = {}
        self.equations: dict[str, dict] = {}
        self._n = 0

    # -------------------------------------------------------- utilities
    def key(self, slide_i: int) -> str:
        self._n += 1
        return f"s{slide_i:02d}.b{self._n:03d}"

    def stamp(self, shape, key: str, paras: list[Para]) -> None:
        """Record which HTML slot each paragraph's runs came from."""
        rec = []
        for p in expand_breaks(paras):
            rec.append([{"path": s.path, "field": s.fieldname, "text": s.text}
                        for s in p.segs if s.path])
        self.map[key] = rec
        for cNvPr in shape._element.xpath(".//p:cNvPr")[:1]:
            cNvPr.set("descr", f"ts:{key}")
            cNvPr.set("title", "")

    def color(self, run_font, token: str) -> None:
        slot = self.t.scheme(token)
        if slot and slot in SLOT_TO_MSO:
            run_font.color.theme_color = SLOT_TO_MSO[slot]
        else:
            run_font.color.rgb = RGBColor.from_string(self.t.hex(token))

    def fill(self, shape, token: str) -> None:
        shape.fill.solid()
        slot = self.t.scheme(token)
        if slot and slot in SLOT_TO_MSO:
            shape.fill.fore_color.theme_color = SLOT_TO_MSO[slot]
        else:
            shape.fill.fore_color.rgb = RGBColor.from_string(self.t.hex(token))

    def textbox(self, slide, x, y, w, h, anchor=MSO_ANCHOR.TOP):
        box = slide.shapes.add_textbox(Emu(px(x)), Emu(px(y)), Emu(px(w)), Emu(px(h)))
        tf = box.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = anchor
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        return box, tf

    def write_paras(self, tf, paras: list[Para], indent_bullets=True) -> None:
        first = True
        for p in expand_breaks(paras):
            para = tf.paragraphs[0] if first else tf.add_paragraph()
            first = False
            para.level = p.level
            para.line_spacing = (p.leading or self.t.leading["normal"]) / LINE_BOX
            if p.space_before:
                para.space_before = Pt(p.space_before * 0.75)
            if p.align == "ctr":
                para.alignment = PP_ALIGN.CENTER
            elif p.align == "r":
                para.alignment = PP_ALIGN.RIGHT
            if not p.bullet:
                self._no_bullet(para, indent=self.t.sp["s5"] if p.level else 0)
            elif indent_bullets:
                self._bullet(para)
            for seg in p.segs:
                self.run(para, seg)

    def run(self, para, seg: Seg):
        r = para.add_run()
        r.text = seg.text
        st = seg.style
        f = r.font
        f.size = Pt(st.size * 0.75)
        f.bold = st.bold or None
        f.italic = st.italic or None
        if st.mono:
            f.name = self.t.pptx["font_mono"]
        elif st.math:
            # Georgia has no Mathematical Alphanumeric Symbols, so set
            # theory glyphs (script M, script T) come out as tofu.
            f.name = self.t.pptx["font_math"]
        elif st.serif:
            f.name = self.t.pptx["font_serif"]
        self.color(f, st.color)
        rPr = r._r.get_or_add_rPr()
        if st.baseline:
            rPr.set("baseline", str(st.baseline))
        if st.highlight:
            hl = rPr.makeelement(
                "{http://schemas.openxmlformats.org/drawingml/2006/main}highlight", {})
            clr = hl.makeelement(
                "{http://schemas.openxmlformats.org/drawingml/2006/main}srgbClr",
                {"val": self.t.hex(st.highlight)})
            hl.append(clr)
            rPr.append(hl)
        return r

    def _bullet(self, para):
        pPr = para._pPr if para._pPr is not None else para._p.get_or_add_pPr()
        pPr.set("marL", str(px(self.t.sp["s5"])))
        pPr.set("indent", str(-px(self.t.sp["s5"])))
        ns = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
        for tag, attrs in (("buClr", None), ("buSzPct", {"val": "80000"}),
                           ("buFont", {"typeface": "Arial"}), ("buChar", {"char": "•"})):
            e = pPr.makeelement(ns + tag, attrs or {})
            if tag == "buClr":
                e.append(e.makeelement(ns + "srgbClr", {"val": self.t.hex("accent")}))
            pPr.append(e)

    def _no_bullet(self, para, indent=0):
        pPr = para._p.get_or_add_pPr()
        pPr.set("marL", str(px(indent)))
        pPr.set("indent", "0")
        ns = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
        pPr.append(pPr.makeelement(ns + "buNone", {}))

    # ---------------------------------------------------------- blocks
    def emit(self, slide, slide_i: int, blocks: list[Block], x, y, w, h) -> float:
        """Lay blocks out top-down in a column. Returns the y overflow, if any."""
        gap = self.t.sp["s4"]
        fixed = sum(b.height for b in blocks if not b.elastic)
        elastic = [b for b in blocks if b.elastic]
        gaps = gap * max(len(blocks) - 1, 0)
        if elastic:
            share = (h - fixed - gaps - sum(b.meta.get("caption_h", 0) for b in elastic))
            share = max(share / len(elastic), 80)
            for b in elastic:
                b.height = share + b.meta.get("caption_h", 0)
        cy = y
        for b in blocks:
            getattr(self, f"put_{b.kind}")(slide, slide_i, b, x, cy, w, b.height)
            cy += b.height + gap
        return max(0.0, (cy - gap) - (y + h))

    def put_text(self, slide, si, b: Block, x, y, w, h):
        box, tf = self.textbox(slide, x, y, w, h)
        box.name = "text"
        self.write_paras(tf, b.paras)
        self.stamp(box, self.key(si), b.paras)

    def put_callout(self, slide, si, b: Block, x, y, w, h):
        tone = b.meta["tone"]
        soft = {"accent": "accent_soft", "positive": "positive_soft",
                "caution": "caution_soft", "negative": "negative_soft"}[tone]
        rect = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,
                                      Emu(px(x)), Emu(px(y)), Emu(px(w)), Emu(px(h)))
        rect.name = f"callout · {tone}"
        rect.adjustments[0] = min(0.5, self.t.shape["radius_md"] / max(h, 1))
        self.fill(rect, soft)
        rect.line.fill.background()
        rect.shadow.inherit = False
        # the left accent bar the CSS draws as a border
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Emu(px(x)), Emu(px(y)),
                                     Emu(px(self.t.shape["rule_accent"])), Emu(px(h)))
        bar.name = f"callout rule · {tone}"
        self.fill(bar, tone)
        bar.line.fill.background()
        bar.shadow.inherit = False

        pad_x, pad_y = self.t.sp["s5"], self.t.sp["s4"]
        box, tf = self.textbox(slide, x + pad_x, y + pad_y,
                               w - 2 * pad_x, h - 2 * pad_y)
        box.name = f"callout text · {tone}"
        self.write_paras(tf, b.paras)
        self.stamp(box, self.key(si), b.paras)

    def put_stats(self, slide, si, b: Block, x, y, w, h):
        tiles = b.meta["tiles"]
        gap = self.t.sp["s4"]
        tw = (w - gap * (len(tiles) - 1)) / max(len(tiles), 1)
        inline = Inline(self.t)
        for i, tile in enumerate(tiles):
            tx = x + i * (tw + gap)
            rule = slide.shapes.add_shape(
                MSO_SHAPE.RECTANGLE, Emu(px(tx)), Emu(px(y)),
                Emu(px(tw)), Emu(px(self.t.shape["rule_accent"])))
            rule.name = "stat rule"
            self.fill(rule, tile["tone"])
            rule.line.fill.background()
            rule.shadow.inherit = False

            paras = []
            if tile["value"] is not None:
                vst = Style(self.t.fs["title"], bold=True, color=tile["tone"])
                paras.append(Para(inline.segs(tile["value"], vst), bullet=False,
                                  size=vst.size,
                                  leading=self.t.leading["tight"]))
            if tile["label"] is not None:
                lst = Style(self.t.fs["sm"], color="ink_muted")
                paras.append(Para(inline.segs(tile["label"], lst), bullet=False,
                                  size=lst.size, space_before=self.t.sp["s1"]))
            box, tf = self.textbox(slide, tx, y + self.t.shape["rule_accent"] + self.t.sp["s3"],
                                   tw, h - self.t.sp["s3"])
            box.name = f"stat · {tile['tone']}"
            self.write_paras(tf, paras)
            self.stamp(box, self.key(si), paras)

    def put_chips(self, slide, si, b: Block, x, y, w, h):
        inline = Inline(self.t)
        cx = x
        ch = self.t.fs["xs"] * 2.2
        for chip in b.meta["chips"]:
            cls = set((chip.get("class") or "").split())
            tone = "ink_muted"
            soft, line = "paper_alt", "rule"
            if "chip--done" in cls:
                tone, soft, line = "positive", "positive_soft", "positive_line"
            elif "chip--wip" in cls:
                tone, soft, line = "caution", "caution_soft", "caution_line"
            elif "chip--blocked" in cls:
                tone, soft, line = "negative", "negative_soft", "negative_line"
            label = norm(chip.text_content()).upper()
            cw = text_w(label, self.t.fs["xs"], bold=True) + self.t.sp["s5"]
            pill = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,
                                          Emu(px(cx)), Emu(px(y)), Emu(px(cw)), Emu(px(ch)))
            pill.name = "chip"
            pill.adjustments[0] = 0.5
            self.fill(pill, soft)
            pill.line.color.rgb = RGBColor.from_string(self.t.hex(line))
            pill.line.width = Pt(0.75)
            pill.shadow.inherit = False
            tf = pill.text_frame
            tf.word_wrap = False
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            st = Style(self.t.fs["xs"], bold=True, color=tone, align="ctr")
            p = Para([Seg(label, st, tree_path(chip), "text")], bullet=False,
                     size=st.size, align="ctr")
            self.write_paras(tf, [p])
            self.stamp(pill, self.key(si), [p])
            cx += cw + self.t.sp["s3"]

    def put_figure(self, slide, si, b: Block, x, y, w, h):
        src = b.meta.get("src")
        cap_h = b.meta.get("caption_h", 0.0)
        img_h = max(h - cap_h, 40)
        if src:
            path = (self.dir / src).resolve()
            if path.is_file():
                if path.suffix.lower() == ".svg":
                    png = svg_to_png(path)
                    if png is None:
                        self.warn(
                            f"slide {si}: {src} is an SVG and has no PNG beside "
                            f"it, so it cannot go into PowerPoint. Re-run "
                            f"tex2svg.py to make both, or "
                            f"'python -m pip install pymupdf' to convert this one.")
                    path = png
                if path:
                    self._place_picture(slide, path, x, y, w, img_h,
                                        b.meta.get("alt", ""),
                                        cap_natural=b.meta.get("scale"))
            else:
                self.warn(f"slide {si}: missing image {src}")
                ph = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Emu(px(x)), Emu(px(y)),
                                            Emu(px(w)), Emu(px(img_h)))
                ph.name = "missing figure"
                self.fill(ph, "paper_alt")
                ph.line.color.rgb = RGBColor.from_string(self.t.hex("rule"))
        if b.paras:
            box, tf = self.textbox(slide, x, y + img_h + self.t.sp["s3"], w, cap_h)
            box.name = "caption"
            self.write_paras(tf, b.paras)
            self.stamp(box, self.key(si), b.paras)

    def _place_picture(self, slide, path: Path, x, y, w, h, alt: str,
                       cap_natural: float | None = None):
        nw, nh = natural_size(path)
        scale = min(w / nw, h / nh)                       # object-fit: contain
        if cap_natural is not None:
            scale = min(scale, cap_natural)               # never upscale math
        dw, dh = nw * scale, nh * scale
        pic = slide.shapes.add_picture(
            str(path), Emu(px(x + (w - dw) / 2)), Emu(px(y + (h - dh) / 2)),
            Emu(px(dw)), Emu(px(dh)))
        pic.name = path.name
        for cNvPr in pic._element.xpath(".//p:cNvPr")[:1]:
            cNvPr.set("descr", alt or path.name)

    # ------------------------------------------------------- equations
    # Office sets a formula in Cambria Math wider than TeX sets it in Latin
    # Modern, and an equation array's rows further apart. Measured on this
    # deck's equations: these are the factors a box has to allow for.
    CAMBRIA_W = 1.12
    CAMBRIA_H = 1.50

    def put_equation(self, slide, si, b: Block, x, y, w, h):
        """A native PowerPoint equation, with the PNG as the fallback.

        Sized the way the picture was: the equation's natural size (the PNG
        at the 12pt it was typeset in), never larger than the HTML shows it
        (SVG_SCALE) and shrunk to fit the space it is given.
        """
        nw, nh = b.meta["natural"]
        scale = min(SVG_SCALE, w / (nw * self.CAMBRIA_W), h / (nh * self.CAMBRIA_H))
        dw = min(nw * scale * self.CAMBRIA_W, w)
        dh = min(nh * scale * self.CAMBRIA_H, h)
        size_pt = 12.0 * scale
        tex: Path = b.meta["tex"]
        try:
            # tx1 is the theme's text colour (dk1 = ink): a theme recolour
            # reaches the equations too
            omml = to_omml(tex.read_text(encoding="utf-8"), size_pt, color="tx1")
        except TexMathError as e:
            self.warn(f"slide {si}: {tex.name} could not become a native equation "
                      f"({e}); placed as a picture instead")
            png = b.meta.get("png")
            if png:
                self._place_picture(slide, png, x, y, w, h, b.meta.get("alt", ""),
                                    cap_natural=SVG_SCALE)
            return
        key = self.key(si)
        bx, by = x + (w - dw) / 2, y + (h - dh) / 2
        sid = slide.shapes._next_shape_id
        name = f"Equation · {tex.stem.removeprefix('math-')}"
        descr = f"ts:eq:{key}"
        png = b.meta.get("png")
        blip = '<a:noFill/>'
        if png:
            _, rid = slide.part.get_or_add_image_part(str(png))
            blip = (f'<a:blipFill><a:blip r:embed="{rid}"/>'
                    f'<a:stretch><a:fillRect/></a:stretch></a:blipFill>')
        xfrm = (f'<a:xfrm><a:off x="{px(bx)}" y="{px(by)}"/>'
                f'<a:ext cx="{px(dw)}" cy="{px(dh)}"/></a:xfrm>'
                f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>')
        nv = (f'<p:nvSpPr><p:cNvPr id="{sid}" name="{name}" descr="{descr}"/>'
              f'<p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>')
        sz = int(round(size_pt * 100))
        xml = (
            f'<mc:AlternateContent xmlns:mc="{URI_MC}" xmlns:a14="{URI_A14}">'
            f'<mc:Choice Requires="a14">'
            f'<p:sp xmlns:p="{URI_P}" xmlns:a="{URI_A}">{nv}'
            f'<p:spPr>{xfrm}<a:noFill/></p:spPr>'
            f'<p:txBody><a:bodyPr wrap="none" lIns="0" tIns="0" rIns="0" bIns="0" '
            f'rtlCol="0" anchor="ctr"><a:noAutofit/></a:bodyPr><a:lstStyle/>'
            f'<a:p><a:pPr algn="ctr"/><a14:m>{omml}</a14:m>'
            f'<a:endParaRPr lang="en-US" sz="{sz}"/></a:p></p:txBody></p:sp>'
            f'</mc:Choice><mc:Fallback>'
            f'<p:sp xmlns:p="{URI_P}" xmlns:a="{URI_A}" xmlns:r="{URI_R}">{nv}'
            f'<p:spPr>{xfrm}{blip}</p:spPr>'
            f'<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="en-US"/></a:p>'
            f'</p:txBody></p:sp></mc:Fallback></mc:AlternateContent>')
        slide.shapes._spTree.append(LH.etree.fromstring(xml))
        self.equations[key] = {
            "source": tex.relative_to(self.dir).as_posix(),
            "text": plain_text(omml),
        }

    # -------------------------------------------------------- notation
    def put_notation(self, slide, si, b: Block, x, y, w, h):
        """dl.notation as a borderless three-column table."""
        rows = b.meta["rows"]
        sym_w, mean_w, unit_w = b.meta["widths"]
        ncol = 3 if unit_w else 2
        gf = slide.shapes.add_table(len(rows), ncol, Emu(px(x)), Emu(px(y)),
                                    Emu(px(w)), Emu(px(h)))
        gf.name = "notation"
        tbl = gf.table
        tbl._tbl.tblPr.set("firstRow", "0")
        tbl._tbl.tblPr.set("bandRow", "0")
        for st in tbl._tbl.tblPr.findall(self._NS_A + "tableStyleId"):
            tbl._tbl.tblPr.remove(st)
        widths = [sym_w, w - sym_w - unit_w, unit_w][:ncol]
        for c, cw in enumerate(widths):
            tbl.columns[c].width = Emu(px(cw))
        inline = Inline(self.t)
        paras_all: list[Para] = []
        sym_fs, mean_fs, row_gap = b.meta["sizes"]
        for r, (dt, dd, unit) in enumerate(rows):
            tbl.rows[r].height = Emu(px(b.meta["heights"][r]))
            key = "is-key" in set((dt.get("class") or "").split())
            cells = [(dt, Style(sym_fs, math=True, italic=True,
                                color="accent" if key else "ink"), "l"),
                     (dd, Style(mean_fs, color="ink_muted"), "l"),
                     (unit, Style(self.t.fs["xs"], mono=True, color="ink_faint"), "r")]
            for c in range(ncol):
                el, st, align = cells[c]
                cell = tbl.cell(r, c)
                cell.margin_left = Emu(0)
                cell.margin_right = Emu(px(self.t.sp["s4"] if c < ncol - 1 else 0))
                cell.margin_top = Emu(0)
                cell.margin_bottom = Emu(px(row_gap))
                cell.vertical_anchor = MSO_ANCHOR.TOP
                self._clear_cell_fill(cell)
                self._no_borders(cell)
                segs = inline.segs(el, st) if el is not None else []
                p = Para(segs, bullet=False, size=st.size, align=align)
                cell.text_frame.word_wrap = True
                self.write_paras(cell.text_frame, [p])
                paras_all.append(p)
        self.stamp(gf, self.key(si), paras_all)

    def _no_borders(self, cell):
        tcPr = cell._tc.get_or_add_tcPr()
        ns = self._NS_A
        for tag in ("lnL", "lnR", "lnT", "lnB"):
            for old in tcPr.findall(ns + tag):
                tcPr.remove(old)
        for tag in ("lnB", "lnT", "lnR", "lnL"):
            e = tcPr.makeelement(ns + tag, {})
            e.append(e.makeelement(ns + "noFill", {}))
            tcPr.insert(0, e)

    # ------------------------------------------------------------ cols
    def put_cols(self, slide, si, b: Block, x, y, w, h):
        cx = x
        for cw, col in zip(b.meta["widths"], b.meta["columns"]):
            self.emit(slide, si, col, cx, y, cw, h)
            cx += cw + self.g.gap

    # ------------------------------------------------------------ card
    def put_card(self, slide, si, b: Block, x, y, w, h):
        variant = b.meta["variant"]
        rect = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,
                                      Emu(px(x)), Emu(px(y)), Emu(px(w)), Emu(px(h)))
        rect.name = f"card · {variant}"
        rect.adjustments[0] = min(0.5, self.t.shape["radius_md"] / max(min(w, h), 1))
        self.fill(rect, "paper_alt" if variant == "fill" else "paper")
        rect.line.color.rgb = RGBColor.from_string(
            self.t.hex("accent" if variant == "accent" else "rule"))
        rect.line.width = Pt(0.75)
        rect.shadow.inherit = False
        pad_x, pad_y = self.t.sp["s5"], self.t.sp["s4"]
        cy = y + pad_y
        kids, gaps = b.meta["children"], b.meta["gaps"]
        for i, c in enumerate(kids):
            getattr(self, f"put_{c.kind}")(slide, si, c, x + pad_x, cy, w - 2 * pad_x, c.height)
            cy += c.height + (gaps[i] if i < len(gaps) else 0)

    # ------------------------------------------------------------ flow
    def put_flow(self, slide, si, b: Block, x, y, w, h):
        steps, sw = b.meta["steps"], b.meta["step_w"]
        gap = self.t.sp["s5"]
        inline = Inline(self.t)
        for i, st in enumerate(steps):
            cls = set((st.get("class") or "").split())
            tone, kc = "accent", "accent"
            if "flow-step--hold" in cls:
                tone, kc = "caution", "caution"
            elif "flow-step--move" in cls:
                tone, kc = "ink_faint", "ink_muted"
            sx = x + i * (sw + gap)
            box = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Emu(px(sx)), Emu(px(y)),
                                         Emu(px(sw)), Emu(px(h)))
            box.name = "flow step"
            self.fill(box, "paper_alt")
            box.line.fill.background()
            box.shadow.inherit = False
            bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Emu(px(sx)), Emu(px(y)),
                                         Emu(px(self.t.shape["rule_accent"])), Emu(px(h)))
            bar.name = "flow step rule"
            self.fill(bar, tone)
            bar.line.fill.background()
            bar.shadow.inherit = False
            paras = []
            for part, style in (
                    ("k", Style(self.t.fs["xs"], bold=True, color=kc)),
                    ("t", Style(self.t.fs["sm"], bold=True)),
                    ("d", Style(self.t.fs["xs"], color="ink_muted"))):
                span = st.find(f".//span[@class='{part}']")
                if span is None:
                    continue
                segs = inline.segs(span, style)
                if part == "k":
                    for s in segs:
                        s.text = s.text.upper()
                paras.append(Para(segs, bullet=False, size=style.size,
                                  space_before=3 if paras else 0))
            pad = self.t.sp["s4"]
            tb, tf = self.textbox(slide, sx + self.t.sp["s5"], y + pad,
                                  sw - self.t.sp["s5"] - pad, h - 2 * pad)
            tb.name = "flow step text"
            self.write_paras(tf, paras)
            self.stamp(tb, self.key(si), paras)
            if i:
                # the connector the CSS draws in the gap: a 2px line, a head
                gx, my = sx - gap, y + h / 2
                line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Emu(px(gx)),
                                              Emu(px(my - 1)), Emu(px(gap)), Emu(px(2)))
                line.name = "flow arrow"
                self.fill(line, "rule")
                line.line.fill.background()
                line.shadow.inherit = False
                head = slide.shapes.add_shape(MSO_SHAPE.ISOSCELES_TRIANGLE,
                                              Emu(px(sx - 9 - 2.5)), Emu(px(my - 2.5)),
                                              Emu(px(10)), Emu(px(5)))
                head.rotation = 90
                head.name = "flow arrow head"
                self.fill(head, "rule")
                head.line.fill.background()
                head.shadow.inherit = False

    def put_code(self, slide, si, b: Block, x, y, w, h):
        rect = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,
                                      Emu(px(x)), Emu(px(y)), Emu(px(w)), Emu(px(h)))
        rect.name = "code"
        rect.adjustments[0] = min(0.5, self.t.shape["radius_md"] / max(h, 1))
        self.fill(rect, "paper_alt")
        rect.line.color.rgb = RGBColor.from_string(self.t.hex("rule"))
        rect.line.width = Pt(0.75)
        rect.shadow.inherit = False
        pad = self.t.sp["s4"]
        box, tf = self.textbox(slide, x + pad, y + pad, w - 2 * pad, h - 2 * pad)
        box.name = "code text"
        tf.word_wrap = False
        self.write_paras(tf, b.paras)
        self.stamp(box, self.key(si), b.paras)

    def put_table(self, slide, si, b: Block, x, y, w, h):
        head, rows = b.meta["head"], b.meta["rows"]
        ncol = len(head) or max((len(r["cells"]) for r in rows), default=1)
        nrow = len(rows) + (1 if head else 0)
        if nrow == 0 or ncol == 0:
            return
        gf = slide.shapes.add_table(nrow, ncol, Emu(px(x)), Emu(px(y)),
                                    Emu(px(w)), Emu(px(h)))
        gf.name = "table"
        tbl = gf.table
        # PowerPoint's default banded-blue table style would fight the deck.
        tbl._tbl.tblPr.set("firstRow", "1")
        for st in tbl._tbl.tblPr.findall(
                "{http://schemas.openxmlformats.org/drawingml/2006/main}tableStyleId"):
            tbl._tbl.tblPr.remove(st)
        self._table_widths(tbl, b, ncol, w)
        if head:
            tbl.rows[0].height = Emu(px(b.meta["head_h"]))
        for r in range(len(rows)):
            tbl.rows[r + (1 if head else 0)].height = Emu(px(b.meta["row_h"]))
        inline = Inline(self.t)
        paras_all: list[Para] = []

        def cell_text(cell, el, style: Style, align: str):
            tf = cell.text_frame
            tf.word_wrap = True
            cell.margin_left = cell.margin_right = Emu(px(self.t.sp["s3"]))
            cell.margin_top = cell.margin_bottom = Emu(px(self.t.sp["s2"]))
            cell.vertical_anchor = MSO_ANCHOR.TOP
            self._clear_cell_fill(cell)
            # The CSS draws horizontal hairlines only -- no grid.
            if el.tag == "th":
                self._cell_borders(cell, "ink", 2)
            else:
                self._cell_borders(cell, "rule", 1)
            segs = inline.segs(el, style)
            if style.bold and el.tag == "th":
                for s in segs:
                    s.text = s.text.upper()
            p = Para(segs, bullet=False, size=style.size, align=align)
            self.write_paras(tf, [p])
            paras_all.append(p)

        r0 = 0
        if head:
            for c, th in enumerate(head):
                align = "r" if "num" in set((th.get("class") or "").split()) else "l"
                cell_text(tbl.cell(0, c), th,
                          Style(self.t.fs["xs"], bold=True, color="ink_muted"), align)
            r0 = 1
        for r, row in enumerate(rows):
            for c, td in enumerate(row["cells"][:ncol]):
                align = "r" if "num" in set((td.get("class") or "").split()) else "l"
                st = Style(self.t.fs["sm"], bold=row["key"], color="ink")
                cell = tbl.cell(r + r0, c)
                cell_text(cell, td, st, align)
                if row["key"]:
                    self._cell_fill(cell, "accent_soft")
        self.stamp(gf, self.key(si), paras_all)

    def _table_widths(self, tbl, b: Block, ncol: int, total_w: float):
        """Proportional columns: a label column earns more than a number.

        A short column -- a status chip, a one- or two-word label -- keeps
        its natural one-line width, so "adopted" never breaks as "adopte|d";
        only the wide columns share what is left, in proportion."""
        head, rows = b.meta["head"], b.meta["rows"]
        pad = 2 * self.t.sp["s3"] + 4          # the cell margins, plus slack
        weights, natural = [], []
        for c in range(ncol):
            cells = ([head[c]] if c < len(head) else [])
            cells += [r["cells"][c] for r in rows if c < len(r["cells"])]
            widest = max((text_w(norm(e.text_content()), self.t.fs["sm"])
                          for e in cells), default=40.0)
            # a header is set in tracked capitals (th in deck.css), and
            # never wraps there either
            th = (text_w(norm(head[c].text_content()).upper(), self.t.fs["xs"], True) * 1.15
                  if c < len(head) else 0.0)
            natural.append(max(widest, th) + pad)
            weights.append(min(max(widest, 48.0), total_w * 0.45))
        short = {c for c in range(ncol) if natural[c] <= total_w * 0.2}
        rest = [c for c in range(ncol) if c not in short]
        fixed = sum(natural[c] for c in short)
        if short and rest and fixed <= total_w * 0.5:
            scale = (total_w - fixed) / sum(weights[c] for c in rest)
            widths = [natural[c] if c in short else weights[c] * scale
                      for c in range(ncol)]
        else:
            scale = total_w / sum(weights)
            widths = [wt * scale for wt in weights]
        for c in range(ncol):
            tbl.columns[c].width = Emu(px(widths[c]))

    _NS_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"

    def _cell_borders(self, cell, bottom_token: str, bottom_px: float):
        tcPr = cell._tc.get_or_add_tcPr()
        ns = self._NS_A
        for tag in ("lnB", "lnT", "lnR", "lnL"):
            for old in tcPr.findall(ns + tag):
                tcPr.remove(old)
        ln_b = tcPr.makeelement(ns + "lnB", {"w": str(px(bottom_px)),
                                             "cap": "flat", "cmpd": "sng"})
        fill = ln_b.makeelement(ns + "solidFill", {})
        fill.append(fill.makeelement(ns + "srgbClr",
                                     {"val": self.t.hex(bottom_token)}))
        ln_b.append(fill)
        # CT_TableCellProperties fixes the order lnL, lnR, lnT, lnB, ... fill
        for tag in ("lnT", "lnR", "lnL"):
            e = tcPr.makeelement(ns + tag, {})
            e.append(e.makeelement(ns + "noFill", {}))
            tcPr.insert(0, e)
        idx = 0
        for i, child in enumerate(tcPr):
            if child.tag in (ns + "lnL", ns + "lnR", ns + "lnT"):
                idx = i + 1
        tcPr.insert(idx, ln_b)

    def _clear_cell_fill(self, cell):
        cell.fill.background()

    def _cell_fill(self, cell, token):
        cell.fill.solid()
        cell.fill.fore_color.rgb = RGBColor.from_string(self.t.hex(token))


# ====================================================================== #
#  Slide assembly
# ====================================================================== #


def _first(section, xpath):
    """First matching descendant, or None.

    Hero slides wrap their eyebrow, heading and lede inside a layout div
    (.titleblock, .cols) rather than hanging them off the section. Looking
    only at direct children silently produced an empty slide -- so look
    through the subtree instead.
    """
    hits = section.xpath(xpath)
    return hits[0] if hits else None


def build_slide(prs, t, g: Grid, w: Writer, section, index: int, notes_el) -> None:
    cls = set((section.get("class") or "").split())
    inline = Inline(t)

    kids = [e for e in section if isinstance(e.tag, str) and e.tag is not LH.etree.Comment]
    eyebrow = _first(section, ".//*[contains(concat(' ',@class,' '),' eyebrow ')]")
    heading = _first(section, ".//h1 | .//h2")

    # ---- title slide -------------------------------------------------
    if "slide--title" in cls:
        slide = prs.slides.add_slide(prs.slide_layouts[LAYOUT["title"]])

        # Cover drawing (.cover-layer): full bleed, behind everything on
        # the slide, at the opacity deck.css gives it.
        cover = _first(section, ".//*[contains(concat(' ',@class,' '),' cover-layer ')]//img")
        if cover is not None and cover.get("src"):
            path = (w.dir / cover.get("src")).resolve()
            if path.suffix.lower() == ".svg":
                path = path.with_suffix(".png")
            if path.is_file():
                w._place_picture(slide, path, 0, 0, g.w, g.h, cover.get("alt") or "")
                pic = slide.shapes[-1]._element
                for blip in pic.xpath(".//a:blip"):
                    alpha = LH.etree.Element(qn("a:alphaModFix"))
                    alpha.set("amt", "60000")
                    blip.insert(0, alpha)
                tree = slide.shapes._spTree
                tree.remove(pic)
                tree.insert(2, pic)            # after nvGrpSpPr and grpSpPr
            else:
                w.warn(f"slide {index}: missing cover {cover.get('src')} "
                       f"(the .pptx needs the PNG beside the SVG)")

        # Institution block: seal, university, department. Fixed position,
        # fixed order -- it is the same on every deck this system makes.
        logo = _first(section, ".//img[contains(@class,'org-logo')]")
        text_x = g.pad_x
        if logo is not None and logo.get("src"):
            path = (w.dir / logo.get("src")).resolve()
            if path.is_file():
                w._place_picture(slide, path, g.pad_x, g.pad_y, 76, 76,
                                 logo.get("alt") or "")
                text_x = g.pad_x + 76 + t.sp["s5"]
            else:
                w.warn(f"slide {index}: missing logo {logo.get('src')}")
        org = _first(section, ".//*[contains(@class,'org-name')]")
        dept = _first(section, ".//*[contains(@class,'org-dept')]")
        if org is not None:
            box = _text_box(slide, text_x, g.pad_y, g.body_w - (text_x - g.pad_x),
                            76, "institution")
            tf = box.text_frame
            tf.word_wrap = True
            _run(tf.paragraphs[0], norm(org.text_content()), t, t.fs["sub"],
                 "ink", bold=True)
            if dept is not None:
                _run(tf.add_paragraph(), norm(dept.text_content()), t,
                     t.fs["sm"], "ink_muted")

        _fill_ph(w, slide, 13, eyebrow, Style(t.fs["xs"], bold=True, color="accent"),
                 index, upper=True)
        _fill_ph(w, slide, 0, heading, Style(t.fs["display"], bold=True), index)
        lede = _first(section, ".//*[contains(concat(' ',@class,' '),' lede ')]")
        _fill_ph(w, slide, 1, lede, Style(t.fs["sub"], color="ink_muted", serif=True), index)

        # The byline block. A deck on this template supplies <dl class="meta">
        # rows; one written before the template existed supplies loose <p>
        # instead. Both are read, because an old dated folder must still
        # export -- it is the record of what was presented on that date.
        st = Style(t.fs["sm"], color="ink_muted")
        paras = []
        for row in section.xpath(".//dl[contains(@class,'meta')]/div"):
            dt, dd = row.find("dt"), row.find("dd")
            if dt is None or dd is None:
                continue
            paras.append(Para([Seg(f"{norm(dt.text_content())}: ", st),
                               Seg(norm(dd.text_content()),
                                   replace(st, bold=True, color="ink"))],
                              bullet=False, size=st.size))
        if not paras:
            for e in kids:
                if e.tag == "p" and e not in (eyebrow, heading, lede):
                    paras.append(Para(inline.segs(e, st), bullet=False, size=st.size))
        ph = _ph(slide, 14)
        if ph is not None:
            if paras:
                w.write_paras(ph.text_frame, paras)
                w.stamp(ph, w.key(index), paras)
            else:
                _drop_body_placeholders(slide)
        _notes(slide, notes_el)
        return

    # ---- section divider ---------------------------------------------
    if "slide--section" in cls:
        slide = prs.slides.add_slide(prs.slide_layouts[LAYOUT["section"]])
        num = _first(section, ".//*[contains(@class,'section-no')]")
        if num is not None:
            box = _text_box(slide, g.pad_x, g.pad_y, g.body_w, t.fs["display"] * 1.2,
                            "section number")
            _run(box.text_frame.paragraphs[0],
                 norm(num.text_content()), t, t.fs["display"], "accent", bold=True)
        _fill_ph(w, slide, 13, eyebrow, Style(t.fs["xs"], bold=True, color="accent"),
                 index, upper=True)
        _fill_ph(w, slide, 0, heading, Style(t.fs["display"], bold=True), index)
        lede = _first(section, ".//*[contains(concat(' ',@class,' '),' lede ')]")
        if lede is not None:
            st = Style(t.fs["sub"], color="ink_muted")
            box = _text_box(slide, g.pad_x, g.h - g.pad_y - 90, g.body_w * 0.7,
                            80, "section lede")
            box.text_frame.word_wrap = True
            box.text_frame.vertical_anchor = MSO_ANCHOR.TOP
            w.write_paras(box.text_frame,
                          [Para(inline.segs(lede, st), bullet=False, size=st.size)])
        # A closing slide is a section divider with no list of its own.
        # Its heading goes to the top, eyebrow above it, so the list below
        # never runs under a title the layout centres on the slide.
        closing = section.xpath(".//ol[contains(@class,'bullets')]")
        if closing:
            for idx, top, height in ((13, g.pad_y, t.fs["xs"] * 2),
                                     (0, g.pad_y + 34, t.fs["display"] * 1.3)):
                ph = _ph(slide, idx)
                if ph is not None:
                    ph.left, ph.top = Emu(px(g.pad_x)), Emu(px(top))
                    ph.width, ph.height = Emu(px(g.body_w)), Emu(px(height))
        for ol in closing:
            st = Style(t.fs["sub"])
            paras = [Para(inline.segs(li, st), bullet=True, size=st.size)
                     for li in ol.findall("li")]
            box = _text_box(slide, g.pad_x, g.pad_y + 140, g.body_w * 0.82,
                            g.h - g.pad_y * 2 - 160, "closing list")
            box.text_frame.word_wrap = True
            box.text_frame.vertical_anchor = MSO_ANCHOR.TOP
            w.write_paras(box.text_frame, paras)
        _chrome(slide, prs.slide_layouts[LAYOUT["section"]], section)
        _notes(slide, notes_el)
        return

    # Content slides sit below the navigation rail.
    g = g.railed()
    reader = Reader(t, g, w.dir)

    # ---- full-bleed figure -------------------------------------------
    if "slide--full" in cls:
        slide = prs.slides.add_slide(prs.slide_layouts[LAYOUT["full"]])
        img = section.find(".//img")
        if img is not None:
            src = img.get("src")
            path = (w.dir / src).resolve() if src else None
            if path and path.is_file():
                w._place_picture(slide, path, 0, 0, g.w, g.h, img.get("alt") or "")
            else:
                w.warn(f"slide {index}: missing image {src}")
        _notes(slide, notes_el)
        return

    # ---- claim slides -------------------------------------------------
    body = next((e for e in kids
                 if "body" in set((e.get("class") or "").split())), None)
    ratio, columns = "1", None
    if body is not None:
        bcls = set((body.get("class") or "").split())
        if "cols" in bcls:
            for r in ("3-2", "2-3", "3", "2"):
                if f"cols--{r}" in bcls:
                    ratio = r
                    break
            columns = [c for c in body
                       if isinstance(c.tag, str) and c.tag is not LH.etree.Comment]
    layout_key = {"1": "claim", "2": "2", "3": "3", "3-2": "3-2", "2-3": "2-3"}[ratio]
    layout = prs.slide_layouts[LAYOUT[layout_key]]
    slide = prs.slides.add_slide(layout)

    # Title goes in the real placeholder: this is what PowerPoint's Outline
    # view lists and what a reorder in the slide sorter keeps attached.
    title_text = norm(heading.text_content()) if heading is not None else ""
    n_lines = wrapped_lines([(title_text, t.fs["title"], True)], g.body_w) if title_text else 1
    title_h = n_lines * t.fs["title"] * t.leading["tight"] + t.sp["s3"]
    rule_y = g.title_y + title_h
    body_y = rule_y + g.rule_h + t.sp["s5"]
    body_h = g.foot_y - body_y - t.sp["s4"]

    if heading is not None:
        _fill_ph(w, slide, 0, heading, Style(t.fs["title"], bold=True), index)
        ph = _ph(slide, 0)
        if ph is not None:
            ph.left, ph.top = Emu(px(g.pad_x)), Emu(px(g.title_y))
            ph.width, ph.height = Emu(px(g.body_w)), Emu(px(title_h))
        title_px = min(text_w(title_text, t.fs["title"], True), g.body_w)
        rule = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Emu(px(g.pad_x)), Emu(px(rule_y)),
            Emu(px(max(title_px, 120))), Emu(px(g.rule_h)))
        rule.name = "title rule"
        w.fill(rule, "accent")
        rule.line.fill.background()
        rule.shadow.inherit = False

    # Resolve the content columns. A column is passed to the reader as an
    # element, not as a child list: a column can be a <figure> as easily as
    # a <div class="stack">, and only the reader knows which is which.
    if columns is not None:
        boxes = g.columns(ratio)
        if len(columns) != len(boxes):
            ratio = "1" if len(columns) == 1 else str(min(len(columns), 3))
            boxes = g.columns(ratio)
        column_els = [[c] for c in columns[:len(boxes)]]
    else:
        boxes = g.columns("1")
        column_els = [[body] if body is not None
                      else [e for e in kids if e not in (heading, eyebrow)]]

    _drop_body_placeholders(slide)
    over = 0.0
    for els, (cx, cw) in zip(column_els, boxes):
        blocks: list[Block] = []
        for el in els:
            blocks.extend(reader.block(el, cw))
        over = max(over, w.emit(slide, index, blocks, cx, body_y, cw, body_h))

    if over > 1:
        w.warn(f"slide {index}: content overflows the safe area by ~{over:.0f}px "
               f"— PowerPoint will shrink it; consider cutting a bullet.")
    _chrome(slide, layout, section, t, g)
    _notes(slide, notes_el)


def _ph(slide, idx: int):
    for ph in slide.placeholders:
        if ph.placeholder_format.idx == idx:
            return ph
    return None


def _fill_ph(w: Writer, slide, idx: int, el, style: Style, si: int, upper=False):
    ph = _ph(slide, idx)
    if ph is None:
        return
    if el is None:
        ph._element.getparent().remove(ph._element)
        return
    segs = Inline(w.t).segs(el, style)
    if upper:
        for s in segs:
            s.text = s.text.upper()
    p = Para(segs, bullet=False, size=style.size,
             leading=w.t.leading["tight"] if style.size >= w.t.fs["head"] else None)
    tf = ph.text_frame
    tf.word_wrap = True
    w.write_paras(tf, [p])
    w.stamp(ph, w.key(si), [p])


def _drop_body_placeholders(slide):
    for ph in list(slide.placeholders):
        if ph.placeholder_format.idx in (1, 2, 3) and not ph.text_frame.text.strip():
            ph._element.getparent().remove(ph._element)


def _text_box(slide, x, y, w, h, name: str):
    """A bare text box for chrome. Deliberately not stamped.

    --pull-text walks stamped shapes only, so an unstamped shape is chrome:
    the exporter owns it, the user's edits to it are not read back, and it
    is rebuilt on every export. The footer and slide number already work
    this way; the rail joins them.
    """
    box = slide.shapes.add_textbox(Emu(px(x)), Emu(px(y)), Emu(px(w)), Emu(px(h)))
    box.name = name
    # tagged, so --pull-text knows it is chrome and not a box the user added
    box._element.xpath(".//p:cNvPr")[0].set("descr", CHROME)
    tf = box.text_frame
    tf.word_wrap = False
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    return box


def _run(para, text: str, t, size: float, color: str,
         bold: bool = False, caps: bool = False, spacing: float | None = None):
    r = para.add_run()
    r.text = text.upper() if caps else text
    f = r.font
    f.size = Pt(size * 0.75)
    f.bold = bold
    f.name = t.pptx["font_sans"]
    f.color.rgb = RGBColor.from_string(t.hex(color))
    if spacing:
        r.font._rPr.set("spc", str(int(spacing * size * 100 * 0.75)))
    return r


def _rail(slide, section, t, g) -> None:
    """Draw the section rail and breadcrumb, from the deck's contents slide.

    The HTML lane builds this at run time from the same source; drawing it
    here keeps the editable copy telling the audience the same thing about
    where they are.
    """
    sec = (section.get("data-sec") or "").strip()
    sub = (section.get("data-sub") or "").strip()
    if not sec or not RAIL["sections"]:
        return

    pad, top = g.pad_x, t.sp["s2"]
    rail_h = g.rail_h
    line_h = t.fs["nav"] * 1.5

    # row 1 — the section tabs
    tabs = _text_box(slide, pad, top, t.slide_w - 2 * pad, line_h, "rail sections")
    p = tabs.text_frame.paragraphs[0]
    for i, s in enumerate(RAIL["sections"]):
        current = s["n"] == sec
        color = "accent" if current else "ink_faint"
        if i:
            _run(p, "    ", t, t.fs["nav"], "rule")
        _run(p, f"{s['n']}  ", t, t.fs["nav"], color, bold=current, caps=True,
             spacing=0.08)
        _run(p, s["short"], t, t.fs["nav"], color, bold=current, caps=True,
             spacing=0.08)

    # row 2 — where inside the section
    here = next((s for s in RAIL["sections"] if s["n"] == sec), None)
    crumb = _text_box(slide, pad, top + line_h + 2,
                      t.slide_w - 2 * pad, line_h, "rail breadcrumb")
    q = crumb.text_frame.paragraphs[0]
    if here:
        _run(q, here["title"], t, t.fs["nav"], "ink_muted")
    if sub:
        _run(q, "  ›  ", t, t.fs["nav"], "ink_faint")
        _run(q, sub, t, t.fs["nav"], "ink", bold=True)
        subs = RAIL["subs"].get(sec, [])
        if len(subs) > 1 and sub in subs:
            _run(q, f"      {subs.index(sub) + 1} / {len(subs)}",
                 t, t.fs["nav"], "ink_faint")

    # the hairline the rail sits on
    hr = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Emu(px(0)), Emu(px(rail_h)),
        Emu(px(t.slide_w)), Emu(px(t.shape["hairline"])))
    hr.name = "rail rule"
    hr.fill.solid()
    hr.fill.fore_color.rgb = RGBColor.from_string(t.hex("rule"))
    hr.line.fill.background()
    hr.shadow.inherit = False


def _chrome(slide, layout, section, t=None, g=None) -> None:
    """Clone the layout's footer + slide-number placeholders onto the slide."""
    if t is not None and g is not None:
        _rail(slide, section, t, g)
    foot = (section.get("data-foot") or "").strip()
    want_num = bool((section.get("data-n") or "").strip())
    spTree = slide.shapes._spTree
    for lph in layout.placeholders:
        idx = lph.placeholder_format.idx
        if idx == 11 and foot:
            el = copy.deepcopy(lph._element)
            spTree.append(el)
            sp = slide.shapes[-1]
            tf = sp.text_frame
            tf.clear()
            tf.paragraphs[0].text = foot.upper()
            sp.name = "footer"
        elif idx == 12 and want_num:
            spTree.append(copy.deepcopy(lph._element))
            slide.shapes[-1].name = "slide number"


def _notes(slide, notes_el) -> None:
    if notes_el is None:
        return
    text = "\n".join(norm(p.text_content()) for p in notes_el.iter()
                     if p.tag in ("p",)) or norm(notes_el.text_content())
    slide.notes_slide.notes_text_frame.text = text.strip()


# ====================================================================== #
#  Export
# ====================================================================== #


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# The section rail, derived once per export from the deck's contents slide.
# Module-level rather than threaded through build_slide: it is deck-wide,
# constant for the whole export, and read in exactly one place.
RAIL: dict = {"sections": [], "subs": {}}


def collect_rail(doc) -> dict:
    """Read the section list off the contents slide, the way the deck does.

    deck.html declares the sections once, in <ol id="toc">, and every slide
    names only its data-sec and data-sub. Both lanes derive the rail from
    that one list, so they cannot disagree about what section 3 is called.
    """
    sections = []
    for li in doc.xpath("//ol[@id='toc']/li"):
        hit = li.xpath(".//*[contains(@class,'toc-t')]")
        title = norm(hit[0].text_content()) if hit else ""
        sections.append({
            "n": (li.get("data-sec") or "").strip(),
            "title": title,
            "short": li.get("data-short") or re.sub(r"^The\s+", "", title, flags=re.I),
        })

    subs: dict[str, list[str]] = {}
    for s in doc.xpath("//section[contains(@class,'slide')]"):
        sec, sub = s.get("data-sec"), s.get("data-sub")
        if not sec or not sub:
            continue
        subs.setdefault(sec, [])
        if sub not in subs[sec]:
            subs[sec].append(sub)
    return {"sections": sections, "subs": subs}


def stamp_chrome(doc, sections) -> None:
    """Fill in data-n and data-foot, exactly as the deck script does.

    Those attributes are not authored: the browser writes them on load from
    the deck's own data-foot, so a slide can be inserted without renumbering
    anything by hand. The exporter has to do the same or the .pptx comes out
    with no page numbers and no running footer.
    """
    deck = doc.xpath("//*[contains(@class,'deck')]")
    foot = (deck[0].get("data-foot") or "").strip() if deck else ""
    for i, s in enumerate(sections, start=1):
        if "slide--title" in set((s.get("class") or "").split()):
            continue
        s.set("data-n", str(i))
        if not (s.get("data-foot") or "").strip():
            s.set("data-foot", foot)


def _html5_entities(raw: bytes) -> bytes:
    """Turn HTML5-only named entities (&ell;, &varepsilon;...) into numbers.

    libxml2's HTML parser knows the HTML 4 set only, so &ell; used to reach
    the .pptx as the literal text "&ell;". A browser knows them all; the
    exporter has to read the page the way the browser does.
    """
    import html.entities as H

    def fix(m):
        name = m.group(1)
        if name in H.name2codepoint:           # HTML 4: libxml2 has it
            return m.group(0)
        ch = H.html5.get(name + ";")
        return "".join(f"&#{ord(c)};" for c in ch) if ch else m.group(0)

    text = raw.decode("utf-8")
    return re.sub(r"&([A-Za-z][A-Za-z0-9]*);", fix, text).encode("utf-8")


def parse_deck(html_path: Path):
    doc = LH.fromstring(_html5_entities(html_path.read_bytes()))
    sections = doc.xpath("//section[contains(@class,'slide')]")
    pairs = []
    for s in sections:
        nxt = s.getnext()
        notes = nxt if (nxt is not None and isinstance(nxt.tag, str)
                        and "notes" in set((nxt.get("class") or "").split())) else None
        pairs.append((s, notes))
    return doc, pairs


def export(deck: Path, force=False, quiet=False) -> int:
    src = deck / "deck.html"
    out = deck / "deck.pptx"
    side = deck / "deck.pptx.json"
    if not src.is_file():
        sys.exit(f"error: {src} not found")
    if not THEME_PPTX.is_file():
        sys.exit("error: _design-system/thesis-theme.pptx missing — "
                 "run: python _tools/build_tokens.py")

    if out.is_file() and side.is_file() and not force:
        prev = json.loads(side.read_text(encoding="utf-8"))
        if prev.get("pptx_sha256") and prev["pptx_sha256"] != sha(out):
            print(f"\n  ! {out.name} has been edited since it was generated.")
            print("    Overwriting would discard those edits.\n")
            print("    pull your PowerPoint wording into deck.html:")
            print(f"      python _tools/to_pptx.py {deck.name} --pull-text")
            print("    or discard the PowerPoint edits:")
            print(f"      python _tools/to_pptx.py {deck.name} --force")
            return 2

    t = load_tokens()
    g = Grid(t)
    warnings: list[str] = []
    prs = Presentation(str(THEME_PPTX))
    w = Writer(prs, t, g, deck, warnings.append)

    doc, pairs = parse_deck(src)
    RAIL.update(collect_rail(doc))
    stamp_chrome(doc, [sec for sec, _ in pairs])
    order = []
    for i, (section, notes) in enumerate(pairs, start=1):
        build_slide(prs, t, g, w, section, i, notes)
        order.append(tree_path(section))

    prs.save(str(out))
    side.write_text(json.dumps({
        "generator": "to_pptx.py",
        "built": datetime.now().isoformat(timespec="seconds"),
        "source": src.name,
        "source_sha256": sha(src),
        "pptx_sha256": sha(out),
        "slides": order,
        "shapes": w.map,
        "equations": w.equations,
    }, indent=1, ensure_ascii=False), encoding="utf-8")

    if not quiet:
        mb = out.stat().st_size / 1_048_576
        print(f"  slides           {len(pairs)}")
        print(f"  equations        {len(w.equations)} native (editable in PowerPoint)")
        try:
            shown = out.relative_to(ROOT)
        except ValueError:
            shown = out
        print(f"  output           {shown}  ({mb:.2f} MB)")
        if warnings:
            print(f"\n  {len(warnings)} warning(s):")
            for m in warnings:
                print(f"    - {m}")
        print("\n  edit it in PowerPoint. When you are done:")
        print(f"    python _tools/to_pptx.py {deck.name} --pull-text")
    return 0


# ====================================================================== #
#  Pull back
# ====================================================================== #


def _apply_segment_edit(segs: list[dict], nodes, new: str) -> bool:
    """Push a changed paragraph back into the one source slot that moved.

    Returns False when the edit straddles two pieces of inline markup --
    there is no honest way to split it, so we report instead of guessing.
    """
    old = "".join(s["text"] for s in segs)
    if old == new:
        return True
    if len(segs) == 1:
        _write_slot(nodes, segs[0], new)
        return True
    sm = difflib.SequenceMatcher(None, old, new, autojunk=False)
    lo, hi = None, None
    for tag, i1, i2, _j1, _j2 in sm.get_opcodes():
        if tag != "equal":
            lo = i1 if lo is None else min(lo, i1)
            hi = i2 if hi is None else max(hi, i2)
    if lo is None:
        return True
    # which segments does [lo, hi) touch?
    pos, hit = 0, []
    for k, s in enumerate(segs):
        a, b = pos, pos + len(s["text"])
        if not (b <= lo or a >= hi):
            hit.append(k)
        pos = b
    if len(hit) != 1:
        return False
    k = hit[0]
    a = sum(len(s["text"]) for s in segs[:k])
    b = a + len(segs[k]["text"])
    delta = len(new) - len(old)
    _write_slot(nodes, segs[k], new[a:b + delta])
    return True


def _write_slot(nodes: dict, seg: dict, text: str) -> None:
    el = nodes.get(seg["path"])
    if el is None:
        return
    if seg["field"] == "text":
        el.text = text
    else:
        el.tail = text


def pull(deck: Path) -> int:
    src = deck / "deck.html"
    out = deck / "deck.pptx"
    side = deck / "deck.pptx.json"
    for p in (src, out, side):
        if not p.is_file():
            sys.exit(f"error: {p.name} not found — export first: "
                     f"python _tools/to_pptx.py {deck.name}")

    meta = json.loads(side.read_text(encoding="utf-8"))
    if meta.get("source_sha256") != sha(src):
        print("  ! deck.html has also changed since the export.")
        print("    Pulling now would apply PowerPoint text onto newer HTML.")
        print("    Re-export first (--force) or revert deck.html.")
        return 2

    doc, pairs = parse_deck(src)
    nodes = {tree_path(el): el for el in doc.iter() if isinstance(el.tag, str)}
    shapes_map = meta["shapes"]

    prs = Presentation(str(out))
    seen: list[str] = []
    applied, skipped, unknown = 0, [], 0

    for si, slide in enumerate(prs.slides, start=1):
        for shape in slide.shapes:
            cNvPr = shape._element.xpath(".//p:cNvPr")
            if not cNvPr:
                continue
            descr = cNvPr[0].get("descr") or ""
            if descr == CHROME:
                continue
            if not descr.startswith("ts:"):
                # Footer and slide-number placeholders are deck chrome, not
                # something the user typed; don't report them as new content.
                chrome_idx = (shape.is_placeholder
                              and shape.placeholder_format.idx in (10, 11, 12))
                if (not chrome_idx and shape.has_text_frame
                        and shape.text_frame.text.strip()):
                    unknown += 1
                continue
            key = descr[3:]
            seen.append(key)
            rec = shapes_map.get(key)
            if rec is None:
                continue
            paras = _shape_paragraphs(shape)
            for pi, segs in enumerate(rec):
                if not segs or pi >= len(paras):
                    continue
                new = norm(paras[pi])
                old = "".join(s["text"] for s in segs)
                if new == old:
                    continue
                if _apply_segment_edit(segs, nodes, new):
                    applied += 1
                else:
                    skipped.append((si, old, new))

    eq_edits, eq_new = _equation_report(prs, meta.get("equations", {}))

    # --- structure: reorder / deletion --------------------------------
    exported = meta.get("slides", [])
    order_keys = [k.split(".")[0] for k in seen]
    present, order = set(), []
    for k in order_keys:
        if k not in present:
            present.add(k)
            order.append(k)
    idx_of = {f"s{i:02d}": i - 1 for i in range(1, len(exported) + 1)}
    new_order = [idx_of[k] for k in order if k in idx_of]
    changed_structure = new_order != list(range(len(exported)))

    if changed_structure:
        sections = [s for s, _ in pairs]
        blocks = []
        for sec in sections:
            grp = [sec]
            # the "==== n ====" banner belongs to the slide below it
            prev = sec.getprevious()
            if prev is not None and _is_banner(prev):
                grp.insert(0, prev)
            nxt = sec.getnext()
            if nxt is not None and isinstance(nxt.tag, str) and \
                    "notes" in set((nxt.get("class") or "").split()):
                grp.append(nxt)
            blocks.append(grp)
        parent = sections[0].getparent()
        for grp in blocks:
            for el in grp:
                parent.remove(el)
        for i in new_order:
            for el in blocks[i]:
                parent.append(el)
        _renumber([blocks[i] for i in new_order])
        dropped = len(exported) - len(new_order)
        print(f"  structure        reordered to match the .pptx"
              + (f", {dropped} slide(s) removed" if dropped else ""))

    src.write_bytes(LH.tostring(doc, encoding="utf-8", doctype="<!doctype html>"))

    print(f"  text edits       {applied} applied")
    if skipped:
        print(f"\n  {len(skipped)} edit(s) could not be attributed to one piece of "
              f"markup — apply these by hand in deck.html:")
        for si, old, new in skipped[:12]:
            print(f"    slide {si}:")
            print(f"      was: {old[:100]}")
            print(f"      now: {new[:100]}")
    if unknown:
        print(f"\n  {unknown} text shape(s) you added in PowerPoint have no source "
              f"in deck.html and stay .pptx-only.")
    if eq_edits:
        print(f"\n  {len(eq_edits)} equation(s) were changed in PowerPoint. An edited "
              f"equation cannot be read back into LaTeX, and the re-export below "
              f"rebuilds it from its .tex -- carry the change into the source first:")
        for si, source, state in eq_edits:
            print(f"    slide {si}: {source}  ({state})")
        print("    then re-render it:  python <deck>/render_math.py, "
              "or _tools/tex2svg.py for one equation")
    if eq_new:
        print(f"\n  {eq_new} equation(s) you added in PowerPoint have no LaTeX source "
              f"and stay .pptx-only.")
    print("\n  re-exporting so both files agree...")
    return export(deck, force=True, quiet=False)


def _equation_report(prs, exported: dict) -> tuple[list, int]:
    """Which native equations changed since the export, judged by their text.

    python-pptx does not list shapes wrapped in mc:AlternateContent, which
    is how PowerPoint stores an equation, so they are found in the XML. The
    fingerprint is the equation's characters in order: moving or resizing
    one is not an edit, changing a symbol is.
    """
    # python-pptx's own .xpath() takes no namespace map: compile with lxml
    ns = {"mc": URI_MC, "p": URI_P, "a14": URI_A14}
    choices = LH.etree.XPath("./mc:AlternateContent/mc:Choice/p:sp", namespaces=ns)
    has_math = LH.etree.XPath(".//a14:m", namespaces=ns)
    descr_of = LH.etree.XPath("./p:nvSpPr/p:cNvPr/@descr", namespaces=ns)
    m_t = "{http://schemas.openxmlformats.org/officeDocument/2006/math}t"
    seen, edits, new = set(), [], 0
    for si, slide in enumerate(prs.slides, start=1):
        for sp in choices(slide.shapes._spTree):
            if not has_math(sp):
                continue
            descr = (descr_of(sp) or [""])[0]
            if not descr.startswith("ts:eq:"):
                new += 1
                continue
            key = descr[len("ts:eq:"):]
            seen.add(key)
            rec = exported.get(key)
            text = "".join(t.text or "" for t in sp.iter(m_t))
            if rec is not None and text != rec["text"]:
                edits.append((si, rec["source"], "edited"))
    for key, rec in exported.items():
        if key not in seen:
            edits.append((int(key[1:3]), rec["source"], "deleted"))
    return edits, new


_BANNER = re.compile(r"^\s*=+\s*(\d+)\s*$")


def _is_banner(node) -> bool:
    return (not isinstance(node.tag, str)
            and node.text is not None
            and _BANNER.match(node.text) is not None)


def _renumber(groups: list[list]) -> None:
    """Slide numbers are positional, so deleting a slide renumbers the rest.

    data-n is only rewritten where it was already set -- a title slide and a
    section divider deliberately carry an empty one.
    """
    for i, grp in enumerate(groups, start=1):
        for el in grp:
            if _is_banner(el):
                el.text = " " + "=" * 60 + f" {i} "
            elif isinstance(el.tag, str) and el.tag == "section":
                if (el.get("data-n") or "").strip():
                    el.set("data-n", str(i))


def _shape_paragraphs(shape) -> list[str]:
    if shape.has_text_frame:
        return [p.text for p in shape.text_frame.paragraphs]
    if shape.has_table:
        out = []
        for row in shape.table.rows:
            for cell in row.cells:
                out.extend(p.text for p in cell.text_frame.paragraphs)
        return out
    return []


# ====================================================================== #


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("deck", help="deck folder name")
    ap.add_argument("--pull-text", action="store_true",
                    help="read PowerPoint wording, order and deletions back into deck.html")
    ap.add_argument("--force", action="store_true",
                    help="overwrite deck.pptx even if you have edited it")
    args = ap.parse_args()

    deck = Path(args.deck)
    if not deck.is_dir():
        deck = ROOT / args.deck
    if not deck.is_dir():
        sys.exit(f"error: {deck} is not a deck folder")
    return pull(deck) if args.pull_text else export(deck, force=args.force)


if __name__ == "__main__":
    raise SystemExit(main())
