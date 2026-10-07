"""Generate the gridshell illustration set for the thesis decks.

    python pictures/make_illustrations.py              # everything, every theme
    python pictures/make_illustrations.py dome levels  # only names starting so
    python pictures/make_illustrations.py --fast       # themeable SVGs only

Every illustration is drawn once, as geometry, and written four ways:

    illustrations/themeable/<name>.svg   colours as var(--c-*). Inline it in
                                         an HTML deck and it follows the live
                                         theme, exactly as the motifs do.
    illustrations/<theme>/<name>.svg     the same drawing, colours fixed to one
                                         theme. <img src> works; so does
                                         Insert > Pictures in PowerPoint.
    illustrations/<theme>/<name>.png     transparent, 2x slide scale (icons 4x),
                                         tagged at a dpi that makes its natural
                                         size its slide size. The PowerPoint
                                         exporter places this sibling of the .svg.
    illustrations/<theme>/<name>.pdf     vector, for \\includegraphics in Beamer.

Colour comes only from _design-system/tokens.json. A shade between two
tokens is written as a mix of the two -- color-mix() in the themeable SVG,
the blended hex in the fixed ones -- never as a new hex value, so a palette
edit reaches every illustration on the next run.

What is drawn is the structure's *type*, not its data. The shell is an
idealised semi-ellipsoid whose polar axis lies on the ground: meridians run
pole to pole (the springing line on each side is itself a meridian) and
parallels stand across the axis as arches. The plane of the equator is the
plane of symmetry; each half-slice runs from one pole to it. A cell is a
module: four steel plates (edges A-D) closed by a glass panel. The topology
matches the case study -- 9 arch bands x 24 courses per half-slice, pole at
the springing, twelve installation levels that are courses counted from the
ground (level 0) to the crown (level 11), slice 2 after slice 1 -- but the
proportions, spacing and plate depth are schematic. No dimension, area or
label from the project data is drawn.

Dashes are cut into real segments rather than left to stroke-dasharray:
the PDF/PNG renderer ignores dasharray, and a dash that exists as geometry
looks the same in every lane.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

import matplotlib

matplotlib.use("Agg")
matplotlib.rcParams["mathtext.fontset"] = "cm"
from matplotlib.font_manager import FontProperties, findfont  # noqa: E402
from matplotlib.textpath import TextPath  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "illustrations"
TOKENS = json.loads((ROOT / "_design-system" / "tokens.json").read_text(encoding="utf-8"))
THEMES = list(TOKENS["themes"])
PI = math.pi


# ================================================================== colour

def _hex2rgb(h: str) -> list[float]:
    h = h.lstrip("#")
    return [int(h[k:k + 2], 16) / 255.0 for k in (0, 2, 4)]


def _rgb2hex(c) -> str:
    return "#" + "".join(f"{round(min(1.0, max(0.0, v)) * 255):02X}" for v in c)


def token(theme: str, key: str) -> str:
    return TOKENS["themes"][theme]["color"][key]["value"]


@dataclass(frozen=True)
class Paint:
    """A token, or a mix of two tokens: base at t=0, other at t=1."""
    base: str
    other: str | None = None
    t: float = 0.0

    def hex(self, theme: str) -> str:
        a = _hex2rgb(token(theme, self.base))
        if self.other is None or self.t <= 0:
            return _rgb2hex(a)
        b = _hex2rgb(token(theme, self.other))
        return _rgb2hex([x + (y - x) * self.t for x, y in zip(a, b)])

    def css(self) -> str:
        def var(k: str) -> str:
            return f"var(--c-{k.replace('_', '-')})"
        if self.other is None or self.t <= 0:
            return var(self.base)
        if self.t >= 1:
            return var(self.other)
        return (f"color-mix(in srgb, {var(self.base)} "
                f"{100 - round(self.t * 100)}%, {var(self.other)})")


_KEYS = set(TOKENS["themes"][THEMES[0]]["color"])


def C(base: str, other: str | None = None, t: float = 0.0) -> Paint:
    """Paint from tokens. Mixes snap to whole percent, as color-mix() writes them."""
    for k in (base, other):
        if k is not None and k not in _KEYS:
            raise KeyError(f"no colour token {k!r}")
    if other is None:
        return Paint(base)
    t = round(min(1.0, max(0.0, t)), 2)
    return Paint(base, other, t)


# ================================================================== canvas

def fmt(v: float, nd: int = 1) -> str:
    s = f"{v:.{nd}f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def path_d(pts, close: bool = False, nd: int = 1) -> str:
    pts = np.asarray(pts, float)
    if len(pts) < 2:
        return ""
    xy = [f"{fmt(x, nd)},{fmt(y, nd)}" for x, y in pts]
    return "M" + xy[0] + " L" + " ".join(xy[1:]) + ("Z" if close else "")


def dash(pts, on: float, off: float):
    """Cut a polyline into dash segments (canvas units)."""
    pts = np.asarray(pts, float)
    out, cur = [], [pts[0]]
    draw, left = True, on
    for p, q in zip(pts[:-1], pts[1:]):
        seg = q - p
        L = float(np.hypot(*seg))
        pos = 0.0
        while L - pos > left:
            pos += left
            r = p + seg * (pos / L)
            if draw:
                cur.append(r)
                out.append(np.array(cur))
            cur = [r]
            draw = not draw
            left = on if draw else off
        left -= L - pos
        if draw:
            cur.append(q)
        else:
            cur = [q]
    if draw and len(cur) > 1:
        out.append(np.array(cur))
    return out


def _family(stack: str) -> str:
    for fam in (f.strip().strip("'\"") for f in stack.split(",")):
        try:
            findfont(FontProperties(family=fam), fallback_to_default=False)
            return fam
        except Exception:
            continue
    return "DejaVu Sans"


SANS = _family(TOKENS["type"]["family_sans"]["value"])


def text_d(s: str, x: float, y: float, size: float, anchor: str = "start",
           weight: str = "normal", nd: int = 1) -> str:
    """Text as outline path data. `$...$` is set as math (Computer Modern)."""
    fp = FontProperties(family=SANS, weight=weight)
    tp = TextPath((0, 0), s, size=size, prop=fp)
    ext = tp.get_extents()
    dx = {"start": 0.0, "middle": -(ext.x0 + ext.x1) / 2, "end": -ext.x1}[anchor]
    out = []
    for verts, code in tp.iter_segments(curves=True, simplify=False):
        if code == 79:
            out.append("Z")
            continue
        v = np.asarray(verts).reshape(-1, 2)
        cmd = {1: "M", 2: "L", 3: "Q", 4: "C"}[code]
        out.append(cmd + " ".join(f"{fmt(x + dx + px, nd)},{fmt(y - py, nd)}"
                                  for px, py in v))
    return "".join(out)


class Canvas:
    """An ordered list of paths in slide pixels, serialised per theme."""

    def __init__(self, w: float, h: float):
        self.w, self.h = int(w), int(h)
        self.nd = 1 if self.w >= 400 else 2
        self.items: list[tuple] = []

    def path(self, d, fill=None, stroke=None, sw=1.0, fo=1.0, so=1.0,
             op=1.0, cap=None, join=None):
        if d:
            self.items.append((d, fill, stroke, sw, fo, so, op, cap, join))

    def poly(self, pts, close=True, **kw):
        self.path(path_d(pts, close, self.nd), **kw)

    def line(self, pts, stroke, sw=1.0, so=1.0, **kw):
        self.path(path_d(pts, False, self.nd), None, stroke, sw, 1.0, so, **kw)

    def dashed(self, pts, stroke, sw=1.0, so=1.0, on=5.0, off=4.0):
        for seg in dash(pts, on, off):
            self.line(seg, stroke, sw, so, cap="butt")

    def circle(self, cx, cy, r, n=40, **kw):
        a = np.linspace(0, 2 * PI, n, endpoint=False)
        self.poly(np.column_stack([cx + r * np.cos(a), cy + r * np.sin(a)]), **kw)

    def text(self, s, x, y, size, fill, anchor="start", weight="normal"):
        self.path(text_d(s, x, y, size, anchor, weight, max(self.nd, 2)), fill=fill)

    def arrow(self, p, q, stroke, sw=1.5, head=7.0, so=1.0):
        p, q = np.asarray(p, float), np.asarray(q, float)
        v = (q - p) / (np.linalg.norm(q - p) + 1e-9)
        n = np.array([-v[1], v[0]])
        self.line([p, q - v * head * 0.6], stroke, sw, so)
        self.poly([q, q - v * head + n * head * 0.5, q - v * head - n * head * 0.5],
                  fill=stroke, fo=so)

    def svg(self, theme: str | None = None, name: str = "", label: str = "") -> str:
        """Fixed colours as presentation attributes (any renderer), or -- theme
        None -- var(--c-*) colours in a <style> scoped to .illus--<name>, for
        inlining into an HTML deck. Scoped, so it cannot restyle the page."""
        W, H = self.w, self.h
        esc = label.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")
        out = ["<!-- GENERATED by pictures/make_illustrations.py - DO NOT EDIT -->"]
        if theme:
            out.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" '
                       f'height="{H}" viewBox="0 0 {W} {H}">')
            out.append(f"<title>{esc}</title>")
            out.append('<g stroke-linecap="round" stroke-linejoin="round">')
            for d, fill, stroke, sw, fo, so, op, cap, join in self.items:
                a = [f'fill="{fill.hex(theme) if fill else "none"}"']
                if stroke:
                    a.append(f'stroke="{stroke.hex(theme)}" stroke-width="{fmt(sw, 2)}"')
                    if so < 1:
                        a.append(f'stroke-opacity="{fmt(so, 3)}"')
                if fill and fo < 1:
                    a.append(f'fill-opacity="{fmt(fo, 3)}"')
                if op < 1:
                    a.append(f'opacity="{fmt(op, 3)}"')
                if cap:
                    a.append(f'stroke-linecap="{cap}"')
                if join:
                    a.append(f'stroke-linejoin="{join}"')
                out.append(f'<path d="{d}" {" ".join(a)}/>')
            out.append("</g>\n</svg>\n")
            return "\n".join(out)
        classes: dict[str, str] = {}
        body = []
        for d, fill, stroke, sw, fo, so, op, cap, join in self.items:
            r = [f"fill:{fill.css() if fill else 'none'}"]
            if stroke:
                r.append(f"stroke:{stroke.css()};stroke-width:{fmt(sw, 2)}")
                if so < 1:
                    r.append(f"stroke-opacity:{fmt(so, 3)}")
            if fill and fo < 1:
                r.append(f"fill-opacity:{fmt(fo, 3)}")
            if op < 1:
                r.append(f"opacity:{fmt(op, 3)}")
            if cap:
                r.append(f"stroke-linecap:{cap}")
            if join:
                r.append(f"stroke-linejoin:{join}")
            rule = ";".join(r)
            cls = classes.setdefault(rule, f"s{len(classes)}")
            body.append(f'<path class="{cls}" d="{d}"/>')
        scope = f".illus--{name}"
        out.append(f'<svg class="illus illus--{name}" viewBox="0 0 {W} {H}" '
                   f'role="img" aria-label="{esc}" xmlns="http://www.w3.org/2000/svg">')
        out.append("<style>" + f"{scope} path{{stroke-linecap:round;stroke-linejoin:round}}"
                   + "".join(f"{scope} .{c}{{{r}}}" for r, c in classes.items()) + "</style>")
        out.extend(body)
        out.append("</svg>\n")
        return "\n".join(out)


# ================================================================== 3-D

def _unit(v):
    v = np.asarray(v, float)
    return v / (np.linalg.norm(v) + 1e-12)


class Camera:
    """Orthographic (or mildly perspective) view; screen y is up."""

    def __init__(self, az: float, el: float, dist: float | None = None,
                 target=(0.0, 0.0, 0.3)):
        a, e = math.radians(az), math.radians(el)
        self.d = np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)])
        self.r = np.array([-math.sin(a), math.cos(a), 0.0])
        self.u = np.cross(self.d, self.r)
        self.dist = dist
        self.target = np.asarray(target, float)
        self.light = _unit(-0.45 * self.r + 0.75 * self.u + 0.45 * self.d)

    def project(self, P):
        Q = np.asarray(P, float) - self.target
        x, y, z = Q @ self.r, Q @ self.u, Q @ self.d
        if self.dist:
            s = self.dist / (self.dist - z)
            x, y = x * s, y * s
        return np.stack([x, y], axis=-1), z


def newell(P) -> np.ndarray:
    P = np.asarray(P, float)
    Q = np.roll(P, -1, axis=0)
    return np.array([np.sum((P[:, 1] - Q[:, 1]) * (P[:, 2] + Q[:, 2])),
                     np.sum((P[:, 2] - Q[:, 2]) * (P[:, 0] + Q[:, 0])),
                     np.sum((P[:, 0] - Q[:, 0]) * (P[:, 1] + Q[:, 1]))])


@dataclass
class Fit:
    s: float
    ox: float
    oy: float

    def map(self, xy):
        xy = np.asarray(xy, float)
        return np.column_stack([self.ox + self.s * xy[:, 0], self.oy - self.s * xy[:, 1]])

    @staticmethod
    def into(xy, box, valign: str = "center", halign: str = "center") -> "Fit":
        xy = np.asarray(xy, float)
        (x0, y0), (x1, y1) = xy.min(0), xy.max(0)
        bw, bh = box[2] - box[0], box[3] - box[1]
        s = min(bw / max(x1 - x0, 1e-9), bh / max(y1 - y0, 1e-9))
        ox = {"center": (box[0] + box[2]) / 2 - s * (x0 + x1) / 2,
              "left": box[0] - s * x0, "right": box[2] - s * x1}[halign]
        oy = {"center": (box[1] + box[3]) / 2 + s * (y0 + y1) / 2,
              "bottom": box[3] + s * y0, "top": box[1] + s * y1}[valign]
        return Fit(s, ox, oy)


class Scene:
    """Depth-sorted primitives (painter's algorithm), drawn onto a Canvas."""

    def __init__(self, cam: Camera):
        self.cam = cam
        self.prims: list[tuple] = []

    def poly(self, P3, bias=0.0, **style):
        xy, z = self.cam.project(P3)
        self.prims.append((float(z.mean()) + bias, "poly", xy, style))

    def line(self, P3, bias=0.0, **style):
        xy, z = self.cam.project(P3)
        self.prims.append((float(z.mean()) + bias, "line", xy, style))

    def fade_line(self, P3, zr, near=1.0, far=0.2, bins=6, bias=0.0, **style):
        """A line whose opacity falls with depth, cut into a few runs."""
        xy, z = self.cam.project(P3)
        t = np.clip((z - zr[0]) / (zr[1] - zr[0]), 0, 1)
        b = np.minimum((t * bins).astype(int), bins - 1)
        start = 0
        for k in range(1, len(b) + 1):
            if k == len(b) or b[k] != b[start]:
                run = slice(start, min(k + 1, len(b)))
                if run.stop - run.start >= 2:
                    op = far + (near - far) * (b[start] + 0.5) / bins
                    so = style.get("so", 1.0) * op
                    st = dict(style, so=so)
                    self.prims.append((float(z[run].mean()) + bias, "line", xy[run], st))
                start = k
        return self

    def group(self, parts, bias=0.0):
        """Polygons drawn together at the depth of the first: a face and its holes."""
        proj = [(self.cam.project(P3), st) for P3, st in parts]
        z0 = float(proj[0][0][1].mean())
        xy = np.vstack([p[0][0] for p in proj])
        self.prims.append((z0 + bias, "group", xy, [(p[0][0], p[1]) for p in proj]))

    def xy(self):
        return np.vstack([p[2] for p in self.prims])

    def render(self, cv: Canvas, fit: Fit, clip=None):
        for _, kind, xy, st in sorted(self.prims, key=lambda p: p[0]):
            if kind == "group":
                for pxy, pst in st:
                    cv.poly(fit.map(pxy), **pst)
                continue
            pts = fit.map(xy)
            if clip is not None:
                (x0, y0), (x1, y1) = pts.min(0), pts.max(0)
                if x1 < clip[0] or x0 > clip[2] or y1 < clip[1] or y0 > clip[3]:
                    continue
            st = dict(st)
            dsh = st.pop("dash", None)
            if kind == "poly":
                cv.poly(pts, **st)
            elif dsh:
                cv.dashed(pts, st["stroke"], st.get("sw", 1.0), st.get("so", 1.0), *dsh)
            else:
                cv.line(pts, **st)


# ================================================================== the shell

def _dedupe(P, tol=1e-9):
    keep = [0]
    for k in range(1, len(P)):
        if np.linalg.norm(P[k] - P[keep[-1]]) > tol:
            keep.append(k)
    if len(keep) > 1 and np.linalg.norm(P[keep[-1]] - P[keep[0]]) <= tol:
        keep.pop()
    return P[keep]


class Dome:
    """Semi-ellipsoid, polar axis along x on the ground, pole-type grid.

    theta in [0, pi] runs pole 1 (x = -a) to pole 2 (x = +a); the equator,
    theta = pi/2, is the plane of symmetry. phi in [0, pi] runs from the
    springing on the +y side, over the crown, to the springing on -y.
    Cell (i, j) lies between parallels theta_i..theta_i+1 and meridians
    phi_j..phi_j+1; it is in half-slice 1 for i < bands.
    """

    def __init__(self, a=1.0, b=1.16, c=0.94, bands=9, rows=24, depth=0.042):
        self.a, self.b, self.c = a, b, c
        self.bands, self.rows, self.depth = bands, rows, depth
        self.th = np.linspace(0.0, PI, 2 * bands + 1)
        self.ph = np.linspace(0.0, PI, rows + 1)

    def P(self, th, ph, s=1.0):
        th, ph, s = np.broadcast_arrays(np.asarray(th, float), np.asarray(ph, float),
                                        np.asarray(s, float))
        return np.stack([-self.a * np.cos(th) * s,
                         self.b * np.sin(th) * np.cos(ph) * s,
                         self.c * np.sin(th) * np.sin(ph) * s], axis=-1)

    def slice_of(self, i: int) -> int:
        return 1 if i < self.bands else 2

    def level_of(self, j: int) -> int:
        return min(j, self.rows - 1 - j)

    def cells(self, k: int | None = None):
        return [(i, j) for i in range(2 * self.bands) for j in range(self.rows)
                if k is None or self.slice_of(i) == k]

    def edge(self, t0, t1, p0, p1, s=1.0, n=4):
        u = np.linspace(0.0, 1.0, n + 1)
        return self.P(t0 + (t1 - t0) * u, p0 + (p1 - p0) * u, s)

    def ring(self, i, j, s=1.0, n=3):
        t0, t1, p0, p1 = self.th[i], self.th[i + 1], self.ph[j], self.ph[j + 1]
        return _dedupe(np.vstack([self.edge(t0, t1, p0, p0, s, n)[:-1],
                                  self.edge(t1, t1, p0, p1, s, n)[:-1],
                                  self.edge(t1, t0, p1, p1, s, n)[:-1],
                                  self.edge(t0, t0, p1, p0, s, n)[:-1]]))

    def plate_edge(self, kind, i, j, s=1.0, n=3):
        if kind == "m":     # meridian plate on phi_j, theta_i..theta_i+1
            return self.edge(self.th[i], self.th[i + 1], self.ph[j], self.ph[j], s, n)
        return self.edge(self.th[i], self.th[i], self.ph[j], self.ph[j + 1], s, n)

    def plate(self, kind, i, j, n=3):
        o = self.plate_edge(kind, i, j, 1.0, n)
        return np.vstack([o, self.plate_edge(kind, i, j, 1.0 - self.depth, n)[::-1]])

    def plates_for(self, cells):
        seen = set()
        for (i, j) in cells:
            for key in (("m", i, j), ("m", i, j + 1), ("p", i, j), ("p", i + 1, j)):
                if key[0] == "p" and key[1] in (0, 2 * self.bands):
                    continue        # the pole: a parallel of zero length
                if key not in seen:
                    seen.add(key)
                    yield key

    def edges_for(self, cells):
        seen = set()
        for (i, j) in cells:
            for key in (("m", i, j), ("m", i, j + 1), ("p", i, j), ("p", i + 1, j)):
                if key[0] == "p" and key[1] in (0, 2 * self.bands):
                    continue
                if key not in seen:
                    seen.add(key)
                    yield key

    def sample(self, n=24):
        th, ph = np.meshgrid(np.linspace(0, PI, n), np.linspace(0, PI, n))
        return self.P(th, ph).reshape(-1, 3)


def depth_range(cam: Camera, P) -> tuple[float, float]:
    _, z = cam.project(P)
    return float(z.min()), float(z.max())


def draw_shaded(sc: Scene, dome: Dome, cells, glass, *, glass_op=0.5,
                lo=0.30, hi=0.80, n=3, sw=0.7, ghost: Paint | None = None,
                ghost_sw=0.7, ghost_so=0.55, ghost_dash=(3.0, 3.0),
                offset=(0.0, 0.0, 0.0), edge=None, ghost_cells=None, shadow=True,
                recede=0.45):
    """Glass panels, then plates shaded by facing; absent cells as ghosts.

    Anything on the far side of the shell -- seen from inside, through the
    near glass -- is pulled toward the paper by `recede`, so the see-through
    structure reads as behind rather than as clutter on top.
    """
    off = np.asarray(offset, float)
    cells = list(cells)
    have = set(cells)
    edge = edge or C("ink")
    axes2 = np.array([dome.a, dome.b, dome.c]) ** 2

    def far(P) -> bool:
        return float((P.mean(0) / axes2) @ sc.cam.d) < 0

    if shadow and cells:
        # a soft footprint under the part that is standing
        ks = {dome.slice_of(i) for i, _ in cells}
        t0 = 0.0 if 1 in ks else PI / 2
        t1 = PI if 2 in ks else PI / 2
        th = np.linspace(t0, t1, 60)
        rim = np.vstack([dome.P(th, 0.0, 1.035), dome.P(th[::-1], PI, 1.035)])
        rim[:, 2] = 0.0
        sc.poly(rim + off, bias=-100.0, fill=C("ink"), fo=0.05)
    for (i, j) in cells:
        ring = dome.ring(i, j, 1.0, n)
        k = 1.0 - recede if far(ring) else 1.0
        sc.poly(ring + off, fill=glass(i, j), fo=glass_op * (0.35 + 0.65 * k),
                stroke=edge, sw=sw * 0.8, so=0.32 * k)
    for key in dome.plates_for(cells):
        P = dome.plate(*key, n=n)
        b = abs(float(_unit(newell(P)) @ sc.cam.light))
        t = lo + (hi - lo) * b
        k = 1.0
        if far(P):
            t, k = t + (1.0 - t) * recede, 1.0 - recede
        sc.poly(P + off, fill=C("ink", "paper", t), stroke=edge, sw=sw, so=0.6 * k)
    if ghost is not None:
        pool = dome.cells() if ghost_cells is None else ghost_cells
        absent = [c for c in pool if c not in have]
        drawn = set(dome.edges_for(cells))
        for key in dome.edges_for(absent):
            if key in drawn:
                continue
            E = dome.plate_edge(*key, 1.0, n * 2)
            k = 0.55 if far(E) else 1.0
            sc.line(E + off, stroke=ghost, sw=ghost_sw, so=ghost_so * k,
                    **({"dash": ghost_dash} if ghost_dash else {}))


def draw_lines(sc: Scene, dome: Dome, paint: Paint, *, sw=1.2, near=1.0, far=0.16,
               inner=0.42, n=64, offset=(0.0, 0.0, 0.0), zr=None, accent=None):
    """The grid as depth-faded lines: outer surface, and the inner one faint."""
    off = np.asarray(offset, float)
    zr = zr or depth_range(sc.cam, dome.sample() + off)
    for s, k in ((1.0, 1.0), (1.0 - dome.depth, inner)):
        if k <= 0:
            continue
        for j in range(dome.rows + 1):
            P = dome.P(np.linspace(0, PI, 2 * n), dome.ph[j], s) + off
            sc.fade_line(P, zr, near * k, far * k, stroke=paint, sw=sw * (1 if s == 1 else 0.7))
        for i in range(1, 2 * dome.bands):
            P = dome.P(dome.th[i], np.linspace(0, PI, n), s) + off
            is_eq = accent is not None and i == dome.bands and s == 1.0
            sc.fade_line(P, zr, (0.8 if is_eq else near) * k, far * k,
                         stroke=accent if is_eq else paint,
                         sw=sw * (1.35 if is_eq else (1 if s == 1 else 0.7)))
    return zr


# ================================================================== illustrations

REGISTRY: dict[str, tuple] = {}


def illustration(name: str, label: str, png_scale: float = 2.0, ground: str = "paper"):
    def deco(fn):
        REGISTRY[name] = (fn, label, png_scale, ground)
        return fn
    return deco


def labelled(name: str, label: str, png_scale: float = 2.0, ground: str = "paper"):
    """Register fn(labels) twice: `name` carries labels, `name-bare` none."""
    def deco(fn):
        REGISTRY[name] = (lambda: fn(True), label, png_scale, ground)
        REGISTRY[name + "-bare"] = (lambda: fn(False), label + " (no labels)",
                                    png_scale, ground)
        return fn
    return deco


def to_canvas(cam: Camera, fit: Fit, P) -> np.ndarray:
    xy, _ = cam.project(np.atleast_2d(np.asarray(P, float)))
    return fit.map(xy)[0]


def below(cv: Canvas, cam: Camera, fit: Fit, P3, text: str, size: float, paint: Paint,
          gap: float = 34.0):
    """Set a label centred under the screen extent of a set of 3-D points."""
    xy, _ = cam.project(np.asarray(P3, float))
    m = fit.map(xy)
    cv.text(text, float((m[:, 0].min() + m[:, 0].max()) / 2), float(m[:, 1].max()) + gap,
            size, paint, "middle")


def slice_rim(dome: Dome, k: int, offset=(0.0, 0.0, 0.0)):
    """The springing of half-slice k on the side every camera here looks from."""
    th = np.linspace(0, PI / 2, 30) if k == 1 else np.linspace(PI / 2, PI, 30)
    return dome.P(th, PI) + np.asarray(offset, float)


def centred(xy, s: float, cx: float, cy: float) -> Fit:
    """A fit at scale s whose bounding box is centred on (cx, cy)."""
    xy = np.asarray(xy, float)
    mx, my = (xy.min(0) + xy.max(0)) / 2
    return Fit(s, cx - s * mx, cy + s * my)


LABEL = 17                                  # label size, slide px
MATH = 21                                   # math labels read smaller: set larger
HERO_CAM = dict(az=-128, el=24)             # the pole at the near springing
SIDE_CAM = dict(az=-112, el=20)             # courses read as horizontal bands


def glass_plain(i, j):
    return C("accent_soft", "accent", 0.10)


def glass_k1(i, j):
    return C("accent_soft", "accent", 0.30)


def glass_k2(i, j):
    return C("paper_alt", "rule", 0.60)


def level_paint(level: int, top: int = 11) -> Paint:
    """Installation level as a sequential ramp: level 0 strongest."""
    return C("accent_deep", "accent_soft", 0.88 * level / top)


# ---------------------------------------------------------------- hero ground

@illustration("dome-hero", "Gridshell dome, line drawing for the hero ground", ground="hero")
def ill_dome_hero():
    cv = Canvas(900, 560)
    dome = Dome()
    sc = Scene(Camera(**HERO_CAM))
    draw_lines(sc, dome, C("motif"), sw=1.25, accent=C("hero_ink"))
    sc.render(cv, Fit.into(sc.xy(), (24, 24, 876, 536)))
    return cv


@illustration("cover-16x9", "Title-slide composition: the dome at the right, "
              "the left half left free for the title block", ground="hero")
def ill_cover():
    cv = Canvas(1280, 720)
    dome = Dome()
    sc = Scene(Camera(**HERO_CAM))
    draw_lines(sc, dome, C("motif"), sw=1.4, accent=C("hero_ink"))
    # large, bleeding off the right edge; the left 45 % stays clear for the title
    sc.render(cv, Fit.into(sc.xy(), (580, 70, 1330, 668), valign="bottom", halign="right"))
    return cv


@illustration("band", "A horizon line with the shell standing on it, for the foot of a "
              "hero slide", ground="hero")
def ill_band():
    cv = Canvas(1280, 220)
    dome = Dome()
    cam = Camera(az=-104, el=11)
    sc = Scene(cam)
    draw_lines(sc, dome, C("motif"), sw=1.1, inner=0.35, accent=C("hero_ink"))
    fit = Fit.into(sc.xy(), (820, 22, 1236, 204), valign="bottom", halign="right")
    sc.render(cv, fit)
    # the ground: a horizon across the slide, a few survey ticks toward the shell
    y = float(fit.map(sc.xy())[:, 1].max())
    cv.line([(0, y), (cv.w, y)], C("motif"), sw=1.2, so=0.75)
    for k, x in enumerate(np.linspace(40, 760, 13)):
        h = 9 if k % 4 == 0 else 5
        cv.line([(x, y), (x, y - h)], C("motif"), sw=1.2, so=0.45 + 0.4 * k / 12)
    return cv


@illustration("pattern-plan", "The plan of the shell as a line pattern for hero backgrounds",
              ground="hero")
def ill_pattern_plan():
    cv = Canvas(640, 720)
    dome = Dome()
    sc = Scene(Camera(az=-90, el=90, target=(0, 0, 0)))
    for j in range(dome.rows + 1):
        sc.line(dome.P(np.linspace(0, PI, 181), dome.ph[j]), stroke=C("motif"),
                sw=1.1, so=0.85 if j in (0, dome.rows) else 0.6)
    for i in range(1, 2 * dome.bands):
        eq = i == dome.bands
        sc.line(dome.P(dome.th[i], np.linspace(0, PI, 91)),
                stroke=C("hero_ink") if eq else C("motif"),
                sw=1.5 if eq else 1.1, so=0.7 if eq else 0.6)
    sc.render(cv, Fit.into(sc.xy(), (24, 24, 616, 696)))
    return cv


# ---------------------------------------------------------------- the shell

@illustration("dome", "Gridshell dome of box modules closed by glass panels")
def ill_dome():
    cv = Canvas(880, 600)
    dome = Dome()
    sc = Scene(Camera(**HERO_CAM))
    draw_shaded(sc, dome, dome.cells(), glass_plain)
    sc.render(cv, Fit.into(sc.xy(), (24, 24, 856, 576)))
    return cv


@labelled("dome-plan", "Plan of the shell: the two half-slices either side of the plane of symmetry")
def ill_dome_plan(labels):
    cv = Canvas(700, 760)
    dome = Dome()
    cam = Camera(az=-90, el=90, target=(0, 0, 0))
    sc = Scene(cam)
    draw_shaded(sc, dome, dome.cells(1), glass_k1, glass_op=0.75, shadow=False)
    draw_shaded(sc, dome, dome.cells(2), glass_k2, glass_op=0.75, shadow=False)
    ext = dome.b * 1.07
    sc.line(np.array([[0.0, -ext, 2.0], [0.0, ext, 2.0]]), stroke=C("ink_muted"),
            sw=1.3, so=0.9, dash=(8.0, 6.0))
    box = (30, 64, 670, 700) if labels else (24, 24, 676, 736)
    fit = Fit.into(sc.xy(), box)
    sc.render(cv, fit)
    if labels:
        top = to_canvas(cam, fit, [0, ext, 2.0])
        cv.text("plane of symmetry", top[0], top[1] - 14, LABEL - 2, C("ink_muted"), "middle")
        for k in (1, 2):
            below(cv, cam, fit, slice_rim(dome, k), f"$k = {k}$", MATH, C("ink"), 40)
    return cv


@labelled("half-slices", "The two symmetrical half-slices, drawn apart at the plane of symmetry")
def ill_half_slices(labels):
    cv = Canvas(1000, 580)
    dome = Dome()
    cam = Camera(az=-116, el=22)
    sc = Scene(cam)
    g = 0.38
    draw_shaded(sc, dome, dome.cells(1), glass_k1, offset=(-g / 2, 0, 0))
    draw_shaded(sc, dome, dome.cells(2), glass_k2, offset=(g / 2, 0, 0))
    # the plane of symmetry: a faint cut face in the gap, in wedges so it sorts
    ph = np.linspace(0, PI, dome.rows + 1)
    for p0, p1 in zip(ph[:-1], ph[1:]):
        arc = dome.P(PI / 2, np.linspace(p0, p1, 4), 1.0)
        sc.poly(np.vstack([[0.0, 0.0, 0.0], arc]), fill=C("accent_soft"), fo=0.45)
    rim = dome.P(PI / 2, np.linspace(0, PI, 97), 1.0)
    sc.line(np.vstack([rim, rim[:1]]), bias=0.05, stroke=C("accent"), sw=1.2, so=0.85,
            dash=(6.0, 4.0))
    box = (24, 64, 976, 500) if labels else (24, 24, 976, 556)
    fit = Fit.into(sc.xy(), box)
    sc.render(cv, fit)
    if labels:
        top = to_canvas(cam, fit, dome.P(PI / 2, PI / 2, 1.0))
        cv.line([(top[0], top[1] - 6), (top[0], 44)], C("accent"), sw=1.0, so=0.7)
        cv.text("plane of symmetry", top[0], 36, LABEL - 1, C("accent_deep"), "middle")
        for k in (1, 2):
            rim = slice_rim(dome, k, ((-1 if k == 1 else 1) * g / 2, 0, 0))
            below(cv, cam, fit, rim, f"$k = {k}$", MATH, C("ink"))
    return cv


def level_legend(cv: Canvas, x: float, y: float, top: int = 11, w: float = 22, gap: float = 3):
    cv.text("installation level", x, y - 12, LABEL - 2, C("ink_muted"))
    for lv in range(top + 1):
        cv.poly([(x + lv * (w + gap), y), (x + lv * (w + gap) + w, y),
                 (x + lv * (w + gap) + w, y + w), (x + lv * (w + gap), y + w)],
                fill=level_paint(lv, top), stroke=C("ink"), sw=0.6, so=0.4)
    cv.text(r"$\ell = 0$", x + w / 2, y + w + 24, MATH - 3, C("ink"), "middle")
    cv.text(rf"$\ell = {top}$", x + top * (w + gap) + w / 2, y + w + 24, MATH - 3,
            C("ink"), "middle")
    ax, bx = x + w + 30, x + top * (w + gap) - 24
    cv.arrow((ax, y + w + 17), (bx, y + w + 17), C("ink_faint"), sw=1.2, head=7)


@labelled("levels", "Installation levels in half-slice 1, counted as courses from the "
          "springing to the crown; half-slice 2 waits")
def ill_levels(labels):
    cv = Canvas(1000, 620)
    dome = Dome()
    cam = Camera(**SIDE_CAM)
    sc = Scene(cam)
    draw_shaded(sc, dome, dome.cells(1), lambda i, j: level_paint(dome.level_of(j)),
                glass_op=0.9, ghost=C("ink_faint"))
    box = (24, 24, 976, 470) if labels else (24, 24, 976, 596)
    fit = Fit.into(sc.xy(), box)
    sc.render(cv, fit)
    if labels:
        for k, paint in ((1, C("ink")), (2, C("ink_faint"))):
            below(cv, cam, fit, slice_rim(dome, k), f"$k = {k}$", MATH, paint, 30)
        level_legend(cv, 40, 548)
    return cv


@labelled("levels-plan", "Installation levels in plan: twelve courses in half-slice 1, "
          "half-slice 2 still to come")
def ill_levels_plan(labels):
    cv = Canvas(700, 800)
    dome = Dome()
    cam = Camera(az=-90, el=90, target=(0, 0, 0))
    sc = Scene(cam)
    draw_shaded(sc, dome, dome.cells(1), lambda i, j: level_paint(dome.level_of(j)),
                glass_op=0.9, ghost=C("ink_faint"), shadow=False)
    ext = dome.b * 1.06
    sc.line(np.array([[0.0, -ext, 2.0], [0.0, ext, 2.0]]), stroke=C("ink_muted"),
            sw=1.2, so=0.9, dash=(8.0, 6.0))
    box = (30, 30, 670, 640) if labels else (24, 24, 676, 776)
    fit = Fit.into(sc.xy(), box)
    sc.render(cv, fit)
    if labels:
        for k, paint in ((1, C("ink")), (2, C("ink_faint"))):
            below(cv, cam, fit, slice_rim(dome, k), f"$k = {k}$", MATH, paint, 34)
        level_legend(cv, 44, 730)
    return cv


# ---------------------------------------------------------------- the module

def _module_parts(i=7, j=8, depth=0.034, tplate=0.0045, n=8):
    """One module in its own frame: x along the band, y along the course, z out."""
    dome = Dome(depth=depth)
    tm, pm = (dome.th[i] + dome.th[i + 1]) / 2, (dome.ph[j] + dome.ph[j + 1]) / 2
    o = dome.P(tm, pm, 1.0)
    nrm = _unit(o / np.array([dome.a, dome.b, dome.c]) ** 2)
    e1 = _unit(dome.P(tm + 1e-4, pm, 1.0) - dome.P(tm - 1e-4, pm, 1.0))
    e1 = _unit(e1 - nrm * (e1 @ nrm))
    e2 = np.cross(nrm, e1)
    M = np.stack([e1, e2, nrm])

    def local(P):
        return (np.asarray(P) - o) @ M.T

    names = {"A": ("m", i, j + 1), "C": ("m", i, j), "B": ("p", i, j), "D": ("p", i + 1, j)}
    plates = {}
    for nm, key in names.items():
        outer = local(dome.plate_edge(*key, 1.0, n))
        inner = local(dome.plate_edge(*key, 1.0 - depth, n))
        plates[nm] = (outer, inner)
    glass = local(dome.ring(i, j, 1.0, n))
    size = float(np.ptp(glass[:, 0]) + np.ptp(glass[:, 1])) / 2
    return plates, glass, tplate, size


def _slab(sc: Scene, outer, inner, t, cam, *, offset=(0, 0, 0), holes=True,
          paint_lo=0.40, paint_hi=0.86, hole_r=0.0034, edge=None):
    """A plate as a thin slab: two faces, a rim, bolt holes on the face you see."""
    edge = edge or C("ink")
    off = np.asarray(offset, float)
    face = np.vstack([outer, inner[::-1]])
    nrm = _unit(newell(face))
    front, back = face + nrm * t / 2 + off, face - nrm * t / 2 + off
    m = len(face)
    for k in range(m):
        q = [front[k], front[(k + 1) % m], back[(k + 1) % m], back[k]]
        b = abs(float(_unit(newell(q)) @ cam.light))
        sc.poly(np.array(q), fill=C("ink", "paper", 0.25 + 0.4 * b), stroke=edge,
                sw=0.5, so=0.5)
    vis = front if (nrm @ cam.d) > 0 else back
    b = abs(float(nrm @ cam.light))
    parts = [(vis, dict(fill=C("ink", "paper", paint_lo + (paint_hi - paint_lo) * b),
                        stroke=edge, sw=0.9, so=0.8))]
    if holes:
        L = len(outer) - 1
        u_ax = _unit(outer[-1] - outer[0])
        v_ax = np.cross(nrm, u_ax)
        a = np.linspace(0, 2 * PI, 18, endpoint=False)
        for u in (0.08, 0.92):
            for v in (0.30, 0.70):
                k = u * L
                k0 = min(int(k), L - 1)
                po = outer[k0] + (outer[k0 + 1] - outer[k0]) * (k - k0)
                pi_ = inner[k0] + (inner[k0 + 1] - inner[k0]) * (k - k0)
                c = po + (pi_ - po) * v
                c = c + (nrm * t / 2 if vis is front else -nrm * t / 2) + off
                ring = c + hole_r * (np.outer(np.cos(a), u_ax) + np.outer(np.sin(a), v_ax))
                parts.append((ring, dict(fill=C("ink", "paper", 0.12), stroke=edge,
                                         sw=0.4, so=0.6)))
    sc.group(parts, bias=1e-5)


def _glass(sc: Scene, glass, *, offset=(0, 0, 0), lift=0.0, reflect=True, fo=0.55):
    off = np.asarray(offset, float) + np.array([0, 0, lift])
    g = glass + off
    parts = [(g, dict(fill=C("accent_soft", "accent", 0.18), fo=fo, stroke=C("accent_deep"),
                      sw=1.1, so=0.8))]
    sc.group(parts, bias=2e-5)
    if reflect:
        c = g.mean(0)
        span = float(np.ptp(glass[:, 0]))
        for dx, ln in ((-0.16, 0.30), (-0.05, 0.18)):
            a = c + np.array([dx * span * 1.6 - ln * span * 0.5, -ln * span * 0.5, 0.0])
            b = c + np.array([dx * span * 1.6 + ln * span * 0.5, ln * span * 0.5, 0.0])
            sc.line(np.array([a, b]) + np.array([0, 0, 0.001]), bias=3e-5,
                    stroke=C("paper"), sw=1.6, so=0.9)


def _module(sc: Scene, cam: Camera, explode=0.0, lift=0.0, holes=True):
    plates, glass, t, size = _module_parts()
    centres = {}
    for nm, (outer, inner) in plates.items():
        c = np.vstack([outer, inner]).mean(0)
        d = np.array([c[0], c[1], 0.0])
        off = _unit(d) * explode * size
        centres[nm] = (c + off, _unit(d), np.vstack([outer, inner]) + off)
        _slab(sc, outer, inner, t, cam, offset=off, holes=holes)
    _glass(sc, glass, lift=lift * size)
    return centres, glass, size


MODULE_CAM = dict(az=-62, el=30, target=(0, 0, 0))


@labelled("module-exploded", "One module: four steel plates, edges A to D, closed by a glass panel")
def ill_module_exploded(labels):
    cv = Canvas(1000, 560)
    cam = Camera(**MODULE_CAM)
    left = Scene(cam)
    _module(left, cam)
    right = Scene(cam)
    lift = 1.05
    centres, glass, size = _module(right, cam, explode=0.30, lift=lift)
    fr = Fit.into(right.xy(), (440, 36, 976, 536))
    left.render(cv, centred(left.xy(), fr.s * 0.62, 190, 300))
    right.render(cv, fr)
    cv.arrow((330, 300), (408, 300), C("ink_faint"), sw=1.6, head=10)
    if labels:
        for nm, (c, d, pts) in centres.items():
            pc, pd = to_canvas(cam, fr, c), to_canvas(cam, fr, c + d * size)
            v = (pd - pc) / (np.linalg.norm(pd - pc) + 1e-9)
            r = float(((fr.map(cam.project(pts)[0]) - pc) @ v).max())
            q = pc + v * (0.55 * r + 16)
            cv.text(nm, q[0], q[1] + 9, 26, C("ink"), "middle", weight="bold")
        gc = fr.map(cam.project(glass + np.array([0, 0, lift * size]))[0])
        top = gc[np.argmin(gc[:, 1])]
        cv.text("glass panel", top[0], top[1] - 14, LABEL, C("accent_deep"), "middle")
    return cv


# ---------------------------------------------------------------- hierarchy and sequence

def _stage_cells(dome: Dome, k: int, top: int):
    return [(i, j) for (i, j) in dome.cells()
            if dome.slice_of(i) < k or (dome.slice_of(i) == k and dome.level_of(j) <= top)]


def _installed(dome: Dome, k: int, top: int):
    def paint(i, j):
        if dome.slice_of(i) == k and dome.level_of(j) == top:
            return C("accent_soft", "accent", 0.55)
        return C("paper_alt", "rule", 0.55)
    return paint


@labelled("hierarchy", "From plate to shell: plate, module, level, half-slice, structure")
def ill_hierarchy(labels):
    cv = Canvas(1280, 290)
    W, G = 204, 65
    xs = [k * (W + G) for k in range(5)]
    top, bot = 16, 232 if labels else 274
    # 1 plate, 2 module: the module's own frame
    mcam = Camera(**MODULE_CAM)
    plates, glass, t, size = _module_parts()
    s1 = Scene(mcam)
    _slab(s1, *plates["A"], t, mcam)
    s2 = Scene(mcam)
    _module(s2, mcam)
    f2 = Fit.into(s2.xy(), (xs[1] + 16, top + 30, xs[1] + W - 16, bot - 20))
    f1 = Fit.into(s1.xy(), (xs[0] + 10, top + 40, xs[0] + W - 10, bot - 30))
    s1.render(cv, centred(s1.xy(), min(f1.s, f2.s * 1.45), xs[0] + W / 2, (top + bot) / 2))
    s2.render(cv, f2)
    # 3 level, 4 half-slice, 5 structure: one camera, one scale
    dome = Dome()
    cam = Camera(**SIDE_CAM)
    ref = Scene(cam)
    draw_shaded(ref, dome, dome.cells(), glass_plain, n=1)
    fits = [Fit.into(ref.xy(), (xs[k] + 6, top, xs[k] + W - 6, bot), valign="center")
            for k in range(2, 5)]
    lv = 3
    s3 = Scene(cam)
    draw_shaded(s3, dome, dome.cells(1), lambda i, j: C("accent_soft", "accent", 0.7)
                if dome.level_of(j) == lv else C("paper_alt", "rule", 0.45), glass_op=0.8, n=1)
    s4 = Scene(cam)
    draw_shaded(s4, dome, dome.cells(1), glass_k1, glass_op=0.75, n=1)
    s5 = Scene(cam)
    draw_shaded(s5, dome, dome.cells(), lambda i, j: glass_k1(i, j) if dome.slice_of(i) == 1
                else glass_k2(i, j), glass_op=0.7, n=1)
    # the half-slice frames keep the shell's scale but sit centred in their boxes
    for sc, fit, k in ((s3, fits[0], 2), (s4, fits[1], 3)):
        m = fit.map(sc.xy())
        dx = xs[k] + W / 2 - (m[:, 0].min() + m[:, 0].max()) / 2
        sc.render(cv, Fit(fit.s, fit.ox + dx, fit.oy))
    s5.render(cv, fits[2])
    ym = (top + bot) / 2
    for k in range(4):
        cv.arrow((xs[k] + W + 12, ym), (xs[k + 1] - 12, ym), C("ink_faint"), sw=1.5, head=8)
    if labels:
        names = ["plate", "module", "level", "half-slice", "structure"]
        for k, nm in enumerate(names):
            cv.text(nm, xs[k] + W / 2, 272, LABEL + 1, C("ink"), "middle")
    return cv


STAGES = [(1, 3), (1, 7), (1, 11), (2, 5), (2, 11)]


def _stage_scene(dome, cam, k, top, sw=0.6, n=3):
    sc = Scene(cam)
    draw_shaded(sc, dome, _stage_cells(dome, k, top), _installed(dome, k, top),
                glass_op=0.75, sw=sw, ghost=C("ink_faint"), ghost_sw=0.5, ghost_so=0.45,
                ghost_dash=None, n=n)
    return sc


@labelled("assembly-stages", "Site assembly in the order precedence allows: level by level "
          "within half-slice 1, then half-slice 2")
def ill_assembly_stages(labels):
    cv = Canvas(1280, 300)
    dome = Dome()
    cam = Camera(**SIDE_CAM)
    ref = Scene(cam)
    draw_shaded(ref, dome, dome.cells(), glass_plain)
    W, G = 240, 20
    bot = 212 if labels else 284
    for n, (k, top) in enumerate(STAGES):
        x0 = n * (W + G)
        fit = Fit.into(ref.xy(), (x0 + 4, 14, x0 + W - 4, bot), valign="bottom")
        _stage_scene(dome, cam, k, top, sw=0.45, n=1).render(cv, fit)
    if labels:
        y = 240
        cv.line([(20, y), (1256, y)], C("ink_faint"), sw=1.1)
        cv.arrow((1236, y), (1262, y), C("ink_faint"), sw=1.1, head=8)
        for n, (k, top) in enumerate(STAGES):
            cx = n * (W + G) + W / 2
            cv.line([(cx, y - 5), (cx, y + 5)], C("ink_muted"), sw=1.4)
            cv.text(rf"$k = {k},\ \ell \leq {top}$", cx, y + 34, MATH - 2, C("ink"), "middle")
    return cv


def _stage_frame(n):
    k, top = STAGES[n]

    def fn():
        cv = Canvas(480, 330)
        dome = Dome()
        cam = Camera(**SIDE_CAM)
        ref = Scene(cam)
        draw_shaded(ref, dome, dome.cells(), glass_plain)
        fit = Fit.into(ref.xy(), (16, 16, 464, 314), valign="bottom")
        _stage_scene(dome, cam, k, top).render(cv, fit)
        return cv
    return fn


for _n, (_k, _t) in enumerate(STAGES):
    illustration(f"assembly-stage-{_n + 1}",
                 f"Assembly stage {_n + 1}: half-slice {_k} up to level {_t}")(_stage_frame(_n))


# ---------------------------------------------------------------- pictograms

ISW = 2.4          # icon stroke, in the 96-unit icon box
INK, ACC, FILL, SOFT = C("ink"), C("accent"), C("paper"), C("accent_soft")


class Pen:
    """Draw in a 96-unit icon box, placed anywhere on a Canvas."""

    def __init__(self, cv: Canvas, ox=0.0, oy=0.0, s=1.0):
        self.cv, self.ox, self.oy, self.s = cv, ox, oy, s

    def T(self, pts):
        return np.asarray(pts, float) * self.s + np.array([self.ox, self.oy])

    def poly(self, pts, fill=None, stroke=INK, sw=ISW, **kw):
        self.cv.poly(self.T(pts), fill=fill, stroke=stroke, sw=sw * self.s, **kw)

    def line(self, pts, stroke=INK, sw=ISW, **kw):
        self.cv.line(self.T(pts), stroke, sw * self.s, **kw)

    def dashed(self, pts, stroke=INK, sw=ISW, on=4.0, off=3.5, so=1.0):
        self.cv.dashed(self.T(pts), stroke, sw * self.s, so, on * self.s, off * self.s)

    def circle(self, cx, cy, r, n=40, **kw):
        a = np.linspace(0, 2 * PI, n, endpoint=False)
        self.poly(np.column_stack([cx + r * np.cos(a), cy + r * np.sin(a)]), **kw)


def iso(x, y, z, s=19.0, cx=48.0, cy=58.0):
    return (cx + (x - y) * 0.866 * s, cy + (x + y) * 0.5 * s - z * s)


def iso_frame(pen: Pen, x0, y0, z0, w, d, h, t, *, s=19.0, cx=48.0, cy=58.0,
              stroke=INK, glass=True, sw=ISW):
    """A module in isometric: four mitred plates, glass tint in the opening."""
    def P(x, y, z):
        return iso(x, y, z, s, cx, cy)
    x1, y1, z1 = x0 + w, y0 + d, z0 + h
    a0, b0, a1, b1 = x0 + t, y0 + t, x1 - t, y1 - t
    shade = C("ink", "paper", 0.78)
    pen.poly([P(a0, b0, z1), P(a0, b1, z1), P(a0, b1, z0), P(a0, b0, z0)], fill=shade,
             stroke=stroke, sw=sw * 0.7)
    pen.poly([P(a0, b0, z1), P(a1, b0, z1), P(a1, b0, z0), P(a0, b0, z0)], fill=shade,
             stroke=stroke, sw=sw * 0.7)
    if glass:
        pen.poly([P(a0, b0, z1), P(a1, b0, z1), P(a1, b1, z1), P(a0, b1, z1)], fill=SOFT,
                 fo=0.85, stroke=None)
    ring = [[P(x0, y0, z1), P(x0, y1, z1), P(a0, b1, z1), P(a0, b0, z1)],
            [P(x0, y0, z1), P(x1, y0, z1), P(a1, b0, z1), P(a0, b0, z1)],
            [P(x1, y0, z1), P(x1, y1, z1), P(a1, b1, z1), P(a1, b0, z1)],
            [P(x0, y1, z1), P(x1, y1, z1), P(a1, b1, z1), P(a0, b1, z1)]]
    for q in ring:
        pen.poly(q, fill=FILL, stroke=stroke, sw=sw * 0.8)
    pen.poly([P(x1, y0, z0), P(x1, y1, z0), P(x1, y1, z1), P(x1, y0, z1)], fill=FILL,
             stroke=stroke, sw=sw)
    pen.poly([P(x0, y1, z0), P(x1, y1, z0), P(x1, y1, z1), P(x0, y1, z1)],
             fill=C("ink", "paper", 0.88), stroke=stroke, sw=sw)


def iso_slab(pen: Pen, z, *, s=19.0, cx=48.0, cy=58.0, r=1.1, h=0.22, stroke=INK,
             fill=FILL, sw=ISW):
    def P(x, y, zz):
        return iso(x, y, zz, s, cx, cy)
    pen.poly([P(r, -r, z - h), P(r, r, z - h), P(r, r, z), P(r, -r, z)], fill=fill,
             stroke=stroke, sw=sw)
    pen.poly([P(-r, r, z - h), P(r, r, z - h), P(r, r, z), P(-r, r, z)],
             fill=C("ink", "paper", 0.88), stroke=stroke, sw=sw)
    pen.poly([P(-r, -r, z), P(r, -r, z), P(r, r, z), P(-r, r, z)], fill=fill,
             stroke=stroke, sw=sw)


def spark(pen: Pen, cx, cy, r=9.0, paint=ACC, n=6, a0=0.0):
    for k in range(n):
        a = a0 + 2 * PI * k / n
        pen.line([(cx + 0.35 * r * math.cos(a), cy + 0.35 * r * math.sin(a)),
                  (cx + r * math.cos(a), cy + r * math.sin(a))], paint, sw=2.0)


def elev_dome(pen: Pen, cx, base, rx, ry, *, meridians=3, bands=6, stroke=INK, sw=ISW,
              grid_sw=1.4, fill=None, solid_upto=None):
    """The shell in side elevation: meridians are half-ellipses, parallels verticals."""
    a = np.linspace(0, PI, 61)
    out = np.column_stack([cx + rx * np.cos(a), base - ry * np.sin(a)])
    if fill is not None:
        pen.poly(out, fill=fill, stroke=None)
    for m in range(1, meridians + 1):
        rym = ry * math.sin(PI / 2 * m / (meridians + 1))
        pen.line(np.column_stack([cx + rx * np.cos(a), base - rym * np.sin(a)]), stroke,
                 sw=grid_sw, so=0.75)
    for q in range(1, bands):
        x = cx - rx * math.cos(PI * q / bands)
        h = ry * math.sqrt(max(0.0, 1 - ((x - cx) / rx) ** 2))
        pen.line([(x, base), (x, base - h)], stroke, sw=grid_sw, so=0.75)
    pen.line(out, stroke, sw=sw)


def icon(name, label):
    def deco(fn):
        def draw():
            cv = Canvas(96, 96)
            fn(Pen(cv))
            return cv
        REGISTRY[f"icon-{name}"] = (draw, label, 4.0, "paper")
        ICONS[name] = fn
        return fn
    return deco


ICONS: dict[str, object] = {}


@icon("cutting", "Plate cutting: a profile cut from steel sheet")
def icon_cutting(p: Pen):
    iso_slab(p, 0.0, cy=62)
    cut = np.array([iso(x, y, 0.0, cy=62) for x, y in
                    [(-0.75, 0.55), (-0.35, 0.05), (0.05, -0.30), (0.45, -0.50), (0.80, -0.55)]])
    t = np.linspace(0, 1, 40)
    pts = np.array([np.interp(t * 4, np.arange(5), cut[:, 0]),
                    np.interp(t * 4, np.arange(5), cut[:, 1])]).T
    p.line(pts[:25], ACC, sw=2.8)
    p.dashed(pts[24:], C("ink_muted"), sw=1.8, on=3.0, off=2.6)
    tip = pts[24]
    p.poly([(tip[0] - 5, tip[1] - 30), (tip[0] + 5, tip[1] - 30), (tip[0] + 5, tip[1] - 17),
            (tip[0] + 2, tip[1] - 11), (tip[0] - 2, tip[1] - 11), (tip[0] - 5, tip[1] - 17)],
           fill=FILL, sw=2.2)
    p.line([(tip[0], tip[1] - 42), (tip[0], tip[1] - 30)], INK, sw=2.2)
    p.line([(tip[0], tip[1] - 10), (tip[0], tip[1] - 2)], ACC, sw=2.2)
    spark(p, tip[0], tip[1], r=8, n=5, a0=-PI / 10)


@icon("plate-store", "Plate store: cut plates held in stock")
def icon_plate_store(p: Pen):
    for n in range(4):
        iso_slab(p, 0.40 * n, cy=70, r=1.05, h=0.14, stroke=ACC if n == 3 else INK,
                 sw=ISW if n == 3 else 2.0)


@icon("module", "A module: four plates and a glass panel")
def icon_module(p: Pen):
    iso_frame(p, -1.0, -1.0, 0.0, 2.0, 2.0, 0.55, 0.26, cy=54)


@icon("welding", "Module welding: four plates joined into a module")
def icon_welding(p: Pen):
    iso_frame(p, -1.0, -1.0, 0.0, 2.0, 2.0, 0.55, 0.26, cy=60, cx=44)
    c = iso(1.0, 1.0, 0.55, cy=60, cx=44)
    p.line([(c[0] + 34, c[1] - 44), (c[0] + 9, c[1] - 12)], INK, sw=3.2)
    p.line([(c[0] + 9, c[1] - 12), (c[0] + 4, c[1] - 5)], INK, sw=2.0)
    spark(p, c[0] + 1, c[1] - 2, r=10, n=7, a0=0.3)


@icon("module-buffer", "Finished modules waiting for dispatch")
def icon_module_buffer(p: Pen):
    iso_frame(p, -1.0, -1.0, 0.0, 2.0, 2.0, 0.5, 0.26, cy=70, s=17)
    iso_frame(p, -1.0, -1.0, 0.62, 2.0, 2.0, 0.5, 0.26, cy=70, s=17)
    p.circle(76, 22, 11, fill=ACC, stroke=None)
    p.line([(70.5, 22.5), (74.5, 26.5), (82, 18)], FILL, sw=2.6)


@icon("truck", "Truck carrying a module")
def icon_truck(p: Pen):
    p.line([(8, 68), (66, 68)], INK, sw=ISW)
    p.poly([(66, 70), (66, 42), (79, 42), (88, 54), (88, 70)], fill=FILL)
    p.poly([(70, 46), (78, 46), (84, 54), (70, 54)], fill=SOFT, sw=1.8)
    p.poly([(12, 64), (14, 44), (58, 44), (60, 64)], fill=SOFT, stroke=ACC, sw=ISW)
    p.line([(14, 50), (58, 50)], ACC, sw=1.6)
    p.line([(26, 50), (27, 64)], ACC, sw=1.6)
    p.line([(46, 50), (45, 64)], ACC, sw=1.6)
    p.line([(8, 64), (66, 64)], INK, sw=ISW)
    for x in (22, 38, 78):
        p.circle(x, 74, 7, fill=FILL)
        p.circle(x, 74, 2.2, fill=INK, stroke=None)


@icon("warehouse", "Warehouse holding modules")
def icon_warehouse(p: Pen):
    p.poly([(12, 84), (12, 40), (48, 18), (84, 40), (84, 84)], fill=FILL)
    p.poly([(30, 84), (30, 52), (66, 52), (66, 84)], fill=C("paper_alt"))
    p.poly([(34, 84), (35, 72), (61, 72), (62, 84)], fill=SOFT, stroke=ACC, sw=2.0)
    p.poly([(38, 72), (39, 62), (57, 62), (58, 72)], fill=SOFT, stroke=ACC, sw=2.0)
    p.line([(4, 84), (92, 84)], INK, sw=ISW)


@icon("site-store", "Modules staged on site")
def icon_site_store(p: Pen):
    elev_dome(p, 64, 82, 26, 26, meridians=2, bands=5)
    p.poly([(6, 82), (7, 70), (31, 70), (32, 82)], fill=SOFT, stroke=ACC, sw=2.0)
    p.poly([(10, 70), (11, 59), (27, 59), (28, 70)], fill=SOFT, stroke=ACC, sw=2.0)
    p.line([(2, 82), (94, 82)], INK, sw=ISW)


@icon("crane", "Crane placing a module on the shell")
def icon_crane(p: Pen):
    elev_dome(p, 64, 86, 27, 24, meridians=2, bands=5, grid_sw=1.2)
    p.line([(18, 86), (18, 14)], INK, sw=ISW)
    p.line([(26, 86), (26, 14)], INK, sw=ISW)
    for y in range(22, 86, 12):
        p.line([(18, y), (26, y - 8)], INK, sw=1.3)
    p.line([(10, 14), (90, 14)], INK, sw=ISW)
    p.line([(22, 4), (10, 14)], INK, sw=1.4)
    p.line([(22, 4), (90, 14)], INK, sw=1.4)
    p.poly([(10, 14), (17, 14), (17, 21), (10, 21)], fill=INK, stroke=INK, sw=1.2)
    p.line([(64, 14), (64, 33)], INK, sw=1.4)
    p.poly([(54, 44), (55, 34), (73, 34), (74, 44)], fill=SOFT, stroke=ACC, sw=2.0)
    p.line([(4, 86), (92, 86)], INK, sw=ISW)


@icon("dome", "The finished shell")
def icon_dome(p: Pen):
    elev_dome(p, 48, 76, 38, 34, meridians=3, bands=7)
    p.line([(4, 76), (92, 76)], INK, sw=ISW)


CHAIN = ["cutting", "plate-store", "welding", "module-buffer", "truck", "warehouse",
         "truck", "site-store", "crane"]


@illustration("chain-strip", "The supply chain as pictograms: cutting, plate store, welding, "
              "module buffer, truck, warehouse, truck, site store, crane", png_scale=2.0)
def ill_chain_strip():
    cv = Canvas(1280, 112)
    step = (1280 - 96) / (len(CHAIN) - 1)
    for k, nm in enumerate(CHAIN):
        ICONS[nm](Pen(cv, k * step, 8, 1.0))
        if k:
            a = (k - 1) * step + 96 + 9
            cv.arrow((a, 56), (k * step - 9, 56), C("ink_faint"), sw=1.5, head=7)
    return cv


# ---------------------------------------------------------------- gridshell types

def _lattice(sc: Scene, paint):
    A, B = 1.55, 1.0

    def inside(x, y):
        return (np.abs(x / A) ** 2.5 + np.abs(y / B) ** 2.5) < 1

    def z(x, y):
        r = np.clip(1 - (np.abs(x / A) ** 2.5 + np.abs(y / B) ** 2.5), 0, None)
        hump = (0.45 + 0.55 * np.exp(-((x + 0.55) ** 2 + (y - 0.05) ** 2) / 0.40)
                + 0.35 * np.exp(-((x - 0.75) ** 2 + (y + 0.2) ** 2) / 0.22))
        return 0.95 * r ** 0.5 * hump

    t = np.linspace(-3, 3, 400)
    lines = []
    for c in np.arange(-2.6, 2.61, 0.15):
        for sgn in (1, -1):
            x, y = t / math.sqrt(2) + c / math.sqrt(2) * sgn, sgn * t / math.sqrt(2) - c / math.sqrt(2)
            m = inside(x, y)
            idx = np.where(m)[0]
            if len(idx) < 2:
                continue
            for run in np.split(idx, np.where(np.diff(idx) > 1)[0] + 1):
                if len(run) > 1:
                    lines.append(np.column_stack([x[run], y[run], z(x[run], y[run])]))
    a = np.linspace(0, 2 * PI, 200)
    ca, sa = np.cos(a), np.sin(a)
    rim = np.column_stack([A * np.sign(ca) * np.abs(ca) ** 0.8, B * np.sign(sa) * np.abs(sa) ** 0.8,
                           np.zeros_like(a)])
    allp = np.vstack(lines + [rim])
    zr = depth_range(sc.cam, allp)
    for L in lines:
        sc.fade_line(L, zr, 1.0, 0.22, stroke=paint, sw=1.0)
    sc.fade_line(rim, zr, 1.0, 0.35, stroke=paint, sw=1.6)


def _single_layer(sc: Scene, paint):
    A, B, H0, H = 1.35, 0.9, 0.14, 0.62

    def z(x, y):
        return H0 + H * np.cos(PI * x / (2 * A)) ** 0.8 * np.cos(PI * y / (2 * B)) ** 0.8

    lines = []
    for x in np.linspace(-A, A, 15):
        y = np.linspace(-B, B, 60)
        lines.append(np.column_stack([np.full_like(y, x), y, z(np.full_like(y, x), y)]))
    for y in np.linspace(-B, B, 11):
        x = np.linspace(-A, A, 80)
        lines.append(np.column_stack([x, np.full_like(x, y), z(x, np.full_like(x, y))]))
    xs, ys = np.linspace(-A, A, 15), np.linspace(-B, B, 11)
    for k in range(-10, 15):
        pts = [(xs[i], ys[i - k]) for i in range(15) if 0 <= i - k < 11]
        if len(pts) > 1:
            P = np.array(pts)
            dense = []
            for (x0, y0), (x1, y1) in zip(P[:-1], P[1:]):
                u = np.linspace(0, 1, 6)[:-1]
                dense += [(x0 + (x1 - x0) * v, y0 + (y1 - y0) * v) for v in u]
            dense.append(tuple(P[-1]))
            D = np.array(dense)
            lines.append(np.column_stack([D, z(D[:, 0], D[:, 1])]))
    walls = []
    for (x0, y0), (x1, y1) in (((-A, -B), (A, -B)), ((A, -B), (A, B)), ((A, B), (-A, B)),
                               ((-A, B), (-A, -B))):
        walls.append(np.array([[x0, y0, 0], [x1, y1, 0]]))
        walls.append(np.array([[x0, y0, H0], [x1, y1, H0]]))
        walls.append(np.array([[x0, y0, 0], [x0, y0, H0]]))
    zr = depth_range(sc.cam, np.vstack(lines))
    for L in lines:
        sc.fade_line(L, zr, 1.0, 0.22, stroke=paint, sw=0.9)
    for L in walls:
        dense = np.linspace(L[0], L[1], 20)
        sc.fade_line(dense, zr, 0.9, 0.3, stroke=paint, sw=1.5)


def _modular(sc: Scene, paint):
    dome = Dome(bands=6, rows=16, depth=0.06)
    draw_lines(sc, dome, paint, sw=1.0, near=1.0, far=0.2, inner=0.6)


TYPES = [("elastic", "Elastic timber lattice: laths bent into shape on site", _lattice,
          dict(az=-58, el=30)),
         ("single-layer", "Single-layer steel and glass grid over a courtyard", _single_layer,
          dict(az=-56, el=30)),
         ("modular", "Modular box gridshell: prefabricated modules, a shell with depth", _modular,
          dict(az=-128, el=22))]


def _type_scene(fn, cam):
    sc = Scene(Camera(**cam))
    fn(sc, C("ink"))
    return sc


for _nm, _lb, _fn, _cam in TYPES:
    def _draw(fn=_fn, cam=_cam):
        cv = Canvas(420, 300)
        sc = _type_scene(fn, cam)
        sc.render(cv, Fit.into(sc.xy(), (16, 16, 404, 284)))
        return cv
    illustration(f"type-{_nm}", _lb)(_draw)


@labelled("gridshell-types", "Three kinds of gridshell: elastic lattice, single-layer grid, "
          "modular box shell")
def ill_gridshell_types(labels):
    cv = Canvas(1280, 360)
    W = 1280 / 3
    bot = 300 if labels else 344
    for k, (_, _, fn, cam) in enumerate(TYPES):
        sc = _type_scene(fn, cam)
        sc.render(cv, Fit.into(sc.xy(), (k * W + 24, 16, (k + 1) * W - 24, bot)))
    if labels:
        for k, nm in enumerate(["elastic lattice", "single-layer grid", "modular box shell"]):
            cv.text(nm, k * W + W / 2, 336, LABEL + 1, C("accent_deep") if k == 2 else C("ink"),
                    "middle")
    return cv


# ================================================================== output

def write(name: str, fast: bool = False, themes=None) -> None:
    fn, label, png_scale, _ = REGISTRY[name]
    cv = fn()
    (OUT / "themeable").mkdir(parents=True, exist_ok=True)
    (OUT / "themeable" / f"{name}.svg").write_text(cv.svg(None, name, label), encoding="utf-8")
    if fast:
        return
    import io
    import pymupdf
    from PIL import Image
    for th in themes or THEMES:
        d = OUT / th
        d.mkdir(parents=True, exist_ok=True)
        svg = cv.svg(th, name, label)
        (d / f"{name}.svg").write_text(svg, encoding="utf-8")
        doc = pymupdf.open(stream=svg.encode("utf-8"), filetype="svg")
        pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(png_scale, png_scale), alpha=True)
        # 256-colour palette: indistinguishable on these flat drawings, a fifth the size
        im = Image.open(io.BytesIO(pix.tobytes("png")))
        im = im.quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
        dpi = round(96 * png_scale)
        im.save(d / f"{name}.png", optimize=True, dpi=(dpi, dpi))
        (d / f"{name}.pdf").write_bytes(doc.convert_to_pdf())
        doc.close()


SECTIONS = [
    ("The shell", ["dome", "dome-plan", "half-slices"]),
    ("Precedence and sequence", ["levels", "levels-plan", "assembly-stages", "assembly-stage-"]),
    ("Plate to structure", ["module-exploded", "hierarchy"]),
    ("Supply chain", ["chain-strip", "icon-"]),
    ("Hero ground", ["cover-16x9", "dome-hero", "band", "pattern-plan"]),
    ("Gridshell types", ["gridshell-types", "type-"]),
]


def write_gallery() -> Path:
    """illustrations/index.html: every themeable SVG inlined, themes switchable.

    It is the same mechanism a deck uses -- data-theme on <html>, colours as
    var(--c-*) -- so if an illustration looks right here in all five themes,
    it will look right inlined in a deck.
    """
    default = TOKENS["default_theme"]
    css = []
    for th in THEMES:
        sel = f':root,[data-theme="{th}"]' if th == default else f'[data-theme="{th}"]'
        body = ";".join(f"--c-{k.replace('_', '-')}:{v['value']}"
                        for k, v in TOKENS["themes"][th]["color"].items())
        css.append(f"{sel}{{{body}}}")
    fam = TOKENS["type"]["family_sans"]["value"]
    mono = TOKENS["type"]["family_mono"]["value"]
    placed, html = set(), []
    for title, prefixes in SECTIONS:
        names = [n for n in REGISTRY
                 if any(n == p or (p.endswith("-") and n.startswith(p)) or n == p + "-bare"
                        for p in prefixes) and n not in placed]
        placed.update(names)
        cards = []
        for n in names:
            f = OUT / "themeable" / f"{n}.svg"
            if not f.is_file():
                continue
            svg = f.read_text(encoding="utf-8").split("\n", 1)[1]
            fn, label, _, ground = REGISTRY[n]
            w, h = (int(v) for v in svg.split('viewBox="0 0 ', 1)[1].split('"', 1)[0].split())
            kind = "icon" if n.startswith("icon-") else ("wide" if w / h > 2.4 else "")
            links = " ".join(f'<a data-ext="{e}" href="{default}/{n}.{e}">{e}</a>'
                             for e in ("svg", "png", "pdf"))
            cards.append(
                f'<figure class="card {kind}"><div class="ground ground--{ground}">{svg}</div>'
                f'<figcaption><code>{n}</code><span class="lab">{label}</span>'
                f'<span class="files">{links} <a href="themeable/{n}.svg">themeable</a>'
                f'</span></figcaption></figure>')
        html.append(f'<section><h2>{title}</h2><div class="grid">{"".join(cards)}</div></section>')
    sw = "".join(
        f'<button data-t="{th}" title="{TOKENS["themes"][th]["label"]}" style="background:'
        f'linear-gradient(135deg,{token(th, "hero_bg")} 50%,{token(th, "accent")} 50%)"></button>'
        for th in THEMES)
    page = f"""<!doctype html>
<!-- GENERATED by pictures/make_illustrations.py - DO NOT EDIT -->
<html lang="en" data-theme="{default}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Gridshell illustrations</title>
<style>
{"".join(css)}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--c-paper-alt);color:var(--c-ink);font-family:{fam};
  line-height:1.4}}
header{{position:sticky;top:0;z-index:2;display:flex;align-items:center;gap:16px;
  flex-wrap:wrap;padding:14px 24px;background:var(--c-paper);
  border-bottom:1px solid var(--c-rule)}}
header h1{{font-size:20px;margin:0;font-weight:600}}
header p{{margin:0;color:var(--c-ink-muted);font-size:14px;flex:1 1 320px}}
.sw{{display:flex;gap:6px}}
.sw button{{width:26px;height:26px;border-radius:50%;border:2px solid var(--c-rule);
  cursor:pointer;padding:0}}
.sw button[aria-pressed="true"]{{border-color:var(--c-ink);outline:2px solid var(--c-accent);
  outline-offset:1px}}
main{{padding:8px 24px 48px;max-width:1500px;margin:0 auto}}
h2{{font-size:15px;letter-spacing:.06em;text-transform:uppercase;color:var(--c-ink-muted);
  margin:28px 0 12px;font-weight:600}}
.grid{{display:grid;align-items:start;grid-template-columns:repeat(auto-fill,minmax(min(100%,380px),1fr));
  gap:16px}}
.card{{margin:0;background:var(--c-paper);border:1px solid var(--c-rule);border-radius:6px;
  overflow:hidden;display:flex;flex-direction:column}}
.card.wide{{grid-column:1/-1}}
.card.icon{{max-width:220px}}
.ground{{padding:10px;display:flex;align-items:center;justify-content:center;flex:1}}
.ground--paper{{background:var(--c-paper)}}
.ground--hero{{background:linear-gradient(135deg,var(--c-hero-bg) 0%,var(--c-hero-bg2) 100%)}}
.ground svg{{width:100%;height:auto;display:block}}
.card.icon svg{{width:96px}}
figcaption{{padding:10px 12px;border-top:1px solid var(--c-rule);font-size:13px;
  display:flex;flex-direction:column;gap:4px}}
figcaption code{{font-family:{mono};font-size:13px;color:var(--c-accent-deep)}}
.lab{{color:var(--c-ink-muted)}}
.files a{{color:var(--c-accent);margin-right:8px;text-decoration:none;font-family:{mono};
  font-size:12px}}
.files a:hover{{text-decoration:underline}}
</style>
</head>
<body>
<header><h1>Gridshell illustrations</h1>
<p>Every drawing inlined as its themeable SVG. Switch the palette with the swatches or
<kbd>T</kbd>; the links fetch the fixed-colour files of the palette shown.</p>
<div class="sw">{sw}</div></header>
<main>{"".join(html)}</main>
<script>
(function () {{
  var themes = {json.dumps(THEMES)};
  function set(t) {{
    document.documentElement.setAttribute("data-theme", t);
    document.querySelectorAll(".sw button").forEach(function (b) {{
      b.setAttribute("aria-pressed", b.dataset.t === t ? "true" : "false");
    }});
    document.querySelectorAll("a[data-ext]").forEach(function (a) {{
      a.href = a.getAttribute("href").replace(/^[a-z]+\\//, t + "/");
    }});
    try {{ localStorage.setItem("gridshell-illus-theme", t); }} catch (e) {{}}
  }}
  var start = location.hash.slice(1);
  if (themes.indexOf(start) < 0) {{
    try {{ start = localStorage.getItem("gridshell-illus-theme"); }} catch (e) {{ start = null; }}
  }}
  set(themes.indexOf(start) >= 0 ? start : "{default}");
  document.querySelectorAll(".sw button").forEach(function (b) {{
    b.addEventListener("click", function () {{ set(b.dataset.t); }});
  }});
  document.addEventListener("keydown", function (e) {{
    if (e.key !== "t" && e.key !== "T") return;
    var cur = document.documentElement.getAttribute("data-theme");
    set(themes[(themes.indexOf(cur) + 1) % themes.length]);
  }});
}})();
</script>
</body>
</html>
"""
    path = OUT / "index.html"
    path.write_text(page, encoding="utf-8")
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("names", nargs="*", help="illustration names (prefix match)")
    ap.add_argument("--fast", action="store_true", help="themeable SVGs only")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--themes", default="", help="comma list; default all five")
    a = ap.parse_args(argv)
    if a.list:
        for k, v in REGISTRY.items():
            print(f"{k:28s} {v[1]}")
        return 0
    names = [k for k in REGISTRY if not a.names or any(k.startswith(p) for p in a.names)]
    themes = [t for t in a.themes.split(",") if t] or None
    for t in themes or []:
        if t not in THEMES:
            ap.error(f"unknown theme {t!r}; have {', '.join(THEMES)}")
    for k in names:
        write(k, a.fast, themes)
        print("wrote", k)
    print("wrote", write_gallery().relative_to(HERE))
    return 0


if __name__ == "__main__":
    sys.exit(main())
