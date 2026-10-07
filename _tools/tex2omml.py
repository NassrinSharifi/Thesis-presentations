"""LaTeX maths -> Office Math (OMML), for native PowerPoint equations.

    python _tools/tex2omml.py "\\sum_{t \\in \\set{T}} x_{mkt} = 1"      # prints OMML
    python _tools/tex2omml.py --file 2026-09-11/figures/math-cut.tex

to_pptx.py calls to_omml() for every equation whose LaTeX source sits next
to its SVG (figures/math-<name>.tex, which tex2svg.py writes). The result is
a real PowerPoint equation: click it, and the equation editor opens on
sums, fractions, scripts and an aligned array -- nothing is a picture.

WHY A CONVERTER OF ITS OWN, and not MathML + Microsoft's MML2OMML.XSL:
that route needs Office's own XSL file on the machine, produces Word's
flavour of OMML (w:rPr), and turns `aligned` into an unaligned matrix. The
subset of LaTeX a formulation slide uses is small and fixed, so it is
parsed directly, and anything outside it fails loudly -- an equation that
silently lost a term would be worse than no equation.

What is supported: scripts, \\sum/\\prod with limits, \\frac, \\text /
\\textbf / \\mathrm / \\mathbf / \\mathcal (and the formulation's \\set,
\\abs, \\vect), \\bar/\\hat/\\tilde, \\overline/\\underline,
\\underbrace/\\overbrace with labels, \\bigl..\\bigr and \\left..\\right
delimiters, \\lceil/\\rceil, Greek, the usual relations and arrows, TeX
spacing, and aligned / align* / array-free multi-line blocks with & columns.

How PowerPoint stores maths, and so how this writes it: every run carries
DrawingML run properties (a:rPr) in Cambria Math, and letters that TeX sets
in italic are stored as Unicode Mathematical Italic characters -- which is
what PowerPoint itself writes when you type an equation.

An `aligned` block becomes an OMML equation array with Office's own
alignment marks, so relation symbols line up across rows the way they do in
the PDF (see Writer.table).
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape, unescape

NS_M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"

MATH_FONT = "Cambria Math"


class TexMathError(ValueError):
    """The LaTeX uses something this converter does not know. Loud on purpose."""


# ====================================================================== #
#  Character tables
# ====================================================================== #

GREEK = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ϵ",
    "varepsilon": "ε", "zeta": "ζ", "eta": "η", "theta": "θ", "vartheta": "ϑ",
    "iota": "ι", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ",
    "pi": "π", "varpi": "ϖ", "rho": "ρ", "varrho": "ϱ", "sigma": "σ",
    "varsigma": "ς", "tau": "τ", "upsilon": "υ", "phi": "ϕ", "varphi": "φ",
    "chi": "χ", "psi": "ψ", "omega": "ω",
    # capitals are upright in TeX, and stay upright here
    "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ",
    "Pi": "Π", "Sigma": "Σ", "Upsilon": "Υ", "Phi": "Φ", "Psi": "Ψ",
    "Omega": "Ω",
}

# symbol -> (character, kind). kind: 'rel' breaks an n-ary body; 'op' too.
SYMBOLS = {
    "leq": ("≤", "rel"), "le": ("≤", "rel"), "geq": ("≥", "rel"),
    "ge": ("≥", "rel"), "neq": ("≠", "rel"), "ne": ("≠", "rel"),
    "approx": ("≈", "rel"), "equiv": ("≡", "rel"), "sim": ("∼", "rel"),
    "in": ("∈", "rel"), "notin": ("∉", "rel"), "subseteq": ("⊆", "rel"),
    "subset": ("⊂", "rel"), "to": ("→", "rel"), "rightarrow": ("→", "rel"),
    "Rightarrow": ("⇒", "rel"), "Longrightarrow": ("⟹", "rel"),
    "Leftarrow": ("⇐", "rel"), "Longleftrightarrow": ("⟺", "rel"),
    "Leftrightarrow": ("⇔", "rel"), "iff": ("⟺", "rel"), "mapsto": ("↦", "rel"),
    "forall": ("∀", "op"), "exists": ("∃", "op"),
    "times": ("×", "op"), "cdot": ("⋅", "op"), "pm": ("±", "op"),
    "cup": ("∪", "op"), "cap": ("∩", "op"), "setminus": ("∖", "op"),
    "infty": ("∞", "ord"), "partial": ("∂", "ord"), "emptyset": ("∅", "ord"),
    "ell": ("ℓ", "ord"), "dots": ("…", "ord"), "ldots": ("…", "ord"),
    "cdots": ("⋯", "ord"), "vdots": ("⋮", "ord"), "prime": ("′", "ord"),
    "lceil": ("⌈", "open"), "rceil": ("⌉", "close"),
    "lfloor": ("⌊", "open"), "rfloor": ("⌋", "close"),
    "langle": ("⟨", "open"), "rangle": ("⟩", "close"),
    "mid": ("∣", "rel"), "colon": (":", "punct"),
    "{": ("{", "open"), "}": ("}", "close"), "|": ("‖", "ord"),
    "%": ("%", "ord"), "#": ("#", "ord"), "&": ("&", "ord"), "_": ("_", "ord"),
}

NARY = {"sum": "∑", "prod": "∏", "coprod": "∐", "bigcup": "⋃", "bigcap": "⋂",
        "int": "∫"}

FUNCS = {"min", "max", "ln", "log", "exp", "sin", "cos", "tan", "lim", "sup",
         "inf", "arg", "det", "deg", "dim", "gcd", "mod"}

SPACES = {",": "\u2006", ":": "\u205f", ">": "\u205f", ";": "\u2005",
          " ": "\u2005", "quad": "\u2003", "qquad": "\u2003\u2003",
          "!": "", "enspace": "\u2002", "thinspace": "\u2006"}

ACCENTS = {"bar": "\u0305", "hat": "\u0302", "tilde": "\u0303", "dot": "\u0307",
           "ddot": "\u0308", "vec": "\u20d7", "check": "\u030c"}

IGNORED = {"displaystyle", "textstyle", "scriptstyle", "limits", "nolimits",
           "relax", "nonumber", "notag", "strut", "big", "Big", "bigg", "Bigg"}

OPEN_DELIMS = {"bigl", "Bigl", "biggl", "Biggl", "left"}
CLOSE_DELIMS = {"bigr", "Bigr", "biggr", "Biggr", "right"}

RELATION_CHARS = set("=<>≤≥≠≈∈∉⊆⊂→⇒⟹⟺⇔∣")
BINARY_CHARS = set("+−-×⋅±∪∩∖/")


def _math_italic(ch: str) -> str:
    """ASCII/Greek letter -> the Mathematical Italic code point PowerPoint stores."""
    if "a" <= ch <= "z":
        return "ℎ" if ch == "h" else chr(0x1D44E + ord(ch) - ord("a"))
    if "A" <= ch <= "Z":
        return chr(0x1D434 + ord(ch) - ord("A"))
    greek = "αβγδεζηθικλμνξοπρςστυφχψω"
    if ch in greek:
        return chr(0x1D6FC + greek.index(ch))
    other = {"ϵ": 0x1D716, "ϑ": 0x1D717, "ϕ": 0x1D719, "ϱ": 0x1D71A, "ϖ": 0x1D71B}
    return chr(other[ch]) if ch in other else ch


_SCRIPT_HOLES = {"B": "ℬ", "E": "ℰ", "F": "ℱ", "H": "ℋ", "I": "ℐ", "L": "ℒ",
                 "M": "ℳ", "R": "ℛ", "e": "ℯ", "g": "ℊ", "o": "ℴ"}


def _script(ch: str) -> str:
    if ch in _SCRIPT_HOLES:
        return _SCRIPT_HOLES[ch]
    if "A" <= ch <= "Z":
        return chr(0x1D49C + ord(ch) - ord("A"))
    if "a" <= ch <= "z":
        return chr(0x1D4B6 + ord(ch) - ord("a"))
    return ch


_BB_HOLES = {"C": "ℂ", "H": "ℍ", "N": "ℕ", "P": "ℙ", "Q": "ℚ", "R": "ℝ", "Z": "ℤ"}


def _blackboard(ch: str) -> str:
    if ch in _BB_HOLES:
        return _BB_HOLES[ch]
    if "A" <= ch <= "Z":
        return chr(0x1D538 + ord(ch) - ord("A"))
    return ch


# ====================================================================== #
#  Tokens
# ====================================================================== #

@dataclass
class Tok:
    kind: str      # 'cmd', 'char', 'open', 'close', 'sub', 'sup', 'amp', 'newline', 'space'
    val: str


_TOKEN_RE = re.compile(r"\\([A-Za-z]+)|\\(.)|([{}^_&])|(\s+)|(.)", re.S)


def tokenize(src: str) -> list[Tok]:
    out: list[Tok] = []
    for m in _TOKEN_RE.finditer(src):
        word, sym, special, ws, ch = m.groups()
        if word:
            out.append(Tok("cmd", word))
        elif sym is not None:
            out.append(Tok("newline", "\\\\") if sym == "\\" else Tok("cmd", sym))
        elif special:
            out.append(Tok({"{": "open", "}": "close", "^": "sup", "_": "sub",
                            "&": "amp"}[special], special))
        elif ws:
            out.append(Tok("space", ws))
        elif ch == "%":
            continue
        else:
            out.append(Tok("char", ch))
    return out


# ====================================================================== #
#  AST
# ====================================================================== #

@dataclass
class Run:
    text: str
    style: str = "var"     # var | up | bold | text | textbold | op | rel
    def plain(self) -> str: return self.text


@dataclass
class Group:
    items: list = field(default_factory=list)


@dataclass
class Script:
    base: object
    sub: object = None
    sup: object = None


@dataclass
class Nary:
    char: str
    sub: object = None
    sup: object = None
    body: object = None
    inline: bool = False


@dataclass
class Frac:
    num: object
    den: object


@dataclass
class Delim:
    beg: str
    end: str
    body: object


@dataclass
class Accent:
    char: str
    body: object


@dataclass
class Bar:
    pos: str
    body: object


@dataclass
class Brace:
    char: str
    pos: str       # bot (underbrace) | top (overbrace)
    body: object
    label: object = None


@dataclass
class Table:
    rows: list     # list[list[Group]]


# ====================================================================== #
#  Parser
# ====================================================================== #

class Parser:
    def __init__(self, src: str):
        self.toks = tokenize(src)
        self.i = 0
        self.textstyle_next = False

    # ------------------------------------------------------------ helpers
    def peek(self, skip_space=True) -> Tok | None:
        j = self.i
        while j < len(self.toks) and skip_space and self.toks[j].kind == "space":
            j += 1
        return self.toks[j] if j < len(self.toks) else None

    def next(self, skip_space=True) -> Tok | None:
        while self.i < len(self.toks) and skip_space and self.toks[self.i].kind == "space":
            self.i += 1
        if self.i >= len(self.toks):
            return None
        t = self.toks[self.i]
        self.i += 1
        return t

    def raw_group(self) -> str:
        """The literal text of a {...} group, for \\text and \\begin names."""
        t = self.next()
        if t is None or t.kind != "open":
            raise TexMathError("expected {")
        depth, out = 1, []
        while self.i < len(self.toks):
            t = self.toks[self.i]
            self.i += 1
            if t.kind == "open":
                depth += 1
            elif t.kind == "close":
                depth -= 1
                if depth == 0:
                    return "".join(out)
            out.append(("\\" + t.val if t.kind == "cmd" else t.val)
                       if t.kind != "newline" else "\\\\")
            if t.kind == "cmd" and re.fullmatch(r"[A-Za-z]+", t.val):
                nxt = self.toks[self.i] if self.i < len(self.toks) else None
                if nxt is not None and nxt.kind == "char" and nxt.val.isalpha():
                    out.append(" ")
        raise TexMathError("unbalanced { in \\text")

    def skip_optional(self):
        """Drop a [..] argument, e.g. the 6pt in \\\\[6pt]."""
        t = self.peek(skip_space=False)
        if t is not None and t.kind == "char" and t.val == "[":
            while True:
                t = self.next(skip_space=False)
                if t is None or (t.kind == "char" and t.val == "]"):
                    return

    def arg(self):
        """One argument: a {group} or a single token."""
        t = self.peek()
        if t is None:
            raise TexMathError("missing argument")
        if t.kind == "open":
            self.next()
            return self.parse_seq(until="close")
        # a bare token: n^L_t is n with sup L and sub t, not n^{L_t}
        return Group(self.parse_atom(scripts=False))

    # -------------------------------------------------------------- core
    def parse(self) -> object:
        g = self.parse_seq(until=None)
        return g

    def parse_seq(self, until: str | None, stop_delim=False) -> Group:
        """Parse until a closing brace (or end), handling & and \\\\ as a table."""
        rows: list[list[Group]] = [[Group()]]
        while True:
            t = self.peek()
            if t is None:
                if until == "close":
                    raise TexMathError("unbalanced {")
                break
            if until == "close" and t.kind == "close":
                self.next()
                break
            if stop_delim and t.kind == "cmd" and t.val in CLOSE_DELIMS:
                break
            if t.kind == "cmd" and t.val == "end":
                break
            if t.kind == "amp":
                self.next()
                rows[-1].append(Group())
                continue
            if t.kind == "newline":
                self.next()
                self.skip_optional()
                rows.append([Group()])
                continue
            rows[-1][-1].items.extend(self.parse_atom())
        if len(rows) == 1 and len(rows[0]) == 1:
            return rows[0][0]
        if rows and all(not c.items for c in rows[-1]):
            rows.pop()                       # a trailing \\ ends no row
        return Group([Table(rows)])

    def parse_atom(self, scripts: bool = True) -> list:
        """One atom, then its scripts. scripts=False for a bare-token
        argument: n^L_t is n with sup L and sub t, not n^{L_t}."""
        t = self.next()
        if t is None or t.kind == "space":
            return []
        if t.kind in ("sub", "sup"):
            # a script with no base (e.g. "_t" after a space): attach to empty
            self.i -= 1
            return self.scripts(Group())
        if t.kind == "open":
            node = self.parse_seq(until="close")
        elif t.kind == "char":
            node = self.char_run(t.val)
        elif t.kind == "cmd":
            res = self.command(t.val)
            if len(res) != 1:
                return res
            node = res[0]
        else:
            raise TexMathError(f"unexpected token {t.val!r}")
        return self.scripts(node) if scripts else [node]

    def char_run(self, ch: str):
        if ch.isalpha():
            return Run(ch, "var")
        if ch.isdigit() or ch == ".":
            return Run(ch, "up")
        if ch == "-":
            return Run("−", "op")
        if ch in "+/*":
            return Run(ch, "op")
        if ch in "=<>":
            return Run(ch, "rel")
        if ch in ",;:!?":
            return Run(ch, "punct")
        if ch in "()[]|":
            return Run(ch, "up")
        if ch == "'":
            return Run("′", "up")
        if ch == "~":
            return Run("\u00a0", "up")
        return Run(ch, "up")

    def scripts(self, base) -> list:
        sub = sup = None
        while True:
            t = self.peek()
            if t is None or t.kind not in ("sub", "sup"):
                break
            self.next()
            a = self.arg()
            if t.kind == "sub":
                sub = a
            else:
                sup = a
        if isinstance(base, Nary):
            base.sub, base.sup = sub or base.sub, sup or base.sup
            base.body = self.nary_body()
            return [base]
        if isinstance(base, Brace):
            if base.pos == "bot" and sub is not None:
                base.label = sub
                sub = None
            elif base.pos == "top" and sup is not None:
                base.label = sup
                sup = None
            if sub is None and sup is None:
                return [base]
        if sub is None and sup is None:
            return [base]
        return [Script(base, sub, sup)]

    def nary_body(self) -> Group:
        """What a \\sum governs: everything up to the next +, -, relation,
        comma, alignment point, line end or wide space at this level."""
        body = Group()
        while True:
            t = self.peek()
            if t is None or t.kind in ("close", "amp", "newline"):
                break
            if t.kind == "char" and (t.val in "+-=<>,;/" ):
                break
            if t.kind == "cmd":
                if t.val in ("quad", "qquad", ";", ":", ">", "text", "textbf",
                             "end") or t.val in CLOSE_DELIMS:
                    break
                sym = SYMBOLS.get(t.val)
                if sym and sym[1] in ("rel", "op", "close"):
                    break
            body.items.extend(self.parse_atom())
        return body

    def command(self, name: str) -> list:
        if name in IGNORED:
            if name == "textstyle":
                self.textstyle_next = True
            return []
        if name in SPACES:
            return [Run(SPACES[name], "space")] if SPACES[name] else []
        if name in GREEK:
            ch = GREEK[name]
            return [Run(ch, "var" if ch.islower() else "up")]
        if name in NARY:
            n = Nary(NARY[name], inline=self.textstyle_next)
            self.textstyle_next = False
            return [n]
        if name in FUNCS:
            return [Run(name, "up")]
        if name in SYMBOLS:
            ch, kind = SYMBOLS[name]
            if name == "iff":
                return [Run("\u2005⟺\u2005", "rel")]
            return [Run(ch, "rel" if kind == "rel" else
                                    "op" if kind == "op" else "up")]
        if name == "frac":
            num, den = self.arg(), self.arg()
            return [Frac(num, den)]
        if name in ("text", "mbox", "textrm", "textnormal"):
            return [self.text_runs(self.raw_group(), bold=False)]
        if name == "textbf":
            return [self.text_runs(self.raw_group(), bold=True)]
        if name in ("mathrm", "operatorname"):
            g = self.arg()
            return [_restyle(g, "up")]
        if name in ("mathbf", "vect", "bm", "boldsymbol"):
            g = self.arg()
            return [_restyle(g, "bold")]
        if name in ("mathcal", "set"):
            g = self.arg()
            return [_map_chars(g, _script)]
        if name == "mathbb":
            g = self.arg()
            return [_map_chars(g, _blackboard)]
        if name == "abs":
            g = self.arg()
            return [Delim("|", "|", g)]
        if name in ACCENTS:
            return [Accent(ACCENTS[name], self.arg())]
        if name in ("overline", "underline"):
            return [Bar("top" if name == "overline" else "bot", self.arg())]
        if name in ("underbrace", "overbrace"):
            pos = "bot" if name == "underbrace" else "top"
            return [Brace("⏟" if pos == "bot" else "⏞", pos, self.arg())]
        if name in OPEN_DELIMS:
            beg = self.delim_char()
            body = self.parse_seq(until=None, stop_delim=True)
            t = self.next()
            if t is None or t.kind != "cmd" or t.val not in CLOSE_DELIMS:
                raise TexMathError(f"\\{name} without a matching right delimiter")
            end = self.delim_char()
            return [Delim(beg, end, body)]
        if name in CLOSE_DELIMS:
            raise TexMathError(f"\\{name} without a matching left delimiter")
        if name == "begin":
            env = self.raw_group()
            if env not in ("aligned", "align", "align*", "gathered", "split",
                           "array", "matrix", "cases"):
                raise TexMathError(f"environment {env!r} is not supported")
            if env == "array":
                self.raw_group()             # column spec; & does the work
            body = self.parse_seq(until=None)
            t = self.next()
            if t is None or t.kind != "cmd" or t.val != "end":
                raise TexMathError(f"\\begin{{{env}}} without \\end")
            self.raw_group()
            if env == "cases":
                return [Delim("{", "", body)]
            return body.items
        raise TexMathError(f"\\{name} is not supported by tex2omml.py")

    def delim_char(self) -> str:
        t = self.next()
        if t is None:
            raise TexMathError("missing delimiter")
        if t.kind == "char":
            return "" if t.val == "." else t.val
        if t.kind == "cmd":
            if t.val in SYMBOLS:
                return SYMBOLS[t.val][0]
            if t.val in ("vert", "lvert", "rvert"):
                return "|"
            if t.val in ("Vert", "lVert", "rVert"):
                return "‖"
        raise TexMathError(f"unknown delimiter {t.val!r}")

    def text_runs(self, raw: str, bold: bool):
        """\\text{...}, which may itself hold \\textbf{...} and --."""
        out = Group()
        pos = 0
        for m in re.finditer(r"\\textbf\{([^{}]*)\}", raw):
            if m.start() > pos:
                out.items.append(Run(_text_clean(raw[pos:m.start()]),
                                     "textbold" if bold else "text"))
            out.items.append(Run(_text_clean(m.group(1)), "textbold"))
            pos = m.end()
        if pos < len(raw):
            out.items.append(Run(_text_clean(raw[pos:]), "textbold" if bold else "text"))
        return out if len(out.items) != 1 else out.items[0]


def _text_clean(s: str) -> str:
    s = s.replace("---", "—").replace("--", "–").replace("~", "\u00a0")
    s = re.sub(r"\\([%&#_$])", r"\1", s)
    s = re.sub(r"\\[,;:!]", " ", s)
    s = s.replace("\\", "")
    return s


def _restyle(node, style: str):
    if isinstance(node, Run):
        return Run(node.text, style if node.style in ("var", "up") else node.style)
    if isinstance(node, Group):
        return Group([_restyle(x, style) for x in node.items])
    if isinstance(node, Script):
        return Script(_restyle(node.base, style), node.sub, node.sup)
    return node


def _map_chars(node, fn):
    if isinstance(node, Run):
        return Run("".join(fn(c) for c in node.text), "up")
    if isinstance(node, Group):
        return Group([_map_chars(x, fn) for x in node.items])
    return node


# ====================================================================== #
#  OMML writer
# ====================================================================== #

class Writer:
    def __init__(self, size_pt: float, color: str | None = None):
        self.sz = int(round(size_pt * 100))
        self.color = color

    def rpr(self, italic=False, bold=False) -> str:
        # color: a hex value, or a theme slot (tx1, accent1...) so the
        # equation follows a theme recolour like the text around it
        if not self.color:
            fill = ""
        elif re.fullmatch(r"[0-9A-Fa-f]{6}", self.color):
            fill = f'<a:solidFill><a:srgbClr val="{self.color}"/></a:solidFill>'
        else:
            fill = f'<a:solidFill><a:schemeClr val="{self.color}"/></a:solidFill>'
        return (f'<a:rPr lang="en-US" sz="{self.sz}" b="{1 if bold else 0}" '
                f'i="{1 if italic else 0}">{fill}'
                f'<a:latin typeface="{MATH_FONT}" panose="02040503050406030204" '
                f'pitchFamily="18" charset="0"/>'
                f'<a:cs typeface="{MATH_FONT}" panose="02040503050406030204" '
                f'pitchFamily="18" charset="0"/></a:rPr>')

    def ctrl(self) -> str:
        return f"<m:ctrlPr>{self.rpr(italic=True)}</m:ctrlPr>"

    # ---------------------------------------------------------------- runs
    def run(self, r: Run) -> str:
        if not r.text:
            return ""
        if r.style == "var":
            text = "".join(_math_italic(c) for c in r.text)
            return f"<m:r>{self.rpr(italic=True)}<m:t>{escape(text)}</m:t></m:r>"
        if r.style in ("text", "textbold"):
            b = r.style == "textbold"
            return (f'<m:r><m:rPr><m:nor/></m:rPr>{self.rpr(bold=b)}'
                    f'<m:t xml:space="preserve">{escape(r.text)}</m:t></m:r>')
        if r.style == "bold":
            return (f'<m:r><m:rPr><m:sty m:val="b"/></m:rPr>{self.rpr(bold=True)}'
                    f"<m:t>{escape(r.text)}</m:t></m:r>")
        # upright: digits, operators, relations, function names, script letters
        return (f'<m:r><m:rPr><m:sty m:val="p"/></m:rPr>{self.rpr()}'
                f'<m:t xml:space="preserve">{escape(r.text)}</m:t></m:r>')

    # ------------------------------------------------------------ elements
    def node(self, n) -> str:
        if n is None:
            return ""
        if isinstance(n, Run):
            return self.run(n)
        if isinstance(n, Group):
            return "".join(self.node(x) for x in n.items)
        if isinstance(n, list):
            return "".join(self.node(x) for x in n)
        if isinstance(n, Script):
            base = f"<m:e>{self.node(n.base)}</m:e>"
            if n.sub is not None and n.sup is not None:
                return (f"<m:sSubSup><m:sSubSupPr>{self.ctrl()}</m:sSubSupPr>{base}"
                        f"<m:sub>{self.node(n.sub)}</m:sub>"
                        f"<m:sup>{self.node(n.sup)}</m:sup></m:sSubSup>")
            if n.sub is not None:
                return (f"<m:sSub><m:sSubPr>{self.ctrl()}</m:sSubPr>{base}"
                        f"<m:sub>{self.node(n.sub)}</m:sub></m:sSub>")
            return (f"<m:sSup><m:sSupPr>{self.ctrl()}</m:sSupPr>{base}"
                    f"<m:sup>{self.node(n.sup)}</m:sup></m:sSup>")
        if isinstance(n, Nary):
            pr = [f'<m:chr m:val="{n.char}"/>',
                  f'<m:limLoc m:val="{"subSup" if n.inline else "undOvr"}"/>']
            if n.sub is None:
                pr.append('<m:subHide m:val="1"/>')
            if n.sup is None:
                pr.append('<m:supHide m:val="1"/>')
            return (f"<m:nary><m:naryPr>{''.join(pr)}{self.ctrl()}</m:naryPr>"
                    f"<m:sub>{self.node(n.sub)}</m:sub>"
                    f"<m:sup>{self.node(n.sup)}</m:sup>"
                    f"<m:e>{self.node(n.body)}</m:e></m:nary>")
        if isinstance(n, Frac):
            return (f"<m:f><m:fPr>{self.ctrl()}</m:fPr>"
                    f"<m:num>{self.node(n.num)}</m:num>"
                    f"<m:den>{self.node(n.den)}</m:den></m:f>")
        if isinstance(n, Delim):
            pr = []
            if n.beg != "(":
                pr.append(f'<m:begChr m:val="{escape(n.beg)}"/>')
            if n.end != ")":
                pr.append(f'<m:endChr m:val="{escape(n.end)}"/>')
            return (f"<m:d><m:dPr>{''.join(pr)}{self.ctrl()}</m:dPr>"
                    f"<m:e>{self.node(n.body)}</m:e></m:d>")
        if isinstance(n, Accent):
            return (f'<m:acc><m:accPr><m:chr m:val="{n.char}"/>{self.ctrl()}</m:accPr>'
                    f"<m:e>{self.node(n.body)}</m:e></m:acc>")
        if isinstance(n, Bar):
            return (f'<m:bar><m:barPr><m:pos m:val="{n.pos}"/>{self.ctrl()}</m:barPr>'
                    f"<m:e>{self.node(n.body)}</m:e></m:bar>")
        if isinstance(n, Brace):
            vert = "top" if n.pos == "bot" else "bot"
            inner = (f'<m:groupChr><m:groupChrPr><m:chr m:val="{n.char}"/>'
                     f'<m:pos m:val="{n.pos}"/><m:vertJc m:val="{vert}"/>'
                     f"{self.ctrl()}</m:groupChrPr><m:e>{self.node(n.body)}</m:e>"
                     f"</m:groupChr>")
            if n.label is None:
                return inner
            tag = "limLow" if n.pos == "bot" else "limUpp"
            return (f"<m:{tag}><m:{tag}Pr>{self.ctrl()}</m:{tag}Pr><m:e>{inner}</m:e>"
                    f"<m:lim>{self.node(n.label)}</m:lim></m:{tag}>")
        if isinstance(n, Table):
            return self.table(n)
        raise TexMathError(f"cannot write {type(n).__name__}")

    def table(self, t: Table) -> str:
        """amsmath `aligned` as an OMML equation array (m:eqArr).

        Office reads a literal & inside an equation-array row as an
        alignment mark, by amsmath's own rule: odd marks align, even marks
        separate. So one & at every cell boundary reproduces `aligned`
        exactly -- relations line up, quantifier and label columns start
        flush -- and in PowerPoint the array stays editable as one: Enter
        adds a row, and the marks are there to type against.

        (An OMML matrix looks like the obvious fit, but Office gives every
        matrix column the width of the widest, which scatters the relation
        away from its left-hand side. m:aln marks are ignored by PowerPoint.)

        The gap between one aligned pair and the next -- what amsmath
        inserts between && columns -- is written as two em spaces at the
        start of that pair, where anyone editing can see and change it.
        """
        ncol = max(len(r) for r in t.rows)
        rows = [r + [Group()] * (ncol - len(r)) for r in t.rows]
        pad_cols = set()
        for pair_start in range(2, ncol, 2):
            for c in (pair_start, pair_start + 1):
                if c < ncol and any(r[c].items for r in rows):
                    pad_cols.add(c)
                    break
        amp = f"<m:r>{self.rpr()}<m:t>&amp;</m:t></m:r>"
        out = [f'<m:eqArr><m:eqArrPr><m:baseJc m:val="center"/>'
               f"{self.ctrl()}</m:eqArrPr>"]
        for r in rows:
            cells = []
            for c, cell in enumerate(r):
                body = self.node(cell)
                if c in pad_cols and cell.items:
                    body = self.run(Run("  ", "space")) + body
                cells.append((amp if c else "") + body)
            out.append(f"<m:e>{''.join(cells)}</m:e>")
        out.append("</m:eqArr>")
        return "".join(out)


def unwrap(tex: str) -> str:
    """The body of a tex2svg snippet: strip $...$ and \\displaystyle."""
    s = tex.strip()
    if s.startswith("$$") and s.endswith("$$"):
        s = s[2:-2]
    elif s.startswith("$") and s.endswith("$"):
        s = s[1:-1]
    elif s.startswith("\\[") and s.endswith("\\]"):
        s = s[2:-2]
    return s.strip()


def to_omml(tex: str, size_pt: float = 20.0, color: str | None = None) -> str:
    """LaTeX maths -> an <m:oMathPara> string (namespaces declared on it)."""
    tree = Parser(unwrap(tex)).parse()
    body = Writer(size_pt, color).node(tree)
    return (f'<m:oMathPara xmlns:m="{NS_M}" xmlns:a="{NS_A}">'
            f'<m:oMathParaPr><m:jc m:val="centerGroup"/></m:oMathParaPr>'
            f"<m:oMath>{body}</m:oMath></m:oMathPara>")


def plain_text(omml: str) -> str:
    """Concatenated m:t text: the fingerprint --pull-text compares.

    Unescaped, because that is what reading the saved .pptx gives back.
    """
    return unescape("".join(re.findall(r"<m:t[^>]*>([^<]*)</m:t>", omml)))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tex", nargs="?")
    ap.add_argument("--file")
    ap.add_argument("--size", type=float, default=20.0)
    a = ap.parse_args()
    tex = Path(a.file).read_text(encoding="utf-8") if a.file else a.tex
    if not tex:
        ap.print_help()
        return 1
    try:
        print(to_omml(tex, a.size))
    except TexMathError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
