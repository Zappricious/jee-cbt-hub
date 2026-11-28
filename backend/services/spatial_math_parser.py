"""Spatial 2D Math & Prose Reconstructor for PDFs with separate math glyph layers (MathJax/KaTeX/Type3)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import pymupdf

MATH_FONT_HINTS = ("unnamed", "cmmi", "cmsy", "cmex", "math", "symbol", "katex", "stix", "mtex", "euclid", "mt-extra")

# Complete SymbolMT / MT-Extra Private Use Area decoding (\uf020 - \uf0fe)
SYMBOL_PUA_MAP = {
    "\uf020": " ",
    "\uf022": "∀",
    "\uf028": "(",
    "\uf029": ")",
    "\uf02b": "+",
    "\uf02d": "−",
    "\uf030": "0",
    "\uf031": "1",
    "\uf032": "2",
    "\uf033": "3",
    "\uf034": "4",
    "\uf035": "5",
    "\uf036": "6",
    "\uf037": "7",
    "\uf038": "8",
    "\uf039": "9",
    "\uf03c": "<",
    "\uf03d": "=",
    "\uf03e": ">",
    "\uf040": "≅",
    "\uf044": "Δ",
    "\uf04d": "M",
    "\uf051": "Θ",
    "\uf053": "∑",
    "\uf057": "Ω",
    "\uf05b": "[",
    "\uf05c": "∴",
    "\uf05d": "]",
    "\uf05e": "⊥",
    "\uf061": "α",
    "\uf062": "β",
    "\uf063": "χ",
    "\uf064": "δ",
    "\uf065": "ε",
    "\uf066": "φ",
    "\uf067": "γ",
    "\uf068": "η",
    "\uf06a": "ϕ",
    "\uf06b": "κ",
    "\uf06c": "λ",
    "\uf06d": "μ",
    "\uf06e": "ν",
    "\uf070": "π",
    "\uf071": "θ",
    "\uf072": "ρ",
    "\uf073": "σ",
    "\uf074": "τ",
    "\uf075": "υ",
    "\uf076": "ϖ",
    "\uf077": "ω",
    "\uf078": "ξ",
    "\uf079": "ψ",
    "\uf07a": "ζ",
    "\uf07b": "{",
    "\uf07d": "}",
    "\uf083": "⇌",
    "\uf086": "⇌",
    "\uf087": "",
    "\uf088": "",
    "\uf0a2": "′",
    "\uf0a3": "≤",
    "\uf0a5": "∞",
    "\uf0a6": "f",
    "\uf0ae": "→",
    "\uf0b0": "°",
    "\uf0b1": "±",
    "\uf0b2": "″",
    "\uf0b3": "≥",
    "\uf0b4": "×",
    "\uf0b5": "∝",
    "\uf0b7": "•",
    "\uf0b8": "÷",
    "\uf0b9": "≠",
    "\uf0bb": "≈",
    "\uf0be": "→",
    "\uf0c4": "⊗",
    "\uf0c5": "⊕",
    "\uf0c7": "∩",
    "\uf0c8": "∪",
    "\uf0ce": "∈",
    "\uf0cf": "∉",
    "\uf0d0": "∠",
    "\uf0d1": "∇",
    "\uf0d6": "√",
    "\uf0d7": "⋅",
    "\uf0d9": "∧",
    "\uf0da": "∨",
    "\uf0de": "⇒",
    "\uf0e0": "→",
    "\uf0e5": "∑",
    "\uf0e6": "(",
    "\uf0e9": "[",
    "\uf0ec": "{",
    "\uf0ef": "|",
    "\uf0f2": "∫",
    "\uf0f6": ")",
    "\uf0f9": "]",
    "\uf0fc": "}",
}
TALL_DELIM_DROP_PIECES = {"\uf0e7", "\uf0e8", "\uf0ea", "\uf0eb", "\uf0ed", "\uf0ee", "\uf0f7", "\uf0f8", "\uf0fa", "\uf0fb", "\uf0fd", "\uf0fe"}
MT_EXTRA_CHAR_MAP = {"l": "ℓ", "¡": "ℝ", "»": "", "¼": ""}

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
    "ℝ": r"\mathbb{R}",
    "∈": r"\in",
    "∉": r"\notin",
    "∪": r"\cup",
    "∩": r"\cap",
    "∀": r"\forall",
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
    "′": "'",
    "°": r"^\circ",
    "ℓ": r"\ell",
    "…": r"\ldots",
    "%": r"\%",
    "µ": r"\mu",
    "∩": r"\cap",
    "⋂": r"\bigcap",
    "∪": r"\cup",
    "⋃": r"\bigcup",
    "∈": r"\in",
    "∉": r"\notin",
    "⊂": r"\subset",
    "⊆": r"\subseteq",
    "⩽": r"\leqslant",
    "⩾": r"\geqslant",
    "⇒": r"\Rightarrow",
    "⟹": r"\implies",
    "⇐": r"\Leftarrow",
    "⇔": r"\Leftrightarrow",
    "∠": r"\angle",
    "∴": r"\therefore",
    "∵": r"\because",
    "≡": r"\equiv",
    "⋅": r"\cdot",
    "·": r"\cdot",
    "ƒ": "f",
    "→": r"\to",
    "∫": r"\int",
    "∑": r"\sum",
    "∏": r"\prod",
    "η": r"\eta",
    "κ": r"\kappa",
    "ξ": r"\xi",
    "ψ": r"\psi",
    "ζ": r"\zeta",
    "χ": r"\chi",
}


def is_math_font(font_name: str) -> bool:
    low = (font_name or "").lower()
    return any(h in low for h in MATH_FONT_HINTS)


def page_has_separate_math_layer(page: pymupdf.Page) -> bool:
    """Detect whether a page uses separate math fonts (e.g., Unnamed-T3 / KaTeX) or Kokila+math layers."""
    try:
        for blk in page.get_text("dict").get("blocks", []):
            if blk.get("type") != 0:
                continue
            for line in blk.get("lines", []):
                for sp in line.get("spans", []):
                    fn = sp.get("font", "")
                    if (is_math_font(fn) or "kokila" in fn.lower()) and (sp.get("text") or "").strip():
                        return True
    except Exception:
        pass
    return False


def page_uses_kokila(page: pymupdf.Page) -> bool:
    """Detect whether a page uses Kokila (whose TTF ascender bbox floats ~19pt above origin oy)."""
    try:
        for blk in page.get_text("dict").get("blocks", []):
            if blk.get("type") != 0:
                continue
            for line in blk.get("lines", []):
                for sp in line.get("spans", []):
                    if "kokila" in (sp.get("font", "")).lower() and (sp.get("text") or "").strip():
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


def _clean_text_glitches(s: str, font_name: str = "") -> str:
    s = s.replace("\u00ad", "")
    s = s.replace("\xa0", " ")
    s = re.sub(r"in\ufffdelastic", "inelastic", s)
    s = s.replace("\ufffd", "")
    fn_low = (font_name or "").lower()
    is_sym_font = "symbol" in fn_low
    is_mt_extra = "mt-extra" in fn_low or "mtextra" in fn_low
    out_chars: List[str] = []
    for ch in s:
        if is_sym_font and "\x20" <= ch <= "\xff":
            ch_norm = chr(ord(ch) + 0xF000)
        else:
            ch_norm = ch
        if ch_norm in TALL_DELIM_DROP_PIECES:
            continue
        if is_mt_extra and ch in MT_EXTRA_CHAR_MAP:
            out_chars.append(MT_EXTRA_CHAR_MAP[ch])
        elif ch == "\uf06c" and ("mt-extra" in fn_low or "euclid" in fn_low or "times" in fn_low):
            out_chars.append("ℓ")
        elif ch_norm in SYMBOL_PUA_MAP:
            out_chars.append(SYMBOL_PUA_MAP[ch_norm])
        elif "\uf020" <= ch <= "\uf0ff":
            # Map basic ASCII offset inside SymbolMT PUA when unlisted
            mapped_ord = ord(ch) - 0xF000
            out_chars.append(chr(mapped_ord) if 32 <= mapped_ord <= 126 else ch)
        else:
            out_chars.append(ch)
    return "".join(out_chars)


def _collect_dark_bars(
    page: pymupdf.Page,
    y_min: float,
    y_max: float,
    x_min: float,
    x_max: float,
    max_width: float = 260.0,
    exclude_rects: Optional[List[Tuple[float, float, float, float]]] = None,
) -> Tuple[List[_Bar], List[_Atom]]:
    """Collect dark horizontal fraction/radical bars AND vector radical symbols (√) inside the target bbox."""
    bars: List[_Bar] = []
    diag_strokes: List[Tuple[float, float, float, float]] = []
    filled_radicals: List[Tuple[float, float, float, float]] = []

    for d in page.get_drawings():
        r = d.get("rect")
        if not r:
            continue
        x0, y0, x1, y1 = float(r.x0), float(r.y0), float(r.x1), float(r.y1)
        w, h = x1 - x0, y1 - y0
        if y1 < y_min - 4.0 or y0 > y_max + 4.0 or x1 < x_min - 4.0 or x0 > x_max + 4.0:
            continue
        if exclude_rects:
            dcx, dcy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
            if any(er[0] - 2.0 <= dcx <= er[2] + 2.0 and er[1] - 2.0 <= dcy <= er[3] + 2.0 for er in exclude_rects):
                continue
        fill = d.get("fill")
        color = d.get("color")
        is_dark = False
        if isinstance(fill, (tuple, list)) and len(fill) >= 3 and max(fill[:3]) < 0.28:
            is_dark = True
        elif isinstance(color, (tuple, list)) and len(color) >= 3 and max(color[:3]) < 0.28:
            is_dark = True
        if not is_dark:
            continue

        items = d.get("items") or []
        if items and all(it[0] == "l" for it in items) and len(items) >= 2 and h <= 2.8:
            # Split multi-segment fraction bars exported as one compound drawing path (e.g. ALLEN RACE Q1(B), Q2(B))
            for it in items:
                p0, p1 = it[1], it[2]
                sx0, sy0 = float(p0.x), float(p0.y)
                sx1, sy1 = float(p1.x), float(p1.y)
                bx0, bx1 = min(sx0, sx1), max(sx0, sx1)
                by0, by1 = min(sy0, sy1), max(sy0, sy1)
                if 4.0 <= (bx1 - bx0) <= max_width and (by1 - by0) <= 2.8 and by0 >= y_min - 2.0:
                    bars.append(_Bar(bx0, by0, bx1, by1))
        elif 4.0 <= w <= max_width and h <= 2.8 and y0 >= y_min - 2.0:
            bars.append(_Bar(x0, y0, x1, y1))
        elif items and all(it[0] == "l" for it in items) and y0 >= y_min - 2.0:
            if fill is None and len(items) <= 2 and w <= 12.0 and 6.0 <= h <= 36.0:
                diag_strokes.append((x0, y0, x1, y1))
            elif fill is not None and len(items) >= 8 and 10.0 <= w <= 80.0 and 10.0 <= h <= 42.0:
                filled_radicals.append((x0, y0, x1, y1))

    # Sort bars top-to-bottom and pair each overbar with at most ONE radical stroke whose top starts at b.y0
    bars.sort(key=lambda b: (b.y0, b.x0))
    diag_strokes.sort(key=lambda s: -(s[3] - s[1]))
    rad_atoms: List[_Atom] = []
    matched_bar_ids: set[int] = set()
    for dx0, dy0, dx1, dy1 in diag_strokes:
        for b in bars:
            if id(b) in matched_bar_ids:
                continue
            if abs(dx1 - b.x0) <= 3.5 and abs(dy0 - b.y0) <= 2.5 and (dy1 - b.y0) >= 6.0:
                if any(ra.x0 <= b.x0 <= ra.x0 + 60.0 and ra.y0 + 3.0 <= b.y0 <= ra.y1 for ra in rad_atoms):
                    continue
                matched_bar_ids.add(id(b))
                rad_atoms.append(
                    _Atom(
                        kind="math",
                        x0=dx0 - 2.0,
                        y0=min(dy0, b.y0),
                        x1=b.x0,
                        y1=dy1,
                        ox=dx0 - 2.0,
                        oy=dy1,
                        size=11.0,
                        text="√",
                        latex=r"\sqrt",
                    )
                )
                break

    # Also support MS Word / MathType filled-polygon √+bar (without separate stroked overbar)
    for fx0, fy0, fx1, fy1 in filled_radicals:
        has_existing = any(abs(ra.x0 - fx0) <= 10.0 and abs(ra.y0 - fy0) <= 10.0 for ra in rad_atoms)
        if has_existing:
            continue
        overbar = _Bar(fx0 + 5.0, fy0, fx1, fy0 + 1.0)
        bars.append(overbar)
        rad_atoms.append(
            _Atom(
                kind="math",
                x0=fx0,
                y0=fy0,
                x1=fx0 + 5.0,
                y1=fy1,
                ox=fx0,
                oy=fy1,
                size=11.0,
                text="√",
                latex=r"\sqrt",
            )
        )

    return bars, rad_atoms


def _collect_atoms(
    page: pymupdf.Page,
    y_min: float,
    y_max: float,
    x_min: float,
    x_max: float,
    exclude_rects: Optional[List[Tuple[float, float, float, float]]] = None,
) -> List[_Atom]:
    """Extract prose sub-tokens (split on inline math/scripts) and individual math glyph atoms."""
    atoms: List[_Atom] = []
    raw = page.get_text("rawdict")
    ph = float(page.rect.height)

    # Determine median body font size inside the crop so small TimesNewRoman superscripts/subscripts split cleanly
    body_sizes: List[float] = []
    for blk in raw.get("blocks", []):
        if blk.get("type") != 0:
            continue
        for ln in blk.get("lines", []):
            for sp in ln.get("spans", []):
                sz = float(sp.get("size", 11.0))
                if sz >= 9.2 and not is_math_font(sp.get("font", "")):
                    for ch in sp.get("chars", []):
                        cy0, cy1 = ch["bbox"][1], ch["bbox"][3]
                        if cy1 >= y_min and cy0 <= y_max and ch["c"].strip():
                            body_sizes.append(sz)
    body_sizes.sort()
    body_size = max(9.8, body_sizes[len(body_sizes) // 2]) if body_sizes else 11.0
    script_cutoff = body_size * 0.78

    # First collect all raw spans/chars within region
    raw_spans: List[Tuple[dict, List[dict]]] = []
    small_char_boxes: List[Tuple[float, float, float, float]] = []
    for blk in raw.get("blocks", []):
        if blk.get("type") != 0:
            continue
        bx0, by0, bx1, by1 = blk["bbox"]
        if by1 < 22.0 or by0 > ph - 20.0:
            continue
        blk_txt = "".join(
            "".join(c["c"] for c in sp.get("chars", []))
            for ln in blk.get("lines", [])
            for sp in ln.get("spans", [])
        ).lower()
        if (
            "#paperphodna" in blk_txt
            or "mathongo.com" in blk_txt
            or "pw web/app" in blk_txt
            or "smart.link" in blk_txt
            or "space for rough work" in blk_txt
            or "think and learn" in blk_txt
            or "byju’s home learning" in blk_txt
            or "byju's home learning" in blk_txt
            or "www.fiitjee.com" in blk_txt
            or "fiitjee ltd" in blk_txt
            or "download the urbanpro" in blk_txt
            or "www.urbanpro.com" in blk_txt
            or "jee mains-2023" in blk_txt
            or "sri chaitanya iit academy" in blk_txt
            or "jee(advanced)-2025-paper" in blk_txt
        ):
            continue

        for line in blk.get("lines", []):
            for sp in line.get("spans", []):
                chars = sp.get("chars", [])
                if not chars:
                    continue
                font = sp.get("font", "")
                size = float(sp.get("size", 11.0))
                math_mode = is_math_font(font) or size <= script_cutoff
                kept = []
                for ch in chars:
                    cx0, cy0, cx1, cy1 = ch["bbox"]
                    ox, oy = ch["origin"]
                    if oy < y_min - 2 or oy > y_max + 2 or cx1 < x_min or cx0 > x_max:
                        continue
                    if exclude_rects and any(
                        er[0] - 2 <= (cx0 + cx1) / 2 <= er[2] + 2 and er[1] - 2 <= (cy0 + cy1) / 2 <= er[3] + 2
                        for er in exclude_rects
                    ):
                        continue
                    kept.append(ch)
                    if math_mode and ch["c"].strip():
                        small_char_boxes.append((cx0, cy0, cx1, cy1, oy))
                if kept:
                    raw_spans.append((sp, kept))

    def _has_math_between_nc(xl: float, xr: float, y_ref: float) -> bool:
        for mx0, my0, mx1, my1, moy in small_char_boxes:
            if abs(moy - y_ref) <= 8.0 and (xl - 1.5 <= (mx0 + mx1) / 2.0 <= xr + 0.5):
                return True
        return False

    small_script_chars: List[dict] = []
    tall_delim_anchors: List[_Atom] = []

    for sp, chars in raw_spans:
        font = sp.get("font", "")
        size = float(sp.get("size", 11.0))
        has_pua = any("\uf020" <= ch["c"] <= "\uf0ff" for ch in chars)
        sp_str = "".join(ch["c"] for ch in chars)
        # Word's Cambria Math often encodes whole English prose & option lines; treat multi-letter ASCII prose as prose unless subscript/superscript sized
        is_cambria_prose = (
            "cambria" in font.lower()
            and not has_pua
            and size > script_cutoff
            and (bool(re.search(r"[A-Za-z]{2,}", sp_str)) or bool(re.match(r"^\s*(?:\d+\.|[a-d]\.)", sp_str)))
        )
        math_mode = (is_math_font(font) and not is_cambria_prose) or size <= script_cutoff or has_pua

        if not math_mode:
            cur_chars: List[dict] = []

            def flush_prose() -> None:
                while cur_chars and not cur_chars[0]["c"].strip():
                    cur_chars.pop(0)
                while cur_chars and not cur_chars[-1]["c"].strip():
                    cur_chars.pop()
                if not cur_chars:
                    return
                txt = _clean_text_glitches("".join(c["c"] for c in cur_chars), font)
                if txt.strip():
                    # Split at inline option markers e.g. "(A) [F", " (b) freq", "2) C", "a. 4", "1. C and D"
                    split_pts = [0]
                    for m_opt in re.finditer(r"(?:^|\s)(?:\([1-4A-Da-d]\)|[1-4A-Da-d]\)|[A-Da-d]\.|1\.)(?=\s|$|[A-Za-z0-9\[])", txt):
                        m_start = m_opt.start()
                        while m_start < len(txt) and txt[m_start] == " ":
                            m_start += 1
                        m_end = m_opt.end()
                        after_sp = m_end
                        while after_sp < len(txt) and txt[after_sp] == " ":
                            after_sp += 1
                        if m_start > split_pts[-1]:
                            split_pts.append(m_start)
                        if after_sp < len(txt) and after_sp > split_pts[-1]:
                            split_pts.append(after_sp)
                    split_pts.append(len(txt))
                    tot_x0 = min(c["bbox"][0] for c in cur_chars)
                    tot_x1 = max(c["bbox"][2] for c in cur_chars)
                    tot_y0 = min(c["bbox"][1] for c in cur_chars)
                    tot_y1 = max(c["bbox"][3] for c in cur_chars)
                    tot_ox = cur_chars[0]["origin"][0]
                    tot_oy = cur_chars[0]["origin"][1]
                    tot_len = max(1, len(txt))
                    if len(split_pts) == 2:
                        atoms.append(
                            _Atom(
                                kind="prose",
                                x0=tot_x0,
                                y0=tot_y0,
                                x1=tot_x1,
                                y1=tot_y1,
                                ox=tot_ox,
                                oy=tot_oy,
                                size=size,
                                text=txt,
                            )
                        )
                    else:
                        span_w = max(1.0, tot_x1 - tot_x0)
                        for s_i in range(len(split_pts) - 1):
                            a_idx, b_idx = split_pts[s_i], split_pts[s_i + 1]
                            seg = txt[a_idx:b_idx].strip()
                            if not seg:
                                continue
                            # Trim leading/trailing spaces when estimating char bbox
                            l_trim = a_idx + (len(txt[a_idx:b_idx]) - len(txt[a_idx:b_idx].lstrip()))
                            r_trim = b_idx - (len(txt[a_idx:b_idx]) - len(txt[a_idx:b_idx].rstrip()))
                            sx0_seg = tot_x0 + (l_trim / tot_len) * span_w
                            sx1_seg = tot_x0 + (r_trim / tot_len) * span_w
                            atoms.append(
                                _Atom(
                                    kind="prose",
                                    x0=sx0_seg,
                                    y0=tot_y0,
                                    x1=sx1_seg,
                                    y1=tot_y1,
                                    ox=sx0_seg,
                                    oy=tot_oy,
                                    size=size,
                                    text=seg,
                                )
                            )
                cur_chars.clear()

            for idx_c, ch in enumerate(chars):
                cx0, cy0, cx1, cy1 = ch["bbox"]
                if ch["c"] == " ":
                    next_is_space = idx_c + 1 < len(chars) and chars[idx_c + 1]["c"] == " "
                    if (cx1 - cx0) > 4.2 or next_is_space:
                        flush_prose()
                        continue
                if cur_chars:
                    prev_x1 = cur_chars[-1]["bbox"][2]
                    cur_oy = ch["origin"][1]
                    has_vjump = bool(
                        ch["c"].strip()
                        and any(c["c"].strip() and abs(cur_oy - c["origin"][1]) > 2.5 for c in cur_chars)
                    )
                    if (
                        cx0 - prev_x1 > 4.2
                        or has_vjump
                        or _has_math_between_nc(prev_x1, cx0, cur_chars[0]["origin"][1])
                    ):
                        flush_prose()
                cur_chars.append(ch)
            flush_prose()
        else:
            fn_low = font.lower()
            is_sym_font = "symbol" in fn_low
            for ch in chars:
                raw_ch = ch["c"]
                ch_norm = chr(ord(raw_ch) + 0xF000) if (is_sym_font and "\x20" <= raw_ch <= "\xff") else raw_ch
                cx0, cy0, cx1, cy1 = ch["bbox"]
                ox, oy = ch["origin"]
                if ch_norm in TALL_DELIM_DROP_PIECES:
                    # Expand vertical bbox of the matching tall top delimiter piece (\uf0e6, \uf0f6, etc.)
                    for da in reversed(tall_delim_anchors):
                        if abs(da.x0 - cx0) <= 6.0 and cy1 > da.y0:
                            da.y0 = min(da.y0, cy0)
                            da.y1 = max(da.y1, cy1)
                            break
                    continue
                c_str = _clean_text_glitches(raw_ch, font)
                if not c_str.strip():
                    continue
                if size <= script_cutoff:
                    small_script_chars.append({"c": c_str, "x0": cx0, "y0": cy0, "x1": cx1, "y1": cy1, "oy": oy, "size": size})
                norm_y0 = (oy - 9.0) if c_str in ("→", "^") else cy0
                norm_y1 = (oy + 1.0) if c_str in ("→", "^") else cy1
                a_obj = _Atom(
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
                atoms.append(a_obj)
                if ch_norm in ("\uf0e6", "\uf0f6", "\uf0e9", "\uf0f9", "\uf0ec", "\uf0fc"):
                    tall_delim_anchors.append(a_obj)

    # Split trailing base token out of prose atoms sitting immediately left of small scripts (e.g. M^0 L^0 T^2, cm^x k^y, P_0)
    split_bases: List[_Atom] = []
    for sc in small_script_chars:
        if any(not b.children_used and -2.0 <= sc["x0"] - b.orig_x1 <= 2.5 and 0.8 <= abs(sc["oy"] - b.oy) <= 8.5 for b in split_bases):
            continue
        best_p: Optional[_Atom] = None
        best_dx = 99.0
        for p in atoms:
            if p.kind != "prose" or p.children_used:
                continue
            dx = sc["x0"] - p.x1
            dy = sc["oy"] - p.oy
            if -4.0 <= dx <= 6.5 and 0.8 <= abs(dy) <= 8.5 and dx < best_dx:
                best_dx = dx
                best_p = p
        if best_p is not None:
            ptxt = best_p.text.rstrip()
            m_tail = re.search(r"(m/s|ms|10|\d+|[A-Za-z]+|\)|\])$", ptxt)
            if m_tail:
                tail = m_tail.group(1)
                prefix = ptxt[: len(ptxt) - len(tail)].rstrip()
                if tail in ("sec", "cos", "sin", "tan", "cot", "csc"):
                    base_latex = f"\\{tail}"
                elif tail == "m/s":
                    base_latex = r"\text{m/s}"
                elif tail == "ms":
                    base_latex = r"\text{ms}"
                elif tail.isdigit() or len(tail) == 1:
                    base_latex = tail
                elif ptxt.lower() in ("is", "as", "at", "of", "in", "on", "to", "by", "or") or tail.lower() in ("is", "as", "at", "of", "in", "on", "to", "by", "or", "the", "and"):
                    continue
                else:
                    base_latex = tail[-1]
                    prefix = ptxt[:-1]
                    tail = tail[-1]
                orig_best_x1 = best_p.x1
                if prefix:
                    frac_w = (best_p.x1 - best_p.x0) * (len(prefix) / max(1, len(ptxt)))
                    tail_x0 = best_p.x0 + frac_w
                    best_p.text = prefix
                    best_p.x1 = tail_x0 - 1.0
                else:
                    tail_x0 = best_p.x0
                    best_p.children_used = True
                b_atom = _Atom(
                    kind="math",
                    x0=tail_x0,
                    y0=best_p.y0,
                    x1=orig_best_x1,
                    y1=best_p.y1,
                    ox=tail_x0,
                    oy=best_p.oy,
                    size=best_p.size,
                    text=tail,
                    latex=base_latex,
                )
                atoms.append(b_atom)
                split_bases.append(b_atom)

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

    # Pass 0: resolve tiny nested superscripts (e.g. 5pt '2' on 7pt 't' -> t^{2} inside e^{-\alpha t^2+\beta t+\gamma})
    active.sort(key=lambda a: a.x0)
    for idx_t, tiny in enumerate(active):
        if tiny.size > 6.5 or tiny.children_used or tiny.text in ("√", "∫"):
            continue
        best_p: Optional[_Atom] = None
        for p in reversed(active[:idx_t]):
            if p.children_used or p.text in ("√", "∫"):
                continue
            if p.size >= tiny.size + 1.2 and -1.5 <= tiny.x0 - p.orig_x1 <= 5.5 and 1.2 <= (p.oy - tiny.oy) <= 6.5:
                best_p = p
                break
        if best_p is not None and not best_p.sup_script:
            best_p.sup_script = tiny.latex.strip()
            best_p.x1 = max(best_p.x1, tiny.x1)
            best_p.y0 = min(best_p.y0, tiny.y0)
            tiny.children_used = True

    active = [a for a in active if not a.children_used]

    # Group consecutive small script characters (e.g., '-1', '3/2', '-\alpha t^{2}+\beta t+\gamma') with tight gap <= 4.5pt
    active.sort(key=lambda a: (round(a.oy / 4.0), a.x0))
    grouped: List[_Atom] = []
    i = 0
    while i < len(active):
        cur = active[i]
        cur_is_scr = cur.size <= 9.2 or (
            cur.size <= 10.8 and (cur.text.strip().isalnum() or cur.text.strip() in ("-", "−", "–", "+"))
        )
        if cur_is_scr:
            j = i + 1
            while j < len(active):
                nxt = active[j]
                nxt_is_scr = nxt.size <= 9.2 or (
                    nxt.size <= 10.8 and (nxt.text.strip().isalnum() or nxt.text.strip() in ("-", "−", "–", "+"))
                )
                if nxt_is_scr and abs(nxt.oy - cur.oy) <= 2.2 and -0.5 <= nxt.x0 - cur.x1 <= 4.5 and (cur.size <= 9.2 or nxt.size <= 10.8):
                    # Do not merge two separate 10.5pt normal numbers/variables unless one is a sign prefix or matches Kokila script
                    if cur.size > 9.2 and nxt.size > 9.2 and cur.text.strip() not in ("-", "−", "–", "+") and abs(nxt.oy - cur.oy) > 1.5:
                        break
                    blocked = any(
                        b.size >= max(cur.size, nxt.size) + 1.5 and abs(b.oy - cur.oy) <= 7.0 and cur.x1 - 1 <= b.cx <= nxt.x0 + 1
                        for b in active
                    )
                    if blocked:
                        break
                    if cur.render_latex().endswith(cur.sup_script or "") and cur.sup_script:
                        cur.latex = cur.render_latex()
                        cur.sup_script = ""
                    nxt_part = nxt.render_latex() if nxt.sup_script else nxt.latex
                    cur.latex += nxt_part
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

    # Sort strictly by x0 so a base atom is always visited before its sub/superscript; track orig_x1 and last_sup for nested scripts (e^{-t^{2}})
    grouped.sort(key=lambda a: a.x0)
    result: List[_Atom] = []
    used_idx = set()
    last_sup_child: Dict[int, _Atom] = {}
    for idx, atom in enumerate(grouped):
        if idx in used_idx:
            continue
        at_s = atom.text.strip()
        is_script_sz = atom.size <= 9.2 or (
            atom.size <= 10.8
            and len(at_s) <= 28
            and (at_s.isalnum() or re.match(r"^[+\-\u2212\u2013]?\d+(?:[+\-\u2212\u2013]\d*)?$", at_s) or at_s in ("-", "−", "–", "+", "'", "′"))
        )
        if is_script_sz:
            is_rad_idx = False
            if at_s.isalnum() and len(at_s) <= 2:
                for nxt_a in grouped:
                    if (
                        nxt_a.text == "√"
                        and -4.5 <= nxt_a.x0 - atom.x1 <= 8.0
                        and atom.x0 < nxt_a.x1
                        and nxt_a.y0 - 4.0 <= atom.cy <= nxt_a.y0 + nxt_a.height * 0.65
                    ):
                        is_rad_idx = True
                        break
            if is_rad_idx:
                result.append(atom)
                continue
            attached = False
            # First check if this is a 2nd-level superscript (e.g. '2' at 6.0pt on 't' at 7.8pt inside e^{-t^2})
            for base in reversed(result):
                sup_atom = last_sup_child.get(id(base))
                if (
                    sup_atom is not None
                    and sup_atom.size >= atom.size + 1.0
                    and -2.0 <= atom.x0 - sup_atom.orig_x1 <= 6.0
                    and 1.2 <= sup_atom.oy - atom.oy <= 6.5
                ):
                    scr = atom.latex.strip()
                    base.sup_script = f"{base.sup_script}^{{{scr}}}"
                    base.x1 = max(base.x1, atom.x1)
                    base.y0 = min(base.y0, atom.y0)
                    used_idx.add(idx)
                    attached = True
                    break
            if attached:
                continue

            # Prefer closest base in oy within tight 7.8pt window so adjacent option rows never steal scripts!
            candidates = [
                base
                for base in reversed(result)
                if base.size >= atom.size + 1.5
                and base.text not in ("√", "∫")
                and -2.0 <= atom.x0 - base.orig_x1 <= 8.0
                and 0.65 <= abs(atom.oy - base.oy) <= 8.5
            ]
            candidates.sort(key=lambda b: (abs(atom.oy - b.oy), abs(atom.x0 - b.orig_x1)))
            for base in candidates:
                dy = atom.oy - base.oy
                scr = atom.latex.strip()
                if dy > 0.65 and not base.sub_script:
                    base.sub_script = scr
                    attached = True
                elif dy < -1.0 and not base.sup_script:
                    base.sup_script = scr
                    last_sup_child[id(base)] = atom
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
    allow_prose_fracs: bool = True,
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
            if allow_prose_fracs and prose_atoms and fb.width >= 4.0 and (not num_atoms or not den_atoms or fb.width <= 120.0):
                p_num, p_den = check_candidates(prose_atoms, is_prose=True)
                comb_num = num_atoms + p_num
                comb_den = den_atoms + p_den
                if comb_num and comb_den and (p_num or p_den):
                    # Convert short prose tokens sitting directly over/under the fraction bar (e.g. 1/2, \Delta a/(a-b), hG/c^4) cleanly
                    if fb.width >= 40.0 and not num_atoms and not den_atoms:
                        num_str = rf"\text{{{' '.join(a.text.strip() for a in sorted(p_num, key=lambda x: x.x0))}}}"
                        den_str = rf"\text{{{' '.join(a.text.strip() for a in sorted(p_den, key=lambda x: x.x0))}}}"
                    else:
                        for pa in p_num + p_den:
                            if not pa.latex:
                                pa.latex = _char_to_latex(pa.text.strip())
                        num_str = _assemble_line_latex(comb_num)
                        den_str = _assemble_line_latex(comb_den)
                    all_kids = comb_num + comb_den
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
            if bar is not None and prose_atoms:
                for pa in prose_atoms:
                    if pa.children_used:
                        continue
                    if OPT_LABEL_RE.match(pa.text.strip()):
                        continue
                    if rx_min <= pa.cx <= rx_max and ry_min <= pa.cy <= ry_max and (pa.x1 - pa.x0) <= (bar.width + 14.0):
                        if not pa.latex:
                            pa.latex = _char_to_latex(pa.text.strip())
                        rad_kids.append(pa)
            if rad_kids:
                rad_index_str = ""
                rad_idx_atom: Optional[_Atom] = None
                for idx_cand in atoms:
                    if idx_cand.children_used or idx_cand is rad or idx_cand in rad_kids:
                        continue
                    c_s = idx_cand.text.strip()
                    if (
                        idx_cand.size <= 9.2
                        and c_s.isalnum()
                        and len(c_s) <= 2
                        and -4.5 <= rad.x0 - idx_cand.x1 <= 9.0
                        and idx_cand.x0 < rad.x1
                        and rad.y0 - 4.0 <= idx_cand.cy <= rad.y0 + rad.height * 0.65
                    ):
                        rad_index_str = c_s
                        rad_idx_atom = idx_cand
                        idx_cand.children_used = True
                        break
                inner = _assemble_line_latex(rad_kids)
                for k in rad_kids:
                    k.children_used = True
                rad.children_used = True
                rad_x0 = min(rad.x0, rad_idx_atom.x0) if rad_idx_atom else rad.x0
                rad_latex = rf"\sqrt[{rad_index_str}]{{{inner}}}" if rad_index_str else rf"\sqrt{{{inner}}}"
                atoms.append(
                    _Atom(
                        kind="math",
                        x0=rad_x0,
                        y0=min(rad.y0, *(k.y0 for k in rad_kids)),
                        x1=max(bar.x1 if bar else rad.x1, *(k.x1 for k in rad_kids)),
                        y1=max(rad.y1, *(k.y1 for k in rad_kids)),
                        ox=rad.ox,
                        oy=max(k.oy for k in rad_kids) if bar is None else rad.oy + 5.0,
                        size=11.0,
                        text=f"sqrt({inner})",
                        latex=rad_latex,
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
            # Merge separated $...$ blocks when an unmatched \left delimiter closes in a later $...$ block on the same line
            tokens = re.split(r"(\$[^$]*\$)", line_str)
            merged_toks: List[str] = []
            idx_t = 0
            while idx_t < len(tokens):
                tok = tokens[idx_t]
                if tok.startswith("$") and tok.endswith("$"):
                    inner = tok[1:-1]
                    bal = len(re.findall(r"\\left(?![a-zA-Z])", inner)) - len(re.findall(r"\\right(?![a-zA-Z])", inner))
                    if bal > 0:
                        acc = [inner]
                        j_t = idx_t + 1
                        closed = False
                        while j_t < len(tokens):
                            ntok = tokens[j_t]
                            if not ntok:
                                j_t += 1
                                continue
                            if ntok.startswith("$") and ntok.endswith("$"):
                                ninner = ntok[1:-1]
                                acc.append(ninner)
                                bal += len(re.findall(r"\\left(?![a-zA-Z])", ninner)) - len(re.findall(r"\\right(?![a-zA-Z])", ninner))
                                if bal <= 0:
                                    closed = True
                                    break
                            else:
                                if len(ntok.strip()) > 24:
                                    break
                                acc.append(ntok.replace("–", "-").replace("−", "-"))
                            j_t += 1
                        if closed:
                            merged_toks.append("$" + "".join(acc).strip() + "$")
                            idx_t = j_t + 1
                            continue
                merged_toks.append(tok)
                idx_t += 1

            # Safety guard: strip unbalanced \left / \right inside any $...$ block so KaTeX never errors on EOF
            final_toks: List[str] = []
            for tok in merged_toks:
                if tok.startswith("$") and tok.endswith("$"):
                    inner = tok[1:-1]
                    lc = len(re.findall(r"\\left(?![a-zA-Z])", inner))
                    rc = len(re.findall(r"\\right(?![a-zA-Z])", inner))
                    if lc != rc:
                        inner = re.sub(r"\\(?:left|right)(?![a-zA-Z])", "", inner)
                    final_toks.append("$" + inner + "$")
                else:
                    final_toks.append(tok)
            line_str = "".join(final_toks).strip()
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


OPT_LABEL_RE = re.compile(r"^\(([1-4A-Da-d])\)$")
OPT_LABEL_FLEX_RE = re.compile(r"^(?:\(([1-4A-Da-d])\)|([A-Da-d])\s*[\.\)]|([1-4])\s*\))$")


def _match_opt_token(txt: str) -> Optional[str]:
    m = OPT_LABEL_FLEX_RE.match((txt or "").strip())
    if not m:
        return None
    raw_k = m.group(1) or m.group(2) or m.group(3) or ""
    num_to_let = {"1": "A", "2": "B", "3": "C", "4": "D"}
    return num_to_let.get(raw_k, raw_k).upper()


def _kokila_collect_atoms(
    page: pymupdf.Page,
    oy_min: float,
    oy_max: float,
    x_min: float,
    x_max: float,
    exclude_rects: Optional[List[Tuple[float, float, float, float]]] = None,
) -> List[_Atom]:
    """Collect prose and math atoms using true baseline origin oy (fixes Kokila's offset TTF bbox)."""
    raw = page.get_text("rawdict")
    ph = float(page.rect.height)
    pw = float(page.rect.width)
    has_quiz_banner = any(
        chars[0]["origin"][1] < 72.0 and "quiz" in "".join(c["c"] for c in chars).lower()
        for blk in raw.get("blocks", []) if blk.get("type") == 0
        for ln in blk.get("lines", [])
        for sp in ln.get("spans", [])
        for chars in [sp.get("chars", [])] if chars
    )
    min_oy = 92.0 if has_quiz_banner else 58.0

    raw_chars: List[dict] = []
    for blk in raw.get("blocks", []):
        if blk.get("type") != 0:
            continue
        for ln in blk.get("lines", []):
            ln_txt = "".join("".join(c["c"] for c in sp.get("chars", [])) for sp in ln.get("spans", [])).strip()
            low_ln = ln_txt.lower()
            if any(
                h in low_ln
                for h in (
                    "target : jee",
                    "jee (main + advanced)",
                    "jee(main + advanced)",
                    "nurture course",
                    "phase : tops",
                    "phase-tops",
                    "physics / quiz",
                    "#paperphodna",
                    "mathongo.com",
                )
            ):
                continue
            if re.match(r"^e-\d+/\d+$", low_ln):
                continue
            for sp in ln.get("spans", []):
                fn = sp.get("font", "")
                sz = float(sp.get("size", 11.0))
                is_kok = "kokila" in fn.lower()
                sp_txt = "".join(c["c"] for c in sp.get("chars", [])).strip()
                # Skip top header badges like QUIZ / PHYSICS / CIRCULAR MOTION_QUIZ # 1
                if has_quiz_banner and not is_kok and any(c["origin"][1] < 105.0 for c in sp.get("chars", [])):
                    if fn.lower().startswith(("unnamed", "arial")) or sp_txt in ("QUIZ", "PHYSICS", "CIRCULAR MOTION_QUIZ # 1"):
                        continue
                for ch in sp.get("chars", []):
                    c_str = _clean_text_glitches(ch["c"])
                    ox, oy = ch["origin"]
                    cx0, _, cx1, _ = ch["bbox"]
                    if oy < oy_min or oy > oy_max or oy > ph - 76.0:
                        continue
                    if cx1 < x_min or cx0 > x_max:
                        continue
                    vy0 = oy - sz * 0.72
                    vy1 = oy + sz * 0.18
                    vcy = (vy0 + vy1) / 2.0
                    vcx = (cx0 + cx1) / 2.0
                    if exclude_rects and any(
                        er[0] - 2 <= vcx <= er[2] + 2 and er[1] - 2 <= vcy <= er[3] + 2
                        for er in exclude_rects
                    ):
                        continue
                    if oy < min_oy:
                        continue
                    if has_quiz_banner and not is_kok and oy < 103.0 and (cx0 < 95.0 or cx1 > 410.0 or fn.lower() == "arial-black"):
                        continue
                    raw_chars.append({
                        "c": c_str,
                        "font": fn,
                        "size": sz,
                        "is_kok": is_kok,
                        "ox": ox,
                        "oy": oy,
                        "x0": cx0,
                        "x1": cx1,
                        "y0": vy0,
                        "y1": vy1,
                    })

    # Separate main Kokila body prose (>= 12.2pt) from math/symbol/sub-superscript characters
    prose_chars = [c for c in raw_chars if c["is_kok"] and c["size"] >= 12.2]
    math_raw = [c for c in raw_chars if not (c["is_kok"] and c["size"] >= 12.2) and c["c"].strip()]

    # Build prose runs split on newlines/wide gaps OR inline math interruptions (subscripts/fractions/symbols mid-span!)
    prose_chars.sort(key=lambda c: (round(c["oy"] / 3.0), c["x0"]))
    atoms: List[_Atom] = []
    cur: List[dict] = []

    def _has_math_between(x_left: float, x_right: float, oy_ref: float, allow_left_overlap: float = 0.5) -> bool:
        for mc in math_raw:
            if abs(mc["oy"] - oy_ref) <= 9.0:
                mc_cx = (mc["x0"] + mc["x1"]) / 2.0
                if x_left - allow_left_overlap <= mc_cx <= x_right + 0.5:
                    return True
        return False

    def flush_p() -> None:
        if not cur:
            return
        txt = "".join(c["c"] for c in cur)
        if txt.strip():
            atoms.append(
                _Atom(
                    kind="prose",
                    x0=min(c["x0"] for c in cur),
                    y0=min(c["y0"] for c in cur),
                    x1=max(c["x1"] for c in cur),
                    y1=max(c["y1"] for c in cur),
                    ox=cur[0]["ox"],
                    oy=cur[0]["oy"],
                    size=cur[0]["size"],
                    text=txt,
                )
            )
        cur.clear()

    for idx_c, ch in enumerate(prose_chars):
        if not ch["c"].strip():
            if cur:
                # Look ahead to the next non-space prose char on the same baseline line
                j_nxt = idx_c + 1
                while j_nxt < len(prose_chars) and not prose_chars[j_nxt]["c"].strip() and abs(prose_chars[j_nxt]["oy"] - cur[0]["oy"]) <= 3.5:
                    j_nxt += 1
                same_line_nxt = (
                    j_nxt < len(prose_chars)
                    and abs(prose_chars[j_nxt]["oy"] - cur[0]["oy"]) <= 3.5
                    and prose_chars[j_nxt]["x0"] >= cur[-1]["x1"] - 2.0
                )
                nxt_x0 = prose_chars[j_nxt]["x0"] if same_line_nxt else (cur[-1]["x1"] + 99.0)
                if not same_line_nxt or (nxt_x0 - cur[-1]["x1"]) > 7.5 or _has_math_between(cur[-1]["x1"], nxt_x0, cur[0]["oy"], allow_left_overlap=3.8):
                    flush_p()
                else:
                    cur.append(ch)
            continue
        if cur:
            if (
                abs(ch["oy"] - cur[0]["oy"]) > 3.5
                or ch["x0"] < cur[-1]["x1"] - 2.0
                or (ch["x0"] - cur[-1]["x1"]) > 7.5
                or _has_math_between(cur[-1]["x1"], ch["x0"], cur[0]["oy"])
            ):
                flush_p()
        cur.append(ch)
    flush_p()

    # Attach tiny Kokila sub/superscripts (e.g., v_0, v^3, v_0^2, m_1, r_1, m/s^2)
    # onto a trailing variable/unit split out of the immediately preceding Kokila prose atom
    small_kok_cands = [
        c for c in math_raw
        if (c["is_kok"] and c["size"] <= 11.5)
        or (c["size"] <= 10.8 and c["c"] in ("-", "−", "–"))
    ]
    split_bases: List[_Atom] = []
    for sc in small_kok_cands:
        # First check if we already split a base atom that handles this subscript/superscript (e.g. v -> ^2 and _0!)
        if any(
            not b.children_used and -2.0 <= sc["x0"] - b.orig_x1 <= 12.0 and 1.2 <= abs(sc["oy"] - b.oy) <= 8.5
            for b in split_bases
        ):
            continue
        best_p: Optional[_Atom] = None
        best_dx = 99.0
        for p in atoms:
            if p.kind != "prose" or p.children_used:
                continue
            dx = sc["x0"] - p.x1
            dy = sc["oy"] - p.oy
            if -4.5 <= dx <= 6.5 and 1.2 <= abs(dy) <= 8.5:
                if dx < best_dx:
                    best_dx = dx
                    best_p = p
        if best_p is not None:
            ptxt = best_p.text.rstrip()
            m_tail = re.search(r"(m/s|ms|\d+|[A-Za-z\u0192]+|\))$", ptxt)
            if m_tail:
                tail = m_tail.group(1)
                prefix = ptxt[: len(ptxt) - len(tail)].rstrip()
                if tail in ("sec", "cos", "sin", "tan", "cot", "csc"):
                    base_latex = f"\\{tail}"
                elif tail == "m/s":
                    base_latex = r"\text{m/s}"
                elif tail == "ms":
                    base_latex = r"\text{ms}"
                elif tail == "ƒ":
                    base_latex = "f"
                elif tail.isdigit() or len(tail) == 1:
                    base_latex = tail
                elif ptxt.lower() in ("is", "as", "at", "of", "in", "on", "to", "by", "or") or tail.lower() in ("is", "as", "at", "of", "in", "on", "to", "by", "or", "the", "and"):
                    continue
                else:
                    base_latex = tail[-1]
                    prefix = ptxt[:-1]
                    tail = tail[-1]
                if prefix:
                    frac_w = (best_p.x1 - best_p.x0) * (len(prefix) / max(1, len(ptxt)))
                    tail_x0 = best_p.x0 + frac_w
                    best_p.text = prefix
                    best_p.x1 = tail_x0 - 1.0
                else:
                    tail_x0 = best_p.x0
                    best_p.children_used = True
                base_atom = _Atom(
                    kind="math",
                    x0=tail_x0,
                    y0=best_p.y0,
                    x1=max(tail_x0 + 4.0, sc["x0"]),
                    y1=best_p.y1,
                    ox=tail_x0,
                    oy=best_p.oy,
                    size=best_p.size,
                    text=tail,
                    latex=base_latex,
                )
                atoms.append(base_atom)
                split_bases.append(base_atom)

    # Now build math _Atoms (character-level for accents/subscripts so 2D reconstruction & ^/vec are exact)
    for c in math_raw:
        ch = c["c"]
        if not ch.strip():
            continue
        oy = c["oy"]
        sz = c["size"]
        # Accent norm box for ^ and →
        y0 = (oy - 9.0) if ch in ("→", "^") else c["y0"]
        y1 = (oy + 1.0) if ch in ("→", "^") else c["y1"]
        atoms.append(
            _Atom(
                kind="math",
                x0=c["x0"],
                y0=y0,
                x1=c["x1"],
                y1=y1,
                ox=c["ox"],
                oy=oy,
                size=sz,
                text=ch,
                latex=_char_to_latex(ch),
            )
        )

    # Promote standalone '/' sitting right beside Tahoma/Greek math atoms (e.g. \pi/\omega) to math
    for p in atoms:
        if p.kind == "prose" and p.text.strip() in ("/", "+", "-", "="):
            if any(
                m.kind == "math" and abs(m.oy - p.oy) <= 8.0 and (abs(m.x1 - p.x0) <= 6.0 or abs(p.x1 - m.x0) <= 6.0)
                for m in atoms
            ):
                p.kind = "math"
                p.latex = p.text.strip()

    return [a for a in atoms if not a.children_used]


def _extract_kokila_region_text_and_options(
    page: pymupdf.Page,
    oy_start: float,
    oy_end: float,
    x_min: float = 10.0,
    x_max: Optional[float] = None,
    diagram_rects: Optional[List[Tuple[float, float, float, float]]] = None,
    allow_frac_bars: bool = True,
    extract_options: bool = True,
    max_bar_width: float = 260.0,
    allow_prose_fracs: bool = True,
) -> Tuple[str, Dict[str, str]]:
    """Baseline-accurate extractor for Kokila/ALLEN-style JEE sheets with 2D equations."""
    pw = float(page.rect.width)
    if x_max is None:
        x_max = pw - 10.0

    # Find option labels (A), (B), (C), (D) using origin oy
    opt_labels: List[Tuple[str, float, float, float, float]] = []
    num_to_let = {"1": "A", "2": "B", "3": "C", "4": "D"}
    raw = page.get_text("rawdict")
    for blk in raw.get("blocks", []):
        if blk.get("type") != 0:
            continue
        for line in blk.get("lines", []):
            for sp in line.get("spans", []):
                if "kokila" not in (sp.get("font", "")).lower() or sp.get("size", 0) < 12.0:
                    continue
                chars = sp.get("chars", [])
                if not chars:
                    continue
                oy = chars[0]["origin"][1]
                sx0, _, sx1, _ = sp["bbox"]
                if oy < oy_start - 2.0 or oy > oy_end + 4.0 or sx0 < x_min or sx1 > x_max:
                    continue
                if diagram_rects and any(
                    dr[0] - 4 <= (sx0 + sx1) / 2 <= dr[2] + 4 and dr[1] - 4 <= oy - 5 <= dr[3] + 4
                    for dr in diagram_rects
                ):
                    continue
                txt = "".join(c["c"] for c in chars).strip()
                m = OPT_LABEL_RE.match(txt)
                if m:
                    key = num_to_let.get(m.group(1), m.group(1)).upper()
                    opt_labels.append((key, sx0, oy, sx1, oy))
                else:
                    m2 = re.match(r"^\(([1-4A-D])\)\s+", txt)
                    if m2 and sx0 < x_max - 20.0:
                        key = num_to_let.get(m2.group(1), m2.group(1)).upper()
                        opt_labels.append((key, sx0, oy, sx0 + 16.0, oy))

    seen = set()
    filtered_opts: List[Tuple[str, float, float, float, float]] = []
    opt_labels.sort(key=lambda o: (round(o[2] / 8), o[1]))
    for item in opt_labels:
        if item[0] not in seen:
            seen.add(item[0])
            filtered_opts.append(item)

    atoms = _kokila_collect_atoms(page, oy_start - 2.0, oy_end + 4.0, x_min, x_max, exclude_rects=diagram_rects)
    bars, vec_rads = _collect_dark_bars(page, oy_start - 22.0, oy_end + 8.0, x_min, x_max, max_width=max_bar_width, exclude_rects=diagram_rects) if allow_frac_bars else ([], [])
    prose_atoms = [a for a in atoms if a.kind == "prose"]
    math_atoms = _reconstruct_2d_math(
        [a for a in atoms if a.kind == "math"] + vec_rads,
        bars,
        prose_atoms=prose_atoms,
        allow_prose_fracs=allow_prose_fracs,
    )
    all_atoms = [a for a in prose_atoms if not a.children_used] + math_atoms

    def _assemble_by_oy(atom_list: List[_Atom]) -> str:
        if not atom_list:
            return ""
        # Group by origin oy within tolerance
        s_atoms = sorted(atom_list, key=lambda a: (a.oy, a.x0))
        lines: List[List[_Atom]] = []
        for a in s_atoms:
            placed = False
            for ln in lines:
                p_oys = [it.oy for it in ln if it.kind == "prose" or it.size >= 11.0]
                ref_oy = (sum(p_oys) / len(p_oys)) if p_oys else ln[0].oy
                tol = 14.0 if a.height >= 18.0 else 8.5
                if abs(a.oy - ref_oy) <= tol:
                    ln.append(a)
                    placed = True
                    break
            if not placed:
                lines.append([a])
        lines.sort(key=lambda ln: min(it.oy for it in ln))
        line_strs: List[str] = []
        for ln in lines:
            ln.sort(key=lambda a: a.x0)
            parts: List[str] = []
            math_buf: List[_Atom] = []
            def flush_m() -> None:
                nonlocal math_buf
                if not math_buf:
                    return
                expr = _assemble_line_latex(math_buf)
                if expr:
                    parts.append(f"${expr}$")
                math_buf = []
            for it in ln:
                if it.kind == "math":
                    math_buf.append(it)
                else:
                    flush_m()
                    t = it.text.strip()
                    if t:
                        parts.append(t)
            flush_m()
            buf: List[str] = []
            for p in parts:
                if not buf:
                    buf.append(p)
                elif p[0] in ".,;:?!)]}" or buf[-1].endswith(("(", "[", "{")):
                    buf.append(p)
                else:
                    buf.append(" " + p)
            ls = "".join(buf).strip()
            if ls:
                line_strs.append(ls)
        joined = " ".join(line_strs)
        joined = re.sub(r"\$\s+\$", " ", joined)
        # Clean common Kokila/Math conversions: sin $-1 -> $\sin^{-1}, $\pi \ell$ n2 -> $\pi\ln 2$, \omega_{moon} -> \omega_{\text{moon}}
        joined = re.sub(r"\b(sin|cos|tan|cot|sec|csc)\s*\$\s*-?\s*1", r"$\\\1^{-1}", joined)
        joined = re.sub(r"\\ell\$\s*n(\d*)", lambda m: rf"\ln {m.group(1)}$" if m.group(1) else r"\ln$", joined)
        joined = re.sub(r"\\omega\s*(moon|earth|ship)\b", r"\\omega_{\\text{\1}}", joined)
        joined = re.sub(r"(\\(?:sin|cos|tan|cot|sec|csc))\s*\\\s+", r"\1 ", joined)
        return _polish_spacing(joined)

    if not extract_options or len(filtered_opts) < 2:
        stem = _assemble_by_oy(all_atoms)
        if extract_options:
            stem = re.sub(r"^(?:Q\s*\.?\s*)?\d{1,3}\s*[\.\):]\s*", "", stem).strip()
        return stem, {}

    first_opt_oy = min(o[2] for o in filtered_opts)
    # Indented wrapped option lines (x0 >= 88) starting slightly above a vertically centered (A) label belong to option (A), NOT the stem!
    def _is_stem_atom(a: _Atom) -> bool:
        if a.oy < first_opt_oy - 15.0:
            return True
        if a.oy < first_opt_oy - 4.0 and a.x0 < 88.0:
            return True
        return False

    stem_atoms = [a for a in all_atoms if _is_stem_atom(a)]
    stem_atom_ids = {id(a) for a in stem_atoms}
    stem = _assemble_by_oy(stem_atoms)
    stem = re.sub(r"^(?:Q\s*\.?\s*)?\d{1,3}\s*[\.\):]\s*", "", stem).strip()

    rows: List[List[Tuple[str, float, float, float, float]]] = []
    for o in filtered_opts:
        placed = False
        for row in rows:
            if abs(o[2] - row[0][2]) <= 8.5:
                row.append(o)
                placed = True
                break
        if not placed:
            rows.append([o])
    rows.sort(key=lambda r: r[0][2])

    row_oys = [min(o[2] for o in r) for r in rows]
    options: Dict[str, str] = {}
    opt_atoms = [
        a for a in all_atoms
        if id(a) not in stem_atom_ids and not (a.kind == "prose" and OPT_LABEL_RE.match(a.text.strip()))
    ]

    for r_idx, row in enumerate(rows):
        row.sort(key=lambda o: o[1])
        r_oy_min = (row_oys[0] - 15.0) if r_idx == 0 else ((row_oys[r_idx - 1] + row_oys[r_idx]) / 2.0 - 2.0)
        r_oy_max = ((row_oys[r_idx] + row_oys[r_idx + 1]) / 2.0 - 2.0) if r_idx + 1 < len(rows) else (oy_end + 1.0)
        for c_idx, (key, lx0, loy, lx1, _) in enumerate(row):
            c_x_min = lx0 + 13.0
            c_x_max = (row[c_idx + 1][1] - 4.0) if c_idx + 1 < len(row) else x_max + 2.0
            cell_atoms = [
                a for a in opt_atoms
                if c_x_min - 2.0 <= a.cx <= c_x_max and r_oy_min <= a.oy < r_oy_max
            ]
            val = _assemble_by_oy(cell_atoms)
            val = re.sub(r"^\([1-4A-D]\)\s*", "", val).strip()
            options[key] = val

    return stem, options


def extract_spatial_question_and_options(
    page: pymupdf.Page,
    y_start: float,
    y_end: float,
    x_min: float = 10.0,
    x_max: Optional[float] = None,
    diagram_rects: Optional[List[Tuple[float, float, float, float]]] = None,
    allow_frac_bars: bool = True,
    extract_options: bool = True,
    max_bar_width: float = 260.0,
    allow_prose_fracs: bool = True,
) -> Tuple[str, Dict[str, str]]:
    """Extract clean question stem + 2D-grid options by reconstructing 2D math once across the question."""
    if page_uses_kokila(page):
        return _extract_kokila_region_text_and_options(
            page,
            oy_start=y_start,
            oy_end=y_end,
            x_min=x_min,
            x_max=x_max,
            diagram_rects=diagram_rects,
            allow_frac_bars=allow_frac_bars,
            extract_options=extract_options,
            max_bar_width=max_bar_width,
            allow_prose_fracs=allow_prose_fracs,
        )
    pw = float(page.rect.width)
    if x_max is None:
        x_max = pw - 10.0

    opt_labels: List[Tuple[str, float, float, float, float]] = []
    num_to_let = {"1": "A", "2": "B", "3": "C", "4": "D"}
    paren_labels: List[Tuple[str, float, float, float, float]] = []
    rparen_labels: List[Tuple[str, float, float, float, float]] = []
    one_dot_candidates: List[Tuple[str, float, float, float, float]] = []
    dot_labels: List[Tuple[str, float, float, float, float]] = []

    raw = page.get_text("dict")
    op_boxes: List[Tuple[float, float, float]] = []
    for blk in raw.get("blocks", []):
        if blk.get("type") != 0:
            continue
        for line in blk.get("lines", []):
            for sp in line.get("spans", []):
                bb = sp["bbox"]
                if bb[1] < y_start - 4.0 or bb[3] > y_end + 4.0:
                    continue
                st = (sp.get("text") or "").strip()
                if st and st[-1] in ("-", "–", "−", "+", "=", "/", "("):
                    op_boxes.append((float(bb[2]), float(bb[1]), float(bb[3])))

    rparen_extra_candidates: List[Tuple[str, float, float, float, float]] = []
    for blk in raw.get("blocks", []):
        if blk.get("type") != 0:
            continue
        for line in blk.get("lines", []):
            lx0_line = float(line["bbox"][0])
            for sp_i, sp in enumerate(line.get("spans", [])):
                sp_font = (sp.get("font") or "").lower()
                if is_math_font(sp_font) and "cambria" not in sp_font:
                    continue
                sx0, sy0, sx1, sy1 = sp["bbox"]
                if sy0 < y_start - 1.0 or sy1 > y_end + 4.0 or sx0 < x_min - 2.0 or sx1 > x_max + 2.0:
                    continue
                txt = (sp.get("text") or "").strip()
                raw_sp_txt = sp.get("text") or ""
                is_explicit_opt_tok = bool(
                    re.match(r"^\([1-4A-Da-d]\)$", txt) or re.match(r"^[1-4A-Da-d]\)$", txt)
                )
                if not is_explicit_opt_tok and diagram_rects and any(
                    dr[0] - 4 <= (sx0 + sx1) / 2 <= dr[2] + 4 and dr[1] - 4 <= (sy0 + sy1) / 2 <= dr[3] - 1.5
                    for dr in diagram_rects
                ):
                    continue
                span_w = max(1.0, sx1 - sx0)
                span_len = max(1, len(raw_sp_txt))

                # Bucket 1: Explicit parenthesized labels (A)-(D), (a)-(d), (1)-(4)
                m_par = re.match(r"^\(([1-4A-Da-d])\)$", txt)
                if m_par:
                    key = num_to_let.get(m_par.group(1), m_par.group(1)).upper()
                    paren_labels.append((key, sx0, sy0, sx1, sy1))
                    continue
                for m_in in re.finditer(r"(?:^|\s|(?<=[a-zA-Z0-9\)\].]))\(([1-4A-Da-d])\)(?=\s|$|[A-Za-z0-9\[])", raw_sp_txt):
                    raw_tok = m_in.group(1)
                    key = num_to_let.get(raw_tok, raw_tok).upper()
                    prefix_before = raw_sp_txt[: m_in.start(1) - 1]
                    # Reject function arguments like "f (4)" / "g (2)" / "P (3)" / "(g o f)(b)" while preserving ") (C)" in option rows!
                    if re.search(r"\b[fghPFG]\s+$", prefix_before) or (raw_tok in "abcd" and prefix_before.endswith(")")):
                        continue
                    if raw_tok in "abcd" and any(r"[A-Z]" and p_txt == "A" for p_txt, *_ in paren_labels):
                        continue
                    if m_in.start() > 0 and raw_sp_txt[m_in.start() - 1] == " " and not paren_labels and key != "A":
                        continue
                    est_x = sx0 + (max(0, m_in.start(1) - 1) / span_len) * span_w
                    if est_x < x_max - 12.0:
                        paren_labels.append((key, est_x, sy0, est_x + 14.0, sy1))

                # Bucket 2: Right-paren labels 1)-4), A)-D), a)-d) + standalone "1." candidate (Sri Chaitanya lists)
                m_rp = re.match(r"^([1-4A-Da-d])\)$", txt)
                if m_rp:
                    # Reject inline math variable closings like "(c - d)" or "(d - a)" right after an operator
                    is_inline_math_var = False
                    if m_rp.group(1) in "abcd":
                        cy_sp = (sy0 + sy1) / 2.0
                        if sp_i > 0 and sx0 - line["spans"][sp_i - 1]["bbox"][2] < 10.0:
                            is_inline_math_var = True
                        elif any(abs((oy0 + oy1) / 2.0 - cy_sp) <= 5.0 and -2.0 <= sx0 - ox1 <= 10.0 for ox1, oy0, oy1 in op_boxes):
                            is_inline_math_var = True
                    if not is_inline_math_var:
                        key = num_to_let.get(m_rp.group(1), m_rp.group(1)).upper()
                        rparen_labels.append((key, sx0, sy0, sx1, sy1))
                elif sp_i == 0 and re.match(r"^([1-4])\.(?=\s|$)", txt):
                    one_dot_candidates.append((num_to_let[txt[0]], sx0, sy0, min(sx1, sx0 + 14.0), sy1))
                elif sp_i == 0 and re.match(r"^[2-4]$", txt) and ("bold" in sp_font or sx0 < 210.0):
                    rparen_extra_candidates.append((num_to_let[txt], sx0, sy0, min(sx1, sx0 + 12.0), sy1))
                else:
                    matched_rp_span = False
                    for m_rp_in in re.finditer(r"(?:^|\s)([1-4A-Da-d])\)(?=\s|$|[A-Za-z0-9\[])", raw_sp_txt):
                        key = num_to_let.get(m_rp_in.group(1), m_rp_in.group(1)).upper()
                        # Ignore closing paren in intervals like "[−4, 4)" or "f(4)"
                        prefix_rp = raw_sp_txt[: m_rp_in.start(1)]
                        if re.search(r"[\(\[,]\s*[-+\d\s]*$", prefix_rp):
                            continue
                        if m_rp_in.start() > 0 and raw_sp_txt[m_rp_in.start() - 1] == " " and not rparen_labels and key != "A":
                            continue
                        est_x = sx0 + (max(0, m_rp_in.start(1)) / span_len) * span_w
                        if est_x < x_max - 12.0:
                            rparen_labels.append((key, est_x, sy0, est_x + 14.0, sy1))
                            matched_rp_span = True
                    # Typo fallback for "2 A is not correct..." / standalone bold "2 " missing ")" when 1), 3), 4) exist
                    if not matched_rp_span and sp_i == 0 and re.match(r"^([2-4])\s+(?=[A-Za-z\\\[])", txt):
                        m_bare2 = re.match(r"^([2-4])\s+", txt)
                        if m_bare2:
                            rparen_extra_candidates.append((num_to_let[m_bare2.group(1)], sx0, sy0, min(sx1, sx0 + 12.0), sy1))
                    elif not matched_rp_span and "bold" in sp_font and re.match(r"^([2-4])$", txt) and sx0 < 240.0:
                        rparen_extra_candidates.append((num_to_let[txt], sx0, sy0, min(sx1, sx0 + 12.0), sy1))

                # Bucket 3: Dot labels a.-d. / A.-D. (only at start of line or standalone span, e.g. BYJU'S / InfinitySheets / UrbanPro)
                if sp_i == 0 or (abs(sx0 - lx0_line) < 4.0) or re.match(r"^[A-Da-d]\.$", txt):
                    m_dot = re.match(r"^([A-Da-d])\.(?=\s|$)", txt)
                    if m_dot:
                        dot_labels.append((m_dot.group(1).upper(), sx0, sy0, min(sx1, sx0 + 14.0), sy1))
                    else:
                        for m_d_in in re.finditer(r"(?:^|\s)([A-Da-d])\.(?=\s|$)", raw_sp_txt):
                            if m_d_in.start() > 0 and not re.match(r"^[A-Da-d]\.\s", raw_sp_txt.lstrip()):
                                continue
                            key = m_d_in.group(1).upper()
                            est_x = sx0 + (max(0, m_d_in.start(1)) / span_len) * span_w
                            if est_x < x_max - 12.0:
                                dot_labels.append((key, est_x, sy0, est_x + 14.0, sy1))

    # Choose active option label bucket by highest distinct count (breaking ties: paren > rparen > dot)
    n_par = len({o[0] for o in paren_labels})
    n_rpar = len({o[0] for o in rparen_labels} | {c[0] for c in one_dot_candidates if c[0] == "A"} if len({o[0] for o in rparen_labels}) >= 2 else set())
    n_dot = len({o[0] for o in dot_labels})

    chosen_mode = "none"
    if max(n_par, n_rpar, n_dot) >= 2:
        # Prefer explicit highest-count bucket; on tie prefer paren > rparen > dot
        best_score = max((n_par, 3), (n_rpar, 2), (n_dot, 1))
        if best_score == (n_par, 3) and n_par >= 2:
            chosen_mode = "paren"
        elif best_score == (n_rpar, 2) and n_rpar >= 2:
            chosen_mode = "rparen"
        elif n_dot >= 2:
            chosen_mode = "dot"

    if chosen_mode == "paren":
        opt_labels = paren_labels
        opt_mode = "paren"
        active_opt_strip_re = re.compile(r"^\(([1-4A-Da-d])\)\s*")
    elif chosen_mode == "rparen":
        seen_rp = {o[0] for o in rparen_labels}
        opt_labels = list(rparen_labels)
        for c in one_dot_candidates:
            if c[0] not in seen_rp:
                opt_labels.append(c)
                seen_rp.add(c[0])
        for c in rparen_extra_candidates:
            if c[0] not in seen_rp:
                opt_labels.append(c)
                seen_rp.add(c[0])
        opt_mode = "rparen"
        active_opt_strip_re = re.compile(r"^(?:[1-4A-Da-d]\)|[1-4]\.|[2-4](?=\s))\s*")
    elif chosen_mode == "dot":
        opt_labels = dot_labels
        opt_mode = "dot"
        active_opt_strip_re = re.compile(r"^[A-Da-d]\.\s*")
    else:
        opt_labels = []
        opt_mode = "none"
        active_opt_strip_re = OPT_LABEL_RE

    seen = set()
    filtered_opts: List[Tuple[str, float, float, float, float]] = []
    opt_labels.sort(key=lambda o: (round(o[2] / 10), o[1]))
    for item in opt_labels:
        k_it = item[0]
        if k_it not in seen:
            seen.add(k_it)
            filtered_opts.append(item)
        elif opt_mode == "rparen" and k_it == "C" and "D" not in seen:
            # Handle source PDF typos like printing "3)" twice instead of "4)"
            seen.add("D")
            filtered_opts.append(("D", item[1], item[2], item[3], item[4]))

    atoms = _collect_atoms(page, y_start - 1.0, y_end, x_min, x_max, exclude_rects=diagram_rects)
    bars, vec_rads = _collect_dark_bars(page, y_start - 1.0, y_end, x_min, x_max, exclude_rects=diagram_rects)
    prose_atoms = [a for a in atoms if a.kind == "prose"]
    math_atoms = _reconstruct_2d_math([a for a in atoms if a.kind == "math"] + vec_rads, bars, prose_atoms=prose_atoms)
    active_prose = [a for a in prose_atoms if not a.children_used]
    all_atoms = active_prose + math_atoms

    stem_clean_re = re.compile(r"^(?:\*\s*)?(?:Q(?:uestion)?\s*\.?\s*)?\d{1,3}\s*(?:[\.\):\-]\s*|\s+)(?:\(\d+\s*marks?\)\s*)?", re.IGNORECASE)

    if len(filtered_opts) < 2:
        stem = _atoms_to_text(all_atoms)
        stem = re.sub(r"^(?:SINGLE\s+CORRECT|MULTIPLE\s+CORRECT|INTEGER\s+ANSWER(?:\s+BASED)?|COMPREHENSION\s+BASED|STATEMENT\s+BASED)\s+QUESTIONS?\s*", "", stem, flags=re.IGNORECASE)
        stem = stem_clean_re.sub("", stem).strip()
        return stem, {}

    first_opt_y = min(o[2] for o in filtered_opts)
    stem_atoms = [a for a in all_atoms if a.cy < first_opt_y - 1.5 and a.y0 < first_opt_y - 1.5]
    stem = _atoms_to_text(stem_atoms)
    stem = re.sub(r"^(?:SINGLE\s+CORRECT|MULTIPLE\s+CORRECT|INTEGER\s+ANSWER(?:\s+BASED)?|COMPREHENSION\s+BASED|STATEMENT\s+BASED)\s+QUESTIONS?\s*", "", stem, flags=re.IGNORECASE)
    stem = stem_clean_re.sub("", stem).strip()

    rows: List[List[Tuple[str, float, float, float, float]]] = []
    for o in filtered_opts:
        placed = False
        for row in rows:
            if abs(o[2] - row[0][2]) <= 8.5:
                row.append(o)
                placed = True
                break
        if not placed:
            rows.append([o])
    rows.sort(key=lambda r: r[0][2])

    row_tops = [min(o[2] for o in r) for r in rows]
    options: Dict[str, str] = {}
    opt_atoms = [a for a in all_atoms if a not in stem_atoms]
    is_stacked_cols = len(rows) >= 2 and all(len(r) == 1 for r in rows)

    def _is_active_label_atom(txt_s: str) -> bool:
        if opt_mode == "paren":
            return bool(re.match(r"^\([1-4A-Da-d]\)$", txt_s))
        if opt_mode == "rparen":
            return bool(re.match(r"^(?:[1-4A-Da-d]\)|1\.)$", txt_s))
        if opt_mode == "dot":
            return bool(re.match(r"^[A-Da-d]\.$", txt_s))
        return False

    for r_idx, row in enumerate(rows):
        row.sort(key=lambda o: o[1])
        has_row_frac = any(row_tops[r_idx] - 18.0 <= b.y0 <= row_tops[r_idx] + 22.0 for b in bars)
        if is_stacked_cols and not has_row_frac:
            r_y_min = row_tops[0] - 8.0 if r_idx == 0 else row_tops[r_idx] - 3.0
            r_y_max = (row_tops[r_idx + 1] - 3.0) if r_idx + 1 < len(rows) else (y_end + 8.0)
        else:
            r_y_min = (row_tops[0] - 12.0) if r_idx == 0 else ((row_tops[r_idx - 1] + row_tops[r_idx]) / 2.0)
            r_y_max = ((row_tops[r_idx] + row_tops[r_idx + 1]) / 2.0) if r_idx + 1 < len(rows) else (y_end + 8.0)

        for c_idx, (key, lx0, ly0, lx1, ly1) in enumerate(row):
            c_x_min = lx0 + 9.0
            c_x_max = (row[c_idx + 1][1] - 4.0) if c_idx + 1 < len(row) else x_max + 2.0
            cell_atoms = [
                a
                for a in opt_atoms
                if not _is_active_label_atom(a.text.strip())
                and (
                    a.cx >= c_x_min - 2.0
                    or (len(row) == 1 and a.y0 >= ly1 - 1.5 and a.x0 >= x_min)
                )
                and a.cx <= c_x_max
                and r_y_min <= a.cy < r_y_max
            ]
            val = _atoms_to_text(cell_atoms)
            val = active_opt_strip_re.sub("", val).strip()
            options[key] = val

    return stem, options
