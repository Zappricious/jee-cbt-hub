"""Spatial 2D Math & Prose Reconstructor for PDFs with separate math glyph layers (MathJax/KaTeX/Type3)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import pymupdf

MATH_FONT_HINTS = ("unnamed", "cmmi", "cmsy", "cmex", "math", "symbol", "katex", "stix", "mtex")

MATH_CHAR_LATEX = {
    "α": r"\alpha",
    "β": r"\beta",
    "γ": r"\gamma",
    "δ": r"\delta",
    "Δ": r"\Delta",
    "ε": r"\varepsilon",
    "θ": r"\theta",
    "Θ": r"\Theta",
    "λ": r"\lambda",
    "μ": r"\mu",
    "ν": r"\nu",
    "π": r"\pi",
    "ρ": r"\rho",
    "σ": r"\sigma",
    "τ": r"\tau",
    "φ": r"\phi",
    "ϕ": r"\varphi",
    "ω": r"\omega",
    "Ω": r"\Omega",
    "∞": r"\infty",
    "≤": r"\le",
    "≥": r"\ge",
    "≠": r"\ne",
    "≈": r"\approx",
    "±": r"\pm",
    "×": r"\times",
    "÷": r"\div",
    "∝": r"\propto",
    "≪": r"\ll",
    "≫": r"\gg",
    "−": "-",
    "–": "-",
    "°": r"^\circ",
    "ℓ": r"\ell",
    "…": r"\ldots",
    "%": r"\%",
}


def is_math_font(font_name: str) -> bool:
    low = (font_name or "").lower()
    return any(h in low for h in MATH_FONT_HINTS)


def page_has_separate_math_layer(page: pymupdf.Page) -> bool:
    """Detect whether a page uses separate math fonts (e.g., Unnamed-T3 / KaTeX)."""
    try:
        for blk in page.get_text("dict").get("blocks", []):
            if blk.get("type") != 0:
                continue
            for line in blk.get("lines", []):
                for sp in line.get("spans", []):
                    if is_math_font(sp.get("font", "")) and (sp.get("text") or "").strip():
                        return True
    except Exception:
        pass
    return False


@dataclass
class _Atom:
    kind: str  # "prose" | "math"
    x0: float
    y0: float
    x1: float
    y1: float
    ox: float
    oy: float
    size: float
    text: str
    latex: str = ""
    children_used: bool = False
    orig_x1: float = 0.0
    sub_script: str = ""
    sup_script: str = ""

    def __post_init__(self) -> None:
        if self.orig_x1 == 0.0:
            self.orig_x1 = self.x1

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2.0

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2.0

    @property
    def height(self) -> float:
        return self.y1 - self.y0

    def render_latex(self) -> str:
        s = self.latex.strip() if self.latex else ""
        if self.sub_script and self.sup_script:
            return f"{s}_{{{self.sub_script}}}^{{{self.sup_script}}}"
        if self.sub_script:
            return f"{s}_{{{self.sub_script}}}"
        if self.sup_script:
            return f"{s}^{{{self.sup_script}}}"
        return self.latex


@dataclass
class _Bar:
    x0: float
    y0: float
    x1: float
    y1: float
    used: bool = False

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2.0

    @property
    def width(self) -> float:
        return self.x1 - self.x0


def _char_to_latex(ch: str) -> str:
    if ch in MATH_CHAR_LATEX:
        cmd = MATH_CHAR_LATEX[ch]
        return cmd + " " if cmd.startswith("\\") and cmd[-1].isalpha() else cmd
    return ch


def _clean_text_glitches(s: str) -> str:
    s = s.replace("\u00ad", "")
    s = s.replace("\xa0", " ")
    s = re.sub(r"in\ufffdelastic", "inelastic", s)
    s = s.replace("\ufffd", "")
    return s


def _collect_dark_bars(page: pymupdf.Page, y_min: float, y_max: float, x_min: float, x_max: float) -> List[_Bar]:
    """Collect dark horizontal math fraction/radical bars inside the target bbox."""
    bars: List[_Bar] = []
    for d in page.get_drawings():
        r = d.get("rect")
        if not r:
            continue
        x0, y0, x1, y1 = float(r.x0), float(r.y0), float(r.x1), float(r.y1)
        w, h = x1 - x0, y1 - y0
        if not (4.0 <= w <= 260.0 and h <= 3.0):
            continue
        if y1 < y_min or y0 > y_max or x1 < x_min or x0 > x_max:
            continue
        fill = d.get("fill")
        color = d.get("color")
        is_dark = False
        if isinstance(fill, (tuple, list)) and len(fill) >= 3 and max(fill[:3]) < 0.28:
            is_dark = True
        elif isinstance(color, (tuple, list)) and len(color) >= 3 and max(color[:3]) < 0.28:
            is_dark = True
        if is_dark:
            bars.append(_Bar(x0, y0, x1, y1))
    return bars


def _collect_atoms(
    page: pymupdf.Page,
    y_min: float,
    y_max: float,
    x_min: float,
    x_max: float,
    exclude_rects: Optional[List[Tuple[float, float, float, float]]] = None,
) -> List[_Atom]:
    """Extract prose sub-tokens (split on wide inline math gaps) and individual math glyph atoms."""
    atoms: List[_Atom] = []
    raw = page.get_text("rawdict")
    ph = float(page.rect.height)

    for blk in raw.get("blocks", []):
        if blk.get("type") != 0:
            continue
        bx0, by0, bx1, by1 = blk["bbox"]
        if by1 < 58.0 or by0 > ph - 75.0:
            continue
        blk_txt = "".join(
            "".join(c["c"] for c in sp.get("chars", []))
            for ln in blk.get("lines", [])
            for sp in ln.get("spans", [])
        ).lower()
        if "#paperphodna" in blk_txt or "mathongo.com" in blk_txt:
            continue

        for line in blk.get("lines", []):
            for sp in line.get("spans", []):
                chars = sp.get("chars", [])
                if not chars:
                    continue
                font = sp.get("font", "")
                size = float(sp.get("size", 11.0))
                math_mode = is_math_font(font)

                if not math_mode:
                    cur_chars: List[dict] = []

                    def flush_prose() -> None:
                        if not cur_chars:
                            return
                        txt = _clean_text_glitches("".join(c["c"] for c in cur_chars))
                        if txt.strip():
                            atoms.append(
                                _Atom(
                                    kind="prose",
                                    x0=min(c["bbox"][0] for c in cur_chars),
                                    y0=min(c["bbox"][1] for c in cur_chars),
                                    x1=max(c["bbox"][2] for c in cur_chars),
                                    y1=max(c["bbox"][3] for c in cur_chars),
                                    ox=cur_chars[0]["origin"][0],
                                    oy=cur_chars[0]["origin"][1],
                                    size=size,
                                    text=txt,
                                )
                            )
                        cur_chars.clear()

                    for idx_c, ch in enumerate(chars):
                        cx0, cy0, cx1, cy1 = ch["bbox"]
                        if cy1 < y_min or cy0 > y_max or cx1 < x_min or cx0 > x_max:
                            continue
                        if exclude_rects and any(
                            er[0] - 2 <= (cx0 + cx1) / 2 <= er[2] + 2 and er[1] - 2 <= (cy0 + cy1) / 2 <= er[3] + 2
                            for er in exclude_rects
                        ):
                            continue
                        if ch["c"] == " ":
                            next_is_space = idx_c + 1 < len(chars) and chars[idx_c + 1]["c"] == " "
                            if (cx1 - cx0) > 4.2 or next_is_space:
                                flush_prose()
                                continue
                        if cur_chars:
                            prev_x1 = cur_chars[-1]["bbox"][2]
                            if cx0 - prev_x1 > 4.2:
                                flush_prose()
                        cur_chars.append(ch)
                    flush_prose()
                else:
                    for ch in chars:
                        c_str = _clean_text_glitches(ch["c"])
                        if not c_str.strip():
                            continue
                        cx0, cy0, cx1, cy1 = ch["bbox"]
                        ox, oy = ch["origin"]
                        if oy < y_min - 2 or oy > y_max + 8 or cx1 < x_min or cx0 > x_max:
                            continue
                        if exclude_rects and any(
                            er[0] - 2 <= (cx0 + cx1) / 2 <= er[2] + 2 and er[1] - 2 <= oy - 3 <= er[3] + 2
                            for er in exclude_rects
                        ):
                            continue
                        norm_y0 = (oy - 9.0) if c_str in ("→", "^") else cy0
                        norm_y1 = (oy + 1.0) if c_str in ("→", "^") else cy1
                        atoms.append(
                            _Atom(
                                kind="math",
                                x0=cx0,
                                y0=norm_y0,
                                x1=cx1,
                                y1=norm_y1,
                                ox=ox,
                                oy=oy,
                                size=size,
                                text=c_str,
                                latex=_char_to_latex(c_str),
                            )
                        )
    return atoms


def _apply_accents_and_scripts(math_atoms: List[_Atom]) -> List[_Atom]:
    """Attach vector arrows (→), unit-vector hats (^), and sub/superscripts onto their base math atoms."""
    if not math_atoms:
        return []

    accents = [a for a in math_atoms if a.text in ("→", "^") and not a.children_used]
    others = [a for a in math_atoms if a not in accents]

    for acc in accents:
        best: Optional[_Atom] = None
        best_dist = 999.0
        for b in others:
            if b.children_used:
                continue
            dy = b.oy - acc.oy
            if -2.0 <= dy <= 7.0 and (abs(acc.cx - b.cx) <= 7.5 or (acc.x0 <= b.x1 + 2 and b.x0 <= acc.x1 + 2)):
                dist = abs(acc.cx - b.cx) + abs(dy)
                if dist < best_dist and len(b.text) == 1 and b.text.isalpha():
                    best_dist = dist
                    best = b
        if best is not None:
            cmd = r"\vec" if acc.text == "→" else r"\hat"
            best.latex = f"{cmd}{{{best.latex.strip()}}}"
            best.x0 = min(best.x0, acc.x0)
            best.x1 = max(best.x1, acc.x1)
            acc.children_used = True
        else:
            acc.latex = r"\to " if acc.text == "→" else "^"

    active = [a for a in math_atoms if not a.children_used]

    # Group consecutive small script characters (e.g., '-1', '3/2', 'II', 'rel') with tight gap <= 2.8pt
    active.sort(key=lambda a: (round(a.oy / 4.0), a.x0))
    grouped: List[_Atom] = []
    i = 0
    while i < len(active):
        cur = active[i]
        if cur.size <= 9.2:
            j = i + 1
            while j < len(active):
                nxt = active[j]
                if nxt.size <= 9.2 and abs(nxt.oy - cur.oy) <= 4.0 and -0.5 <= nxt.x0 - cur.x1 <= 2.8:
                    blocked = any(
                        b.size > 9.2 and abs(b.oy - cur.oy) <= 7.0 and cur.x1 - 1 <= b.cx <= nxt.x0 + 1
                        for b in active
                    )
                    if blocked:
                        break
                    cur.latex += nxt.latex
                    cur.text += nxt.text
                    cur.x1 = max(cur.x1, nxt.x1)
                    cur.orig_x1 = cur.x1
                    cur.y0 = min(cur.y0, nxt.y0)
                    cur.y1 = max(cur.y1, nxt.y1)
                    j += 1
                else:
                    break
            grouped.append(cur)
            i = j
        else:
            grouped.append(cur)
            i += 1

    # Sort strictly by x0 so a base atom is always visited before its sub/superscript; track orig_x1 for stacked sub+sup (v_0^2)
    grouped.sort(key=lambda a: a.x0)
    result: List[_Atom] = []
    used_idx = set()
    for idx, atom in enumerate(grouped):
        if idx in used_idx:
            continue
        if atom.size <= 9.2:
            attached = False
            # Prefer closest base in oy within tight 5.5pt window so adjacent option rows never steal scripts!
            candidates = [
                base
                for base in reversed(result)
                if base.size > 9.2 and base.text != "√" and -2.0 <= atom.x0 - base.orig_x1 <= 6.0 and abs(atom.oy - base.oy) <= 5.5
            ]
            candidates.sort(key=lambda b: (abs(atom.oy - b.oy), abs(atom.x0 - b.orig_x1)))
            for base in candidates:
                dy = atom.oy - base.oy
                scr = atom.latex.strip()
                if dy > 1.0 and not base.sub_script:
                    base.sub_script = scr
                    attached = True
                elif dy < -1.0 and not base.sup_script:
                    base.sup_script = scr
                    attached = True
                if attached:
                    base.x1 = max(base.x1, atom.x1)
                    base.y0 = min(base.y0, atom.y0)
                    base.y1 = max(base.y1, atom.y1)
                    used_idx.add(idx)
                    break
            if not attached:
                result.append(atom)
        else:
            result.append(atom)
    return result


def _assemble_line_latex(atoms: List[_Atom]) -> str:
    if not atoms:
        return ""
    ordered = sorted(atoms, key=lambda a: a.x0)
    out: List[str] = []
    prev_a: Optional[_Atom] = None
    for a in ordered:
        part = a.render_latex()
        if not part:
            continue
        if prev_a is not None:
            gap = a.x0 - prev_a.x1
            if gap >= 2.2 and prev_a.text[-1:].isalpha() and a.text[:1].isalpha() and not part.startswith("_") and not part.startswith("^"):
                out.append(r"\ ")
            elif out and not out[-1].endswith(" ") and not out[-1].endswith("}") and out[-1][-1:].isalpha() and part[0].isalpha():
                if "\\" in out[-1]:
                    out.append(" ")
        out.append(part)
        prev_a = a
    res = "".join(out).strip()
    # Format inverse trig and standard trig/log safely without ever doubling backslashes
    res = re.sub(r"(?<!\\)\b(sin|cos|tan|cot|sec|csc)\s*-\s*1\b", r"\\\1^{-1}", res)
    res = re.sub(r"(?<!\\)(?<![a-z]{3})(sin|cos|tan|cot|sec|csc|ln|log)(?![a-z])", r"\\\1 ", res)
    res = re.sub(r"\s{2,}", " ", res)
    return res


def _reconstruct_2d_math(
    math_atoms: List[_Atom],
    bars: List[_Bar],
    prose_atoms: Optional[List[_Atom]] = None,
) -> List[_Atom]:
    """Resolve fractions AND radicals together in unified narrowest-first order (handles nested radicals & fractions!)."""
    atoms = _apply_accents_and_scripts(math_atoms)
    if not bars and not any(a.text == "√" for a in atoms):
        return atoms

    radicals = [a for a in atoms if a.text == "√" and not a.children_used]
    radical_bar_pairs: List[Tuple[_Atom, Optional[_Bar]]] = []
    for rad in radicals:
        matched_bar: Optional[_Bar] = None
        for b in bars:
            if not b.used and abs(b.x0 - rad.x1) <= 6.0 and abs(b.y0 - rad.y0) <= 6.0:
                matched_bar = b
                b.used = True
                break
        radical_bar_pairs.append((rad, matched_bar))

    # Build unified work queue sorted by (nesting_priority, width):
    # priority 0 = inner radicals (do not vertically straddle any fraction bar -> resolve BEFORE enclosing fraction)
    # priority 1 = fraction bars
    # priority 2 = outer radicals (straddle a fraction bar vertically, e.g. \sqrt{GM/r} -> resolve AFTER inner fraction)
    tasks: List[Tuple[int, float, str, object]] = []
    frac_bars = [b for b in bars if not b.used]
    for fb in frac_bars:
        tasks.append((1, fb.width, "frac", fb))
    for rad, bar in radical_bar_pairs:
        r_x_max = bar.x1 if bar is not None else (rad.x1 + 24.0)
        straddles_frac = any(
            rad.y0 - 1.0 <= fb.cy <= rad.y1 + 1.0 and rad.x0 - 4.0 <= fb.x1 and fb.x0 <= r_x_max + 4.0
            for fb in frac_bars
        )
        prio = 2 if straddles_frac else 0
        r_width = r_x_max - rad.x0
        tasks.append((prio, r_width, "rad", (rad, bar)))
    tasks.sort(key=lambda t: (t[0], t[1]))

    for _, _, kind, obj in tasks:
        if kind == "frac":
            fb: _Bar = obj  # type: ignore[assignment]
            x_pad = 1.5

            def check_candidates(cand_list: List[_Atom], is_prose: bool = False) -> Tuple[List[_Atom], List[_Atom]]:
                n_list: List[_Atom] = []
                d_list: List[_Atom] = []
                for a in cand_list:
                    if a.children_used or a.text == "√":
                        continue
                    if is_prose and re.match(r"^\([1-4A-D]\)", a.text.strip()):
                        continue
                    if not (fb.x0 - x_pad <= a.cx <= fb.x1 + x_pad):
                        continue
                    if is_prose and (a.x1 - a.x0) > fb.width + 24.0:
                        continue
                    closer_other = False
                    dist_to_fb = min(abs(a.y1 - fb.cy), abs(a.y0 - fb.cy), abs(a.oy - fb.cy))
                    for other in frac_bars:
                        if other is fb or other.used:
                            continue
                        if other.x0 - x_pad <= a.cx <= other.x1 + x_pad:
                            dist_other = min(abs(a.y1 - other.cy), abs(a.y0 - other.cy), abs(a.oy - other.cy))
                            if dist_other + 1.0 < dist_to_fb:
                                closer_other = True
                                break
                    if closer_other:
                        continue
                    if fb.cy - 17.0 <= a.cy < fb.cy and fb.cy - 10.0 <= a.y1 <= fb.cy + 3.0:
                        n_list.append(a)
                    elif fb.cy < a.cy <= fb.cy + 16.5 and fb.cy - 2.0 <= a.y0 <= fb.cy + 10.0:
                        d_list.append(a)
                return n_list, d_list

            num_atoms, den_atoms = check_candidates(atoms, is_prose=False)
            if (not num_atoms or not den_atoms) and prose_atoms and fb.width >= 40.0:
                p_num, p_den = check_candidates(prose_atoms, is_prose=True)
                if p_num and p_den:
                    num_str = rf"\text{{{' '.join(a.text.strip() for a in sorted(p_num, key=lambda x: x.x0))}}}"
                    den_str = rf"\text{{{' '.join(a.text.strip() for a in sorted(p_den, key=lambda x: x.x0))}}}"
                    all_kids = p_num + p_den
                    for k in all_kids:
                        k.children_used = True
                    atoms.append(
                        _Atom(
                            kind="math",
                            x0=min(fb.x0, *(k.x0 for k in all_kids)),
                            y0=min(k.y0 for k in all_kids),
                            x1=max(fb.x1, *(k.x1 for k in all_kids)),
                            y1=max(k.y1 for k in all_kids),
                            ox=fb.x0,
                            oy=fb.cy + 3.0,
                            size=11.0,
                            text=f"({num_str})/({den_str})",
                            latex=rf"\frac{{{num_str}}}{{{den_str}}}",
                        )
                    )
                    fb.used = True
                    continue

            if num_atoms and den_atoms:
                num_str = _assemble_line_latex(num_atoms)
                den_str = _assemble_line_latex(den_atoms)
                all_kids = num_atoms + den_atoms
                for k in all_kids:
                    k.children_used = True
                atoms.append(
                    _Atom(
                        kind="math",
                        x0=min(fb.x0, *(k.x0 for k in all_kids)),
                        y0=min(k.y0 for k in all_kids),
                        x1=max(fb.x1, *(k.x1 for k in all_kids)),
                        y1=max(k.y1 for k in all_kids),
                        ox=fb.x0,
                        oy=fb.cy + 3.0,
                        size=11.0,
                        text=f"({num_str})/({den_str})",
                        latex=rf"\frac{{{num_str}}}{{{den_str}}}",
                    )
                )
                fb.used = True

        else:
            rad, bar = obj  # type: ignore[misc]
            if bar is not None:
                rx_min, rx_max = bar.x0 - 2.0, bar.x1 + 2.0
                ry_min, ry_max = rad.y0 - 4.0, rad.y1 + 5.0
            else:
                rx_min, rx_max = rad.x1 - 1.0, rad.x1 + 24.0
                ry_min, ry_max = rad.y0 - 3.0, rad.y1 + 4.0

            rad_kids = []
            for a in atoms:
                if a.children_used or a is rad:
                    continue
                if rx_min <= a.cx <= rx_max and ry_min <= a.cy <= ry_max:
                    if bar is None and a.text in (")", "+", "-", "=", " "):
                        continue
                    # Do not let a radical swallow an outer fraction taller than the radical!
                    if a.height > (rad.height + 8.0):
                        continue
                    rad_kids.append(a)
            if rad_kids:
                inner = _assemble_line_latex(rad_kids)
                for k in rad_kids:
                    k.children_used = True
                rad.children_used = True
                atoms.append(
                    _Atom(
                        kind="math",
                        x0=rad.x0,
                        y0=min(rad.y0, *(k.y0 for k in rad_kids)),
                        x1=max(bar.x1 if bar else rad.x1, *(k.x1 for k in rad_kids)),
                        y1=max(rad.y1, *(k.y1 for k in rad_kids)),
                        ox=rad.ox,
                        oy=max(k.oy for k in rad_kids) if bar is None else rad.oy + 5.0,
                        size=11.0,
                        text=f"sqrt({inner})",
                        latex=rf"\sqrt{{{inner}}}",
                    )
                )

    rem = [a for a in atoms if not a.children_used]
    # Convert tall delimiters '(' / ')' / '[' / ']' and attach trailing exponents (e.g. \left(\frac{4}{3}\right)^{3/2})
    for a in rem:
        if a.height >= 19.0:
            if a.text == "(":
                a.latex = r"\left("
            elif a.text == ")":
                a.latex = r"\right)"
            elif a.text == "[":
                a.latex = r"\left["
            elif a.text == "]":
                a.latex = r"\right]"

    # Post-pass: attach small exponent scripts sitting at the top-right of tall ')' / ']' or fractions (e.g. Q12)
    final_rem: List[_Atom] = []
    for a in sorted(rem, key=lambda x: x.x0):
        if a.size <= 9.2 and not a.sub_script and not a.sup_script:
            attached = False
            for base in reversed(final_rem):
                if base.height >= 18.0 and -2.0 <= a.x0 - base.x1 <= 6.5 and base.y0 - 6.0 <= a.cy <= base.y0 + base.height * 0.45:
                    base.sup_script = a.render_latex().strip()
                    base.x1 = max(base.x1, a.x1)
                    attached = True
                    break
            if not attached:
                final_rem.append(a)
        else:
            final_rem.append(a)
    return final_rem


def _polish_spacing(text: str) -> str:
    if not text:
        return ""
    s = re.sub(r"[ \t]+", " ", text)
    s = re.sub(r"\s+([.,;:?!\)\]\}])", r"\1", s)
    s = re.sub(r"([\(\[\{])\s+", r"\1", s)
    s = re.sub(r"\bin-\s+elastically\b", "inelastically", s)
    s = re.sub(r"[ \t]{2,}", " ", s)
    return s.strip()


def _atoms_to_text(atoms: List[_Atom]) -> str:
    """Group pre-reconstructed prose & math atoms into clean lines using visual vertical center cy."""
    if not atoms:
        return ""

    sorted_atoms = sorted(atoms, key=lambda a: (a.cy, a.x0))
    lines: List[List[_Atom]] = []
    for a in sorted_atoms:
        placed = False
        for ln in lines:
            prose_cys = [it.cy for it in ln if it.kind == "prose"]
            ref_cy = (sum(prose_cys) / len(prose_cys)) if prose_cys else ln[0].cy
            tol = 13.5 if a.height >= 18.0 else 9.5
            if abs(a.cy - ref_cy) <= tol:
                ln.append(a)
                placed = True
                break
        if not placed:
            lines.append([a])

    lines.sort(key=lambda ln: min(it.cy for it in ln))
    assembled_lines: List[str] = []

    for ln in lines:
        ln.sort(key=lambda a: a.x0)
        parts: List[str] = []
        math_buf: List[_Atom] = []

        def flush_math() -> None:
            nonlocal math_buf
            if not math_buf:
                return
            expr = _assemble_line_latex(math_buf)
            if expr:
                parts.append(f"${expr}$")
            math_buf = []

        for item in ln:
            if item.kind == "math":
                if (
                    item.size <= 9.2
                    and not math_buf
                    and parts
                    and item.oy
                    < (sum(it.oy for it in ln if it.kind == "prose") / max(1, sum(1 for it in ln if it.kind == "prose"))) - 1.5
                ):
                    parts[-1] = parts[-1] + f"$^{{{item.render_latex().strip()}}}$"
                else:
                    math_buf.append(item)
            else:
                flush_math()
                txt = item.text.strip()
                if txt:
                    parts.append(txt)
        flush_math()

        line_buf: List[str] = []
        for p in parts:
            if not line_buf:
                line_buf.append(p)
                continue
            prev = line_buf[-1]
            if p[0] in ".,;:?!)]}":
                line_buf.append(p)
            elif prev.endswith("(") or prev.endswith("[") or prev.endswith("{"):
                line_buf.append(p)
            else:
                line_buf.append(" " + p)
        line_str = "".join(line_buf).strip()
        if line_str:
            assembled_lines.append(line_str)

    para_chunks: List[str] = []
    for ln_str in assembled_lines:
        # Handle wrapped m/s^2 where "^2" landed at start of next line (e.g. Q20)
        if para_chunks and re.match(r"^\$\d+\$(?:\s|$)", ln_str) and para_chunks[-1].rstrip().endswith("m/s"):
            m_sup = re.match(r"^\$(\d+)\$\s*(.*)$", ln_str)
            if m_sup:
                para_chunks[-1] = para_chunks[-1].rstrip() + f"$^{{{m_sup.group(1)}}}$"
                if m_sup.group(2):
                    para_chunks.append(m_sup.group(2))
                continue
        if para_chunks and re.match(r"^(?:Question|Comprehension)\s*:", ln_str, re.IGNORECASE):
            para_chunks.append("\n" + ln_str)
        elif para_chunks and para_chunks[-1].endswith("$") and ln_str.startswith("$") and "=" in para_chunks[-1] and "=" in ln_str:
            # Separate stacked standalone equations cleanly (e.g. Q34 R_1=... \n R_2=...)
            para_chunks.append("\n" + ln_str)
        else:
            para_chunks.append(ln_str)

    joined = " ".join(para_chunks).replace(" \n", "\n")
    return _polish_spacing(joined)


OPT_LABEL_RE = re.compile(r"^\(([1-4A-D])\)$")


def extract_spatial_question_and_options(
    page: pymupdf.Page,
    y_start: float,
    y_end: float,
    x_min: float = 10.0,
    x_max: Optional[float] = None,
    diagram_rects: Optional[List[Tuple[float, float, float, float]]] = None,
) -> Tuple[str, Dict[str, str]]:
    """Extract clean question stem + 2D-grid options by reconstructing 2D math once across the question."""
    pw = float(page.rect.width)
    if x_max is None:
        x_max = pw - 10.0

    opt_labels: List[Tuple[str, float, float, float, float]] = []
    num_to_let = {"1": "A", "2": "B", "3": "C", "4": "D"}
    raw = page.get_text("dict")
    for blk in raw.get("blocks", []):
        if blk.get("type") != 0:
            continue
        for line in blk.get("lines", []):
            for sp in line.get("spans", []):
                if is_math_font(sp.get("font", "")):
                    continue
                sx0, sy0, sx1, sy1 = sp["bbox"]
                if sy0 < y_start + 8.0 or sy1 > y_end + 4.0 or sx0 < x_min or sx1 > x_max:
                    continue
                if diagram_rects and any(
                    dr[0] - 4 <= (sx0 + sx1) / 2 <= dr[2] + 4 and dr[1] - 4 <= (sy0 + sy1) / 2 <= dr[3] + 4
                    for dr in diagram_rects
                ):
                    continue
                txt = (sp.get("text") or "").strip()
                m = OPT_LABEL_RE.match(txt)
                if m:
                    key = num_to_let.get(m.group(1), m.group(1)).upper()
                    opt_labels.append((key, sx0, sy0, sx1, sy1))
                else:
                    m2 = re.match(r"^\(([1-4A-D])\)\s+", txt)
                    if m2 and sx0 < pw * 0.65:
                        key = num_to_let.get(m2.group(1), m2.group(1)).upper()
                        opt_labels.append((key, sx0, sy0, sx0 + 14.0, sy1))

    seen = set()
    filtered_opts: List[Tuple[str, float, float, float, float]] = []
    opt_labels.sort(key=lambda o: (round(o[2] / 10), o[1]))
    for item in opt_labels:
        if item[0] not in seen:
            seen.add(item[0])
            filtered_opts.append(item)

    atoms = _collect_atoms(page, y_start + 8.0, y_end, x_min, x_max, exclude_rects=diagram_rects)
    bars = _collect_dark_bars(page, y_start + 8.0, y_end, x_min, x_max)
    prose_atoms = [a for a in atoms if a.kind == "prose"]
    math_atoms = _reconstruct_2d_math([a for a in atoms if a.kind == "math"], bars, prose_atoms=prose_atoms)
    active_prose = [a for a in prose_atoms if not a.children_used]
    all_atoms = active_prose + math_atoms

    if len(filtered_opts) < 2:
        stem = _atoms_to_text(all_atoms)
        stem = re.sub(r"^Q\s*\.?\s*\d{1,3}\s*[\.\):]?\s*", "", stem).strip()
        return stem, {}

    first_opt_y = min(o[2] for o in filtered_opts)
    stem_atoms = [a for a in all_atoms if a.cy < first_opt_y - 1.5 and a.y0 < first_opt_y - 1.5]
    stem = _atoms_to_text(stem_atoms)
    stem = re.sub(r"^Q\s*\.?\s*\d{1,3}\s*[\.\):]?\s*", "", stem).strip()

    rows: List[List[Tuple[str, float, float, float, float]]] = []
    for o in filtered_opts:
        placed = False
        for row in rows:
            if abs(o[2] - row[0][2]) <= 14.0:
                row.append(o)
                placed = True
                break
        if not placed:
            rows.append([o])
    rows.sort(key=lambda r: r[0][2])

    row_tops = [min(o[2] for o in r) for r in rows]
    options: Dict[str, str] = {}
    opt_atoms = [a for a in all_atoms if a not in stem_atoms]

    for r_idx, row in enumerate(rows):
        row.sort(key=lambda o: o[1])
        r_y_min = (row_tops[0] - 8.0) if r_idx == 0 else (row_tops[r_idx] - 2.0)
        r_y_max = (row_tops[r_idx + 1] - 2.0) if r_idx + 1 < len(rows) else (y_end + 8.0)

        for c_idx, (key, lx0, ly0, lx1, ly1) in enumerate(row):
            c_x_min = lx0 + 13.0
            c_x_max = (row[c_idx + 1][1] - 4.0) if c_idx + 1 < len(row) else x_max + 2.0
            cell_atoms = [
                a
                for a in opt_atoms
                if c_x_min - 2.0 <= a.cx <= c_x_max
                and r_y_min <= (a.y0 if a.height >= 16.0 else a.cy) < r_y_max
            ]
            val = _atoms_to_text(cell_atoms)
            val = re.sub(r"^\([1-4A-D]\)\s*", "", val).strip()
            options[key] = val

    return stem, options
