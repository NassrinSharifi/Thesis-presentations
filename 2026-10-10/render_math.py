"""Render every equation group this deck needs, in one pass.

    python 2026-10-10/render_math.py

Each entry becomes figures/math-<name>.svg (HTML lane) and .png (PowerPoint
lane), plus a .tex beside it so any single group can be re-rendered by hand.

Grouping is deliberate: one image per *slide*, not one per equation.
`aligned` rather than `align`: align fills the line width, and inside
the maxdimen-wide box tex2svg renders into, that means a 17000 px image.
`aligned` takes its natural width. An
align environment aligns its relations with each other, which a stack of
separately rendered images cannot do -- and mis-aligned relation symbols
are the fastest way to make a formulation slide look amateur.

The bodies below are transcribed from the formulation document. Keep them
that way: an equation that drifts from the source is worse than no slide.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DECK = HERE.name
TOOL = HERE.parent / "_tools" / "tex2svg.py"

# --------------------------------------------------------------------- #
#  Objectives
# --------------------------------------------------------------------- #

EQ: dict[str, str] = {}

EQ["obj-f1"] = r"""
\begin{aligned}
\min\ F_1 =\;
  &\underbrace{\sum_{t \in \set{T}} c^L n^L_t}_{\text{production lines}}
  +\underbrace{\sum_{t} c^W g^W_t}_{\text{welders}}
  +\underbrace{\sum_{t} c^A n^A_t + \sum_{t} c^B n^B_t}_{\text{transport}}
  +\underbrace{\sum_{t} c^C g^C_t}_{\text{assembly crew}}
  \\[6pt]
  &+\underbrace{h^{\mathrm{pl}}\sum_{t}\sum_{p} v^{\mathrm{pl}}_p I^{\mathrm{pl}}_{pt}}_{\text{plate holding}}
  +\underbrace{h^{\mathrm{wh}}\sum_{t}\sum_{m} v^{\mathrm{mod}}_m I^{\mathrm{WH}}_{mt}}_{\text{warehouse holding}}
  +\underbrace{h^{\mathrm{st}}\sum_{t}\sum_{m} v^{\mathrm{mod}}_m I^{\mathrm{ST}}_{mt}}_{\text{site holding}}
  \\[6pt]
  &+\underbrace{c^{\mathrm{cr}}\sum_{t} w_t}_{\text{crane}}
  +\underbrace{c^{su}\sum_{t}\sum_{p} \sigma_{pt}}_{\text{cutting setup}}
\end{aligned}
"""

EQ["obj-f2"] = r"""
\begin{aligned}
\min\ F_2 \;=\;
  \alpha^{\mathrm{fac}}\,\Delta_{\mathrm{fac}}
  \;+\; \alpha^{\mathrm{wh}}\,\Delta_{\mathrm{wh}}
  \;+\; \alpha^{\mathrm{site}}\,\Delta_{\mathrm{site}}
  \qquad
  \Delta_s = F_s - S_s + 1
\end{aligned}
"""

# --------------------------------------------------------------------- #
#  Constraints, in the order the material physically moves
# --------------------------------------------------------------------- #

EQ["cut"] = r"""
\begin{aligned}
  \sum_{p \in \set{P}} q_{pt} &\leq \kappa\, n^L_t
     &&\forall\, t \in \set{T} &&\text{(C1) cutting capacity}\\
  \sum_{t \in \set{T}} q_{pt} &= D_p
     &&\forall\, p \in \set{P} &&\text{(C2) exact plate demand}\\
  I^{\mathrm{pl}}_{pt} &= I^{\mathrm{pl}}_{p,t-1} + q_{pt}
     - \sum_{m \in \set{M}} a_{mp}\, y_{mt}
     &&\forall\, p,\, t &&\text{(C3) plate balance}\\
  \sum_{p \in \set{P}} v^{\mathrm{pl}}_p I^{\mathrm{pl}}_{pt} &\leq Q^{\mathrm{fac}}
     &&\forall\, t \in \set{T} &&\text{(C4) store capacity}
\end{aligned}
"""

EQ["setup"] = r"""
\begin{aligned}
  z_{pt} &\leq q_{pt} &&\forall\, p,\,t &&\text{(CS1a)}\\
  q_{pt} &\leq D_p\, z_{pt} &&\forall\, p,\,t &&\text{(CS1b)}\\
  \sigma_{pt} &\geq z_{pt} - z_{p,t-1} &&\forall\, p,\; t > 1 &&\text{(CS2)}\\
  \sigma_{p1} &\geq z_{p1} &&\forall\, p &&\text{(CS3)}
\end{aligned}
"""

EQ["fac"] = r"""
\begin{aligned}
  e^{\mathrm{fac}} \sum_{m \in \set{M}} \sum_{\tau=1}^{t} y_{m\tau}
    &\;\leq\; \sum_{\tau=1}^{t} g^W_\tau
    &&\forall\, t \in \set{T} &&\text{(C5) effort pool}\\
  \sum_{t \in \set{T}} y_{mt} &= N_m
    &&\forall\, m \in \set{M} &&\text{(C6) build every module}\\
  I^{\mathrm{FM}}_{mt} &= I^{\mathrm{FM}}_{m,t-1} + y_{mt} - s^A_{mt}
    &&\forall\, m,\, t &&\text{(C7) finished-module buffer}
\end{aligned}
"""

EQ["transport"] = r"""
\begin{aligned}
  \mu^A n^A_t \;\leq\; \sum_{m} v^{\mathrm{mod}}_m s^A_{mt} &\;\leq\; q^A n^A_t
     &&\forall\, t &&\text{(C8, C9) leg A load window}\\
  I^{\mathrm{WH}}_{mt} &= I^{\mathrm{WH}}_{m,t-1}
       + s^A_{m,\,t-L_A}\mathbf{1}[t > L_A] - s^B_{mt}
     &&\forall\, m,\,t &&\text{(C10)}\\
  \mu^B n^B_t \;\leq\; \sum_{m} v^{\mathrm{mod}}_m s^B_{mt} &\;\leq\; q^B n^B_t
     &&\forall\, t &&\text{(C12, C13) leg B load window}\\
  I^{\mathrm{ST}}_{mt} &= I^{\mathrm{ST}}_{m,t-1}
       + s^B_{m,\,t-L_B}\mathbf{1}[t > L_B] - \sum_{k \in \set{K}} x_{mkt}
     &&\forall\, m,\,t &&\text{(C15)}\\
  \sum_{m} v^{\mathrm{mod}}_m I^{\mathrm{WH}}_{mt} \leq Q^{\mathrm{wh}},
  \qquad
  \sum_{m} v^{\mathrm{mod}}_m I^{\mathrm{ST}}_{mt} &\leq Q^{\mathrm{st}}
     &&\forall\, t &&\text{(C11, C16)}
\end{aligned}
"""

EQ["site"] = r"""
\begin{aligned}
  \sum_{t \in \set{T}} x_{mkt} &= 1
     &&\forall\, m,\,k &&\text{(C17) assembled once}\\
  e^{\mathrm{site}} \sum_{m}\sum_{k}\sum_{\tau=1}^{t} x_{mk\tau}
    &\;\leq\; \sum_{\tau=1}^{t} g^C_\tau
     &&\forall\, t &&\text{(C18) crew effort pool}\\
  g^C_t &\leq \bar{C}\, w_t
     &&\forall\, t &&\text{(C19a) crew needs the crane}\\
  c_{mk} &= \sum_{t \in \set{T}} t\, x_{mkt}
     &&\forall\, m,\,k &&\text{(C21) completion day}
\end{aligned}
"""

EQ["prec"] = r"""
\begin{aligned}
  \Gamma_{k\ell} &\;\geq\; c_{mk}
    &&\forall\, k,\; \ell,\; m \in \set{M}_\ell
    &&\text{(C22) level finish}\\[4pt]
  c_{mk} &\;\geq\; \Gamma_{k,\,\ell-1} + 1
    &&\forall\, k,\; \ell > \min(\set{L}),\; m \in \set{M}_\ell
    &&\text{(C23) level precedence}\\[4pt]
  c_{mk} &\;\geq\; \Gamma_{k-1,\,\max(\set{L})} + 1
    &&\forall\, m,\; k > \min(\set{K})
    &&\text{(C24) slice precedence}
\end{aligned}
"""

EQ["crane"] = r"""
\begin{aligned}
  w_t \;\leq\; \sum_{m \in \set{M}}\sum_{k \in \set{K}} x_{mkt}
    &\qquad \forall\, t \in \set{T} &&\text{(C25)}\\[4pt]
  x_{mkt} \;\leq\; w_t
    &\qquad \forall\, m,\,k,\,t &&\text{(C26)}\\[8pt]
  \Longrightarrow\quad w_t = 1 \iff \text{assembly happens on day } t &
\end{aligned}
"""

EQ["indicator"] = r"""
\begin{aligned}
  \sum_{p} q_{pt} \leq \bar{L}\kappa\, u^P_t,
  \quad
  \sum_{m} v^{\mathrm{mod}}_m s^A_{mt} \leq q^A \bar{N}^A u^A_t,
  \quad
  \sum_{m} v^{\mathrm{mod}}_m s^B_{mt} &\leq q^B \bar{N}^B u^B_t
  &&\text{(C27a--c)}\\[8pt]
  \zeta^s_1 = u^s_1, \qquad
  \zeta^s_t \geq u^s_t, \qquad
  \zeta^s_t \geq \zeta^s_{t-1}, \qquad
  \zeta^s_t &\leq \zeta^s_{t-1} + u^s_t
  &&\text{(C27d)}\\[8pt]
  \Longrightarrow\quad
  S_s \;=\; T_{\max} + 1 - \sum_{t \in \set{T}} \zeta^s_t
  \qquad\text{exactly the first active day} &
  &&\text{(C28a, C29a, C30a)}
\end{aligned}
"""

EQ["bigm"] = r"""
\begin{aligned}
\text{\textbf{Big-M, discarded:}}\quad
  S_{\mathrm{fac}} &\;\leq\; t + T_{\max}\bigl(1 - u^P_t\bigr)
  \qquad \forall\, t \in \set{T}
  \\[10pt]
\text{\textbf{Cumulative indicator, adopted:}}\quad
  S_{\mathrm{fac}} &\;=\; T_{\max} + 1 - \sum_{t \in \set{T}} \zeta^P_t
\end{aligned}
"""

EQ["disagg"] = r"""
\begin{aligned}
\text{\textbf{Aggregated:}}\quad
  \sum_{m \in \set{M}} \sum_{k \in \set{K}} x_{mkt} &\;\leq\; \abs{\set{A}}\, w_t
  \qquad \forall\, t
  \\[10pt]
\text{\textbf{Disaggregated:}}\quad
  x_{mkt} &\;\leq\; w_t
  \qquad \forall\, m,\,k,\,t
\end{aligned}
"""

EQ["windows"] = r"""
\begin{aligned}
  \underline{t}_{mk} &= \bigl(k-\min(\set{K})\bigr)\abs{\set{L}} + r(m) + 1
    &&\text{(TW-a) earliest}\\[4pt]
  \overline{t}_{mk} &= T_{\max} - \Bigl[\bigl(\max(\set{K})-k\bigr)\abs{\set{L}}
     + \bigl(\abs{\set{L}}-1-r(m)\bigr)\Bigr]
    &&\text{(TW-b) latest}\\[4pt]
  x_{mkt} &= 0
    \qquad \forall\, m,\,k,\;\; t \notin \bigl[\underline{t}_{mk},\, \overline{t}_{mk}\bigr]
    &&\text{(TW-c)}
\end{aligned}
"""

EQ["vi"] = r"""
\begin{aligned}
  \sum_{t} w_t &\geq \abs{\set{L}}\abs{\set{K}} &&\text{(VI1) crane-days}
    &\sum_{t} n^A_t &\geq \bigl\lceil V / q^A \bigr\rceil &&\text{(VI5)}\\
  \sum_{t} g^W_t &\geq \bigl\lceil e^{\mathrm{fac}} \abs{\set{A}} \bigr\rceil &&\text{(VI2)}
    &\sum_{t} n^B_t &\geq \bigl\lceil V / q^B \bigr\rceil &&\text{(VI6)}\\
  \sum_{t} g^C_t &\geq \bigl\lceil e^{\mathrm{site}} \abs{\set{A}} \bigr\rceil &&\text{(VI3)}
    &\sum_{t} \sigma_{pt} &\geq 1 \;\; \forall p : D_p > 0 &&\text{(VI7)}\\
  \sum_{t} n^L_t &\geq \bigl\lceil \textstyle\sum_{p} D_p / \kappa \bigr\rceil &&\text{(VI4)}
    &\Delta_{\mathrm{site}} &\geq \abs{\set{L}}\abs{\set{K}} &&\text{(VI8)}
\end{aligned}
"""

EQ["gap"] = r"""
\begin{aligned}
\text{gap} \;=\; \frac{\text{incumbent} - \text{lower bound}}{\abs{\text{incumbent}}}
\qquad\qquad
\text{true gap} \;\leq\; \frac{\text{incumbent} - \text{analytic bound}}{\text{incumbent}}
\end{aligned}
"""

EQ["growth"] = r"""
\begin{aligned}
  \ln T(n) \;=\; 0.386\, n + 3.145
  \qquad\Longleftrightarrow\qquad
  T(n) \;\approx\; 23.2 \cdot (1.47)^{\,n}
\end{aligned}
"""

EQ["size"] = r"""
\begin{aligned}
\text{binaries} \;=\;
  \underbrace{\abs{\set{M}}\abs{\set{K}}}_{x_{mkt}}
  \;+\; \underbrace{2\abs{\set{P}}}_{z_{pt},\, \sigma_{pt}}
  \;+\; \underbrace{7}_{w_t,\, u^s_t,\, \zeta^s_t}
\quad\text{per day} \;=\;
  432 + 474 + 7 \;=\; 913
\end{aligned}
"""


def main() -> int:
    fail = 0
    for name, body in EQ.items():
        r = subprocess.run(
            [sys.executable, str(TOOL), DECK, name, body.strip(), "--display"],
            capture_output=True, text=True,
        )
        if r.returncode != 0:
            fail += 1
            print(f"  FAILED  {name}")
            print("    " + "\n    ".join(r.stderr.strip().splitlines()[-12:]))
        else:
            svg = HERE / "figures" / f"math-{name}.svg"
            print(f"  ok      math-{name}.svg  ({svg.stat().st_size:,} B)")
    print(f"\n{len(EQ) - fail}/{len(EQ)} rendered")
    return 1 if fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
