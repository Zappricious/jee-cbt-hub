"""Intelligent JEE PDF parser: layout-aware extraction, LaTeX formatting, defaults, and optional Gemini vision."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pymupdf

from backend.models import DiagramItem, ExamType, MatrixData, Question, QuestionType, SubjectType, TestPaper
from backend.services.answer_key_service import (
    _extract_subject_section_maps_from_pdf,
    extract_answer_key_from_text,
    extract_sectioned_answers_and_solutions_from_text,
    parse_answer_token,
)
from backend.services.diagram_extractor import ExtractedDiagram, extract_page_diagrams, render_question_crop
from backend.services.spatial_math_parser import (
    SYMBOL_PUA_MAP,
    TALL_DELIM_DROP_PIECES,
    extract_spatial_question_and_options,
    page_has_separate_math_layer,
    page_uses_kokila,
)

UNICODE_LATEX_MAP = {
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
    "∫": r"\int",
    "∑": r"\sum",
    "∏": r"\prod",
    "√": r"\sqrt",
    "≤": r"\le",
    "≥": r"\ge",
    "≠": r"\ne",
    "≈": r"\approx",
    "±": r"\pm",
    "×": r"\times",
    "÷": r"\div",
    "→": r"\to",
    "⇒": r"\Rightarrow",
    "⇌": r"\rightleftharpoons",
    "∇": r"\nabla",
    "⊗": r"\otimes",
    "⊕": r"\oplus",
    "∧": r"\wedge",
    "∨": r"\vee",
    "∴": r"\therefore",
    "⊥": r"\perp",
    "⋅": r"\cdot",
    "∠": r"\angle",
    "ℝ": r"\mathbb{R}",
    "ℓ": r"\ell",
    "−": "-",
    "–": "-",
    "°": r"^\circ",
}

SUBJECT_KEYWORDS: Dict[SubjectType, List[str]] = {
    "Physics": [
        "velocity", "acceleration", "force", "mass", "pulley", "friction", "torque",
        "moment of inertia", "angular", "kinetic energy", "potential energy", "spring",
        "pendulum", "thermodynamic", "carnot", "entropy", "capacitor",
        "resistor", "circuit", "wheatstone", "inductor", "magnetic", "flux", "emf",
        "lens", "mirror", "refraction", "diffraction", "interference", "photon",
        "de broglie", "bohr", "ohm", "ampere", "volt", "newton", "joule", "tesla",
        "gravitation", "escape velocity", "shm", "doppler", "electrostatic",
        "hydrostatic", "buoyancy", "bubble", "capillary", "viscous",
        "charge", "conservation of charge", "nucleon", "nucleons", "proton", "protons", "neutron", "neutrons", "radius vector", "velocity vector", "mean velocity",
    ],
    "Chemistry": [
        "mole", "molarity", "molality", "enthalpy", "gibbs", "equilibrium", "kp", "kc",
        "ph", "buffer", "titration", "redox", "nernst", "electrode", "rate constant",
        "half-life", "first order", "hybridization", "orbital", "dipole", "benzene",
        "alkene", "alkyne", "aldehyde", "ketone", "carboxylic", "grignard", "aldol",
        "cannizzaro", "sn1", "sn2", "iupac", "isomer", "enantiomer",
        "chiral", "coordination", "ligand", "crystal field", "electrolysis", "raoult",
        "osmotic", "aniline", "phenol", "ethanol", "haloalkane", "oxidizing", "reagent",
        "distillation", "chromatography", "sublimation", "crystallisation", "nacl",
        "dissolution", "compressibility", "ideal gas", "van der waals", "organic compound",
    ],
    "Mathematics": [
        "integral", "derivative", "differentiable", "continuous", "limit", "matrix",
        "determinant", "eigen", "quadratic", "roots", "polynomial", "complex number",
        "argand", "sequence", "series", "progression", "permutation", "combination",
        "probability", "bayes", "binomial", "parabola", "ellipse", "hyperbola",
        "tangent", "vector", "direction cosines",
        "trigonometric", "sin", "cos", "tan", "logarithm", "domain", "range",
        "differential equation", "area bounded", "collinear", "locus",
        "modulus", "satisfying the equation", "inequality", "skew-symmetric",
        "decreasing function", "increasing function",
    ],
}

# Precompile word-boundary keyword regexes so "ph" never matches "hemispherical" or "sphere"
_SUBJECT_KEYWORD_PATTERNS: Dict[SubjectType, List[re.Pattern]] = {
    subj: [re.compile(rf"\b{re.escape(kw)}\b", re.IGNORECASE) for kw in kws]
    for subj, kws in SUBJECT_KEYWORDS.items()
}

TOPIC_MAP: Dict[SubjectType, List[Tuple[str, List[str]]]] = {
    "Physics": [
        ("Circular Motion", ["circular", "centripetal", "angular velocity", "angular speed", "radius of curvature", "turntable", "roundabout", "helical", "semicircular wire", "skater"]),
        ("Rotational Motion", ["moment of inertia", "torque", "angular momentum", "rolling", "disc", "rod"]),
        ("Laws of Motion & Friction", ["pulley", "tension", "friction", "incline", "wedge", "newton"]),
        ("Work, Energy & Power", ["work done", "kinetic energy", "potential energy", "spring", "collision"]),
        ("Electrostatics & Capacitors", ["capacitor", "capacitance", "gauss", "electric field", "dipole", "dielectric"]),
        ("Current Electricity", ["resistor", "resistance", "wheatstone", "circuit", "kirchhoff", "battery", "ohm", "current"]),
        ("Magnetism & EMI", ["magnetic", "solenoid", "faraday", "inductor", "lorentz", "flux", "emf"]),
        ("Optics", ["lens", "mirror", "prism", "refractive", "young", "slit", "diffraction"]),
        ("Thermodynamics & KTG", ["carnot", "adiabatic", "isothermal", "entropy", "ideal gas", "cp", "cv"]),
        ("Modern Physics", ["photon", "photoelectric", "bohr", "de broglie", "half-life", "nucleus"]),
        ("Fluid Mechanics & Surface Tension", ["bubble", "capillary", "buoyancy", "fluid", "gate", "pressure", "bernoulli"]),
        ("Units, Dimensions & Errors", ["percentage error", "dimensional formula", "screw gauge", "vernier", "least count", "precision", "measurement", "young's modulus"]),
        ("Kinematics & Gravitation", ["projectile", "trajectory", "escape velocity", "orbit", "satellite", "planet", "asteroid", "kepler"]),
    ],
    "Chemistry": [
        ("Organic Reaction Mechanisms", ["sn1", "sn2", "aldol", "grignard", "cannizzaro", "reagent", "major product"]),
        ("Aromatic Compounds", ["benzene", "phenol", "aniline", "toluene", "electrophilic", "friedel"]),
        ("Carbonyls & Biomolecules", ["aldehyde", "ketone", "carboxylic", "ester", "amine"]),
        ("Chemical & Ionic Equilibrium", ["equilibrium", "kp", "kc", "ph", "buffer", "solubility", "ksp"]),
        ("Thermodynamics & Electrochemistry", ["enthalpy", "gibbs", "entropy", "nernst", "emf", "cell", "faraday"]),
        ("Chemical Kinetics", ["rate constant", "half-life", "first order", "activation energy", "arrhenius"]),
        ("Coordination & Inorganic", ["coordination", "ligand", "crystal field", "hybridization", "magnetic moment"]),
        ("Mole Concept & Solutions", ["molarity", "molality", "raoult", "osmotic", "colligative", "mole"]),
    ],
    "Mathematics": [
        ("Definite & Indefinite Integration", ["integral", "area bounded", "dx", "leibniz"]),
        ("Limits, Continuity & Differentiation", ["limit", "continuous", "differentiable", "derivative", "maxima", "minima"]),
        ("Matrices & Determinants", ["matrix", "determinant", "adjoint", "inverse", "cramer"]),
        ("Conic Sections", ["parabola", "ellipse", "hyperbola", "focus", "eccentricity", "chord"]),
        ("Vectors & 3D Geometry", ["vector", "plane", "line", "skew", "dot product", "cross product"]),
        ("Complex Numbers & Quadratic", ["complex", "argand", "quadratic", "roots", "omega"]),
        ("Probability & Combinatorics", ["probability", "permutation", "combination", "bayes", "dice", "balls"]),
        ("Sequences & Binomial Theorem", ["progression", "ap", "gp", "binomial", "coefficient", "series"]),
    ],
}

# Wrap raw LaTeX expressions left outside $...$ (e.g., \int_{0}^{3} x^2 dx, \int_{0}^{1} (4x^3 + 2x)\,dx, \frac{a}{b}, \lim_{...})
RAW_LATEX_EXPR_RE = re.compile(
    r"(\\(?:int|sum|lim|prod)(?:\s*_\{?[^}\s]+\}?)?(?:\s*\^\{?[^}\s]+\}?)?(?:\s*[^\.;\n]{1,48}?(?:\\[,; ]*\s*)?d[a-z])?"
    r"|\\frac\{[^{}]+\}\{[^{}]+\}"
    r"|\\sqrt\{[^{}]+\})"
)


def _strip_and_map_pua(text: str) -> str:
    """Replace Symbol/MT-Extra PUA glyphs cleanly and drop tall-delimiter fragment pieces."""
    if not text:
        return ""
    out_chars: List[str] = []
    for ch in text:
        if ch in TALL_DELIM_DROP_PIECES:
            out_chars.append(" ")
        elif ch in SYMBOL_PUA_MAP:
            out_chars.append(SYMBOL_PUA_MAP[ch])
        elif 0xF000 <= ord(ch) <= 0xF0FF:
            out_chars.append(" ")
        else:
            out_chars.append(ch)
    return "".join(out_chars)


def _sanitize_katex_string(text: str) -> str:
    """Ensure strings have zero raw PUA glyphs and no malformed KaTeX delimiters/braces."""
    if not text:
        return ""
    s = _strip_and_map_pua(text)
    # Collapse double superscripts/subscripts that trigger KaTeX ParseError
    s = re.sub(r"\^\{([^{}]+)\}\s*\^\{([^{}]+)\}", r"^{\1\2}", s)
    s = re.sub(r"\^\{([^{}]+)\}\^([0-9A-Za-z])", r"^{\1\2}", s)
    s = re.sub(r"_\{([^{}]+)\}\s*_\{([^{}]+)\}", r"_{\1\2}", s)
    # Replace bare orphan \sqrt (no argument) or \sqrt\sqrt with argumentless \surd so KaTeX never errors
    s = re.sub(r"\\sqrt\s*\\sqrt\b", r"\\surd \\surd", s)
    s = re.sub(r"\\sqrt(?![A-Za-z\{\[])(?:\s*([A-Za-z0-9]+))?", lambda m: rf"\sqrt{{{m.group(1)}}}" if m.group(1) else r"\surd", s)

    # Balance curly braces inside each $...$ segment to guarantee 0 KaTeX ParseErrors
    def _fix_math_block(match: re.Match) -> str:
        inner = match.group(1)
        bal = 0
        fixed: List[str] = []
        i = 0
        while i < len(inner):
            ch = inner[i]
            if ch == "\\" and i + 1 < len(inner) and inner[i + 1] in ("{", "}", "$"):
                fixed.append(inner[i : i + 2])
                i += 2
                continue
            if ch == "{":
                bal += 1
                fixed.append(ch)
            elif ch == "}":
                if bal > 0:
                    bal -= 1
                    fixed.append(ch)
            else:
                fixed.append(ch)
            i += 1
        if bal > 0:
            fixed.append("}" * bal)
        return "$" + "".join(fixed).strip() + "$"

    s = re.sub(r"\$([^$\n]+)\$", _fix_math_block, s)
    # Replace empty/degenerate "$ $" or "${}$" or inline accidental "$$" pairs that trigger KaTeX errors
    s = re.sub(r"\$\s*(?:\{\s*\}\s*)+\$", " ", s)
    s = re.sub(r"(?<!\\)\$\$+", " ", s)
    return re.sub(r"[ \t]{2,}", " ", s).strip()


def normalize_to_latex(text: str) -> str:
    """Convert raw PDF math unicode & patterns cleanly into KaTeX-safe $...$ spans."""
    if not text:
        return ""
    cleaned = re.sub(r"[ \t]+", " ", _strip_and_map_pua(text)).strip()

    parts = re.split(r"(\$\$[\s\S]+?\$\$|\$[^$\n]+?\$)", cleaned)
    out: List[str] = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            out.append(part)
            continue
        seg = part
        sup_map = {"⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4", "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9"}
        sub_map = {"₀": "0", "₁": "1", "₂": "2", "₃": "3", "₄": "4", "₅": "5", "₆": "6", "₇": "7", "₈": "8", "₉": "9"}
        for k in sup_map:
            seg = re.sub(
                rf"([A-Za-z0-9\)\]])[{''.join(sup_map.keys())}]+",
                lambda m: f"${m.group(1)}^{{{''.join(sup_map[ch] for ch in m.group(0)[1:])}}}$",
                seg,
            )
        for k in sub_map:
            seg = re.sub(
                rf"([A-Za-z0-9\)\]])[{''.join(sub_map.keys())}]+",
                lambda m: f"${m.group(1)}_{{{''.join(sub_map[ch] for ch in m.group(0)[1:])}}}$",
                seg,
            )

        # Wrap raw LaTeX commands before wrapping individual carets
        seg = RAW_LATEX_EXPR_RE.sub(lambda m: f"${m.group(1).strip()}$", seg)

        for uni, cmd in UNICODE_LATEX_MAP.items():
            if uni in seg:
                seg = seg.replace(uni, f" ${cmd}$ ")

        # Convert caret exponents outside existing $...$
        sub_parts = re.split(r"(\$[^$\n]+?\$)", seg)
        for sp_idx in range(0, len(sub_parts), 2):
            sub_parts[sp_idx] = re.sub(r"\b([A-Za-z0-9]+)\^(-?\d+)\b", r"$\1^{\2}$", sub_parts[sp_idx])
        seg = "".join(sub_parts)
        seg = re.sub(r"\$\s+\$", " ", seg)
        seg = re.sub(r"\s{2,}", " ", seg)
        out.append(seg)
    return _sanitize_katex_string("".join(out))


def classify_subject_and_topic(
    text: str,
    current_section: Optional[SubjectType],
    default_subj: SubjectType = "Physics",
) -> Tuple[SubjectType, str]:
    # Trust explicit PDF section header when present!
    if current_section is not None:
        subj = current_section
    else:
        scores: Dict[SubjectType, int] = {"Physics": 0, "Chemistry": 0, "Mathematics": 0}
        for s_name, patterns in _SUBJECT_KEYWORD_PATTERNS.items():
            for pat in patterns:
                if pat.search(text):
                    scores[s_name] += 1
        best_subj = max(scores, key=lambda s: scores[s])
        subj = best_subj if scores[best_subj] > 0 else default_subj

    low = text.lower()
    topic = "General " + subj
    best_topic_hits = 0
    for tname, kws in TOPIC_MAP[subj]:
        hits = sum(1 for kw in kws if re.search(rf"\b{re.escape(kw)}\b", low))
        if hits > best_topic_hits:
            best_topic_hits = hits
            topic = tname
    return subj, topic


def _detect_metadata_from_text(full_text: str, num_questions: int) -> dict:
    low = full_text.lower()
    exam_type: ExamType = (
        "JEE_ADVANCED"
        if (
            "jee advanced" in low
            or "jee (advanced)" in low
            or "main + advanced" in low
            or "one or more than one" in low
            or "multiple correct" in low
            or "multi correct" in low
        )
        else "JEE_MAIN"
    )

    # Duration detection (handles "Time: 90 Minutes", "Time Allowed: 3 Hours", "Duration: 180 mins", "of 3 hours duration")
    duration_minutes: Optional[int] = None
    time_source = "default_3.5_min_per_q"
    m_dur = re.search(
        r"(?:time|duration)(?:\s+[a-z\.]+){0,3}\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(hours?|hrs?|minutes?|mins?)\b"
        r"|(\d+(?:\.\d+)?)\s*(hours?|hrs?|minutes?|mins?)\s+duration\b",
        low,
    )
    if m_dur:
        val = float(m_dur.group(1) or m_dur.group(3))
        unit = (m_dur.group(2) or m_dur.group(4)).lower()
        if unit.startswith("h"):
            duration_minutes = max(10, int(round(val * 60)))
        else:
            duration_minutes = max(10, int(round(val)))
        time_source = "pdf"
    else:
        duration_minutes = max(10, int(round(max(1, num_questions) * 3.5)))
        time_source = "default_3.5_min_per_q"

    # Marking scheme detection (+4/-1, +3/-1, [3 M (-1)], [3 M (·1)], [4 M (·2)])
    marking_source = "default_jee"
    pos_default = 3.0 if exam_type == "JEE_ADVANCED" else 4.0
    neg_default = 1.0

    # Fallback loose heuristic ONLY on first ~3000 chars (instruction pages) so "+3"/"-1" inside math solutions never false-fire
    head_meta_text = full_text[:3000]
    m_bracket = re.search(r"\[\s*(\d+(?:\.\d+)?)\s*M\s*\(\s*[\-\u00b7\u2212]?\s*(\d+(?:\.\d+)?)\s*\)\s*\]", full_text, re.IGNORECASE)
    m_mark = re.search(r"(?<![A-Za-z0-9|])\+(\d+(?:\.\d+)?)\s*[,/|;]+\s*[\-\u2013\u2212](\d+(?:\.\d+)?)(?=\s|$|[,;\)])", head_meta_text)
    if not m_mark:
        m_mark = re.search(r"\+(\d+(?:\.\d+)?)\s*for\s+correct\s+answer[^\n]{0,45}[\-\u2013\u2212](\d+(?:\.\d+)?)", low)
    if not m_mark:
        m_mark = re.search(r"(\d+)\s*marks?\s*(?:for|each)\s*correct.*?(\d+)\s*(?:negative|deducted)", low)
    if m_mark and float(m_mark.group(2)) > float(m_mark.group(1)):
        m_mark = None

    if m_bracket:
        pos_default = float(m_bracket.group(1))
        neg_default = float(m_bracket.group(2))
        marking_source = "pdf"
    elif m_mark:
        pos_default = float(m_mark.group(1))
        neg_default = float(m_mark.group(2))
        marking_source = "pdf"
    elif exam_type == "JEE_ADVANCED" and re.search(r"(?:^|[\s(/,;])\+[3]\b[^\n]{0,30}[\-\u2013\u2212]1\b", head_meta_text, re.MULTILINE):
        pos_default = 3.0
        neg_default = 1.0
        marking_source = "pdf"
    elif re.search(r"(?:^|[\s(/,;])\+[4]\b[^\n]{0,30}[\-\u2013\u2212]1\b", head_meta_text, re.MULTILINE):
        pos_default = 4.0
        neg_default = 1.0
        marking_source = "pdf"
    elif re.search(r"(?:^|[\s(/,;])\+[3]\b[^\n]{0,30}[\-\u2013\u2212]1\b", head_meta_text, re.MULTILINE):
        pos_default = 3.0
        neg_default = 1.0
        marking_source = "pdf"

    return {
        "exam_type": exam_type,
        "duration_minutes": duration_minutes,
        "time_source": time_source,
        "pos_default": pos_default,
        "neg_default": neg_default,
        "marking_source": marking_source,
    }


@dataclass
class _LineItem:
    page_num: int
    col: int  # 0 or 1
    x0: float
    y0: float
    x1: float
    y1: float
    text: str


def _is_non_question_page_text(raw_text: str) -> bool:
    """Return True for blank rough-work pages, OMR instruction covers, or back signature pages."""
    low = (raw_text or "").replace("\xa0", " ").lower()
    if not low.strip():
        return True
    if "space for rough work" in low and len(low.strip()) < 80:
        return True
    if ("read the instructions carefully" in low or "important instruction" in low) and (
        "sealed booklet" in low or "general" in low or "test booklet" in low or "admission number" in low
    ):
        return True
    if "general instructions" in low and "filling of omr sheet" in low:
        return True
    if "i have read all the instructions" in low and "shall abide by them" in low:
        return True
    return False


def _is_promo_or_footer_line(txt: str) -> bool:
    low = (txt or "").strip().lower()
    if not low:
        return True
    if re.match(r"^(?:page\s*\|?\s*\d+(?:\s+of\s+\d+)?|[\s_\-–=]{8,})$", low):
        return True
    if re.match(r"^e-\d+/\d+$", low):
        return True
    if low in ("download the", "urbanpro app"):
        return True
    if any(
        tok in low
        for tok in (
            "#paperphodna",
            "mathongo.com",
            "pw web/app",
            "smart.link",
            "library-",
            "http://",
            "https://",
            "target : jee",
            "nurture course",
            "phase : tops",
            "space for rough work",
            "byju’s home learning",
            "byju's home learning",
            "think and learn",
            "sri chaitanya iit academy",
            "jee mains-2023",
            "fiitjee ltd",
            "fitje ltd",
            "fiitjee house",
            "fitje house",
            "kalu sarai",
            "sarvapriya vihar",
            "26569493",
            "46106000",
            "www.fiitjee.com",
            "allen career institute",
            "regular analysis through continuous exercise",
            "enthusiast course",
            "mathematics / assignment",
            "download the urbanpro",
            "www.urbanpro.com",
            "get free worksheets",
            "jee(advanced)-2025-paper",
        )
    ):
        return True
    if re.search(r"\bmodulus\s*\(session\s*-\s*1\)\s*page\s*\|?\s*\d+", low):
        return True
    return False


def _collapse_shadow_bold(txt: str) -> str:
    """Collapse MS Word faux-bold overlapping doubled/tripled characters like 'SSSEEECCCTTIIIOOONNN---222'."""
    s = (txt or "").strip()
    if len(s) >= 6 and len(re.findall(r"([A-Z0-9:\-])\1+", s)) >= 3 and re.search(r"[A-Z]{2,}", s):
        collapsed = re.sub(r"([A-Z0-9:\-])\1+", r"\1", s)
        return re.sub(r"\s{2,}", " ", collapsed).strip()
    return s


def _extract_ordered_lines(
    doc: pymupdf.Document,
    strip_math_headers: bool = False,
    kokila_mode: bool = False,
) -> Tuple[List[_LineItem], bool, List[str]]:
    """Detect 1-col vs 2-col layout reliably and return lines in true reading order."""
    all_lines: List[_LineItem] = []
    two_col_votes = 0
    page1_top_lines: List[str] = []

    for page_idx in range(len(doc)):
        page = doc[page_idx]
        if _is_non_question_page_text(page.get_text("text")):
            continue
        pw = float(page.rect.width)
        ph = float(page.rect.height)
        mid_x = pw / 2.0

        if kokila_mode:
            raw = page.get_text("rawdict")
            has_quiz_banner = any(
                chars[0]["origin"][1] < 72.0 and "quiz" in "".join(c["c"] for c in chars).lower()
                for blk in raw.get("blocks", []) if blk.get("type") == 0
                for ln in blk.get("lines", [])
                for sp in ln.get("spans", [])
                for chars in [sp.get("chars", [])] if chars
            )
            min_oy = 92.0 if has_quiz_banner else 58.0
            raw_spans = []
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
                        )
                    ):
                        continue
                    if re.match(r"^e-\d+/\d+$", low_ln):
                        continue
                    for sp in ln.get("spans", []):
                        chars = sp.get("chars", [])
                        if not chars:
                            continue
                        stxt = "".join(c["c"] for c in chars).strip()
                        if not stxt:
                            continue
                        fn = sp.get("font", "")
                        is_kok = "kokila" in fn.lower()
                        sz = float(sp.get("size", 11.0))
                        oy = float(chars[0]["origin"][1])
                        lx0, _, lx1, _ = sp["bbox"]
                        if oy > ph - 76.0 or oy < min_oy:
                            continue
                        if has_quiz_banner and not is_kok and oy < 103.0 and (
                            stxt.upper() in ("QUIZ", "PHYSICS")
                            or "QUIZ #" in stxt.upper()
                            or lx0 < 95.0
                            or lx1 > 410.0
                        ):
                            if not page1_top_lines or stxt.upper() != "QUIZ":
                                if page_idx <= 2 and stxt.upper() != "QUIZ":
                                    page1_top_lines.append(stxt)
                            continue
                        # Do not merge small math superscripts/hats/arrows into structural line detection (prevents Q6/Q7 merging with '^' or '3 2 2')
                        if sz < 11.5 or stxt in ("^", "→"):
                            continue
                        raw_spans.append((oy, lx0, lx1, sz, stxt, fn))

            # Merge spans on the same baseline oy (within 4.5pt) sorted left-to-right into logical lines
            raw_spans.sort(key=lambda s: (round(s[0] / 3.0), s[1]))
            merged_rows: List[List[tuple]] = []
            for sp_t in raw_spans:
                oy, lx0, lx1, sz, stxt, fn = sp_t
                placed = False
                for row in merged_rows:
                    ref_oy = row[0][0]
                    if abs(oy - ref_oy) <= 4.5:
                        row.append(sp_t)
                        placed = True
                        break
                if not placed:
                    merged_rows.append([sp_t])

            page_items: List[_LineItem] = []
            for row in merged_rows:
                row.sort(key=lambda s: s[1])
                row_oy = min(s[0] for s in row if s[3] >= 12.0) if any(s[3] >= 12.0 for s in row) else row[0][0]
                row_txt = " ".join(s[4] for s in row)
                row_txt = re.sub(r"\s{2,}", " ", row_txt).strip()
                if not row_txt:
                    continue
                page_items.append(
                    _LineItem(
                        page_num=page_idx + 1,
                        col=0,
                        x0=min(s[1] for s in row),
                        y0=row_oy,
                        x1=max(s[2] for s in row),
                        y1=row_oy + 12.0,
                        text=row_txt,
                    )
                )
            page_items.sort(key=lambda it: (it.y0, it.x0))
            all_lines.extend(page_items)
            continue

        raw = page.get_text("dict")
        page_raw_low = " ".join(
            "".join(sp.get("text", "") for sp in ln.get("spans", []))
            for blk in raw.get("blocks", []) if blk.get("type") == 0
            for ln in blk.get("lines", [])
        ).lower()
        has_running_chrome = any(
            tok in page_raw_low
            for tok in ("mathongo", "#paperphodna", "allen", "nurture course", "phase : tops")
        )
        page_items: List[_LineItem] = []
        left_body_count = 0
        right_body_count = 0
        page_ak_y: Optional[float] = None

        for blk in raw.get("blocks", []):
            if blk.get("type") != 0:
                continue
            bx0, by0, bx1, by1 = blk["bbox"]
            if strip_math_headers and has_running_chrome:
                if by1 < 58.0:
                    if page_idx == 0:
                        for ln in blk.get("lines", []):
                            t = "".join(sp.get("text", "") for sp in ln.get("spans", [])).strip()
                            if t:
                                page1_top_lines.append(t)
                    continue
                if by0 > ph - 72.0:
                    continue
            else:
                if by1 < 22.0 or by0 > ph - 20.0:
                    continue
                if page_idx == 0 and by1 < 110.0:
                    for ln in blk.get("lines", []):
                        t = "".join(sp.get("text", "") for sp in ln.get("spans", [])).strip()
                        if t and not _is_promo_or_footer_line(t) and not QUESTION_START_RE.match(t) and not re.match(r"^\([1-4A-D]\)", t):
                            page1_top_lines.append(t)
                if page_idx > 0 and by1 < ph * 0.048:
                    blk_preview = " ".join(
                        "".join(sp.get("text", "") for sp in ln.get("spans", [])).strip()
                        for ln in blk.get("lines", [])
                    )
                    if _is_promo_or_footer_line(blk_preview) or len(blk_preview) < 40:
                        continue
            if blk.get("type") == 0 and blk["bbox"][1] < 100.0:
                blk_lines_txt = ["".join(sp.get("text", "") for sp in ln.get("spans", [])).strip() for ln in blk.get("lines", [])]
                joined_faux = "".join(blk_lines_txt)
                if len(blk_lines_txt) >= 5 and len(re.findall(r"([A-Z0-9:\-–])\1+", joined_faux)) >= 4:
                    collapsed_blk = re.sub(r"\s{2,}", " ", re.sub(r"([A-Z0-9:\-–])\1+", r"\1", joined_faux)).strip()
                    if SECTION_RE.match(collapsed_blk):
                        lx0, ly0, lx1, ly1 = blk["bbox"]
                        page_items.append(
                            _LineItem(page_num=page_idx + 1, col=0, x0=lx0, y0=ly0, x1=lx1, y1=ly1, text=collapsed_blk)
                        )
                        continue
            for line in blk.get("lines", []):
                lx0, ly0, lx1, ly1 = line["bbox"]
                spans_text = _collapse_shadow_bold("".join(sp.get("text", "") for sp in line.get("spans", [])).strip())
                if not spans_text or _is_promo_or_footer_line(spans_text):
                    continue
                if ANSWER_SECTION_RE.match(spans_text):
                    page_ak_y = ly0 if page_ak_y is None else min(page_ak_y, ly0)
                line_w = lx1 - lx0
                # Count substantial body-text lines cleanly isolated to left or right half
                if page_ak_y is None or ly0 < page_ak_y - 4.0:
                    if lx1 < mid_x + 12 and line_w > 45 and len(spans_text) >= 12:
                        left_body_count += 1
                    elif lx0 > mid_x - 12 and line_w > 45 and len(spans_text) >= 12:
                        right_body_count += 1
                page_items.append(
                    _LineItem(
                        page_num=page_idx + 1,
                        col=0,
                        x0=lx0,
                        y0=ly0,
                        x1=lx1,
                        y1=ly1,
                        text=spans_text,
                    )
                )

        is_two_col_page = left_body_count >= 5 and right_body_count >= 5
        if is_two_col_page:
            two_col_votes += 1
            for item in page_items:
                if page_ak_y is not None and item.y0 >= page_ak_y - 4.0:
                    item.col = 2
                else:
                    item.col = 1 if item.x0 >= mid_x - 14 else 0
            # Group by baseline y1 within 6pt bands so raised fraction numerators (e.g. dv/dt) sort on line 1 with their Q#
            page_items.sort(key=lambda it: (it.col, round(it.y1 / 6), it.x0))
        else:
            page_items.sort(key=lambda it: (round(it.y1 / 6), it.x0))

        # Merge bare left-margin Q# lines ('3', '5') with their immediately following same-baseline question line
        merged_page_items: List[_LineItem] = []
        pi_i = 0
        while pi_i < len(page_items):
            cur_it = page_items[pi_i]
            if (
                not kokila_mode
                and pi_i + 1 < len(page_items)
                and cur_it.x0 < 85.0
                and re.match(r"^\d{1,2}$", cur_it.text.strip())
            ):
                nxt_it = page_items[pi_i + 1]
                if (
                    nxt_it.col == cur_it.col
                    and abs(nxt_it.y0 - cur_it.y0) <= 5.5
                    and nxt_it.x0 >= cur_it.x1 + 3.0
                    and re.match(r"^[A-Z\(]", nxt_it.text.strip())
                ):
                    merged_page_items.append(
                        _LineItem(
                            page_num=cur_it.page_num,
                            col=cur_it.col,
                            x0=cur_it.x0,
                            y0=min(cur_it.y0, nxt_it.y0),
                            x1=max(cur_it.x1, nxt_it.x1),
                            y1=max(cur_it.y1, nxt_it.y1),
                            text=f"{cur_it.text.strip()} {nxt_it.text.strip()}",
                        )
                    )
                    pi_i += 2
                    continue
            merged_page_items.append(cur_it)
            pi_i += 1

        all_lines.extend(merged_page_items)

    return all_lines, two_col_votes > 0, page1_top_lines


# Matches "*Q.1", "Q.1 ", "Q. 8", "Question 1 (1 mark)", "01.", "04)", "1. ", and bare "3 Two parallel..." (never decimals like "3.0 cm")
QUESTION_START_RE = re.compile(
    r"^(?:\*\s*)?(?:Q(?:uestion)?\s*\.?\s*(\d{1,3})(?:\s*[\.\):\-]\s*|\s+)|(\d{1,3})(?:\s*[\.\)]\s+|\s*[\.\)]$)|(\d{1,2})\s+(?=[A-Z][a-z]))"
)
Q_PREFIX_ONLY_RE = re.compile(
    r"^(?:\*\s*)?Q(?:uestion)?\s*\.?\s*(\d{1,3})(?:\s*[\.\):\-]\s*|\s+|$)"
)
SECTION_RE = re.compile(
    r"^(?:(?:SECTION|PART|SUBJECT)\s*[-–]?\s*(?:[IVX1-9A-C]+)?\s*[:\-–]{1,2}\s*)?(PHYSICS|CHEMISTRY|MATHEMATICS|MATHS)(?:\s*[:\-–—]\s*[A-Za-z &]+)?$",
    re.IGNORECASE,
)
SUBJ_IN_LINE_RE = re.compile(r"\b(PHYSICS|CHEMISTRY|MATHEMATICS|MATHS)\b", re.IGNORECASE)
SECTION_BANNER_RE = re.compile(
    r"^(?:SECTION|PART)\s*(?:[-–#]\s*)?(?:0*(\d+)|([IVX1-9A-C]+(?:\s*\([ivx\da-c]+\))?))\b",
    re.IGNORECASE,
)
PARA_HEADER_RE = re.compile(
    r"^(?:(?:Paragraph|Passage|Comprehension)\s+(?:for\s+)?Questions?|Directions?\s*\(\s*Q\.?)\s*(\d{1,3})\s*(?:-|–|to|and|&)\s*Q?\.?\s*(\d{1,3})\)?\b",
    re.IGNORECASE,
)
ANSWER_SECTION_RE = re.compile(
    r"^(?:WORKSHEET\s+ANSWERS|ANSWER\s*KEY|ANSWERS|HINTS?\s*(?:&|AND)\s*SOLUTIONS?|SOLUTIONS(?:\s+TO\b)?)\b",
    re.IGNORECASE,
)


def _split_options_from_body(body: str) -> Tuple[str, Dict[str, str]]:
    """Extract (A)/(B)/(C)/(D), (1)/(2)/(3)/(4), 1)/2)/3)/4), or A./a. options cleanly from question text."""
    opt_pattern = re.compile(
        r"(?:^|\s)\(([A-Da-d1-4])\)\s+([\s\S]*?)(?=(?:\s\([A-Da-d1-4]\)\s)|$)"
    )
    matches = list(opt_pattern.finditer(body))
    if len(matches) < 2:
        opt_pattern_rp = re.compile(
            r"(?:^|\n|\s)([1-4])\)\s+([\s\S]*?)(?=(?:(?:\n|\s)[1-4]\)\s)|$)"
        )
        matches = list(opt_pattern_rp.finditer(body))
    if len(matches) < 2:
        opt_pattern2 = re.compile(
            r"(?:^|\n)\s*([A-Da-d])\s*[\.\)]\s*\n?\s*([\s\S]*?)(?=(?:\n\s*[A-Da-d]\s*[\.\)]\s)|$)"
        )
        matches = list(opt_pattern2.finditer(body))

    if len(matches) < 2:
        return body.strip(), {}

    q_stem = body[: matches[0].start()].strip()
    letter_map = {"1": "A", "2": "B", "3": "C", "4": "D"}
    options: Dict[str, str] = {}
    for m in matches:
        key = letter_map.get(m.group(1), m.group(1)).upper()
        if key in ("A", "B", "C", "D"):
            options[key] = normalize_to_latex(m.group(2).strip())
    return q_stem, options


def _refine_with_gemini(
    pdf_path: Path,
    questions: List[Question],
    api_key: str,
) -> Optional[List[dict]]:
    if not api_key:
        return None
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        doc = pymupdf.open(str(pdf_path))
        image_parts = []
        for i in range(min(6, len(doc))):
            pix = doc[i].get_pixmap(matrix=pymupdf.Matrix(1.6, 1.6), alpha=False)
            image_parts.append(types.Part.from_bytes(data=pix.tobytes("png"), mime_type="image/png"))
        doc.close()

        q_brief = [
            {
                "number": q.number,
                "subject": q.subject,
                "qtype": q.qtype,
                "text": q.text[:350],
                "options": q.options,
            }
            for q in questions[:25]
        ]
        prompt = (
            "You are a JEE exam parser. Given these exam page images and extracted draft questions, "
            "return strictly valid JSON array where each element has: "
            "{number, subject ('Physics'|'Chemistry'|'Mathematics'), topic, qtype ('SCQ'|'MCQ'|'NUMERICAL'), "
            "text (clean LaTeX inside $...$), options ({A,B,C,D} or {}), positive_marks, negative_marks}. "
            f"Draft: {json.dumps(q_brief)}"
        )
        resp = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=[*image_parts, prompt],
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        )
        data = json.loads(resp.text)
        if isinstance(data, list):
            return data
    except Exception:
        return None
    return None


def _extract_matrix_columns(
    page: pymupdf.Page,
    y_col_hdr: float,
    y_end: float,
    diagram_rects: Optional[List[Tuple[float, float, float, float]]] = None,
) -> MatrixData:
    """Parse Column-I (A..D) and Column-II (P..T) rows cleanly from a Matrix Match block."""
    # Find visual divider x between Column-I and Column-II (vertical header "Column-II" or second-column labels (P))
    col2_x = 186.0
    raw = page.get_text("rawdict")
    pw = float(page.rect.width)
    min_y_limit = y_col_hdr + 10.0
    max_y_limit = y_end
    if diagram_rects:
        # Exclude any diagram below the table
        for dr in diagram_rects:
            if dr[1] > y_col_hdr + 40.0:
                max_y_limit = min(max_y_limit, dr[1] - 4.0)

    # Locate x-coordinate of Column-II or (P) strictly inside this table's vertical range
    for blk in raw.get("blocks", []):
        if blk.get("type") != 0:
            continue
        for ln in blk.get("lines", []):
            for sp in ln.get("spans", []):
                chars = sp.get("chars", [])
                if not chars:
                    continue
                oy = float(chars[0]["origin"][1])
                if oy < min_y_limit - 8.0 or oy > max_y_limit + 8.0:
                    continue
                t = ("".join(c["c"] for c in chars)).strip()
                if t.startswith("(P)") and sp["bbox"][0] > 140.0:
                    col2_x = sp["bbox"][0] - 8.0
                    break

    def _extract_col_by_labels(x0_min: float, x0_max: float, letters: str) -> List[str]:
        lbl_pat = re.compile(rf"^\(([{letters}])\)(?:\s+|$)")
        labels: List[Tuple[str, float, float]] = []
        seen_lets = set()
        raw_d = page.get_text("rawdict")
        for blk in raw_d.get("blocks", []):
            if blk.get("type") != 0:
                continue
            for ln in blk.get("lines", []):
                for sp in ln.get("spans", []):
                    chars = sp.get("chars", [])
                    if not chars:
                        continue
                    oy = float(chars[0]["origin"][1])
                    sx0 = float(sp["bbox"][0])
                    if oy < min_y_limit - 6.0 or oy > max_y_limit + 6.0 or sx0 < x0_min or sx0 > x0_max - 15.0:
                        continue
                    st = "".join(c["c"] for c in chars).strip()
                    m = lbl_pat.match(st)
                    if m and m.group(1) not in seen_lets:
                        seen_lets.add(m.group(1))
                        labels.append((m.group(1), oy, sx0))

        labels.sort(key=lambda item: item[1])
        if len(labels) >= 2:
            out: List[str] = []
            for idx_l, (let, loy, _) in enumerate(labels):
                r_oy_min = min_y_limit - 4.0 if idx_l == 0 else ((labels[idx_l - 1][1] + loy) / 2.0 + 1.0)
                r_oy_max = (max_y_limit - 1.0) if idx_l + 1 >= len(labels) else ((loy + labels[idx_l + 1][1]) / 2.0 - 1.0)
                row_txt, _ = extract_spatial_question_and_options(
                    page,
                    y_start=r_oy_min,
                    y_end=r_oy_max,
                    x_min=x0_min,
                    x_max=x0_max,
                    diagram_rects=diagram_rects,
                    allow_frac_bars=True,
                    extract_options=False,
                    max_bar_width=68.0,
                    allow_prose_fracs=False,
                )
                row_txt = re.sub(r"\bColumn\s*-\s*I{1,2}\b", "", row_txt, flags=re.IGNORECASE)
                row_txt = re.sub(rf"\(\s*{let}\s*\)\s*", "", row_txt).strip()
                row_txt = re.sub(r"\s+", " ", row_txt).strip()
                out.append(f"({let}) {row_txt}")
            return out

        blob, _ = extract_spatial_question_and_options(
            page,
            y_start=min_y_limit,
            y_end=max_y_limit,
            x_min=x0_min,
            x_max=x0_max,
            diagram_rects=diagram_rects,
            allow_frac_bars=True,
            extract_options=False,
            max_bar_width=68.0,
            allow_prose_fracs=False,
        )
        pat2 = re.compile(rf"\(([{letters}])\)\s*([\s\S]*?)(?=(?:\s*\([{letters}]\)\s)|$)")
        return [f"({m.group(1)}) {re.sub(r'\s+', ' ', m.group(2)).strip()}" for m in pat2.finditer(blob)]

    list1 = _extract_col_by_labels(30.0, col2_x, "A-D")
    list2 = _extract_col_by_labels(col2_x, pw - 20.0, "P-T")
    return MatrixData(list1=list1, list2=list2)


def parse_jee_pdf(
    pdf_path: Path,
    test_id: str,
    title_override: Optional[str] = None,
    exam_type_override: Optional[ExamType] = None,
    gemini_api_key: Optional[str] = None,
) -> TestPaper:
    """Parse an uploaded JEE PDF into a full TestPaper with diagram PNGs, LaTeX, metadata, and defaults."""
    doc = pymupdf.open(str(pdf_path))
    try:
        page_count = len(doc)
        full_text = "\n".join(doc[i].get_text("text") for i in range(page_count))
        kokila_mode = any(page_uses_kokila(doc[i]) for i in range(min(page_count, 5)))
        has_math_layer = kokila_mode or any(page_has_separate_math_layer(doc[i]) for i in range(min(page_count, 5)))
        lines, is_two_col, page1_top_lines = _extract_ordered_lines(
            doc, strip_math_headers=has_math_layer, kokila_mode=kokila_mode
        )

        # In separate-math-layer PDFs (non-Kokila), check if questions use explicit Q1/Q2... prefixes
        q_prefixed_cnt = sum(1 for li in lines if Q_PREFIX_ONLY_RE.match(li.text))
        active_q_re = Q_PREFIX_ONLY_RE if (has_math_layer and not kokila_mode and q_prefixed_cnt >= 4) else QUESTION_START_RE

        # In non-Kokila PDFs, suppress false two-column layouts (e.g., PET-5 where equations create right-half noise)
        if is_two_col and not kokila_mode:
            mid_x_doc = float(doc[0].rect.width) / 2.0
            q_right = sum(1 for li in lines if active_q_re.match(li.text) and li.x0 > float(doc[0].rect.width) * 0.45)
            two_col_pages = len({li.page_num for li in lines if li.col == 1})
            cross_gutter_lines = sum(
                1 for li in lines
                if li.x0 < mid_x_doc - 45.0 and li.x1 > mid_x_doc + 45.0 and len(li.text) >= 25
            )
            two_col_body_lines = sum(1 for li in lines if li.col == 1 and len(li.text) >= 20)
            if (
                q_right == 0
                or (page_count >= 5 and two_col_pages < max(2, int(page_count * 0.22)))
                or cross_gutter_lines > two_col_body_lines * 0.6
            ):
                is_two_col = False
                for li in lines:
                    li.col = 0
                lines.sort(key=lambda li: (li.page_num, round(li.y1 / 6), li.x0))

        # Detect repeated watermark raster xrefs (>=2 pages) and per-page ANSWER KEY cutoffs
        from collections import Counter
        xref_pages: Counter = Counter()
        if page_count >= 2:
            for pi in range(page_count):
                p_obj = doc[pi]
                seen_x = set()
                for im_info in p_obj.get_images(full=True):
                    xr = im_info[0]
                    if xr in seen_x:
                        continue
                    for r_im in p_obj.get_image_rects(xr):
                        if r_im.width >= 20.0 and r_im.height >= 20.0:
                            seen_x.add(xr)
                            xref_pages[xr] += 1
                            break
        repeated_xrefs = {xr for xr, cnt in xref_pages.items() if cnt >= max(2, int(page_count * 0.45))}

        page_ak_y: Dict[int, float] = {}
        page_stop_ys: Dict[Tuple[int, int], List[Tuple[float, float]]] = {}
        seen_any_q_pre = False
        for li in lines:
            t_pre = li.text.strip()
            if QUESTION_START_RE.match(t_pre):
                seen_any_q_pre = True
            if ANSWER_SECTION_RE.match(t_pre):
                if (li.page_num == 1 and not seen_any_q_pre) or "solutions to" in t_pre.lower():
                    continue
                pno = li.page_num
                if pno not in page_ak_y or li.y0 < page_ak_y[pno]:
                    page_ak_y[pno] = li.y0
                page_stop_ys.setdefault((pno, li.col), []).append((li.y0, li.y1))
                if is_two_col and li.col == 2:
                    page_stop_ys.setdefault((pno, 0), []).append((li.y0, li.y1))
                    page_stop_ys.setdefault((pno, 1), []).append((li.y0, li.y1))

        page_diagrams: Dict[int, List[ExtractedDiagram]] = {}
        for i in range(page_count):
            page_diagrams[i + 1] = extract_page_diagrams(
                doc[i],
                test_id,
                i + 1,
                repeated_xrefs=repeated_xrefs,
                max_y=page_ak_y.get(i + 1),
            )

        current_section: Optional[SubjectType] = None
        if page1_top_lines:
            hdr_subjs = set()
            for hl in page1_top_lines:
                for sm in SUBJ_IN_LINE_RE.findall(hl):
                    sw = sm.lower()
                    hdr_subjs.add("Physics" if "phys" in sw else ("Chemistry" if "chem" in sw else "Mathematics"))
            if len(hdr_subjs) == 1:
                current_section = next(iter(hdr_subjs))

        current_section_name: str = ""
        current_part_name: str = ""
        section_qtype_hint: Optional[QuestionType] = None
        section_marks_hint: Optional[Tuple[float, float]] = None
        section_partial_hint: bool = False
        answer_key_lines: List[str] = []
        in_answer_section = False

        @dataclass
        class _ParaSpan:
            section_name: str
            subject_hint: Optional[SubjectType]
            q_start: int
            q_end: int
            page_num: int
            col: int
            y_start: float
            y_end: float

        para_spans: List[_ParaSpan] = []
        open_para: Optional[_ParaSpan] = None

        @dataclass
        class _RawQ:
            global_num: int
            section_q_num: int
            section_name: str
            part_name: str
            page_num: int
            col: int
            y_start: float
            y_end: float
            x0: float
            x1: float
            subject_hint: Optional[SubjectType]
            qtype_hint: Optional[QuestionType]
            marks_hint: Optional[Tuple[float, float]]
            partial_hint: bool
            lines: List[_LineItem]
            inline_ans: Optional[object] = None
            inline_sol_lines: List[str] = None  # type: ignore[assignment]
            inline_sol_y: Optional[float] = None
            inline_sol_page: Optional[int] = None
            ans_row_y: Optional[float] = None
            ans_row_page: Optional[int] = None
            in_sol: bool = False

            def __post_init__(self) -> None:
                if self.inline_sol_lines is None:
                    self.inline_sol_lines = []

        raw_questions: List[_RawQ] = []
        cur_q: Optional[_RawQ] = None
        global_counter = 0
        just_saw_part_or_sec = False

        def _close_open_para(end_y: float) -> None:
            nonlocal open_para
            if open_para is not None:
                open_para.y_end = max(open_para.y_start + 12.0, end_y - 6.0)
                para_spans.append(open_para)
                page_stop_ys.setdefault((open_para.page_num, open_para.col), []).append((open_para.y_start, open_para.y_end + 3.0))
                open_para = None

        for item in lines:
            txt = item.text.strip()
            if ANSWER_SECTION_RE.match(txt):
                if global_counter == 0 or "solutions to" in txt.lower():
                    continue
                _close_open_para(item.y0)
                in_answer_section = True
                answer_key_lines.append(txt)
                continue
            if in_answer_section:
                answer_key_lines.append(txt)
                continue

            subj_hits = SUBJ_IN_LINE_RE.findall(txt)
            sec_m = SECTION_RE.match(txt)
            if sec_m and len(subj_hits) == 1 and len(txt) < 60 and not QUESTION_START_RE.match(txt):
                _close_open_para(item.y0)
                if cur_q is not None:
                    raw_questions.append(cur_q)
                    cur_q = None
                s_word = sec_m.group(1).lower()
                if "phys" in s_word:
                    current_section = "Physics"
                elif "chem" in s_word:
                    current_section = "Chemistry"
                else:
                    current_section = "Mathematics"
                current_part_name = ""
                section_qtype_hint = None
                section_marks_hint = None
                section_partial_hint = False
                just_saw_part_or_sec = True
                continue

            low_txt = txt.lower()
            if not QUESTION_START_RE.match(txt) and len(txt) < 180:
                is_banner = False
                sec_bm = SECTION_BANNER_RE.match(txt)
                if sec_bm:
                    _close_open_para(item.y0)
                    if cur_q is not None:
                        raw_questions.append(cur_q)
                        cur_q = None
                    is_banner = True
                    m_sec_lbl = re.match(r"((?:SECTION|PART)\s*(?:[-–#]\s*)?(?:0*\d+|[IVX1-9A-C]+(?:\s*\([ivx\da-c]+\))?))", txt, re.IGNORECASE)
                    raw_lbl = re.sub(r"\s+", " ", m_sec_lbl.group(1)) if m_sec_lbl else sec_bm.group(0)
                    raw_lbl = re.sub(r"^(section|part)", lambda m: m.group(0).upper(), raw_lbl, flags=re.IGNORECASE)
                    if raw_lbl.upper().startswith("PART"):
                        p_norm = re.sub(r"[\s\-–#]+", "", raw_lbl).upper()
                        current_part_name = re.sub(r"^PART0+(\d+)$", r"PART\1", p_norm)
                    current_section_name = re.sub(r"\bSECTION\s+", "SECTION-", raw_lbl).replace("SECTION--", "SECTION-")
                    section_qtype_hint = None
                    section_marks_hint = None
                    section_partial_hint = False
                    just_saw_part_or_sec = True

                if "matrix match" in low_txt or "matrix-match" in low_txt:
                    if cur_q is not None:
                        raw_questions.append(cur_q)
                        cur_q = None
                    section_qtype_hint = "MATRIX"
                    section_partial_hint = "each entry" in low_txt or "partial" in low_txt
                    is_banner = True
                elif (
                    re.match(r"^multiple\s+correct\s+questions?$", low_txt)
                    or "multiple correct" in low_txt
                    or ("one or more" in low_txt and "matrix" not in low_txt and section_qtype_hint != "MATRIX")
                    or "partial marks" in low_txt
                ):
                    if re.match(r"^multiple\s+correct\s+questions?$", low_txt) and not current_section_name.startswith("SECTION"):
                        if cur_q is not None:
                            raw_questions.append(cur_q)
                            cur_q = None
                        current_section_name = "MULTIPLE CORRECT"
                    section_qtype_hint = "MCQ"
                    section_partial_hint = True
                    is_banner = True
                elif (
                    re.match(r"^(?:single\s+correct|statement\s+based)\s+questions?$", low_txt)
                    or ("single correct" in low_txt and "[" not in low_txt)
                    or "single option correct" in low_txt
                    or "only one of these four options is correct" in low_txt
                ):
                    if re.match(r"^(?:single\s+correct|statement\s+based)\s+questions?$", low_txt) and not current_section_name.startswith("SECTION"):
                        if cur_q is not None:
                            raw_questions.append(cur_q)
                            cur_q = None
                        current_section_name = txt.strip().title()
                    section_qtype_hint = "SCQ"
                    section_partial_hint = False
                    is_banner = True
                elif (
                    re.match(r"^(?:integer|numerical)\s+(?:answer\s+based|type|value)\s+questions?$", low_txt)
                    or (
                        ("numerical" in low_txt or "integer" in low_txt or "second decimal" in low_txt)
                        and ("type" in low_txt or "section" in low_txt or "full marks" in low_txt or "decimal" in low_txt or "grid" in low_txt or "value" in low_txt or "based" in low_txt)
                    )
                ):
                    if re.match(r"^(?:integer|numerical)\s+answer\s+based\s+questions?$", low_txt) and not current_section_name.startswith("SECTION"):
                        if cur_q is not None:
                            raw_questions.append(cur_q)
                            cur_q = None
                        current_section_name = "INTEGER / NUMERICAL"
                    section_qtype_hint = "NUMERICAL"
                    section_partial_hint = False
                    is_banner = True
                elif re.match(r"^comprehension\s+based\s+questions?$", low_txt):
                    if not current_section_name.startswith("SECTION"):
                        if cur_q is not None:
                            raw_questions.append(cur_q)
                            cur_q = None
                        current_section_name = "COMPREHENSION"
                    section_qtype_hint = "SCQ"
                    section_partial_hint = False
                    is_banner = True
                elif any(
                    k in low_txt
                    for k in (
                        "this section contains",
                        "each question has four options",
                        "for each question, choose the option",
                        "for each question, enter the correct",
                        "answer to each question will be evaluated",
                        "zero marks",
                        "marking scheme:",
                        "marking scheme :",
                    )
                ):
                    is_banner = True

                m_matrix_mark = re.search(
                    r"\[\s*(\d+(?:\.\d+)?)\s*M\s*[;,]?\s*\(?for\s+each\s+entry\s*\+?(\d+(?:\.\d+)?)\s*\(\s*[\-\u2013\u2212]?\s*(\d+(?:\.\d+)?)\s*\)",
                    txt,
                    re.IGNORECASE,
                )
                m_sec_mark = re.search(
                    r"\[\s*(\d+(?:\.\d+)?)\s*M\s*\(\s*[\-\u00b7\u2212\u2013]?\s*(\d+(?:\.\d+)?)\s*\)\s*\]",
                    txt,
                    re.IGNORECASE,
                )
                m_full_mark = re.search(
                    r"full\s*marks?\s*[:\-]?\s*\+?(\d+(?:\.\d+)?)\s*[,;]?\s*(?:negative\s*marks?\s*[:\-]?\s*[\-\u2212\u2013]?(\d+(?:\.\d+)?))?",
                    low_txt,
                )
                m_neg_only = re.search(
                    r"negative\s*marks?\s*[:\-]?\s*[\-\u2212\u2013]\s*(\d+(?:\.\d+)?)",
                    low_txt,
                )
                if m_matrix_mark:
                    section_marks_hint = (float(m_matrix_mark.group(1)), float(m_matrix_mark.group(3)))
                    section_partial_hint = True
                    is_banner = True
                elif m_sec_mark:
                    section_marks_hint = (float(m_sec_mark.group(1)), float(m_sec_mark.group(2)))
                    is_banner = True
                elif m_full_mark:
                    pos_m = float(m_full_mark.group(1))
                    neg_m = float(m_full_mark.group(2)) if m_full_mark.group(2) is not None else 0.0
                    section_marks_hint = (pos_m, neg_m)
                    is_banner = True
                elif m_neg_only and section_marks_hint is not None:
                    section_marks_hint = (section_marks_hint[0], float(m_neg_only.group(1)))
                    is_banner = True

                if is_banner:
                    page_stop_ys.setdefault((item.page_num, item.col), []).append((item.y0, item.y1))
                    continue

            # Detect "Paragraph for Questions 11 - 13" or "Direction (Q.22 to Q.24) : ..."
            pm = PARA_HEADER_RE.match(txt)
            if pm:
                page_stop_ys.setdefault((item.page_num, item.col), []).append((item.y0, item.y1))
                _close_open_para(item.y0)
                if cur_q is not None:
                    raw_questions.append(cur_q)
                    cur_q = None
                open_para = _ParaSpan(
                    section_name=current_section_name,
                    subject_hint=current_section,
                    q_start=int(pm.group(1)),
                    q_end=int(pm.group(2)),
                    page_num=item.page_num,
                    col=item.col,
                    y_start=item.y0 + 8.0,
                    y_end=float(doc[item.page_num - 1].rect.height) - 20.0,
                )
                continue

            # Check inline Answer ("Key: 2", "Ans. A, C", "Ans. 105") and Solution ("Sol. ...") inside solution-booklet questions
            def _parse_inline_ans_tok(raw_ak_tok: str, rq_obj: _RawQ) -> Optional[object]:
                raw_ak_tok = (raw_ak_tok or "").strip()
                if not raw_ak_tok:
                    return None
                q_blob_low = " ".join(l.text.lower() for l in rq_obj.lines)
                is_num_hint = rq_obj.qtype_hint == "NUMERICAL" or (
                    ("how many" in q_blob_low or "number of" in q_blob_low)
                    and any(k in q_blob_low for k in ("statement", "correct", "incorrect", "true", "false"))
                )
                has_opt_markers = any(re.search(r"(?:^|\s)(?:[1-4]\)|[A-Da-d]\.|\([A-Da-d1-4]\))", l.text) for l in rq_obj.lines)
                parsed_tok = parse_answer_token(raw_ak_tok)
                if not is_num_hint:
                    if parsed_tok is None and re.match(r"^[1-4]$", raw_ak_tok) and (has_opt_markers or rq_obj.qtype_hint in ("SCQ", "MCQ")):
                        parsed_tok = {"1": "A", "2": "B", "3": "C", "4": "D"}[raw_ak_tok]
                    elif isinstance(parsed_tok, int) and 1 <= parsed_tok <= 4 and (has_opt_markers or any(re.search(r"1\)|\(A\)", l.text) for l in rq_obj.lines)):
                        parsed_tok = {"1": "A", "2": "B", "3": "C", "4": "D"}[str(parsed_tok)]
                return parsed_tok

            if cur_q is not None:
                m_ans_inline = re.match(r"^(?:Key|Ans\.?)\s*[:\-]?\s*(.*)$", txt, re.IGNORECASE)
                m_sol_inline = re.match(r"^Sol(?:ution)?\s*[\.\:]\s*(.*)$", txt, re.IGNORECASE)
                if m_ans_inline and not QUESTION_START_RE.match(txt):
                    if cur_q.inline_sol_y is None:
                        cur_q.inline_sol_page = item.page_num
                        cur_q.inline_sol_y = item.y0
                    cur_q.ans_row_page = item.page_num
                    cur_q.ans_row_y = item.y0
                    cur_q.in_sol = True
                    p_tok = _parse_inline_ans_tok(m_ans_inline.group(1), cur_q)
                    if p_tok is not None:
                        cur_q.inline_ans = p_tok
                    continue
                if m_sol_inline and not QUESTION_START_RE.match(txt):
                    if cur_q.inline_sol_y is None:
                        cur_q.inline_sol_page = item.page_num
                        cur_q.inline_sol_y = item.y0
                    cur_q.in_sol = True
                    rest_sol = m_sol_inline.group(1).strip()
                    if rest_sol:
                        cur_q.inline_sol_lines.append(rest_sol)
                    continue

            # Require left-margin x0 < 95 on Kokila numeric starts; allow up to 115pt on single-col MS Word worksheets (BYJU'S/FIITJEE/InfinitySheets)
            qm = active_q_re.match(txt)
            if qm and (not kokila_mode or item.x0 < 95.0):
                if not kokila_mode and q_prefixed_cnt < 4:
                    col_left = (float(doc[item.page_num - 1].rect.width) / 2.0) if (is_two_col and item.col == 1) else 0.0
                    is_bare_num = bool(qm.lastindex and qm.lastindex >= 3 and qm.group(3) is not None)
                    max_indent = 75.0 if (is_two_col or is_bare_num) else 115.0
                    if item.x0 - col_left > max_indent and not re.match(r"^(?:\*\s*)?Q", txt, re.IGNORECASE):
                        qm = None
            if qm and cur_q is not None and not just_saw_part_or_sec:
                cand_q = int(qm.group(1) or (qm.group(2) if qm.lastindex and qm.lastindex >= 2 else 0) or (qm.group(3) if qm.lastindex and qm.lastindex >= 3 else 0))
                if cand_q <= cur_q.section_q_num and not re.match(r"^(?:\*\s*)?Q", txt, re.IGNORECASE):
                    qm = None
            if qm and (not kokila_mode or item.x0 < 95.0):
                sec_q_num = int(qm.group(1) or (qm.group(2) if qm.lastindex and qm.lastindex >= 2 else 0) or (qm.group(3) if qm.lastindex and qm.lastindex >= 3 else 0))
                if 1 <= sec_q_num <= 120:
                    just_saw_part_or_sec = False
                    if open_para is not None and open_para.page_num == item.page_num:
                        _close_open_para(item.y0)
                    elif open_para is not None:
                        _close_open_para(float(doc[open_para.page_num - 1].rect.height) - 76.0)
                    if cur_q is not None:
                        raw_questions.append(cur_q)
                    global_counter += 1
                    stripped = txt[qm.end() :].strip()
                    q_marks_override = section_marks_hint
                    m_qmark = re.match(r"^\((\d+(?:\.\d+)?)\s*marks?\)\s*(.*)$", stripped, re.IGNORECASE)
                    if m_qmark:
                        q_marks_override = (float(m_qmark.group(1)), 0.0)
                        stripped = m_qmark.group(2).strip()
                    first_item = _LineItem(
                        page_num=item.page_num,
                        col=item.col,
                        x0=item.x0,
                        y0=item.y0,
                        x1=item.x1,
                        y1=item.y1,
                        text=stripped,
                    )
                    cur_q = _RawQ(
                        global_num=global_counter,
                        section_q_num=sec_q_num,
                        section_name=current_section_name,
                        part_name=current_part_name,
                        page_num=item.page_num,
                        col=item.col,
                        y_start=item.y0,
                        y_end=item.y1,
                        x0=item.x0,
                        x1=item.x1,
                        subject_hint=current_section,
                        qtype_hint=section_qtype_hint,
                        marks_hint=q_marks_override,
                        partial_hint=section_partial_hint,
                        lines=[first_item] if stripped else [],
                    )
                    continue

            if open_para is not None and open_para.page_num == item.page_num:
                # Lines belonging to the open Comprehension passage before the first question
                continue

            if cur_q is not None:
                if cur_q.in_sol:
                    if (
                        cur_q.inline_ans is None
                        and cur_q.ans_row_y is not None
                        and item.page_num == cur_q.ans_row_page
                        and abs(item.y0 - cur_q.ans_row_y) <= 8.0
                    ):
                        p_tok = _parse_inline_ans_tok(txt, cur_q)
                        if p_tok is not None:
                            cur_q.inline_ans = p_tok
                            continue
                    cur_q.inline_sol_lines.append(txt)
                    continue
                cur_q.lines.append(item)
                if item.page_num == cur_q.page_num and item.col == cur_q.col:
                    # Do not let a lone short fraction numerator (e.g. 'L' of next Q's formula) inflate cur_q.y_end
                    has_cur_opts = any(re.search(r"\([CD]\)", l.text) for l in cur_q.lines)
                    if not (has_cur_opts and len(item.text.strip()) <= 4):
                        cur_q.y_end = max(cur_q.y_end, item.y1)
                    cur_q.x0 = min(cur_q.x0, item.x0)
                    cur_q.x1 = max(cur_q.x1, item.x1)

        if cur_q is not None:
            raw_questions.append(cur_q)

        if not raw_questions and full_text.strip():
            raw_questions.append(
                _RawQ(
                    global_num=1,
                    section_q_num=1,
                    section_name="",
                    part_name="",
                    page_num=1,
                    col=0,
                    y_start=60.0,
                    y_end=float(doc[0].rect.height) - 60.0,
                    x0=36.0,
                    x1=float(doc[0].rect.width) - 36.0,
                    subject_hint="Physics",
                    qtype_hint=None,
                    marks_hint=None,
                    partial_hint=False,
                    lines=[_LineItem(1, 0, 36, 60, 500, 80, full_text[:1800])],
                )
            )

        meta = _detect_metadata_from_text(full_text, len(raw_questions))
        exam_type: ExamType = exam_type_override or meta["exam_type"]

        numerical_q_nums = {
            rq.global_num
            for rq in raw_questions
            if rq.qtype_hint == "NUMERICAL"
        }

        # Extract embedded keys + end-of-PDF solutions across sectioned/tabular/flat formats
        embedded_answers: Dict[int, object] = {}
        sec_part_ans: Dict[Tuple[str, str, int], object] = {}
        end_solutions: Dict[int, str] = {}
        tab_subj_sec_ans: Dict[Tuple[str, str, int], object] = {}
        tab_sec_ans: Dict[Tuple[str, int], object] = {}
        tab_flat_ans: Dict[int, object] = {}

        raw_ak_pages = [
            doc[i].get_text("text")
            for i in range(page_count)
            if re.search(r"(?:^|\n)\s*(?:WORKSHEET\s+ANSWERS|ANSWER\s*KEYS?|ANSWERS)\b", doc[i].get_text("text"), re.IGNORECASE)
        ]
        ak_blob = ""
        if raw_ak_pages and any("P\nPPH" in p or "C\nCCH" in p or "M\nMA" in p for p in raw_ak_pages):
            # Prefer full raw page text for faux-bold multi-section answer pages (e.g., PET-5 P16)
            ak_blob = "\n".join(raw_ak_pages)
        elif len(answer_key_lines) >= 8:
            ak_blob = "\n".join(answer_key_lines)
        elif raw_ak_pages:
            ak_blob = "\n".join(raw_ak_pages)
        elif answer_key_lines:
            ak_blob = "\n".join(answer_key_lines)

        if ak_blob:
            embedded_answers = extract_answer_key_from_text(ak_blob, require_header=True, numerical_q_nums=numerical_q_nums)
            sec_part_ans, flat_ak2, end_solutions = extract_sectioned_answers_and_solutions_from_text(ak_blob)
            for k_f, v_f in flat_ak2.items():
                embedded_answers.setdefault(k_f, v_f)
            if not sec_part_ans:
                tab_subj_sec_ans, tab_sec_ans, tab_flat_ans = _extract_subject_section_maps_from_pdf(pdf_path)
                if len(tab_flat_ans) >= 8 and not tab_subj_sec_ans and not tab_sec_ans:
                    # Authoritative horizontal/tabular key (e.g., BYJU'S Page 4) overrides solution-number noise
                    embedded_answers.update(tab_flat_ans)
                else:
                    for k_t, v_t in tab_flat_ans.items():
                        embedded_answers.setdefault(k_t, v_t)

        # Resolve linked comprehension paragraphs + shared diagrams upfront so questions get both cleanly
        used_diagram_urls: set[str] = set()
        resolved_paras: List[Tuple[_ParaSpan, str, List[DiagramItem]]] = []
        for ps in para_spans:
            p_page = doc[ps.page_num - 1]
            p_diag_items: List[DiagramItem] = []
            p_diag_rects: List[Tuple[float, float, float, float]] = []
            for d in page_diagrams.get(ps.page_num, []):
                if d.url in used_diagram_urls:
                    continue
                d_cy = (d.rect[1] + d.rect[3]) / 2.0
                if ps.y_start - 18.0 <= d_cy <= ps.y_end + 8.0:
                    used_diagram_urls.add(d.url)
                    p_diag_rects.append(d.rect)
                    p_diag_items.append(
                        DiagramItem(
                            url=d.url,
                            caption=f"Comprehension Figure (Q.{ps.q_start}–{ps.q_end})",
                            width=d.width,
                            height=d.height,
                        )
                    )
            p_txt, _ = extract_spatial_question_and_options(
                p_page,
                y_start=ps.y_start,
                y_end=ps.y_end,
                x_min=36.0,
                x_max=(float(p_page.rect.width) / 2.0 + 4.0) if is_two_col else (float(p_page.rect.width) - 20.0),
                diagram_rects=p_diag_rects,
            )
            p_txt = re.sub(
                r"^(?:(?:Paragraph|Passage|Comprehension)\s+(?:for\s+)?Questions?|Directions?\s*\(\s*Q\.?)\s*\d+\s*(?:-|–|to|and|&)\s*Q?\.?\s*\d+\)?\s*:?\s*",
                "",
                p_txt,
                flags=re.IGNORECASE,
            ).strip()
            resolved_paras.append((ps, p_txt, p_diag_items))

        questions: List[Question] = []
        subjects_found: List[SubjectType] = []
        head_low = full_text[:1200].lower()
        paper_default_subj: SubjectType = (
            "Mathematics"
            if (
                any(k in head_low for k in ("modulus", "mathematics", "trigonometr", "calculus", "algebra", "coordinate geometry"))
                and not re.search(r"\b(?:physics|chemistry)\b", head_low)
            )
            else "Chemistry"
            if ("chemistry" in head_low and not re.search(r"\b(?:physics|mathematics)\b", head_low))
            else "Physics"
        )

        # Cache per-page bottom footer y0 so last question on a page never swallows "Page | 2" footers
        page_footer_y: Dict[int, float] = {}
        if not kokila_mode:
            for pi_f in range(page_count):
                p_f = doc[pi_f]
                ph_f = float(p_f.rect.height)
                for blk_f in p_f.get_text("dict").get("blocks", []):
                    if blk_f.get("type") != 0 or blk_f["bbox"][1] < ph_f - 75.0:
                        continue
                    for ln_f in blk_f.get("lines", []):
                        ltxt_f = "".join(s.get("text", "") for s in ln_f.get("spans", [])).strip()
                        if ltxt_f and (
                            re.search(r"(?:^page\s*\|?\s*\d+|urbanpro|byju|smart\.link|mathongo\.com|fiitjee\s+ltd|sri\s+chaitanya)", ltxt_f, re.IGNORECASE)
                        ):
                            cur_fy = page_footer_y.get(pi_f + 1, ph_f - 20.0)
                            page_footer_y[pi_f + 1] = min(cur_fy, float(ln_f["bbox"][1]) - 4.0)

        for idx, rq in enumerate(raw_questions):
            page = doc[rq.page_num - 1]
            pw = float(page.rect.width)
            ph = float(page.rect.height)
            mid_x = pw / 2.0

            next_y = (ph - 76.0) if kokila_mode else (ph - 20.0)
            for nxt in raw_questions[idx + 1 :]:
                if nxt.page_num == rq.page_num and nxt.col == rq.col:
                    if kokila_mode:
                        next_y = nxt.y_start - (15.0 if (nxt.y_start - rq.y_end) >= 16.0 else 7.0)
                    else:
                        # Stop above nxt's top fraction numerator ONLY when a short fraction bar sits directly above nxt.y_start
                        col_xmin_nxt = (mid_x - 8.0) if (is_two_col and nxt.col == 1) else 10.0
                        col_xmax_nxt = (pw - 10.0) if (not is_two_col or nxt.col == 1) else (mid_x + 8.0)
                        has_nxt_top_frac = False
                        if nxt.y_start - rq.y_end >= 6.0:
                            for dr in page.get_drawings():
                                drect = dr.get("rect")
                                if not drect:
                                    continue
                                dw, dh = drect.width, drect.height
                                if (
                                    nxt.y_start - 11.0 <= drect.y0 <= nxt.y_start + 7.0
                                    and col_xmin_nxt <= drect.x0
                                    and drect.x1 <= col_xmax_nxt
                                    and 4.0 <= dw <= 75.0
                                    and dh <= 2.8
                                ):
                                    has_nxt_top_frac = True
                                    break
                        if has_nxt_top_frac:
                            next_y = max(rq.y_end + 2.0, nxt.y_start - 9.0)
                        else:
                            next_y = nxt.y_start - 2.0
                    break
            # Stop before any section/banner/answer-key heading below rq.y_start in the same column
            for sy0, _ in page_stop_ys.get((rq.page_num, rq.col), []):
                if sy0 > rq.y_start + 8.0:
                    next_y = min(next_y, sy0 - 4.0)
            # Stop before next paragraph header on the same page AND SAME COLUMN if one starts before nxt!
            for ps, _, _ in resolved_paras:
                if ps.page_num == rq.page_num and ps.col == rq.col and ps.y_start > rq.y_start + 12.0:
                    next_y = min(next_y, ps.y_start - 14.0)
            if rq.inline_sol_y is not None and rq.inline_sol_page == rq.page_num:
                next_y = min(next_y, rq.inline_sol_y - 3.0)
            if rq.page_num in page_ak_y and page_ak_y[rq.page_num] > rq.y_start + 8.0:
                next_y = min(next_y, page_ak_y[rq.page_num] - 4.0)
            if rq.page_num in page_footer_y and page_footer_y[rq.page_num] > rq.y_start + 12.0:
                next_y = min(next_y, page_footer_y[rq.page_num])

            # Safe non-overlapping top padding for MathType/fraction numerators above first line (never overlap prev question or banner!)
            prev_same_col_end = 0.0
            if idx > 0 and raw_questions[idx - 1].page_num == rq.page_num and raw_questions[idx - 1].col == rq.col:
                prev_end = raw_questions[idx - 1].y_end
                # If previous question's last line has a horizontal fraction bar, its denominator extends ~8pt lower
                prev_has_frac_end = any(
                    (prev_end - 18.0 <= dr["rect"].y0 <= prev_end + 4.0 and 4.0 <= dr["rect"].width <= 80.0 and dr["rect"].height <= 2.8)
                    for dr in page.get_drawings()
                    if dr.get("rect")
                )
                prev_same_col_end = min(rq.y_start + 1.5, prev_end + 9.0) if prev_has_frac_end else (prev_end + 2.0)
            for sy0, sy1 in page_stop_ys.get((rq.page_num, rq.col), []):
                if sy0 < rq.y_start - 2.0:
                    prev_same_col_end = max(prev_same_col_end, sy1 + 1.5)

            q_diag_items: List[DiagramItem] = []
            q_diag_rects: List[Tuple[float, float, float, float]] = []
            for d in page_diagrams.get(rq.page_num, []):
                if d.url in used_diagram_urls:
                    continue
                d_cx = (d.rect[0] + d.rect[2]) / 2.0
                d_cy = (d.rect[1] + d.rect[3]) / 2.0
                if is_two_col:
                    straddles_center = d.rect[0] < mid_x - 15 and d.rect[2] > mid_x + 15
                    if not straddles_center:
                        d_col = 1 if d_cx >= mid_x - 14 else 0
                        if d_col != rq.col:
                            continue
                y_tol = 26.0 if kokila_mode else 18.0
                if rq.y_start - y_tol <= d_cy <= next_y:
                    used_diagram_urls.add(d.url)
                    q_diag_rects.append(d.rect)
                    q_diag_items.append(
                        DiagramItem(
                            url=d.url,
                            caption=f"Figure for Q.{rq.global_num}",
                            width=d.width,
                            height=d.height,
                        )
                    )

            # Attach matching Comprehension passage + shared diagrams if any
            q_para_text = ""
            para_diags_to_prepend: List[DiagramItem] = []
            for ps, p_txt, p_diags in resolved_paras:
                if (
                    ps.section_name == rq.section_name
                    and (ps.subject_hint is None or ps.subject_hint == rq.subject_hint)
                    and ps.q_start <= rq.section_q_num <= ps.q_end
                ):
                    q_para_text = p_txt
                    para_diags_to_prepend = list(p_diags)
                    break

            all_q_diags = para_diags_to_prepend + q_diag_items

            crop_x0 = (min(40.0, rq.x0) if kokila_mode else rq.x0) if rq.lines else (mid_x + 8 if rq.col == 1 else 28.0)
            crop_x1 = max(rq.x1, (pw - 24.0) if (not is_two_col or rq.col == 1) else (mid_x - 8.0))
            crop_y0 = max(4.0, rq.y_start - (22.0 if kokila_mode else 0.0))
            crop_y1 = max(rq.y_end, min(next_y, max([rq.y_end] + [d.rect[3] + 6.0 for d in page_diagrams.get(rq.page_num, []) if d.url in {x.url for x in q_diag_items}])))
            crop_url = render_question_crop(page, test_id, rq.global_num, (crop_x0, crop_y0, crop_x1, crop_y1))

            joined_body = "\n".join(li.text for li in rq.lines)
            matrix_data: Optional[MatrixData] = None

            # Check for Matrix Match question before full extraction so Column-I/II table splits cleanly
            is_matrix = rq.qtype_hint == "MATRIX" or ("column-i" in joined_body.lower() and "column-ii" in joined_body.lower())
            if is_matrix:
                col_hdr_oy: Optional[float] = None
                for li in rq.lines:
                    if re.search(r"\bcolumn\s*-\s*i\b(?!i)", li.text, re.IGNORECASE) or li.text.strip().lower().startswith("column-i"):
                        col_hdr_oy = li.y0
                        break
                stem_end = (col_hdr_oy - 6.0) if col_hdr_oy else next_y
                stem_latex, options = extract_spatial_question_and_options(
                    page,
                    y_start=rq.y_start - (14.0 if kokila_mode else 2.0),
                    y_end=stem_end,
                    x_min=62.0 if kokila_mode else 10.0,
                    x_max=pw - 10.0,
                    diagram_rects=q_diag_rects,
                )
                if col_hdr_oy is not None:
                    matrix_data = _extract_matrix_columns(page, col_hdr_oy, next_y, diagram_rects=q_diag_rects)
            elif has_math_layer:
                x_min_col = (mid_x - 8.0) if (is_two_col and rq.col == 1) else (62.0 if kokila_mode else 10.0)
                x_max_col = (pw - 10.0) if (not is_two_col or rq.col == 1) else (mid_x + 8.0)
                top_pad = 4.0
                if not kokila_mode:
                    # Reach higher above rq.y_start when an inline fraction bar or radical sits on line 1
                    has_raised_top = any(
                        (rq.y_start - 10.0 <= dr["rect"].y0 <= rq.y_start + 12.0 and x_min_col <= dr["rect"].x0 and dr["rect"].x1 <= x_max_col and 4.0 <= dr["rect"].width <= 80.0 and dr["rect"].height <= 2.8)
                        for dr in page.get_drawings()
                        if dr.get("rect")
                    )
                    if has_raised_top:
                        top_pad = 11.0
                stem_latex, options = extract_spatial_question_and_options(
                    page,
                    y_start=rq.y_start - 14.0 if kokila_mode else max(prev_same_col_end, rq.y_start - top_pad),
                    y_end=next_y,
                    x_min=x_min_col,
                    x_max=x_max_col,
                    diagram_rects=q_diag_rects,
                )
                # Recover options spilled onto the top of the continuation page (e.g., FIITJEE 2025 Q19/Q31)
                if (
                    len(options) < 4
                    and rq.qtype_hint != "NUMERICAL"
                    and rq.inline_sol_page is not None
                    and rq.inline_sol_page == rq.page_num + 1
                    and (rq.inline_sol_y or 0.0) > 55.0
                ):
                    cont_page = doc[rq.inline_sol_page - 1]
                    cont_y_end = max(55.0, float(rq.inline_sol_y) - 3.0)
                    cont_diag_rects = [
                        d.rect for d in page_diagrams.get(rq.inline_sol_page, [])
                        if (d.rect[1] + d.rect[3]) / 2.0 <= cont_y_end
                    ]
                    for d in page_diagrams.get(rq.inline_sol_page, []):
                        if d.url not in used_diagram_urls and 40.0 <= (d.rect[1] + d.rect[3]) / 2.0 <= cont_y_end:
                            used_diagram_urls.add(d.url)
                            all_q_diags.append(DiagramItem(url=d.url, caption=f"Figure for Q.{rq.global_num}", width=d.width, height=d.height))
                    c_stem, c_opts = extract_spatial_question_and_options(
                        cont_page,
                        y_start=45.0,
                        y_end=cont_y_end,
                        x_min=x_min_col,
                        x_max=x_max_col,
                        diagram_rects=cont_diag_rects,
                    )
                    if not options and c_stem and not c_stem.lower().startswith("question "):
                        stem_latex = (stem_latex + " " + c_stem).strip()
                    for ck, cv in c_opts.items():
                        options.setdefault(ck, cv)
                if rq.section_q_num:
                    stem_latex = re.sub(rf"^(?:\d{{1,2}}\s+){{1,2}}{rq.section_q_num}\.\s+", "", stem_latex).strip()
            else:
                stem_raw, options = _split_options_from_body(joined_body)
                stem_latex = normalize_to_latex(stem_raw)

            low_body = (stem_latex + " " + joined_body).lower()
            if is_matrix:
                qtype: QuestionType = "MATRIX"
                options = {}
            elif rq.qtype_hint == "NUMERICAL" or not options:
                qtype = "NUMERICAL"
                if options:
                    num_lbl_map = {"A": "1", "B": "2", "C": "3", "D": "4"}
                    stmt_lines = "\n".join(f"{num_lbl_map.get(k, k)}. {v}" for k, v in sorted(options.items()) if (v or "").strip())
                    if stmt_lines:
                        stem_latex = (stem_latex + "\n" + stmt_lines).strip()
                    options = {}
            elif rq.qtype_hint == "SCQ":
                qtype = "SCQ"
            elif (
                rq.qtype_hint == "MCQ"
                or "one or more" in low_body
                or "multiple correct" in low_body
                or "statement(s)" in low_body
                or "option(s)" in low_body
                or "alternative(s)" in low_body
                or "curve(s)" in low_body
                or "is/are" in low_body
            ):
                qtype = "MCQ"
            else:
                qtype = "SCQ"

            if rq.marks_hint is not None:
                pos, neg = rq.marks_hint
                partial = rq.partial_hint or (qtype in ("MCQ", "MATRIX"))
                meta["marking_source"] = "pdf"
            elif meta["marking_source"] == "pdf":
                if qtype == "NUMERICAL":
                    pos, neg, partial = meta["pos_default"], 0.0, False
                else:
                    pos, neg, partial = meta["pos_default"], meta["neg_default"], (qtype in ("MCQ", "MATRIX"))
            else:
                if exam_type == "JEE_ADVANCED":
                    if qtype == "MCQ":
                        pos, neg, partial = 4.0, 2.0, True
                    elif qtype == "MATRIX":
                        pos, neg, partial = 8.0, 0.0, True
                    elif qtype == "NUMERICAL":
                        pos, neg, partial = 4.0, 0.0, False
                    else:
                        pos, neg, partial = 3.0, 1.0, False
                else:
                    if qtype == "NUMERICAL":
                        pos, neg, partial = 4.0, 0.0, False
                    else:
                        pos, neg, partial = 4.0, 1.0, False

            subj, topic = classify_subject_and_topic(
                q_para_text + " " + joined_body,
                rq.subject_hint,
                default_subj=paper_default_subj,
            )
            if subj not in subjects_found:
                subjects_found.append(subj)

            ans_val = rq.inline_ans
            if ans_val is None and sec_part_ans:
                part_aliases = [rq.part_name]
                p_num_to_let = {"PART1": "PARTA", "PART2": "PARTB", "PART3": "PARTC", "PARTA": "PART1", "PARTB": "PART2", "PARTC": "PART3"}
                if rq.part_name in p_num_to_let:
                    part_aliases.append(p_num_to_let[rq.part_name])
                for pa in part_aliases:
                    ans_val = sec_part_ans.get((subj, pa, rq.section_q_num))
                    if ans_val is None:
                        ans_val = sec_part_ans.get(("", pa, rq.section_q_num))
                    if ans_val is not None:
                        break
                if ans_val is None:
                    ans_val = sec_part_ans.get((subj, "", rq.section_q_num))
            if ans_val is None and (tab_subj_sec_ans or tab_sec_ans):
                n_sec_norm = re.sub(r"[\s\-–_]+", "", rq.section_name).upper()
                ans_val = tab_subj_sec_ans.get((subj, n_sec_norm, rq.section_q_num))
                if ans_val is None:
                    ans_val = tab_sec_ans.get((n_sec_norm, rq.section_q_num))
            if ans_val is None and not (sec_part_ans and rq.part_name):
                ans_val = embedded_answers.get(rq.global_num)
            if ans_val is None and rq.inline_sol_lines:
                # Fallback when source booklet left "Key:" blank next to a complete worked "Sol:" ending with "= 6860" or "= 125 \Omega"
                tail_sol = _strip_and_map_pua(" ".join(l for l in rq.inline_sol_lines[-5:] if l.strip()))
                sol_num_matches = list(
                    re.finditer(
                        r"=\s*([-\u2013\u2212]?\s*\d+(?:\.\d+)?)\s*(?:\\?Omega|Ω|ohm|volt|V|m|s|kg|cm|km|J|N|%)?(?:\s|$)",
                        tail_sol,
                        re.IGNORECASE,
                    )
                )
                if sol_num_matches:
                    raw_num_hit = sol_num_matches[-1].group(1)
                    sol_num_str = re.sub(r"[\u2013\u2212\s]+", lambda m: "-" if ("\u2013" in m.group(0) or "\u2212" in m.group(0)) else "", raw_num_hit)
                    if qtype == "NUMERICAL":
                        ans_val = float(sol_num_str) if "." in sol_num_str else int(sol_num_str)
                    elif qtype == "SCQ" and options:
                        num_f = float(sol_num_str)
                        for ok, ov in options.items():
                            m_ov = re.match(r"^\$?\s*(-?\d+(?:\.\d+)?)\s*\$?$", ov.strip())
                            if m_ov and abs(float(m_ov.group(1)) - num_f) < 1e-6:
                                ans_val = ok
                                break
            if qtype == "NUMERICAL" and isinstance(ans_val, str) and ans_val.upper() in ("A", "B", "C", "D"):
                ans_val = {"A": 1, "B": 2, "C": 3, "D": 4}[ans_val.upper()]
            ans_src = "pdf" if ans_val is not None else "missing"
            if isinstance(ans_val, list) and len(ans_val) > 1 and qtype == "SCQ":
                qtype = "MCQ"
                if exam_type == "JEE_ADVANCED":
                    pos, neg, partial = 4.0, 2.0, True

            stem_latex = _sanitize_katex_string(stem_latex)
            q_para_text = _sanitize_katex_string(q_para_text)
            options = {ok: _sanitize_katex_string(ov) for ok, ov in options.items()}
            q_sol = ""
            if rq.inline_sol_lines:
                q_sol = normalize_to_latex("\n".join(rq.inline_sol_lines))
            elif end_solutions.get(rq.global_num):
                q_sol = normalize_to_latex(end_solutions[rq.global_num])

            questions.append(
                Question(
                    id=f"{test_id}-q{rq.global_num}",
                    number=rq.global_num,
                    section=rq.section_name,
                    section_q_num=rq.section_q_num,
                    paragraph=q_para_text,
                    subject=subj,
                    topic=topic,
                    qtype=qtype,
                    text=stem_latex or f"Question {rq.global_num} (see original PDF crop)",
                    options=options,
                    matrix=matrix_data,
                    diagrams=all_q_diags,
                    question_crop_url=crop_url,
                    source_page=rq.page_num,
                    positive_marks=pos,
                    negative_marks=neg,
                    partial_marking=partial,
                    correct_answer=ans_val,
                    answer_source=ans_src,
                    solution=q_sol,
                    key_concept=topic,
                    difficulty="Moderate",
                )
            )

        effective_key = gemini_api_key or os.environ.get("GEMINI_API_KEY", "")
        if effective_key and questions:
            refined = _refine_with_gemini(pdf_path, questions, effective_key)
            if refined:
                by_num = {int(item.get("number", -1)): item for item in refined if "number" in item}
                for q in questions:
                    r = by_num.get(q.number)
                    if not r:
                        continue
                    if r.get("text"):
                        q.text = str(r["text"])
                    if isinstance(r.get("options"), dict) and r["options"]:
                        q.options = {str(k).upper(): str(v) for k, v in r["options"].items()}
                    if r.get("subject") in ("Physics", "Chemistry", "Mathematics"):
                        q.subject = r["subject"]
                    if r.get("topic"):
                        q.topic = str(r["topic"])
                    if r.get("qtype") in ("SCQ", "MCQ", "NUMERICAL"):
                        q.qtype = r["qtype"]

        title = (title_override or "").strip()
        if not title:
            if page1_top_lines:
                title = " — ".join(page1_top_lines[:2])[:90]
            else:
                first_lines = [
                    li.text
                    for li in lines[:6]
                    if len(li.text) > 6
                    and not QUESTION_START_RE.match(li.text)
                    and not re.match(r"^(?:time|duration)\b", li.text, re.IGNORECASE)
                ]
                title = first_lines[0][:90] if first_lines else pdf_path.stem.replace("_", " ").replace("-", " ").title()

        answered_cnt = sum(1 for q in questions if q.correct_answer is not None)
        ak_source = "pdf" if answered_cnt == len(questions) and questions else ("partial_pdf" if answered_cnt > 0 else "missing")

        return TestPaper(
            id=test_id,
            title=title,
            description=f"Converted from {pdf_path.name} ({len(questions)} questions, {page_count} page{'s' if page_count != 1 else ''}).",
            exam_type=exam_type,
            duration_minutes=meta["duration_minutes"],
            time_source=meta["time_source"],
            marking_source=meta["marking_source"],
            answer_key_source=ak_source,
            pdf_filename=pdf_path.name,
            pdf_url=f"/api/tests/{test_id}/pdf",
            page_count=page_count,
            subjects=subjects_found or ["Physics"],
            difficulty="Hard" if exam_type == "JEE_ADVANCED" else "Moderate",
            source_tag="Community",
            published=True,
            attempts_count=0,
            avg_score_pct=0.0,
            created_at=datetime.now(timezone.utc).isoformat(),
            questions=questions,
        )
    finally:
        doc.close()
