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

from backend.models import DiagramItem, ExamType, Question, QuestionType, SubjectType, TestPaper
from backend.services.answer_key_service import extract_answer_key_from_text
from backend.services.diagram_extractor import ExtractedDiagram, extract_page_diagrams, render_question_crop
from backend.services.spatial_math_parser import (
    extract_spatial_question_and_options,
    page_has_separate_math_layer,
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
    "⇌": r"\rightleftharpoons",
    "°": r"^\circ",
}

SUBJECT_KEYWORDS: Dict[SubjectType, List[str]] = {
    "Physics": [
        "velocity", "acceleration", "force", "mass", "pulley", "friction", "torque",
        "moment of inertia", "angular", "kinetic energy", "potential energy", "spring",
        "pendulum", "thermodynamic", "carnot", "entropy", "ideal gas", "capacitor",
        "resistor", "circuit", "wheatstone", "inductor", "magnetic", "flux", "emf",
        "lens", "mirror", "refraction", "diffraction", "interference", "photon",
        "de broglie", "bohr", "ohm", "ampere", "volt", "newton", "joule", "tesla",
        "gravitation", "escape velocity", "shm", "doppler", "electrostatic",
        "hydrostatic", "buoyancy", "bubble", "capillary", "viscous",
    ],
    "Chemistry": [
        "mole", "molarity", "molality", "enthalpy", "gibbs", "equilibrium", "kp", "kc",
        "ph", "buffer", "titration", "redox", "nernst", "electrode", "rate constant",
        "half-life", "first order", "hybridization", "orbital", "dipole", "benzene",
        "alkene", "alkyne", "aldehyde", "ketone", "carboxylic", "grignard", "aldol",
        "cannizzaro", "sn1", "sn2", "iupac", "isomer", "enantiomer",
        "chiral", "coordination", "ligand", "crystal field", "electrolysis", "raoult",
        "osmotic", "aniline", "phenol", "ethanol", "haloalkane", "oxidizing", "reagent",
    ],
    "Mathematics": [
        "integral", "derivative", "differentiable", "continuous", "limit", "matrix",
        "determinant", "eigen", "quadratic", "roots", "polynomial", "complex number",
        "argand", "sequence", "series", "progression", "permutation", "combination",
        "probability", "bayes", "binomial", "parabola", "ellipse", "hyperbola",
        "tangent", "vector", "direction cosines",
        "trigonometric", "sin", "cos", "tan", "logarithm", "domain", "range",
        "differential equation", "area bounded", "collinear", "locus",
    ],
}

# Precompile word-boundary keyword regexes so "ph" never matches "hemispherical" or "sphere"
_SUBJECT_KEYWORD_PATTERNS: Dict[SubjectType, List[re.Pattern]] = {
    subj: [re.compile(rf"\b{re.escape(kw)}\b", re.IGNORECASE) for kw in kws]
    for subj, kws in SUBJECT_KEYWORDS.items()
}

TOPIC_MAP: Dict[SubjectType, List[Tuple[str, List[str]]]] = {
    "Physics": [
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


def normalize_to_latex(text: str) -> str:
    """Convert raw PDF math unicode & patterns cleanly into KaTeX-safe $...$ spans."""
    if not text:
        return ""
    cleaned = re.sub(r"[ \t]+", " ", text).strip()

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
    return "".join(out).strip()


def classify_subject_and_topic(text: str, current_section: Optional[SubjectType]) -> Tuple[SubjectType, str]:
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
        subj = best_subj if scores[best_subj] > 0 else "Physics"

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
        )
        else "JEE_MAIN"
    )

    # Duration detection (handles "Time: 90 Minutes", "Time Allowed: 3 Hours", "Duration: 180 mins")
    duration_minutes: Optional[int] = None
    time_source = "default_3.5_min_per_q"
    m_dur = re.search(
        r"(?:time|duration)(?:\s+[a-z\.]+){0,3}\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(hours?|hrs?|minutes?|mins?)\b",
        low,
    )
    if m_dur:
        val = float(m_dur.group(1))
        unit = m_dur.group(2)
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

    m_bracket = re.search(r"\[\s*(\d+(?:\.\d+)?)\s*M\s*\(\s*[\-\u00b7\u2212]?\s*(\d+(?:\.\d+)?)\s*\)\s*\]", full_text, re.IGNORECASE)
    m_mark = re.search(r"\+(\d+(?:\.\d+)?)\s*[,/|and\s]+-(\d+(?:\.\d+)?)", full_text)
    if not m_mark:
        m_mark = re.search(r"(\d+)\s*marks?\s*(?:for|each)\s*correct.*?(\d+)\s*(?:negative|deducted)", low)

    if m_bracket:
        pos_default = float(m_bracket.group(1))
        neg_default = float(m_bracket.group(2))
        marking_source = "pdf"
    elif m_mark:
        pos_default = float(m_mark.group(1))
        neg_default = float(m_mark.group(2))
        marking_source = "pdf"
    elif "+3" in full_text and "-1" in full_text:
        pos_default = 3.0
        neg_default = 1.0
        marking_source = "pdf"
    elif "+4" in full_text and "-1" in full_text:
        pos_default = 4.0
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


def _extract_ordered_lines(doc: pymupdf.Document, strip_math_headers: bool = False) -> Tuple[List[_LineItem], bool, List[str]]:
    """Detect 1-col vs 2-col layout reliably and return lines in true reading order."""
    all_lines: List[_LineItem] = []
    two_col_votes = 0
    page1_top_lines: List[str] = []

    for page_idx in range(len(doc)):
        page = doc[page_idx]
        pw = float(page.rect.width)
        ph = float(page.rect.height)
        mid_x = pw / 2.0

        raw = page.get_text("dict")
        page_items: List[_LineItem] = []
        left_body_count = 0
        right_body_count = 0

        for blk in raw.get("blocks", []):
            if blk.get("type") != 0:
                continue
            bx0, by0, bx1, by1 = blk["bbox"]
            if strip_math_headers:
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
                if page_idx > 0 and by1 < ph * 0.048:
                    continue
                if by0 > ph * 0.955:
                    continue
            for line in blk.get("lines", []):
                lx0, ly0, lx1, ly1 = line["bbox"]
                spans_text = "".join(sp.get("text", "") for sp in line.get("spans", [])).strip()
                if not spans_text:
                    continue
                if re.match(r"^Page\s+\d+(?:\s+of\s+\d+)?$", spans_text, re.IGNORECASE):
                    continue
                line_w = lx1 - lx0
                # Count substantial body-text lines cleanly isolated to left or right half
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
                item.col = 1 if item.x0 >= mid_x - 14 else 0
            page_items.sort(key=lambda it: (it.col, round(it.y0 / 4), it.x0))
        else:
            page_items.sort(key=lambda it: (round(it.y0 / 4), it.x0))

        all_lines.extend(page_items)

    return all_lines, two_col_votes > 0, page1_top_lines


# Matches "Q.1 ", "Q1.", "Q. 1:", "Question 1.", "1. ", "1) "
QUESTION_START_RE = re.compile(
    r"^(?:Q(?:uestion)?\s*\.?\s*(\d{1,3})(?:\s*[\.\):\-]\s*|\s+)|(\d{1,3})\s*[\.\)]\s+(?=[A-Z0-9\\$\(\[]))"
)
Q_PREFIX_ONLY_RE = re.compile(
    r"^Q(?:uestion)?\s*\.?\s*(\d{1,3})(?:\s*[\.\):\-]\s*|\s+|$)"
)
SECTION_RE = re.compile(
    r"^(?:(?:SECTION|PART|SUBJECT)\s*(?:[I1-3A-C]+)?\s*[:\-–]?\s*)?(PHYSICS|CHEMISTRY|MATHEMATICS|MATHS)(?:\s*[:\-–—]\s*[A-Za-z &]+)?$",
    re.IGNORECASE,
)
SUBJ_IN_LINE_RE = re.compile(r"\b(PHYSICS|CHEMISTRY|MATHEMATICS|MATHS)\b", re.IGNORECASE)
SECTION_BANNER_RE = re.compile(
    r"^(?:SECTION|PART)\s*[-–]?\s*(?:[I1-9A-C]+|\(\w+\))?\b",
    re.IGNORECASE,
)
ANSWER_SECTION_RE = re.compile(
    r"^(?:ANSWER\s*KEY|ANSWERS|HINTS?\s*(?:&|AND)\s*SOLUTIONS?|SOLUTIONS)\b",
    re.IGNORECASE,
)


def _split_options_from_body(body: str) -> Tuple[str, Dict[str, str]]:
    """Extract (A)/(B)/(C)/(D) or (1)/(2)/(3)/(4) options cleanly from question text."""
    opt_pattern = re.compile(
        r"(?:^|\s)\(([A-D1-4])\)\s+([\s\S]*?)(?=(?:\s\([A-D1-4]\)\s)|$)"
    )
    matches = list(opt_pattern.finditer(body))
    if len(matches) < 2:
        opt_pattern2 = re.compile(
            r"(?:^|\n)\s*([A-D])\s*[\.\)]\s+([\s\S]*?)(?=(?:\n\s*[A-D]\s*[\.\)]\s)|$)"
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
        has_math_layer = any(page_has_separate_math_layer(doc[i]) for i in range(min(page_count, 5)))
        lines, is_two_col, page1_top_lines = _extract_ordered_lines(doc, strip_math_headers=has_math_layer)

        # In separate-math-layer PDFs, check if questions use explicit Q1/Q2... prefixes; if so, avoid false matches on "15." inside prose!
        q_prefixed_cnt = sum(1 for li in lines if Q_PREFIX_ONLY_RE.match(li.text))
        active_q_re = Q_PREFIX_ONLY_RE if (has_math_layer and q_prefixed_cnt >= 4) else QUESTION_START_RE

        if has_math_layer and is_two_col:
            q_right = sum(1 for li in lines if active_q_re.match(li.text) and li.x0 > float(doc[0].rect.width) * 0.45)
            if q_right == 0:
                is_two_col = False
                for li in lines:
                    li.col = 0
                lines.sort(key=lambda li: (li.page_num, round(li.y0 / 4), li.x0))

        page_diagrams: Dict[int, List[ExtractedDiagram]] = {}
        for i in range(page_count):
            page_diagrams[i + 1] = extract_page_diagrams(doc[i], test_id, i + 1)

        current_section: Optional[SubjectType] = None
        # If Page 1 top header explicitly names a single subject (e.g., "Mechanics 1 — Physics"), lock default section to it
        if page1_top_lines:
            hdr_subjs = set()
            for hl in page1_top_lines:
                for sm in SUBJ_IN_LINE_RE.findall(hl):
                    sw = sm.lower()
                    hdr_subjs.add("Physics" if "phys" in sw else ("Chemistry" if "chem" in sw else "Mathematics"))
            if len(hdr_subjs) == 1:
                current_section = next(iter(hdr_subjs))
        section_qtype_hint: Optional[QuestionType] = None
        section_marks_hint: Optional[Tuple[float, float]] = None
        answer_key_lines: List[str] = []
        in_answer_section = False

        @dataclass
        class _RawQ:
            number: int
            page_num: int
            col: int
            y_start: float
            y_end: float
            x0: float
            x1: float
            subject_hint: Optional[SubjectType]
            qtype_hint: Optional[QuestionType]
            marks_hint: Optional[Tuple[float, float]]
            lines: List[_LineItem]

        raw_questions: List[_RawQ] = []
        cur_q: Optional[_RawQ] = None

        for item in lines:
            txt = item.text.strip()
            if ANSWER_SECTION_RE.match(txt):
                in_answer_section = True
                answer_key_lines.append(txt)
                continue
            if in_answer_section:
                answer_key_lines.append(txt)
                continue

            # Detect subject section headers cleanly (never match multi-subject title subtitles like "Physics, Chemistry & Mathematics")
            subj_hits = SUBJ_IN_LINE_RE.findall(txt)
            sec_m = SECTION_RE.match(txt)
            if sec_m and len(subj_hits) == 1 and len(txt) < 60 and not QUESTION_START_RE.match(txt):
                s_word = sec_m.group(1).lower()
                if "phys" in s_word:
                    current_section = "Physics"
                elif "chem" in s_word:
                    current_section = "Chemistry"
                else:
                    current_section = "Mathematics"
                section_qtype_hint = None
                section_marks_hint = None
                continue

            # Detect section-level question type & marking banners and DO NOT bleed them into preceding question!
            low_txt = txt.lower()
            if not QUESTION_START_RE.match(txt) and len(txt) < 140:
                is_banner = False
                if SECTION_BANNER_RE.match(txt):
                    is_banner = True
                    # Reset hints at new section boundary unless specified on same line
                    section_qtype_hint = None
                    section_marks_hint = None
                if "multiple correct" in low_txt or "one or more than one" in low_txt or "partial marks" in low_txt:
                    section_qtype_hint = "MCQ"
                    is_banner = True
                elif "single correct" in low_txt:
                    section_qtype_hint = "SCQ"
                    is_banner = True
                elif ("numerical" in low_txt or "integer" in low_txt) and ("type" in low_txt or "section" in low_txt or "full marks" in low_txt):
                    section_qtype_hint = "NUMERICAL"
                    is_banner = True

                m_sec_mark = re.search(r"\[\s*(\d+(?:\.\d+)?)\s*M\s*\(\s*[\-\u00b7\u2212]?\s*(\d+(?:\.\d+)?)\s*\)\s*\]", txt, re.IGNORECASE)
                m_full_mark = re.search(
                    r"full\s*marks?\s*[:\-]?\s*\+?(\d+(?:\.\d+)?)\s*[,;]?\s*(?:negative\s*marks?\s*[:\-]?\s*[\-\u2212]?(\d+(?:\.\d+)?))?",
                    low_txt,
                )
                if m_sec_mark:
                    section_marks_hint = (float(m_sec_mark.group(1)), float(m_sec_mark.group(2)))
                    is_banner = True
                elif m_full_mark:
                    pos_m = float(m_full_mark.group(1))
                    neg_m = float(m_full_mark.group(2)) if m_full_mark.group(2) is not None else 0.0
                    section_marks_hint = (pos_m, neg_m)
                    is_banner = True

                if is_banner:
                    continue

            qm = active_q_re.match(txt)
            if qm:
                q_num = int(qm.group(1) or (qm.group(2) if qm.lastindex and qm.lastindex >= 2 else 0))
                if 1 <= q_num <= 120:
                    if cur_q is not None:
                        raw_questions.append(cur_q)
                    stripped = txt[qm.end() :].strip()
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
                        number=q_num,
                        page_num=item.page_num,
                        col=item.col,
                        y_start=item.y0,
                        y_end=item.y1,
                        x0=item.x0,
                        x1=item.x1,
                        subject_hint=current_section,
                        qtype_hint=section_qtype_hint,
                        marks_hint=section_marks_hint,
                        lines=[first_item] if stripped else [],
                    )
                    continue

            if cur_q is not None:
                cur_q.lines.append(item)
                if item.page_num == cur_q.page_num and item.col == cur_q.col:
                    cur_q.y_end = max(cur_q.y_end, item.y1)
                    cur_q.x0 = min(cur_q.x0, item.x0)
                    cur_q.x1 = max(cur_q.x1, item.x1)

        if cur_q is not None:
            raw_questions.append(cur_q)

        if not raw_questions and full_text.strip():
            raw_questions.append(
                _RawQ(
                    number=1,
                    page_num=1,
                    col=0,
                    y_start=60.0,
                    y_end=float(doc[0].rect.height) - 60.0,
                    x0=36.0,
                    x1=float(doc[0].rect.width) - 36.0,
                    subject_hint="Physics",
                    qtype_hint=None,
                    marks_hint=None,
                    lines=[_LineItem(1, 0, 36, 60, 500, 80, full_text[:1800])],
                )
            )

        meta = _detect_metadata_from_text(full_text, len(raw_questions))
        exam_type: ExamType = exam_type_override or meta["exam_type"]

        # Only parse embedded answer keys if an explicit ANSWER KEY / SOLUTIONS section exists!
        embedded_answers: Dict[int, object] = {}
        if answer_key_lines:
            embedded_answers = extract_answer_key_from_text("\n".join(answer_key_lines), require_header=True)
        else:
            # Check raw page texts in case ANSWER KEYS appeared as a grid/table block
            raw_ak_pages = [
                doc[i].get_text("text")
                for i in range(page_count)
                if re.search(r"(?:^|\n)\s*ANSWER\s*KEYS?\b", doc[i].get_text("text"), re.IGNORECASE)
            ]
            if raw_ak_pages:
                embedded_answers = extract_answer_key_from_text("\n".join(raw_ak_pages), require_header=True)

        used_diagram_urls: set[str] = set()
        questions: List[Question] = []
        subjects_found: List[SubjectType] = []

        for idx, rq in enumerate(raw_questions):
            page = doc[rq.page_num - 1]
            pw = float(page.rect.width)
            ph = float(page.rect.height)
            mid_x = pw / 2.0

            next_y = (ph - 72.0) if has_math_layer else (ph - 25.0)
            for nxt in raw_questions[idx + 1 :]:
                if nxt.page_num == rq.page_num and nxt.col == rq.col:
                    next_y = max(rq.y_end + 8.0, nxt.y_start - 4.0)
                    break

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
                if rq.y_start - 18.0 <= d_cy <= next_y:
                    used_diagram_urls.add(d.url)
                    q_diag_rects.append(d.rect)
                    q_diag_items.append(
                        DiagramItem(
                            url=d.url,
                            caption=f"Figure for Q.{rq.number}",
                            width=d.width,
                            height=d.height,
                        )
                    )

            crop_x0 = rq.x0 if rq.lines else (mid_x + 8 if rq.col == 1 else 28.0)
            crop_x1 = max(rq.x1, (pw - 24.0) if (not is_two_col or rq.col == 1) else (mid_x - 8.0))
            crop_y0 = rq.y_start
            crop_y1 = max(rq.y_end, min(next_y, rq.y_end + 140.0 if q_diag_items else rq.y_end))
            crop_url = render_question_crop(page, test_id, rq.number, (crop_x0, crop_y0, crop_x1, crop_y1))

            joined_body = "\n".join(li.text for li in rq.lines)
            if has_math_layer:
                x_min_col = (mid_x - 8.0) if (is_two_col and rq.col == 1) else 10.0
                x_max_col = (pw - 10.0) if (not is_two_col or rq.col == 1) else (mid_x + 8.0)
                stem_latex, options = extract_spatial_question_and_options(
                    page,
                    y_start=rq.y_start - 2.0,
                    y_end=next_y,
                    x_min=x_min_col,
                    x_max=x_max_col,
                    diagram_rects=q_diag_rects,
                )
            else:
                stem_raw, options = _split_options_from_body(joined_body)
                stem_latex = normalize_to_latex(stem_raw)

            low_body = (stem_latex + " " + joined_body).lower()
            if not options:
                qtype: QuestionType = "NUMERICAL"
            elif (
                "one or more" in low_body
                or "multiple correct" in low_body
                or "statement(s)" in low_body
                or "option(s)" in low_body
                or "alternative(s)" in low_body
                or "curve(s)" in low_body
                or "is/are" in low_body
                or rq.qtype_hint == "MCQ"
            ):
                qtype = "MCQ"
            else:
                qtype = "SCQ"

            if rq.marks_hint is not None:
                pos, neg = rq.marks_hint
                partial = qtype == "MCQ"
                meta["marking_source"] = "pdf"
            elif meta["marking_source"] == "pdf":
                if qtype == "NUMERICAL":
                    pos, neg, partial = meta["pos_default"], 0.0, False
                else:
                    pos, neg, partial = meta["pos_default"], meta["neg_default"], (qtype == "MCQ")
            else:
                if exam_type == "JEE_ADVANCED":
                    if qtype == "MCQ":
                        pos, neg, partial = 4.0, 2.0, True
                    elif qtype == "NUMERICAL":
                        pos, neg, partial = 4.0, 0.0, False
                    else:
                        pos, neg, partial = 3.0, 1.0, False
                else:
                    if qtype == "NUMERICAL":
                        pos, neg, partial = 4.0, 0.0, False
                    else:
                        pos, neg, partial = 4.0, 1.0, False

            subj, topic = classify_subject_and_topic(joined_body, rq.subject_hint)
            if subj not in subjects_found:
                subjects_found.append(subj)

            ans_val = embedded_answers.get(rq.number)
            ans_src = "pdf" if ans_val is not None else "missing"
            if isinstance(ans_val, list) and len(ans_val) > 1 and qtype == "SCQ":
                qtype = "MCQ"
                if exam_type == "JEE_ADVANCED":
                    pos, neg, partial = 4.0, 2.0, True

            questions.append(
                Question(
                    id=f"{test_id}-q{rq.number}",
                    number=rq.number,
                    subject=subj,
                    topic=topic,
                    qtype=qtype,
                    text=stem_latex or f"Question {rq.number} (see original PDF crop)",
                    options=options,
                    diagrams=q_diag_items,
                    question_crop_url=crop_url,
                    source_page=rq.page_num,
                    positive_marks=pos,
                    negative_marks=neg,
                    partial_marking=partial,
                    correct_answer=ans_val,
                    answer_source=ans_src,
                    solution="",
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
