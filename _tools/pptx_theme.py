"""Generate the PowerPoint theme from tokens.json — the fourth consumer.

    tokens.json
        |-- deck.css                       -> HTML decks
        |-- beamercolorthemethesis.sty     -> Beamer decks
        |-- thesis_slides.mplstyle         -> matplotlib figures
        `-- thesis-theme.pptx              -> PowerPoint decks   (this file)

Called by _tools/build_tokens.py. Do not run it directly; run:

    python _tools/build_tokens.py

What it produces is a *template*, not a deck: a .pptx holding one slide
master, a generated colour scheme, a generated font scheme and nine named
layouts that mirror the HTML lane's slide variants. _tools/to_pptx.py
starts every deck from it.

Why a theme and not just coloured shapes
----------------------------------------
The point of this lane is that YOU edit the .pptx afterwards. A theme is
what makes those edits stay on-brand: the thesis palette is what the colour
picker offers, "Segoe UI" is what the font box already says, and a new text
box inherits ink rather than PowerPoint's default black. Shapes carrying
literal RGB would look identical and behave like a photograph of a deck.

Token colours are mapped onto PowerPoint's own theme slots (tokens.json ->
pptx.theme_map), so `accent1` in any PowerPoint UI *is* --c-accent.

Geometry note
-------------
The HTML slide is 1280x720 CSS px. A 16:9 PowerPoint slide is 13.333 x 7.5
inches. At 96 dpi those are the same rectangle, so 1 px == 9525 EMU exactly
and every spacing token transfers without rounding. Font sizes divide by
the same constant: 1 px == 0.75 pt.
"""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

from lxml import etree

ROOT = Path(__file__).resolve().parent.parent
DS = ROOT / "_design-system"
TOKENS = DS / "tokens.json"
THEME_PPTX = DS / "thesis-theme.pptx"

NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}
A = NS["a"]
P = NS["p"]

EMU_PX = 9525          # 1 CSS px at 96 dpi
PT_PX = 0.75           # 1 CSS px in points


# ------------------------------------------------------------------ units


def px(v) -> int:
    """CSS px -> EMU."""
    return int(round(float(v) * EMU_PX))


def pxv(token: str) -> float:
    """'24px' -> 24.0"""
    return float(str(token).replace("px", "").strip())


def pt100(v_px) -> int:
    """CSS px -> OOXML sz (hundredths of a point)."""
    return int(round(float(v_px) * PT_PX * 100))


def spc(em: float, size_px: float) -> int:
    """CSS letter-spacing in em -> OOXML spc (hundredths of a point)."""
    return int(round(em * size_px * PT_PX * 100))


# ----------------------------------------------------------------- tokens


class Tokens:
    """tokens.json, resolved for the PowerPoint lane."""

    def __init__(self, t: dict):
        self.raw = t
        self.color = {
            k: (v["value"] if isinstance(v, dict) else v)
            for k, v in t["color"].items()
            if not k.startswith("$")
        }
        self.pptx = t["pptx"]
        self.fs = {k: pxv(v) for k, v in t["type"]["scale"].items()}
        self.sp = {
            k: pxv(v)
            for k, v in t["space"].items()
            if not k.startswith("$") and k != "unit"
        }
        self.shape = {k: pxv(v) for k, v in t["shape"].items()}
        self.weight = t["type"]["weight"]
        self.leading = t["type"]["leading"]
        self.tracking = {
            k: float(str(v).replace("em", "")) for k, v in t["type"]["tracking"].items()
        }
        self.slide_w = float(t["slide"]["width"])
        self.slide_h = float(t["slide"]["height"])
        self.chart = t["chart"]

        # theme-slot -> hex, for shapes that should follow a theme recolour
        self.slot = {
            slot: self.color[tok] for slot, tok in self.pptx["theme_map"].items()
        }
        self.slot_of = {tok: slot for slot, tok in self.pptx["theme_map"].items()}

    def hex(self, name: str) -> str:
        return self.color[name].lstrip("#").upper()

    def scheme(self, name: str) -> str | None:
        """Theme slot for a colour token, or None if it has no slot."""
        return self.slot_of.get(name)

    # --- derived geometry, shared with to_pptx.py ----------------------
    @property
    def pad_x(self) -> float:
        return self.sp["slide_pad_x"]

    @property
    def pad_y(self) -> float:
        return self.sp["slide_pad_y"]

    @property
    def content_w(self) -> float:
        return self.slide_w - 2 * self.pad_x


def load_tokens() -> Tokens:
    import build_tokens
    return Tokens(build_tokens.load())


# --------------------------------------------------------------- geometry
#
# One place where the slide grid lives. to_pptx.py imports these so the
# exported shapes land on the same lines the layouts draw.


class Grid:
    def __init__(self, t: Tokens, top_offset: float = 0.0):
        self.t = t
        self.top_offset = top_offset
        self.rail_h = t.sp.get("rail_h", 0.0)
        self.pad_x = t.pad_x
        self.pad_y = t.pad_y
        self.w = t.slide_w
        self.h = t.slide_h

        # h2: fs-title, lh-tight, then sp-s3 padding above its accent rule.
        # top_offset is the navigation rail: deck.css pushes a slide that
        # carries one down by rail_h + s5, and this has to agree with it or
        # the two lanes stop being the same deck.
        self.title_y = self.pad_y + top_offset
        self.title_h = t.fs["title"] * t.leading["tight"] + t.sp["s3"]
        self.rule_y = self.title_y + self.title_h
        self.rule_h = t.shape["rule_accent"]

        # body starts sp-s5 below the rule (h2 margin-bottom)
        self.body_y = self.rule_y + self.rule_h + t.sp["s5"]
        self.foot_y = self.h - self.pad_y / 2 - t.fs["xs"] * 1.4
        self.body_h = self.foot_y - self.body_y - t.sp["s4"]
        self.body_x = self.pad_x
        self.body_w = t.content_w

        self.gap = t.sp["s6"]

    def railed(self) -> "Grid":
        """The same grid, pushed below a navigation rail."""
        return Grid(self.t, self.rail_h + self.t.sp["s5"])

    def columns(self, ratio: str) -> list[tuple[float, float]]:
        """'2', '3', '3-2', '2-3' -> [(x, width), ...] matching .cols--*."""
        parts = {
            "1": [1],
            "2": [1, 1],
            "3": [1, 1, 1],
            "3-2": [3, 2],
            "2-3": [2, 3],
        }[ratio]
        n = len(parts)
        avail = self.body_w - self.gap * (n - 1)
        total = sum(parts)
        out, x = [], self.body_x
        for i, share in enumerate(parts):
            cw = avail * share / total
            out.append((x, cw))
            x += cw + self.gap
        return out


# -------------------------------------------------------------- theme XML


def clr_scheme(t: Tokens) -> str:
    order = [
        "dk1", "lt1", "dk2", "lt2",
        "accent1", "accent2", "accent3", "accent4", "accent5", "accent6",
        "hlink", "folHlink",
    ]
    rows = []
    for slot in order:
        tok = t.pptx["theme_map"][slot]
        hexv = t.hex(tok)
        # dk1/lt1 must be wrapped in sysClr or srgbClr; srgbClr is legal and
        # avoids inheriting a system colour that is not ours.
        rows.append(f'<a:{slot}><a:srgbClr val="{hexv}"/></a:{slot}>')
    return (
        f'<a:clrScheme xmlns:a="{A}" name="Thesis">' + "".join(rows) + "</a:clrScheme>"
    )


def font_scheme(t: Tokens) -> str:
    sans = t.pptx["font_sans"]
    serif = t.pptx["font_serif"]
    # major = headings, minor = body. Both sans: the serif is reserved for
    # the title-slide lede and pull quotes, applied per-run at export.
    def block(tag: str, latin: str) -> str:
        return (
            f"<a:{tag}>"
            f'<a:latin typeface="{latin}"/>'
            '<a:ea typeface=""/><a:cs typeface=""/>'
            f"</a:{tag}>"
        )

    return (
        f'<a:fontScheme xmlns:a="{A}" name="Thesis">'
        + block("majorFont", sans)
        + block("minorFont", sans)
        + "</a:fontScheme>"
    )


# ------------------------------------------------------------- layout XML


def _txbody(paras: str, anchor: str = "t", wrap: str = "square",
            ins: tuple[int, int, int, int] = (0, 0, 0, 0),
            lst_style: str = "") -> str:
    l, tp, r, b = ins
    return (
        "<p:txBody>"
        f'<a:bodyPr wrap="{wrap}" lIns="{l}" tIns="{tp}" rIns="{r}" bIns="{b}" '
        f'anchor="{anchor}"><a:normAutofit/></a:bodyPr>'
        f"<a:lstStyle>{lst_style}</a:lstStyle>"
        f"{paras}"
        "</p:txBody>"
    )


def _prompt(text: str) -> str:
    return f'<a:p><a:r><a:rPr lang="en-US" dirty="0"/><a:t>{text}</a:t></a:r></a:p>'


def _sp(shape_id: int, name: str, ph: str, x, y, w, h, txbody: str) -> str:
    return (
        "<p:sp>"
        "<p:nvSpPr>"
        f'<p:cNvPr id="{shape_id}" name="{name}"/>'
        '<p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
        f"<p:nvPr>{ph}</p:nvPr>"
        "</p:nvSpPr>"
        "<p:spPr>"
        f'<a:xfrm><a:off x="{px(x)}" y="{px(y)}"/>'
        f'<a:ext cx="{px(w)}" cy="{px(h)}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        "</p:spPr>"
        f"{txbody}"
        "</p:sp>"
    )


def body_lst_style(t: Tokens) -> str:
    """Default bullet formatting for a body placeholder — mirrors .bullets."""
    ink = t.scheme("ink")
    muted = t.scheme("ink_muted")
    accent = t.scheme("accent")
    mar = px(t.sp["s5"])
    return (
        # level 1: the bullet
        f'<a:lvl1pPr marL="{mar}" indent="-{mar}" algn="l">'
        f'<a:lnSpc><a:spcPct val="{int(t.leading["normal"] * 100000)}"/></a:lnSpc>'
        f'<a:spcBef><a:spcPts val="{int(t.sp["s4"] * PT_PX * 100)}"/></a:spcBef>'
        f'<a:buClr><a:schemeClr val="{accent}"/></a:buClr>'
        '<a:buSzPct val="80000"/><a:buFont typeface="Arial"/><a:buChar char="•"/>'
        f'<a:defRPr sz="{pt100(t.fs["body"])}" b="0">'
        f'<a:solidFill><a:schemeClr val="{ink}"/></a:solidFill>'
        "</a:defRPr>"
        "</a:lvl1pPr>"
        # level 2: the .sub line under a bullet — smaller, muted, no marker
        f'<a:lvl2pPr marL="{mar}" indent="0" algn="l">'
        f'<a:lnSpc><a:spcPct val="{int(t.leading["normal"] * 100000)}"/></a:lnSpc>'
        f'<a:spcBef><a:spcPts val="{int(t.sp["s1"] * PT_PX * 100)}"/></a:spcBef>'
        "<a:buNone/>"
        f'<a:defRPr sz="{pt100(t.fs["sm"])}">'
        f'<a:solidFill><a:schemeClr val="{muted}"/></a:solidFill>'
        "</a:defRPr>"
        "</a:lvl2pPr>"
        f'<a:lvl3pPr marL="{px(t.sp["s5"] * 2)}" indent="-{mar}" algn="l">'
        "<a:buFont typeface=\"Arial\"/><a:buChar char=\"–\"/>"
        f'<a:defRPr sz="{pt100(t.fs["sm"])}">'
        f'<a:solidFill><a:schemeClr val="{muted}"/></a:solidFill>'
        "</a:defRPr>"
        "</a:lvl3pPr>"
    )


def title_lst_style(t: Tokens, size_px: float, weight: str, color_tok: str,
                    anchor_pct: float | None = None) -> str:
    b = 1 if t.weight[weight] >= 600 else 0
    return (
        '<a:lvl1pPr algn="l">'
        f'<a:lnSpc><a:spcPct val="{int(t.leading["tight"] * 100000)}"/></a:lnSpc>'
        f'<a:defRPr sz="{pt100(size_px)}" b="{b}" '
        f'spc="{spc(t.tracking["tight"], size_px)}">'
        f'<a:solidFill><a:schemeClr val="{t.scheme(color_tok)}"/></a:solidFill>'
        "</a:defRPr>"
        "</a:lvl1pPr>"
    )


def small_lst_style(t: Tokens, size_px: float, color_tok: str, weight: str = "semibold",
                    wide: bool = True, align: str = "l") -> str:
    b = 1 if t.weight[weight] >= 600 else 0
    tr = t.tracking["wide"] if wide else 0.0
    return (
        f'<a:lvl1pPr algn="{align}">'
        f'<a:defRPr sz="{pt100(size_px)}" b="{b}" spc="{spc(tr, size_px)}">'
        f'<a:solidFill><a:schemeClr val="{t.scheme(color_tok)}"/></a:solidFill>'
        "</a:defRPr>"
        "</a:lvl1pPr>"
    )


def chrome(t: Tokens, g: Grid, start_id: int) -> str:
    """Footer + slide-number placeholders, present on every content layout."""
    fs = t.fs["xs"]
    h = fs * 1.6
    return (
        _sp(start_id, "Footer Placeholder", '<p:ph type="ftr" idx="11"/>',
            g.pad_x, g.foot_y, g.w * 0.55, h,
            _txbody(_prompt("Running footer"), anchor="ctr",
                    lst_style=small_lst_style(t, fs, "ink_faint")))
        + _sp(start_id + 1, "Slide Number Placeholder",
              '<p:ph type="sldNum" idx="12"/>',
              g.w - g.pad_x - 200, g.foot_y, 200, h,
              _txbody(
                  '<a:p><a:fld id="{B7B7B7B7-0000-4000-8000-00000000FFFF}" '
                  'type="slidenum"><a:rPr lang="en-US"/><a:t>#</a:t></a:fld>'
                  '<a:endParaRPr lang="en-US"/></a:p>',
                  anchor="ctr",
                  lst_style=small_lst_style(t, fs, "ink_faint", weight="regular",
                                            wide=False, align="r")))
    )


def build_layouts(t: Tokens, g: Grid) -> list[dict]:
    """The layout set. Order is the New Slide gallery order."""
    ttl = title_lst_style(t, t.fs["title"], "semibold", "ink")
    body_ls = body_lst_style(t)
    eyebrow_ls = small_lst_style(t, t.fs["xs"], "accent")

    def claim_head(next_id: int = 2) -> str:
        return _sp(next_id, "Title 1", '<p:ph type="title"/>',
                   g.pad_x, g.title_y, g.body_w, g.title_h,
                   _txbody(_prompt("The claim this slide defends"),
                           lst_style=ttl))

    def cols_layout(name: str, ratio: str, heads: list[str]) -> dict:
        shapes = claim_head()
        for i, (x, w) in enumerate(g.columns(ratio), start=1):
            shapes += _sp(
                2 + i, f"Content Placeholder {i}",
                f'<p:ph idx="{i}"/>',
                x, g.body_y, w, g.body_h,
                _txbody(_prompt(heads[i - 1]), lst_style=body_ls),
            )
        shapes += chrome(t, g, 20)
        return {"name": name, "type": "obj", "shapes": shapes}

    layouts: list[dict] = []

    # 1 — title slide
    lede_size = t.fs["sub"]
    layouts.append({
        "name": "Title",
        "type": "title",
        "shapes": (
            _sp(2, "Eyebrow", '<p:ph type="body" idx="13" hasCustomPrompt="1"/>',
                g.pad_x, 176, g.body_w, t.fs["xs"] * 1.6,
                _txbody(_prompt("PHASE · DATE"), lst_style=eyebrow_ls))
            + _sp(3, "Title 1", '<p:ph type="ctrTitle"/>',
                  g.pad_x, 176 + t.fs["xs"] * 1.6 + t.sp["s3"], g.body_w, 150,
                  _txbody(_prompt("The one claim the whole deck defends"),
                          lst_style=title_lst_style(t, t.fs["display"], "bold", "ink")))
            + _sp(4, "Subtitle 2", '<p:ph type="subTitle" idx="1"/>',
                  g.pad_x, 356, g.body_w, 80,
                  _txbody(_prompt("Thesis subtitle"),
                          lst_style=(
                              '<a:lvl1pPr algn="l">'
                              f'<a:lnSpc><a:spcPct val="{int(t.leading["normal"] * 100000)}"/></a:lnSpc>'
                              f'<a:defRPr sz="{pt100(lede_size)}">'
                              f'<a:solidFill><a:schemeClr val="{t.scheme("ink_muted")}"/></a:solidFill>'
                              f'<a:latin typeface="{t.pptx["font_serif"]}"/>'
                              "</a:defRPr></a:lvl1pPr>")))
            + _sp(5, "Byline", '<p:ph type="body" idx="14" hasCustomPrompt="1"/>',
                  g.pad_x, 470, g.body_w, 110,
                  _txbody(_prompt("Author\nProvenance line"),
                          lst_style=(
                              '<a:lvl1pPr algn="l"><a:buNone/>'
                              f'<a:defRPr sz="{pt100(t.fs["sm"])}">'
                              f'<a:solidFill><a:schemeClr val="{t.scheme("ink_muted")}"/></a:solidFill>'
                              "</a:defRPr></a:lvl1pPr>")))
        ),
    })

    # 2 — section divider (paper_alt ground)
    layouts.append({
        "name": "Section",
        "type": "secHead",
        "bg": "lt2",
        "shapes": (
            _sp(2, "Eyebrow", '<p:ph type="body" idx="13" hasCustomPrompt="1"/>',
                g.pad_x, 300, g.body_w, t.fs["xs"] * 1.6,
                _txbody(_prompt("SECTION"), lst_style=eyebrow_ls))
            + _sp(3, "Title 1", '<p:ph type="title"/>',
                  g.pad_x, 330, g.body_w, 120,
                  _txbody(_prompt("What the next few slides establish"),
                          lst_style=title_lst_style(t, t.fs["display"], "bold", "ink")))
            + chrome(t, g, 20)
        ),
    })

    # 3-7 — claim slides, one per .cols variant
    layouts.append(cols_layout("Claim", "1", ["Evidence for the claim"]))
    layouts.append(cols_layout("Claim · Two Columns", "2",
                               ["Left column", "Right column"]))
    layouts.append(cols_layout("Claim · Wide + Narrow", "3-2",
                               ["Figure or main evidence", "Reading instructions"]))
    layouts.append(cols_layout("Claim · Narrow + Wide", "2-3",
                               ["Reading instructions", "Figure or main evidence"]))
    layouts.append(cols_layout("Claim · Three Columns", "3",
                               ["First", "Second", "Third"]))

    # 8 — full-bleed figure
    layouts.append({
        "name": "Figure · Full Bleed",
        "type": "blank",
        "shapes": _sp(2, "Picture Placeholder", '<p:ph type="pic" idx="1"/>',
                      0, 0, g.w, g.h,
                      _txbody(_prompt("Figure"), anchor="ctr")),
    })

    # 9 — closing
    layouts.append({
        "name": "Closing",
        "type": "obj",
        "shapes": (
            claim_head()
            + _sp(3, "Content Placeholder 1", '<p:ph idx="1"/>',
                  g.body_x, g.body_y, g.body_w, g.body_h,
                  _txbody(_prompt("What you are asking for"), lst_style=body_ls))
            + chrome(t, g, 20)
        ),
    })

    # 10 — title only, 11 — blank. Escape hatches for hand-built slides.
    layouts.append({
        "name": "Title Only",
        "type": "titleOnly",
        "shapes": claim_head() + chrome(t, g, 20),
    })
    layouts.append({
        "name": "Blank",
        "type": "blank",
        "shapes": chrome(t, g, 20),
    })
    return layouts


def layout_xml(spec: dict) -> str:
    bg = ""
    if spec.get("bg"):
        bg = (
            "<p:bg><p:bgPr>"
            f'<a:solidFill><a:schemeClr val="{spec["bg"]}"/></a:solidFill>'
            "<a:effectLst/></p:bgPr></p:bg>"
        )
    return (
        f'<p:cSld xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{NS["r"]}" '
        f'name="{spec["name"]}">'
        f"{bg}"
        "<p:spTree>"
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        "<p:grpSpPr><a:xfrm><a:off x=\"0\" y=\"0\"/><a:ext cx=\"0\" cy=\"0\"/>"
        "<a:chOff x=\"0\" y=\"0\"/><a:chExt cx=\"0\" cy=\"0\"/></a:xfrm></p:grpSpPr>"
        f'{spec["shapes"]}'
        "</p:spTree>"
        "</p:cSld>"
    )


# ------------------------------------------------------------- master XML


def master_cSld(t: Tokens, g: Grid) -> str:
    ttl = title_lst_style(t, t.fs["title"], "semibold", "ink")
    return (
        f'<p:cSld xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{NS["r"]}">'
        "<p:bg><p:bgPr>"
        '<a:solidFill><a:schemeClr val="lt1"/></a:solidFill>'
        "<a:effectLst/></p:bgPr></p:bg>"
        "<p:spTree>"
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        "<p:grpSpPr><a:xfrm><a:off x=\"0\" y=\"0\"/><a:ext cx=\"0\" cy=\"0\"/>"
        "<a:chOff x=\"0\" y=\"0\"/><a:chExt cx=\"0\" cy=\"0\"/></a:xfrm></p:grpSpPr>"
        + _sp(2, "Title Placeholder 1", '<p:ph type="title"/>',
              g.pad_x, g.title_y, g.body_w, g.title_h,
              _txbody(_prompt("Click to edit Master title style"), lst_style=ttl))
        + _sp(3, "Text Placeholder 2", '<p:ph type="body" idx="1"/>',
              g.body_x, g.body_y, g.body_w, g.body_h,
              _txbody(_prompt("Click to edit Master text styles"),
                      lst_style=body_lst_style(t)))
        + chrome(t, g, 20)
        + "</p:spTree>"
        "</p:cSld>"
    )


def master_txStyles(t: Tokens) -> str:
    """Master defaults. These are what a hand-added text box inherits."""

    def lvls(size_px: float, color_tok: str, bullet: bool, n: int = 9) -> str:
        out = []
        mar = px(t.sp["s5"])
        for i in range(1, n + 1):
            step = max(size_px - (i - 1) * 2, t.fs["xs"])
            bu = ('<a:buFont typeface="Arial"/><a:buChar char="•"/>'
                  if bullet else "<a:buNone/>")
            out.append(
                '<a:lvl%dpPr marL="%d" indent="%d" algn="l">'
                '<a:lnSpc><a:spcPct val="%d"/></a:lnSpc>%s'
                '<a:defRPr sz="%d"><a:solidFill><a:schemeClr val="%s"/></a:solidFill>'
                "</a:defRPr></a:lvl%dpPr>"
                % (i, mar * i if bullet else 0, -mar if bullet else 0,
                   int(t.leading["normal"] * 100000), bu,
                   pt100(step), t.scheme(color_tok), i)
            )
        return "".join(out)

    return (
        f'<p:txStyles xmlns:p="{P}" xmlns:a="{A}">'
        "<p:titleStyle>"
        + title_lst_style(t, t.fs["title"], "semibold", "ink")
        + "</p:titleStyle>"
        "<p:bodyStyle>" + lvls(t.fs["body"], "ink", True) + "</p:bodyStyle>"
        "<p:otherStyle>" + lvls(t.fs["body"], "ink", False) + "</p:otherStyle>"
        "</p:txStyles>"
    )


# ------------------------------------------------------------------ build


def _replace_child(parent, tag_q: str, new_xml: str) -> None:
    new = etree.fromstring(new_xml.encode("utf-8"))
    old = parent.find(tag_q, NS)
    if old is None:
        parent.append(new)
    else:
        parent.replace(old, new)


def build(verbose: bool = True) -> Path:
    from pptx import Presentation
    from pptx.util import Emu

    t = load_tokens()
    g = Grid(t)

    # A default python-pptx presentation is a known-valid OOXML package with
    # one master and eleven layouts. Rewriting its parts is far safer than
    # authoring a package from scratch — a malformed one makes PowerPoint
    # show a "repair" prompt rather than an error we could read.
    prs = Presentation()
    prs.slide_width = Emu(px(t.slide_w))
    prs.slide_height = Emu(px(t.slide_h))
    buf = io.BytesIO()
    prs.save(buf)
    buf.seek(0)

    specs = build_layouts(t, g)
    src = zipfile.ZipFile(buf)
    names = src.namelist()
    layout_parts = sorted(
        (n for n in names if n.startswith("ppt/slideLayouts/slideLayout")
         and n.endswith(".xml")),
        key=lambda n: int("".join(c for c in n.split("slideLayout")[-1] if c.isdigit())),
    )
    if len(layout_parts) < len(specs):
        raise RuntimeError(
            f"base template has {len(layout_parts)} layouts, need {len(specs)}"
        )

    rewritten: dict[str, bytes] = {}

    # --- theme --------------------------------------------------------
    theme_name = next(n for n in names if n.startswith("ppt/theme/theme"))
    th = etree.fromstring(src.read(theme_name))
    th.set("name", "Thesis")
    elements = th.find("a:themeElements", NS)
    _replace_child(elements, "a:clrScheme", clr_scheme(t))
    _replace_child(elements, "a:fontScheme", font_scheme(t))
    rewritten[theme_name] = etree.tostring(th, xml_declaration=True,
                                           encoding="UTF-8", standalone=True)

    # --- master -------------------------------------------------------
    master_name = next(n for n in names if n.startswith("ppt/slideMasters/slideMaster"))
    ms = etree.fromstring(src.read(master_name))
    _replace_child(ms, "p:cSld", master_cSld(t, g))
    _replace_child(ms, "p:txStyles", master_txStyles(t))
    rewritten[master_name] = etree.tostring(ms, xml_declaration=True,
                                            encoding="UTF-8", standalone=True)

    # --- layouts ------------------------------------------------------
    for spec, part in zip(specs, layout_parts):
        lay = etree.fromstring(src.read(part))
        lay.set("type", spec["type"])
        lay.set("preserve", "1")
        _replace_child(lay, "p:cSld", layout_xml(spec))
        rewritten[part] = etree.tostring(lay, xml_declaration=True,
                                         encoding="UTF-8", standalone=True)
    # Layouts beyond our set would show as stock clutter in New Slide.
    for part in layout_parts[len(specs):]:
        lay = etree.fromstring(src.read(part))
        lay.set("type", "blank")
        _replace_child(lay, "p:cSld",
                       layout_xml({"name": "Blank", "type": "blank",
                                   "shapes": chrome(t, g, 20)}))
        rewritten[part] = etree.tostring(lay, xml_declaration=True,
                                         encoding="UTF-8", standalone=True)

    THEME_PPTX.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(THEME_PPTX, "w", zipfile.ZIP_DEFLATED) as out:
        for item in src.infolist():
            data = rewritten.get(item.filename, src.read(item.filename))
            out.writestr(item.filename, data)
    src.close()

    if verbose:
        kb = THEME_PPTX.stat().st_size / 1024
        print(f"  wrote {THEME_PPTX.relative_to(ROOT)}  ({kb:.1f} KB, "
              f"{len(specs)} layouts)")
    return THEME_PPTX


LAYOUT_NAMES = [
    "Title", "Section", "Claim", "Claim · Two Columns",
    "Claim · Wide + Narrow", "Claim · Narrow + Wide",
    "Claim · Three Columns", "Figure · Full Bleed", "Closing",
    "Title Only", "Blank",
]


if __name__ == "__main__":
    print("this module is a generator; run:  python _tools/build_tokens.py")
    build()
