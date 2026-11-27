"""Seed library generator: builds real multi-page JEE PDFs with vector diagrams, crops them, and seeds SQLite."""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Tuple

import pymupdf
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from backend.database import STORAGE_DIR, count_tests, save_test
from backend.models import DiagramItem, Question, TestPaper
from backend.services.diagram_extractor import extract_page_diagrams, render_question_crop


def _draw_pulley_incline(c: canvas.Canvas, x: float, y: float) -> None:
    """Draw a crisp 30-degree inclined plane + pulley + m1/m2 blocks."""
    c.saveState()
    c.setStrokeColor(colors.HexColor("#1e293b"))
    c.setLineWidth(1.5)
    # Triangle wedge
    c.line(x, y, x + 130, y)
    c.line(x + 130, y, x + 130, y + 75)
    c.line(x, y, x + 130, y + 75)
    # Pulley at top corner
    px, py = x + 134, y + 80
    c.setFillColor(colors.HexColor("#cbd5e1"))
    c.circle(px, py, 9, stroke=1, fill=1)
    # Block m1 on slope
    c.setFillColor(colors.HexColor("#dbeafe"))
    c.saveState()
    c.translate(x + 64, y + 37)
    c.rotate(30)
    c.rect(-14, 0, 28, 18, stroke=1, fill=1)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 8)
    c.drawCentredString(0, 6, "m1=4kg")
    c.restoreState()
    # String from m1 to pulley and down to m2
    c.line(x + 74, y + 51, px - 5, py + 7)
    c.line(px + 9, py, px + 9, py - 42)
    # Hanging block m2
    c.setFillColor(colors.HexColor("#fee2e2"))
    c.rect(px - 3, py - 62, 24, 20, stroke=1, fill=1)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 8)
    c.drawCentredString(px + 9, py - 55, "m2=3kg")
    c.setFont("Helvetica", 8)
    c.drawString(x + 24, y + 5, "30 deg")
    c.restoreState()


def _draw_circuit(c: canvas.Canvas, x: float, y: float) -> None:
    """Draw a series-parallel resistor circuit with 16V source."""
    c.saveState()
    c.setStrokeColor(colors.HexColor("#0f172a"))
    c.setLineWidth(1.4)
    # Main loop wires
    c.line(x, y + 20, x, y + 75)
    c.line(x, y + 75, x + 22, y + 75)
    # R1 zigzag box
    c.setFillColor(colors.HexColor("#fef3c7"))
    c.rect(x + 22, y + 68, 36, 14, stroke=1, fill=1)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 8)
    c.drawCentredString(x + 40, y + 72, "R1=6Ω")
    c.line(x + 58, y + 75, x + 80, y + 75)
    # Parallel branch split
    c.line(x + 80, y + 55, x + 80, y + 95)
    c.line(x + 80, y + 95, x + 98, y + 95)
    c.line(x + 80, y + 55, x + 98, y + 55)
    c.setFillColor(colors.HexColor("#e0f2fe"))
    c.rect(x + 98, y + 88, 36, 14, stroke=1, fill=1)
    c.rect(x + 98, y + 48, 36, 14, stroke=1, fill=1)
    c.setFillColor(colors.black)
    c.drawCentredString(x + 116, y + 92, "R2=4Ω")
    c.drawCentredString(x + 116, y + 52, "R3=4Ω")
    c.line(x + 134, y + 95, x + 150, y + 95)
    c.line(x + 134, y + 55, x + 150, y + 55)
    c.line(x + 150, y + 55, x + 150, y + 95)
    # Return to battery
    c.line(x + 150, y + 75, x + 165, y + 75)
    c.line(x + 165, y + 75, x + 165, y + 20)
    c.line(x + 165, y + 20, x + 92, y + 20)
    # Battery symbol
    c.setLineWidth(2.2)
    c.line(x + 84, y + 10, x + 84, y + 30)
    c.setLineWidth(1.2)
    c.line(x + 76, y + 15, x + 76, y + 25)
    c.line(x + 76, y + 20, x, y + 20)
    c.setFont("Helvetica-Bold", 8)
    c.drawCentredString(x + 82, y + 1, "16 V")
    c.restoreState()


def _draw_convex_lens(c: canvas.Canvas, x: float, y: float) -> None:
    """Draw a thin convex lens ray diagram on principal axis."""
    c.saveState()
    c.setStrokeColor(colors.HexColor("#1e293b"))
    c.setLineWidth(1.1)
    # Principal axis
    c.line(x, y + 40, x + 165, y + 40)
    # Convex lens at x+75
    lx = x + 75
    c.setStrokeColor(colors.HexColor("#0284c7"))
    c.setLineWidth(1.8)
    c.arc(lx - 12, y + 12, lx + 12, y + 68, -65, 130)
    c.arc(lx - 12, y + 12, lx + 12, y + 68, 115, 130)
    # Object arrow at x+30
    c.setStrokeColor(colors.HexColor("#dc2626"))
    c.line(x + 30, y + 40, x + 30, y + 58)
    c.line(x + 27, y + 54, x + 30, y + 58)
    c.line(x + 33, y + 54, x + 30, y + 58)
    # Rays to image at x+150
    c.setStrokeColor(colors.HexColor("#ea580c"))
    c.setLineWidth(1.0)
    c.line(x + 30, y + 58, lx, y + 58)
    c.line(lx, y + 58, x + 150, y + 14)
    c.line(x + 30, y + 58, x + 150, y + 14)
    c.setFillColor(colors.black)
    c.setFont("Helvetica", 7.5)
    c.drawString(x + 18, y + 29, "u=30cm")
    c.drawString(lx - 12, y + 2, "f=20cm")
    c.restoreState()


def _draw_benzene_reaction(c: canvas.Canvas, x: float, y: float) -> None:
    """Draw anisole + Br2/FeBr3 -> [ ? ] skeletal question diagram (no answer leakage)."""
    c.saveState()
    c.setStrokeColor(colors.HexColor("#0f172a"))
    c.setLineWidth(1.3)

    def hex_ring(cx: float, cy: float, r: float = 18.0) -> None:
        pts = [(cx + r * math.cos(math.radians(60 * k + 30)), cy + r * math.sin(math.radians(60 * k + 30))) for k in range(6)]
        for i in range(6):
            p1, p2 = pts[i], pts[(i + 1) % 6]
            c.line(p1[0], p1[1], p2[0], p2[1])
        c.circle(cx, cy, r * 0.56, stroke=1, fill=0)

    # Reactant: Anisole
    hex_ring(x + 30, y + 36)
    c.line(x + 30, y + 54, x + 30, y + 66)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 8)
    c.drawCentredString(x + 30, y + 69, "OCH3")

    # Reaction arrow
    c.line(x + 64, y + 36, x + 124, y + 36)
    c.line(x + 119, y + 40, x + 124, y + 36)
    c.line(x + 119, y + 32, x + 124, y + 36)
    c.setFont("Helvetica", 7.8)
    c.drawCentredString(x + 94, y + 43, "Br2 / FeBr3")

    # Unknown Product Box
    c.setStrokeColor(colors.HexColor("#2563eb"))
    c.setFillColor(colors.HexColor("#eff6ff"))
    c.roundRect(x + 136, y + 20, 44, 32, 4, stroke=1, fill=1)
    c.setFillColor(colors.HexColor("#1d4ed8"))
    c.setFont("Helvetica-Bold", 11)
    c.drawCentredString(x + 158, y + 32, "?")
    c.restoreState()


def _draw_parabola_area(c: canvas.Canvas, x: float, y: float) -> None:
    """Draw y = x^2 and y = 2x region graph with clean curve labels."""
    c.saveState()
    ox, oy = x + 25, y + 16
    c.setStrokeColor(colors.HexColor("#334155"))
    c.setLineWidth(1.1)
    c.line(ox - 10, oy, ox + 125, oy)
    c.line(ox, oy - 10, ox, oy + 76)
    c.setStrokeColor(colors.HexColor("#2563eb"))
    c.setLineWidth(1.5)
    pts = []
    for k in range(23):
        xv = k * 0.1
        yv = xv * xv
        pts.append((ox + xv * 40, oy + yv * 14))
    for i in range(len(pts) - 1):
        c.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])
    c.setStrokeColor(colors.HexColor("#dc2626"))
    c.line(ox, oy, ox + 90, oy + 63)
    c.setFillColor(colors.HexColor("#dc2626"))
    c.setFont("Helvetica-Bold", 7.5)
    c.drawString(ox + 34, oy + 46, "y=2x")
    c.setFillColor(colors.HexColor("#2563eb"))
    c.drawString(ox + 91, oy + 64, "y=x^2")
    c.restoreState()


def _draw_capacitor_network(c: canvas.Canvas, x: float, y: float) -> None:
    """Draw series-parallel capacitor network between A and B."""
    c.saveState()
    c.setStrokeColor(colors.HexColor("#0f172a"))
    c.setLineWidth(1.4)
    # Terminal A
    c.circle(x + 8, y + 40, 2.5, stroke=1, fill=1)
    c.line(x + 10, y + 40, x + 30, y + 40)
    # Split
    c.line(x + 30, y + 20, x + 30, y + 60)
    # Top branch: 6uF and 3uF in series
    c.line(x + 30, y + 60, x + 52, y + 60)
    c.line(x + 52, y + 51, x + 52, y + 69)
    c.line(x + 58, y + 51, x + 58, y + 69)
    c.line(x + 58, y + 60, x + 92, y + 60)
    c.line(x + 92, y + 51, x + 92, y + 69)
    c.line(x + 98, y + 51, x + 98, y + 69)
    c.line(x + 98, y + 60, x + 125, y + 60)
    # Bottom branch: 4uF
    c.line(x + 30, y + 20, x + 72, y + 20)
    c.line(x + 72, y + 11, x + 72, y + 29)
    c.line(x + 78, y + 11, x + 78, y + 29)
    c.line(x + 78, y + 20, x + 125, y + 20)
    # Join & Terminal B
    c.line(x + 125, y + 20, x + 125, y + 60)
    c.line(x + 125, y + 40, x + 148, y + 40)
    c.circle(x + 150, y + 40, 2.5, stroke=1, fill=1)
    c.setFont("Helvetica-Bold", 7.5)
    c.drawString(x, y + 45, "A")
    c.drawString(x + 154, y + 45, "B")
    c.drawCentredString(x + 55, y + 73, "6 uF")
    c.drawCentredString(x + 95, y + 73, "3 uF")
    c.drawCentredString(x + 75, y + 3, "4 uF")
    c.restoreState()


def _build_pdf_file(pdf_path: Path, title: str, subtitle: str, pages_spec: List[dict]) -> None:
    """Create a multi-page JEE PDF with vector figures and clean typography."""
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(pdf_path), pagesize=A4)
    w, h = A4

    for p_idx, spec in enumerate(pages_spec):
        # Clean two-tier header bar so title and subtitle never collide
        c.setFillColor(colors.HexColor("#0f172a"))
        c.rect(32, h - 62, w - 64, 40, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 10.5)
        c.drawString(42, h - 38, title)
        c.setFont("Helvetica", 8)
        c.setFillColor(colors.HexColor("#cbd5e1"))
        c.drawString(42, h - 52, subtitle)
        c.drawRightString(w - 42, h - 52, f"Page {p_idx + 1}")

        y_cursor = h - 86
        for item in spec.get("items", []):
            if item.get("section"):
                c.setFillColor(colors.HexColor("#eff6ff"))
                c.rect(34, y_cursor - 14, w - 68, 18, stroke=0, fill=1)
                c.setFillColor(colors.HexColor("#1d4ed8"))
                c.setFont("Helvetica-Bold", 9.5)
                c.drawString(40, y_cursor - 9, item["section"])
                y_cursor -= 28

            c.setFillColor(colors.black)
            c.setFont("Helvetica-Bold", 9.5)
            c.drawString(36, y_cursor, item["head"])
            y_cursor -= 15

            c.setFont("Helvetica", 9)
            for line in item.get("lines", []):
                c.drawString(44, y_cursor, line)
                y_cursor -= 13

            if item.get("draw_fn"):
                # Generous vertical gap above & below diagrams so prose/options never touch diagram crop
                y_cursor -= 12
                item["draw_fn"](c, 55, y_cursor - 94)
                y_cursor -= 114

            if item.get("opts"):
                c.setFont("Helvetica", 8.8)
                for opt in item["opts"]:
                    c.drawString(48, y_cursor, opt)
                    y_cursor -= 13

            y_cursor -= 14

        c.showPage()
    c.save()


def _attach_real_diagrams(pdf_path: Path, test_id: str, questions: List[Question], diagram_q_numbers: Dict[int, int]) -> None:
    """Run real PyMuPDF diagram extraction on the generated PDF and attach crops to questions."""
    doc = pymupdf.open(str(pdf_path))
    try:
        all_diags_by_page = {}
        for i in range(len(doc)):
            all_diags_by_page[i + 1] = extract_page_diagrams(doc[i], test_id, i + 1)

        # Match diagrams per page sequentially to questions marked for diagrams
        for q in questions:
            if q.number in diagram_q_numbers:
                pg = diagram_q_numbers[q.number]
                page_diags = all_diags_by_page.get(pg, [])
                if page_diags:
                    d = page_diags.pop(0)
                    q.diagrams = [
                        DiagramItem(
                            url=d.url,
                            caption=f"Figure Q.{q.number} ({q.topic})",
                            width=d.width,
                            height=d.height,
                        )
                    ]
            # Render page region crop for every question
            pg = q.source_page
            if 1 <= pg <= len(doc):
                page = doc[pg - 1]
                pw, ph = float(page.rect.width), float(page.rect.height)
                # Locate question header line on that page
                hits = page.search_for(f"Q.{q.number} ")
                if hits:
                    y0 = max(60.0, hits[0].y0 - 4)
                    y1 = min(ph - 30.0, y0 + 180.0)
                    crop_url = render_question_crop(page, test_id, q.number, (30.0, y0, pw - 30.0, y1))
                    if crop_url:
                        q.question_crop_url = crop_url
    finally:
        doc.close()


def seed_database_if_empty() -> None:
    if count_tests() > 0:
        return

    now = datetime.now(timezone.utc)

    # ------------------------------------------------------------------
    # 1. JEE Advanced 2025 — Paper 1 Full Pattern Mock (12 Questions)
    # ------------------------------------------------------------------
    t1_id = "jee-adv-2025-p1"
    t1_pdf = STORAGE_DIR / "pdfs" / f"{t1_id}.pdf"
    _build_pdf_file(
        t1_pdf,
        "JEE (Advanced) 2025 — Paper 1 Full Pattern Mock",
        "Time: 45 Minutes  |  SCQ +3/-1, MCQ +4/-2 (Partial), Numerical +4/0",
        [
            {
                "items": [
                    {
                        "section": "PART I: PHYSICS",
                        "head": "Q.1 (SCQ +3/-1) Laws of Motion — Pulley & Wedge",
                        "lines": [
                            "Block m1 = 4 kg rests on a smooth 30 deg incline connected by a light string over a frictionless",
                            "pulley to hanging block m2 = 3 kg (g = 10 m/s^2). Find the tension T in the string.",
                        ],
                        "draw_fn": _draw_pulley_incline,
                        "opts": ["(A) 150/7 N    (B) 180/7 N    (C) 210/7 N    (D) 240/7 N"],
                    },
                    {
                        "head": "Q.2 (MCQ +4/-2 Partial) Current Electricity — Resistor Network",
                        "lines": [
                            "In the circuit shown, R1 = 6 ohm is in series with parallel resistors R2 = 4 ohm and R3 = 4 ohm",
                            "across an ideal 16 V battery. Which of the following statement(s) is/are CORRECT?",
                        ],
                        "draw_fn": _draw_circuit,
                        "opts": [
                            "(A) Equivalent resistance is 8 ohm       (B) Total current drawn is 2 A",
                            "(C) Voltage across R2 is 8 V            (D) Power dissipated in R1 is 24 W",
                        ],
                    },
                ]
            },
            {
                "items": [
                    {
                        "head": "Q.3 (Numerical +4/0) Ray Optics — Convex Lens",
                        "lines": [
                            "A thin convex lens of focal length f = 20 cm forms a real image of an object placed at 30 cm",
                            "in front of it. Find the distance (in cm) between the object and its real image.",
                        ],
                        "draw_fn": _draw_convex_lens,
                    },
                    {
                        "head": "Q.4 (SCQ +3/-1) Rotational Motion",
                        "lines": [
                            "A solid sphere of mass M and radius R rolls without slipping down an inclined plane of vertical",
                            "height h starting from rest. Its speed at the bottom of the incline is:",
                        ],
                        "opts": ["(A) sqrt(2gh)    (B) sqrt(4gh/3)    (C) sqrt(10gh/7)    (D) sqrt(6gh/5)"],
                    },
                    {
                        "section": "PART II: CHEMISTRY",
                        "head": "Q.5 (SCQ +3/-1) Aromatic Compounds",
                        "lines": [
                            "Anisole (methoxybenzene) is treated with Br2 in the presence of FeBr3. The major product is:",
                        ],
                        "draw_fn": _draw_benzene_reaction,
                        "opts": ["(A) 3-Bromoanisole   (B) 4-Bromoanisole   (C) 2,4,6-Tribromoanisole   (D) Bromobenzene"],
                    },
                    {
                        "head": "Q.6 (MCQ +4/-2 Partial) Thermodynamics",
                        "lines": [
                            "One mole of an ideal gas expands isothermally and reversibly from volume V1 to V2 (> V1) at",
                            "temperature T. Which of the following hold true? (One or more than one correct)",
                        ],
                        "opts": [
                            "(A) delta U = 0                 (B) delta S_system = 0",
                            "(C) delta H = 0                 (D) q = nRT ln(V2/V1) > 0",
                        ],
                    },
                ]
            },
            {
                "items": [
                    {
                        "head": "Q.7 (Numerical +4/0) Chemical Kinetics",
                        "lines": [
                            "A first-order reaction has a half-life of 20 minutes. Calculate the time (in minutes) required",
                            "for 75% completion of the reaction.",
                        ],
                    },
                    {
                        "head": "Q.8 (SCQ +3/-1) Coordination Compounds",
                        "lines": [
                            "The hybridization and magnetic nature of [Ni(CN)4]^(2-) ion respectively are (Ni atomic no. 28):",
                        ],
                        "opts": [
                            "(A) dsp2, diamagnetic   (B) sp3, paramagnetic   (C) dsp2, paramagnetic   (D) sp3d2, diamagnetic",
                        ],
                    },
                    {
                        "section": "PART III: MATHEMATICS",
                        "head": "Q.9 (SCQ +3/-1) Definite Integration — Area Bounded",
                        "lines": [
                            "Find the area of the region bounded by the parabola y = x^2 and the line y = 2x.",
                        ],
                        "draw_fn": _draw_parabola_area,
                        "opts": ["(A) 2/3    (B) 3/4    (C) 4/3    (D) 8/3"],
                    },
                    {
                        "head": "Q.10 (MCQ +4/-2 Partial) Applications of Derivatives",
                        "lines": [
                            "Let f(x) = x^3 - 3x + 2 for x in R. Which of the following statement(s) is/are TRUE?",
                        ],
                        "opts": [
                            "(A) Local maximum at x = -1 with value 4    (B) Local minimum at x = 1 with value 0",
                            "(C) f(x) = 0 has 3 distinct real roots      (D) f is strictly increasing on (1, infinity)",
                        ],
                    },
                    {
                        "head": "Q.11 (Numerical +4/0) Limits",
                        "lines": [
                            "Evaluate the limit: lim_{x -> 0} (1 - cos(4x)) / x^2.",
                        ],
                    },
                    {
                        "head": "Q.12 (SCQ +3/-1) Matrices & Determinants",
                        "lines": [
                            "If A = [[2, 1], [1, 2]], then the value of det(A^3 - 3A^2) is:",
                        ],
                        "opts": ["(A) 0    (B) 4    (C) -8    (D) 16"],
                    },
                ]
            },
        ],
    )

    t1_questions = [
        Question(
            id=f"{t1_id}-q1", number=1, subject="Physics", topic="Laws of Motion & Friction", qtype="SCQ",
            text=r"Block $m_1 = 4\text{ kg}$ rests on a smooth $30^\circ$ incline connected by a light string over a frictionless pulley to hanging block $m_2 = 3\text{ kg}$ ($g = 10\text{ m/s}^2$). Find the tension $T$ in the string.",
            options={"A": r"$\frac{150}{7}\text{ N}$", "B": r"$\frac{180}{7}\text{ N}$", "C": r"$\frac{210}{7}\text{ N}$", "D": r"$\frac{240}{7}\text{ N}$"},
            source_page=1, positive_marks=3.0, negative_marks=1.0, partial_marking=False,
            correct_answer="B", answer_source="pdf", key_concept=r"$a = \frac{m_2 g - m_1 g\sin\theta}{m_1 + m_2},\; T = m_2(g - a)$",
            difficulty="Moderate",
            solution=(
                r"Downward gravitational pull on $m_2$: $m_2 g = 3 \times 10 = 30\text{ N}$." "\n"
                r"Component along the incline for $m_1$: $m_1 g \sin 30^\circ = 4 \times 10 \times \frac{1}{2} = 20\text{ N}$." "\n\n"
                r"$$a = \frac{30 - 20}{4 + 3} = \frac{10}{7}\text{ m/s}^2$$" "\n"
                r"$$T = m_2(g - a) = 3\left(10 - \frac{10}{7}\right) = \frac{180}{7}\text{ N}$$"
            ),
        ),
        Question(
            id=f"{t1_id}-q2", number=2, subject="Physics", topic="Current Electricity", qtype="MCQ",
            text=r"In the circuit shown, $R_1 = 6\,\Omega$ is in series with parallel resistors $R_2 = 4\,\Omega$ and $R_3 = 4\,\Omega$ across an ideal $16\text{ V}$ battery. Which of the following statement(s) is/are **CORRECT**?",
            options={
                "A": r"Equivalent resistance of the circuit is $8\,\Omega$",
                "B": r"Total current drawn from the battery is $2\text{ A}$",
                "C": r"Potential difference across $R_2$ is $8\text{ V}$",
                "D": r"Power dissipated in $R_1$ is $24\text{ W}$",
            },
            source_page=1, positive_marks=4.0, negative_marks=2.0, partial_marking=True,
            correct_answer=["A", "B", "D"], answer_source="pdf", key_concept=r"$R_{eq} = R_1 + (R_2 \parallel R_3),\; P = I^2 R$",
            difficulty="Moderate",
            solution=(
                r"1. Parallel combination: $R_{23} = \frac{4 \times 4}{4 + 4} = 2\,\Omega$." "\n"
                r"2. Total resistance: $R_{eq} = 6 + 2 = 8\,\Omega$ $\implies$ **(A) is correct**." "\n"
                r"3. Battery current: $I = \frac{16}{8} = 2\text{ A}$ $\implies$ **(B) is correct**." "\n"
                r"4. Voltage across $R_2$: $V_{23} = I \cdot R_{23} = 2 \times 2 = 4\text{ V} \ne 8\text{ V}$ $\implies$ (C) is false." "\n"
                r"5. Power in $R_1$: $P_1 = I^2 R_1 = 2^2 \times 6 = 24\text{ W}$ $\implies$ **(D) is correct**."
            ),
        ),
        Question(
            id=f"{t1_id}-q3", number=3, subject="Physics", topic="Optics", qtype="NUMERICAL",
            text=r"A thin convex lens of focal length $f = 20\text{ cm}$ forms a real image of an object placed at $30\text{ cm}$ in front of it. Find the distance (in $\text{cm}$) between the object and its real image.",
            options={}, source_page=2, positive_marks=4.0, negative_marks=0.0, partial_marking=False,
            correct_answer=90, answer_source="pdf", key_concept=r"$\frac{1}{v} - \frac{1}{u} = \frac{1}{f}$",
            difficulty="Easy",
            solution=(
                r"By sign convention, $u = -30\text{ cm}$ and $f = +20\text{ cm}$:" "\n"
                r"$$\frac{1}{v} = \frac{1}{f} + \frac{1}{u} = \frac{1}{20} - \frac{1}{30} = \frac{1}{60} \implies v = +60\text{ cm}$$" "\n"
                r"Distance between object and image $= |u| + |v| = 30 + 60 = 90\text{ cm}$."
            ),
        ),
        Question(
            id=f"{t1_id}-q4", number=4, subject="Physics", topic="Rotational Motion", qtype="SCQ",
            text=r"A solid sphere of mass $M$ and radius $R$ rolls without slipping down an inclined plane of vertical height $h$ starting from rest. Its speed at the bottom of the incline is:",
            options={"A": r"$\sqrt{2gh}$", "B": r"$\sqrt{\frac{4gh}{3}}$", "C": r"$\sqrt{\frac{10gh}{7}}$", "D": r"$\sqrt{\frac{6gh}{5}}$"},
            source_page=2, positive_marks=3.0, negative_marks=1.0, partial_marking=False,
            correct_answer="C", answer_source="pdf", key_concept=r"$mgh = \frac{1}{2}mv^2\left(1 + \frac{I}{mR^2}\right)$",
            difficulty="Easy",
            solution=(
                r"For a solid sphere, $I = \frac{2}{5}MR^2$ and pure rolling gives $\omega = v/R$." "\n"
                r"$$Mgh = \frac{1}{2}Mv^2 + \frac{1}{2}\left(\frac{2}{5}MR^2\right)\frac{v^2}{R^2} = \frac{7}{10}Mv^2 \implies v = \sqrt{\frac{10gh}{7}}$$"
            ),
        ),
        Question(
            id=f"{t1_id}-q5", number=5, subject="Chemistry", topic="Aromatic Compounds", qtype="SCQ",
            text=r"Anisole (methoxybenzene) is treated with $\text{Br}_2$ in the presence of $\text{FeBr}_3$. The major product formed is:",
            options={"A": "3-Bromoanisole", "B": "4-Bromoanisole", "C": "2,4,6-Tribromoanisole", "D": "Bromobenzene"},
            source_page=2, positive_marks=3.0, negative_marks=1.0, partial_marking=False,
            correct_answer="B", answer_source="pdf", key_concept=r"$-\text{OCH}_3$ is strongly activating and ortho/para directing",
            difficulty="Easy",
            solution=(
                r"The $-\text{OCH}_3$ group exerts a strong $+M$ resonance effect, activating the ortho and para positions towards electrophilic aromatic substitution. "
                r"Due to steric hindrance at the ortho position, **4-Bromoanisole (para-isomer)** is obtained as the major product."
            ),
        ),
        Question(
            id=f"{t1_id}-q6", number=6, subject="Chemistry", topic="Thermodynamics & Electrochemistry", qtype="MCQ",
            text=r"One mole of an ideal gas expands isothermally and reversibly from volume $V_1$ to $V_2$ ($V_2 > V_1$) at temperature $T$. Which of the following statement(s) is/are **TRUE**?",
            options={
                "A": r"$\Delta U = 0$",
                "B": r"$\Delta S_{\text{system}} = 0$",
                "C": r"$\Delta H = 0$",
                "D": r"$q = nRT\ln\left(\frac{V_2}{V_1}\right) > 0$",
            },
            source_page=2, positive_marks=4.0, negative_marks=2.0, partial_marking=True,
            correct_answer=["A", "C", "D"], answer_source="pdf", key_concept=r"Isothermal ideal gas: $\Delta T = 0 \implies \Delta U = \Delta H = 0$",
            difficulty="Moderate",
            solution=(
                r"For an ideal gas, $U$ and $H$ depend solely on temperature $T$. Since $T$ is constant ($\Delta T = 0$): "
                r"$\Delta U = 0$ and $\Delta H = 0$ **(A, C)**. By the First Law, $q = -w = nRT\ln(V_2/V_1) > 0$ **(D)**. "
                r"However, $\Delta S_{\text{system}} = nR\ln(V_2/V_1) > 0 \ne 0$, so (B) is false."
            ),
        ),
        Question(
            id=f"{t1_id}-q7", number=7, subject="Chemistry", topic="Chemical Kinetics", qtype="NUMERICAL",
            text=r"A first-order reaction has a half-life $t_{1/2} = 20\text{ min}$. Calculate the time (in minutes) required for $75\%$ completion of the reaction.",
            options={}, source_page=3, positive_marks=4.0, negative_marks=0.0, partial_marking=False,
            correct_answer=40, answer_source="pdf", key_concept=r"$t_{75\%} = 2 \cdot t_{1/2}$ for first-order kinetics",
            difficulty="Easy",
            solution=(
                r"At $75\%$ completion, remaining fraction $= 25\% = \left(\frac{1}{2}\right)^2$, which corresponds to exactly $2$ half-lives:" "\n"
                r"$$t_{75\%} = 2 \times t_{1/2} = 2 \times 20 = 40\text{ min}$$"
            ),
        ),
        Question(
            id=f"{t1_id}-q8", number=8, subject="Chemistry", topic="Coordination & Inorganic", qtype="SCQ",
            text=r"The hybridization and magnetic nature of $[\text{Ni(CN)}_4]^{2-}$ ion respectively are ($\text{Ni}: Z = 28$):",
            options={
                "A": r"$dsp^2$, diamagnetic",
                "B": r"$sp^3$, paramagnetic",
                "C": r"$dsp^2$, paramagnetic",
                "D": r"$sp^3d^2$, diamagnetic",
            },
            source_page=3, positive_marks=3.0, negative_marks=1.0, partial_marking=False,
            correct_answer="A", answer_source="pdf", key_concept=r"Strong field $\text{CN}^-$ pairs $3d^8$ electrons $\implies dsp^2$",
            difficulty="Easy",
            solution=(
                r"$\text{Ni}^{2+}$ has $3d^8$ configuration. Since $\text{CN}^-$ is a strong-field ligand, all $8$ electrons pair up in four $3d$ orbitals, "
                r"leaving one $3d$, one $4s$, and two $4p$ orbitals for $dsp^2$ (square planar) hybridization with $0$ unpaired electrons (**diamagnetic**)."
            ),
        ),
        Question(
            id=f"{t1_id}-q9", number=9, subject="Mathematics", topic="Definite Integration", qtype="SCQ",
            text=r"Find the area of the region bounded by the parabola $y = x^2$ and the line $y = 2x$.",
            options={"A": r"$\frac{2}{3}$", "B": r"$\frac{3}{4}$", "C": r"$\frac{4}{3}$", "D": r"$\frac{8}{3}$"},
            source_page=3, positive_marks=3.0, negative_marks=1.0, partial_marking=False,
            correct_answer="C", answer_source="pdf", key_concept=r"$\text{Area} = \int_a^b (y_{\text{upper}} - y_{\text{lower}})\,dx$",
            difficulty="Easy",
            solution=(
                r"Intersection points: $x^2 = 2x \implies x = 0, 2$." "\n"
                r"$$\text{Area} = \int_0^2 (2x - x^2)\,dx = \left[x^2 - \frac{x^3}{3}\right]_0^2 = 4 - \frac{8}{3} = \frac{4}{3}$$"
            ),
        ),
        Question(
            id=f"{t1_id}-q10", number=10, subject="Mathematics", topic="Applications of Derivatives", qtype="MCQ",
            text=r"Let $f(x) = x^3 - 3x + 2$ for $x \in \mathbb{R}$. Which of the following statement(s) is/are **TRUE**?",
            options={
                "A": r"$f$ has a local maximum at $x = -1$ with value $4$",
                "B": r"$f$ has a local minimum at $x = 1$ with value $0$",
                "C": r"$f(x) = 0$ has $3$ distinct real roots",
                "D": r"$f$ is strictly increasing on $(1, \infty)$",
            },
            source_page=3, positive_marks=4.0, negative_marks=2.0, partial_marking=True,
            correct_answer=["A", "B", "D"], answer_source="pdf", key_concept=r"$f'(x) = 3(x^2 - 1),\; f(x) = (x-1)^2(x+2)$",
            difficulty="Moderate",
            solution=(
                r"$f'(x) = 3(x-1)(x+1)$ changes sign $+ \to -$ at $x=-1$ (local max $f(-1)=4$, **A**) and $- \to +$ at $x=1$ (local min $f(1)=0$, **B**). "
                r"For $x > 1$, $f'(x) > 0$, so $f$ is strictly increasing on $(1,\infty)$ (**D**). "
                r"Since $f(x) = (x-1)^2(x+2)$, $x=1$ is a repeated root, so it has only $2$ distinct real roots."
            ),
        ),
        Question(
            id=f"{t1_id}-q11", number=11, subject="Mathematics", topic="Limits, Continuity & Differentiation", qtype="NUMERICAL",
            text=r"Evaluate the limit: $$\lim_{x \to 0} \frac{1 - \cos(4x)}{x^2}$$",
            options={}, source_page=3, positive_marks=4.0, negative_marks=0.0, partial_marking=False,
            correct_answer=8, answer_source="pdf", key_concept=r"$\lim_{u \to 0}\frac{1 - \cos u}{u^2} = \frac{1}{2}$",
            difficulty="Easy",
            solution=(
                r"Using $1 - \cos(4x) = 2\sin^2(2x)$:" "\n"
                r"$$\lim_{x \to 0} \frac{2\sin^2(2x)}{x^2} = 2 \cdot 4 \lim_{x \to 0} \left(\frac{\sin 2x}{2x}\right)^2 = 8$$"
            ),
        ),
        Question(
            id=f"{t1_id}-q12", number=12, subject="Mathematics", topic="Matrices & Determinants", qtype="SCQ",
            text=r"If $A = \begin{pmatrix} 2 & 1 \\ 1 & 2 \end{pmatrix}$, then the value of $\det(A^3 - 3A^2)$ is:",
            options={"A": "$0$", "B": "$4$", "C": "$-8$", "D": "$16$"},
            source_page=3, positive_marks=3.0, negative_marks=1.0, partial_marking=False,
            correct_answer="A", answer_source="pdf", key_concept=r"Eigenvalues of $p(A)$ are $p(\lambda_i)$",
            difficulty="Moderate",
            solution=(
                r"Eigenvalues of $A$ satisfy $\det(A - \lambda I) = (2-\lambda)^2 - 1 = 0 \implies \lambda = 3, 1$. "
                r"For $B = A^3 - 3A^2$, the eigenvalue corresponding to $\lambda = 3$ is $3^3 - 3(3^2) = 0$. "
                r"Hence $\det(A^3 - 3A^2) = 0 \times (-2) = 0$."
            ),
        ),
    ]
    _attach_real_diagrams(t1_pdf, t1_id, t1_questions, {1: 1, 2: 1, 3: 2, 5: 2, 9: 3})

    save_test(
        TestPaper(
            id=t1_id,
            title="JEE (Advanced) 2025 — Paper 1 Full Pattern Mock",
            description="Authentic JEE Advanced Paper 1 with SCQ (+3/-1), Multi-Correct partial marking (+4/+3/+2/+1/-2), Numerical (+4/0), and extracted vector diagrams.",
            exam_type="JEE_ADVANCED",
            duration_minutes=45,
            time_source="pdf",
            marking_source="pdf",
            answer_key_source="pdf",
            pdf_filename=t1_pdf.name,
            pdf_url=f"/api/tests/{t1_id}/pdf",
            page_count=3,
            subjects=["Physics", "Chemistry", "Mathematics"],
            difficulty="Hard",
            source_tag="Featured",
            published=True,
            attempts_count=18,
            avg_score_pct=64.5,
            created_at=(now - timedelta(hours=6)).isoformat(),
            questions=t1_questions,
        )
    )

    # ------------------------------------------------------------------
    # 2. JEE Main 2025 NTA — Shift 1 Practice Paper (15 Questions)
    # ------------------------------------------------------------------
    t2_id = "jee-main-2025-shift1"
    t2_pdf = STORAGE_DIR / "pdfs" / f"{t2_id}.pdf"
    _build_pdf_file(
        t2_pdf,
        "JEE (Main) 2025 NTA — Shift 1 Practice Paper",
        "Time: 60 Minutes  |  SCQ +4/-1, Numerical +4/0",
        [
            {
                "items": [
                    {
                        "section": "SECTION A: PHYSICS",
                        "head": "Q.1 (SCQ +4/-1) Capacitors",
                        "lines": ["Find the equivalent capacitance between terminals A and B in the network shown below."],
                        "draw_fn": _draw_capacitor_network,
                        "opts": ["(A) 4 uF    (B) 6 uF    (C) 8 uF    (D) 13 uF"],
                    },
                    {
                        "head": "Q.2 (SCQ +4/-1) Gravitation",
                        "lines": [
                            "Escape velocity from Earth (radius R) is 11.2 km/s. For a planet of radius 2R and the same",
                            "mean density as Earth, the escape velocity will be:",
                        ],
                        "opts": ["(A) 5.6 km/s    (B) 11.2 km/s    (C) 22.4 km/s    (D) 44.8 km/s"],
                    },
                    {
                        "head": "Q.3 (SCQ +4/-1) Modern Physics",
                        "lines": [
                            "Threshold wavelength of a metal is 600 nm. If light of wavelength 400 nm is incident on it",
                            "(take hc = 1200 eV.nm), the maximum kinetic energy of emitted photoelectrons is:",
                        ],
                        "opts": ["(A) 1.0 eV    (B) 1.5 eV    (C) 2.0 eV    (D) 3.0 eV"],
                    },
                    {
                        "head": "Q.4 (SCQ +4/-1) Magnetic Effects of Current",
                        "lines": [
                            "A circular coil of 10 turns and radius pi cm carries a current of 2 A. Find the magnetic",
                            "field at the center of the coil (mu0 = 4*pi*10^-7 T.m/A).",
                        ],
                        "opts": ["(A) 1 x 10^-4 T    (B) 2 x 10^-4 T    (C) 3 x 10^-4 T    (D) 4 x 10^-4 T"],
                    },
                    {
                        "head": "Q.5 (Numerical +4/0) Thermodynamics",
                        "lines": [
                            "A Carnot engine operates between a source at 227 deg C and a sink at 27 deg C.",
                            "Find its percentage efficiency (in %).",
                        ],
                    },
                ]
            },
            {
                "items": [
                    {
                        "section": "SECTION B: CHEMISTRY",
                        "head": "Q.6 (SCQ +4/-1) Ionic Equilibrium",
                        "lines": [
                            "Calculate the pH of a 10^-3 M aqueous Ba(OH)2 solution assuming complete dissociation at 25 deg C",
                            "(log10 2 = 0.30).",
                        ],
                        "opts": ["(A) 11.00    (B) 11.15    (C) 11.30    (D) 12.30"],
                    },
                    {
                        "head": "Q.7 (SCQ +4/-1) Chemical Bonding",
                        "lines": ["Using Molecular Orbital Theory, the bond order of O2+ ion is:"],
                        "opts": ["(A) 2.0    (B) 2.5    (C) 1.5    (D) 3.0"],
                    },
                    {
                        "head": "Q.8 (SCQ +4/-1) Organic Chemistry — Grignard Reagent",
                        "lines": [
                            "Acetone reacts with excess CH3MgBr followed by acidic hydrolysis (H3O+) to yield:",
                        ],
                        "opts": ["(A) 2-Methylpropan-2-ol   (B) Propan-2-ol   (C) Butan-2-ol   (D) 2-Methylpropan-1-ol"],
                    },
                    {
                        "head": "Q.9 (SCQ +4/-1) d-Block Elements",
                        "lines": ["The spin-only magnetic moment of [Fe(H2O)6]^(3+) (high spin) in Bohr Magnetons is:"],
                        "opts": ["(A) 3.87 BM    (B) 4.90 BM    (C) 5.48 BM    (D) 5.92 BM"],
                    },
                    {
                        "head": "Q.10 (Numerical +4/0) Mole Concept & Solutions",
                        "lines": [
                            "An aqueous solution of NaOH (molar mass 40 g/mol) is 20% by mass and has density 1.2 g/mL.",
                            "Calculate the molarity of the solution (in mol/L).",
                        ],
                    },
                ]
            },
            {
                "items": [
                    {
                        "section": "SECTION C: MATHEMATICS",
                        "head": "Q.11 (SCQ +4/-1) Circles",
                        "lines": ["The radius of the circle x^2 + y^2 - 6x + 8y - 11 = 0 is:"],
                        "opts": ["(A) 4    (B) 6    (C) 8    (D) 36"],
                    },
                    {
                        "head": "Q.12 (SCQ +4/-1) Definite Integration",
                        "lines": ["Evaluate I = integral from 0 to pi/2 of sin(x) / (sin(x) + cos(x)) dx."],
                        "opts": ["(A) pi/2    (B) pi/3    (C) pi/4    (D) pi/6"],
                    },
                    {
                        "head": "Q.13 (SCQ +4/-1) Permutations & Combinations",
                        "lines": ["How many permutations of the word ARRANGE have the two R's NOT adjacent?"],
                        "opts": ["(A) 900    (B) 1260    (C) 360    (D) 720"],
                    },
                    {
                        "head": "Q.14 (SCQ +4/-1) Quadratic Equations",
                        "lines": ["If alpha and beta are roots of x^2 - 5x + 6 = 0, then alpha^3 + beta^3 equals:"],
                        "opts": ["(A) 19    (B) 27    (C) 31    (D) 35"],
                    },
                    {
                        "head": "Q.15 (Numerical +4/0) Sequences & Series",
                        "lines": ["Find the sum to infinity of the geometric progression: 12 + 4 + 4/3 + 4/9 + ..."],
                    },
                ]
            },
        ],
    )

    t2_questions = [
        Question(
            id=f"{t2_id}-q1", number=1, subject="Physics", topic="Electrostatics & Capacitors", qtype="SCQ",
            text=r"Find the equivalent capacitance between terminals $A$ and $B$ in the network shown.",
            options={"A": r"$4\,\mu\text{F}$", "B": r"$6\,\mu\text{F}$", "C": r"$8\,\mu\text{F}$", "D": r"$13\,\mu\text{F}$"},
            source_page=1, positive_marks=4.0, negative_marks=1.0, correct_answer="B", answer_source="pdf",
            key_concept=r"Series: $\frac{C_1 C_2}{C_1 + C_2}$; Parallel: $C_a + C_b$",
            solution=r"Top branch ($6\,\mu\text{F}$ and $3\,\mu\text{F}$ in series): $C_{\text{top}} = \frac{6 \times 3}{6 + 3} = 2\,\mu\text{F}$. In parallel with $4\,\mu\text{F}$: $C_{AB} = 2 + 4 = 6\,\mu\text{F}$.",
        ),
        Question(
            id=f"{t2_id}-q2", number=2, subject="Physics", topic="Kinematics & Gravitation", qtype="SCQ",
            text=r"Escape velocity from Earth (radius $R$) is $11.2\text{ km/s}$. For a planet of radius $2R$ and the same mean density as Earth, the escape velocity will be:",
            options={"A": r"$5.6\text{ km/s}$", "B": r"$11.2\text{ km/s}$", "C": r"$22.4\text{ km/s}$", "D": r"$44.8\text{ km/s}$"},
            source_page=1, positive_marks=4.0, negative_marks=1.0, correct_answer="C", answer_source="pdf",
            key_concept=r"$v_e = R\sqrt{\frac{8\pi G\rho}{3}} \propto R$ at constant density",
            solution=r"Since $M = \frac{4}{3}\pi R^3 \rho$, $v_e = \sqrt{\frac{2GM}{R}} = R\sqrt{\frac{8\pi G\rho}{3}}$. Doubling $R$ at constant $\rho$ doubles $v_e$ to $22.4\text{ km/s}$.",
        ),
        Question(
            id=f"{t2_id}-q3", number=3, subject="Physics", topic="Modern Physics", qtype="SCQ",
            text=r"Threshold wavelength of a metal is $600\text{ nm}$. If light of wavelength $400\text{ nm}$ is incident on it (take $hc = 1200\text{ eV}\cdot\text{nm}$), the maximum kinetic energy of emitted photoelectrons is:",
            options={"A": r"$1.0\text{ eV}$", "B": r"$1.5\text{ eV}$", "C": r"$2.0\text{ eV}$", "D": r"$3.0\text{ eV}$"},
            source_page=1, positive_marks=4.0, negative_marks=1.0, correct_answer="A", answer_source="pdf",
            key_concept=r"$K_{\max} = \frac{hc}{\lambda} - \frac{hc}{\lambda_0}$",
            solution=r"$E = \frac{1200}{400} = 3.0\text{ eV}$ and $\phi = \frac{1200}{600} = 2.0\text{ eV}$. Thus $K_{\max} = 3.0 - 2.0 = 1.0\text{ eV}$.",
        ),
        Question(
            id=f"{t2_id}-q4", number=4, subject="Physics", topic="Magnetism & EMI", qtype="SCQ",
            text=r"A circular coil of $10$ turns and radius $\pi\text{ cm}$ carries a current of $2\text{ A}$. Find the magnetic field at the center of the coil ($\mu_0 = 4\pi \times 10^{-7}\text{ T}\cdot\text{m/A}$).",
            options={"A": r"$1\times 10^{-4}\text{ T}$", "B": r"$2\times 10^{-4}\text{ T}$", "C": r"$3\times 10^{-4}\text{ T}$", "D": r"$4\times 10^{-4}\text{ T}$"},
            source_page=1, positive_marks=4.0, negative_marks=1.0, correct_answer="D", answer_source="pdf",
            key_concept=r"$B = \frac{\mu_0 N I}{2R}$",
            solution=r"$$B = \frac{(4\pi \times 10^{-7})(10)(2)}{2(\pi \times 10^{-2})} = 4 \times 10^{-4}\text{ T}$$",
        ),
        Question(
            id=f"{t2_id}-q5", number=5, subject="Physics", topic="Thermodynamics & KTG", qtype="NUMERICAL",
            text=r"A Carnot engine operates between a source at $227^\circ\text{C}$ and a sink at $27^\circ\text{C}$. Find its percentage efficiency (in $\%$).",
            options={}, source_page=1, positive_marks=4.0, negative_marks=0.0, correct_answer=40, answer_source="pdf",
            key_concept=r"$\eta = 1 - \frac{T_L}{T_H}$ in Kelvin",
            solution=r"$T_H = 500\text{ K}$, $T_L = 300\text{ K}$. $\eta = 1 - \frac{300}{500} = 0.40 = 40\%$.",
        ),
        Question(
            id=f"{t2_id}-q6", number=6, subject="Chemistry", topic="Chemical & Ionic Equilibrium", qtype="SCQ",
            text=r"Calculate the $\text{pH}$ of a $10^{-3}\text{ M}$ aqueous $\text{Ba(OH)}_2$ solution assuming complete dissociation at $25^\circ\text{C}$ ($\log_{10} 2 = 0.30$).",
            options={"A": "11.00", "B": "11.15", "C": "11.30", "D": "12.30"},
            source_page=2, positive_marks=4.0, negative_marks=1.0, correct_answer="C", answer_source="pdf",
            key_concept=r"$[\text{OH}^-] = 2C,\; \text{pH} = 14 - \text{pOH}$",
            solution=r"$[\text{OH}^-] = 2 \times 10^{-3}\text{ M} \implies \text{pOH} = 3 - \log_{10} 2 = 2.70 \implies \text{pH} = 14 - 2.70 = 11.30$.",
        ),
        Question(
            id=f"{t2_id}-q7", number=7, subject="Chemistry", topic="Coordination & Inorganic", qtype="SCQ",
            text=r"Using Molecular Orbital Theory, the bond order of $\text{O}_2^+$ ion is:",
            options={"A": "2.0", "B": "2.5", "C": "1.5", "D": "3.0"},
            source_page=2, positive_marks=4.0, negative_marks=1.0, correct_answer="B", answer_source="pdf",
            key_concept=r"$\text{BO} = \frac{N_b - N_a}{2}$",
            solution=r"$\text{O}_2^+$ has $15$ electrons ($10$ bonding, $5$ antibonding): $\text{BO} = \frac{10 - 5}{2} = 2.5$.",
        ),
        Question(
            id=f"{t2_id}-q8", number=8, subject="Chemistry", topic="Organic Reaction Mechanisms", qtype="SCQ",
            text=r"Acetone reacts with excess $\text{CH}_3\text{MgBr}$ followed by acidic hydrolysis ($\text{H}_3\text{O}^+$) to yield:",
            options={"A": "2-Methylpropan-2-ol", "B": "Propan-2-ol", "C": "Butan-2-ol", "D": "2-Methylpropan-1-ol"},
            source_page=2, positive_marks=4.0, negative_marks=1.0, correct_answer="A", answer_source="pdf",
            key_concept="Ketone + Grignard reagent -> Tertiary alcohol",
            solution=r"Nucleophilic addition of $\text{CH}_3^-$ to $\text{CH}_3\text{COCH}_3$ followed by protonation gives $(\text{CH}_3)_3\text{COH}$, i.e., **2-Methylpropan-2-ol**.",
        ),
        Question(
            id=f"{t2_id}-q9", number=9, subject="Chemistry", topic="Coordination & Inorganic", qtype="SCQ",
            text=r"The spin-only magnetic moment of $[\text{Fe(H}_2\text{O)}_6]^{3+}$ (high spin) in Bohr Magnetons is:",
            options={"A": "3.87 BM", "B": "4.90 BM", "C": "5.48 BM", "D": "5.92 BM"},
            source_page=2, positive_marks=4.0, negative_marks=1.0, correct_answer="D", answer_source="pdf",
            key_concept=r"$\mu = \sqrt{n(n+2)}\text{ BM}$",
            solution=r"$\text{Fe}^{3+}$ is $3d^5$ high-spin with $n=5$ unpaired electrons: $\mu = \sqrt{5(7)} = \sqrt{35} \approx 5.92\text{ BM}$.",
        ),
        Question(
            id=f"{t2_id}-q10", number=10, subject="Chemistry", topic="Mole Concept & Solutions", qtype="NUMERICAL",
            text=r"An aqueous solution of $\text{NaOH}$ ($M = 40\text{ g/mol}$) is $20\%\text{ w/w}$ and has density $1.2\text{ g/mL}$. Calculate its molarity (in $\text{mol/L}$).",
            options={}, source_page=2, positive_marks=4.0, negative_marks=0.0, correct_answer=6, answer_source="pdf",
            key_concept=r"$M = \frac{10 \times (\%\text{ w/w}) \times d}{M_{\text{solute}}}$",
            solution=r"$$M = \frac{10 \times 20 \times 1.2}{40} = 6\text{ mol/L}$$",
        ),
        Question(
            id=f"{t2_id}-q11", number=11, subject="Mathematics", topic="Conic Sections", qtype="SCQ",
            text=r"The radius of the circle $x^2 + y^2 - 6x + 8y - 11 = 0$ is:",
            options={"A": "4", "B": "6", "C": "8", "D": "36"},
            source_page=3, positive_marks=4.0, negative_marks=1.0, correct_answer="B", answer_source="pdf",
            key_concept=r"$r = \sqrt{g^2 + f^2 - c}$",
            solution=r"Here $g=-3, f=4, c=-11 \implies r = \sqrt{9 + 16 + 11} = \sqrt{36} = 6$.",
        ),
        Question(
            id=f"{t2_id}-q12", number=12, subject="Mathematics", topic="Definite Integration", qtype="SCQ",
            text=r"Evaluate $$I = \int_0^{\pi/2} \frac{\sin x}{\sin x + \cos x}\,dx$$",
            options={"A": r"$\frac{\pi}{2}$", "B": r"$\frac{\pi}{3}$", "C": r"$\frac{\pi}{4}$", "D": r"$\frac{\pi}{6}$"},
            source_page=3, positive_marks=4.0, negative_marks=1.0, correct_answer="C", answer_source="pdf",
            key_concept=r"$\int_0^a f(x)\,dx = \int_0^a f(a-x)\,dx$",
            solution=r"Applying King's property $x \mapsto \frac{\pi}{2}-x$: $2I = \int_0^{\pi/2} 1\,dx = \frac{\pi}{2} \implies I = \frac{\pi}{4}$.",
        ),
        Question(
            id=f"{t2_id}-q13", number=13, subject="Mathematics", topic="Probability & Combinatorics", qtype="SCQ",
            text=r"How many permutations of the letters of the word `ARRANGE` have the two `R`'s **not** adjacent?",
            options={"A": "900", "B": "1260", "C": "360", "D": "720"},
            source_page=3, positive_marks=4.0, negative_marks=1.0, correct_answer="A", answer_source="pdf",
            key_concept=r"Total arrangements $-$ Adjacent arrangements",
            solution=r"Total $= \frac{7!}{2!2!} = 1260$. Treating `RR` as one block: $\frac{6!}{2!} = 360$. Required $= 1260 - 360 = 900$.",
        ),
        Question(
            id=f"{t2_id}-q14", number=14, subject="Mathematics", topic="Complex Numbers & Quadratic", qtype="SCQ",
            text=r"If $\alpha$ and $\beta$ are the roots of $x^2 - 5x + 6 = 0$, then $\alpha^3 + \beta^3$ equals:",
            options={"A": "19", "B": "27", "C": "31", "D": "35"},
            source_page=3, positive_marks=4.0, negative_marks=1.0, correct_answer="D", answer_source="pdf",
            key_concept=r"$\alpha^3 + \beta^3 = (\alpha+\beta)^3 - 3\alpha\beta(\alpha+\beta)$",
            solution=r"$\alpha+\beta = 5,\; \alpha\beta = 6 \implies \alpha^3 + \beta^3 = 5^3 - 3(6)(5) = 125 - 90 = 35$ (roots are $2, 3$: $2^3 + 3^3 = 35$).",
        ),
        Question(
            id=f"{t2_id}-q15", number=15, subject="Mathematics", topic="Sequences & Binomial Theorem", qtype="NUMERICAL",
            text=r"Find the sum to infinity of the geometric progression: $12 + 4 + \frac{4}{3} + \frac{4}{9} + \cdots$",
            options={}, source_page=3, positive_marks=4.0, negative_marks=0.0, correct_answer=18, answer_source="pdf",
            key_concept=r"$S_\infty = \frac{a}{1 - r}$ for $|r| < 1$",
            solution=r"First term $a = 12$, common ratio $r = \frac{1}{3}$. $S_\infty = \frac{12}{1 - 1/3} = 18$.",
        ),
    ]
    _attach_real_diagrams(t2_pdf, t2_id, t2_questions, {1: 1})

    save_test(
        TestPaper(
            id=t2_id,
            title="JEE (Main) 2025 NTA — Shift 1 Practice Paper",
            description="Standard NTA JEE Main format across Physics, Chemistry & Mathematics with +4/-1 SCQ, +4/0 Numerical keypad questions, and capacitor schematic.",
            exam_type="JEE_MAIN",
            duration_minutes=60,
            time_source="pdf",
            marking_source="pdf",
            answer_key_source="pdf",
            pdf_filename=t2_pdf.name,
            pdf_url=f"/api/tests/{t2_id}/pdf",
            page_count=3,
            subjects=["Physics", "Chemistry", "Mathematics"],
            difficulty="Moderate",
            source_tag="Featured",
            published=True,
            attempts_count=24,
            avg_score_pct=71.2,
            created_at=(now - timedelta(hours=12)).isoformat(),
            questions=t2_questions,
        )
    )

    # ------------------------------------------------------------------
    # 3. Class 11 Mechanics & Calculus Coaching Worksheet (DPP) (6 Qs)
    # ------------------------------------------------------------------
    t3_id = "class11-mechanics-calculus-dpp"
    t3_pdf = STORAGE_DIR / "pdfs" / f"{t3_id}.pdf"
    _build_pdf_file(
        t3_pdf,
        "Class 11 Mechanics & Calculus Coaching DPP",
        "Default Time: 21 Mins  |  SCQ +4/-1, Numerical +4/0",
        [
            {
                "items": [
                    {
                        "section": "PHYSICS — MECHANICS",
                        "head": "Q.1 (SCQ +4/-1) Projectile Motion",
                        "lines": [
                            "A projectile is launched at 20 m/s at 60 deg above horizontal (g = 10 m/s^2). Its speed at",
                            "the highest point of its trajectory is:",
                        ],
                        "opts": ["(A) 0 m/s    (B) 10 m/s    (C) 10*sqrt(3) m/s    (D) 20 m/s"],
                    },
                    {
                        "head": "Q.2 (SCQ +4/-1) Pulley & Wedge System",
                        "lines": ["For the smooth 30 deg incline pulley system shown (m1=4kg, m2=3kg, g=10 m/s^2), find acceleration a."],
                        "draw_fn": _draw_pulley_incline,
                        "opts": ["(A) 10/7 m/s^2    (B) 20/7 m/s^2    (C) 5 m/s^2    (D) 2 m/s^2"],
                    },
                    {
                        "head": "Q.3 (Numerical +4/0) Work-Energy Theorem",
                        "lines": ["A 2 kg block starts from rest and is pushed by F = 12 N over 3 m on a smooth floor. Find KE (in J)."],
                    },
                    {
                        "section": "MATHEMATICS — CALCULUS",
                        "head": "Q.4 (SCQ +4/-1) Limits",
                        "lines": ["Evaluate lim_{x -> 0} (sin(5x)) / (tan(2x))."],
                        "opts": ["(A) 2/5    (B) 5/2    (C) 1    (D) 0"],
                    },
                    {
                        "head": "Q.5 (SCQ +4/-1) Area Under Curve",
                        "lines": ["Find the area bounded between y = x^2 and y = 2x."],
                        "draw_fn": _draw_parabola_area,
                        "opts": ["(A) 4/3    (B) 2/3    (C) 8/3    (D) 1"],
                    },
                    {
                        "head": "Q.6 (Numerical +4/0) Differentiation",
                        "lines": ["If f(x) = x^3 - 6x^2 + 9x + 5, find f'(2)."],
                    },
                ]
            }
        ],
    )

    t3_questions = [
        Question(
            id=f"{t3_id}-q1", number=1, subject="Physics", topic="Kinematics & Gravitation", qtype="SCQ",
            text=r"A projectile is launched at $20\text{ m/s}$ at $60^\circ$ above horizontal ($g = 10\text{ m/s}^2$). Its speed at the highest point of its trajectory is:",
            options={"A": r"$0\text{ m/s}$", "B": r"$10\text{ m/s}$", "C": r"$10\sqrt{3}\text{ m/s}$", "D": r"$20\text{ m/s}$"},
            source_page=1, positive_marks=4.0, negative_marks=1.0, correct_answer="B", answer_source="pdf",
            key_concept=r"$v_{\text{top}} = u\cos\theta$",
            solution=r"At the highest point, vertical velocity is $0$ and horizontal velocity remains $u\cos 60^\circ = 20 \times \frac{1}{2} = 10\text{ m/s}$.",
        ),
        Question(
            id=f"{t3_id}-q2", number=2, subject="Physics", topic="Laws of Motion & Friction", qtype="SCQ",
            text=r"For the smooth $30^\circ$ incline pulley system shown ($m_1 = 4\text{ kg}$, $m_2 = 3\text{ kg}$, $g = 10\text{ m/s}^2$), find the magnitude of acceleration $a$.",
            options={"A": r"$\frac{10}{7}\text{ m/s}^2$", "B": r"$\frac{20}{7}\text{ m/s}^2$", "C": r"$5\text{ m/s}^2$", "D": r"$2\text{ m/s}^2$"},
            source_page=1, positive_marks=4.0, negative_marks=1.0, correct_answer="A", answer_source="pdf",
            key_concept=r"$a = \frac{F_{\text{net}}}{m_1 + m_2}$",
            solution=r"$$a = \frac{30 - 40\sin 30^\circ}{4 + 3} = \frac{30 - 20}{7} = \frac{10}{7}\text{ m/s}^2$$",
        ),
        Question(
            id=f"{t3_id}-q3", number=3, subject="Physics", topic="Work, Energy & Power", qtype="NUMERICAL",
            text=r"A $2\text{ kg}$ block starts from rest and is pushed by a constant horizontal force $F = 12\text{ N}$ over $3\text{ m}$ on a smooth floor. Find its kinetic energy (in $\text{J}$).",
            options={}, source_page=1, positive_marks=4.0, negative_marks=0.0, correct_answer=36, answer_source="pdf",
            key_concept=r"$W_{\text{net}} = \Delta K$",
            solution=r"$K_f = F \cdot d = 12 \times 3 = 36\text{ J}$.",
        ),
        Question(
            id=f"{t3_id}-q4", number=4, subject="Mathematics", topic="Limits, Continuity & Differentiation", qtype="SCQ",
            text=r"Evaluate $$\lim_{x \to 0} \frac{\sin(5x)}{\tan(2x)}$$",
            options={"A": r"$\frac{2}{5}$", "B": r"$\frac{5}{2}$", "C": "$1$", "D": "$0$"},
            source_page=1, positive_marks=4.0, negative_marks=1.0, correct_answer="B", answer_source="pdf",
            key_concept=r"$\lim_{u \to 0}\frac{\sin u}{u} = \lim_{u \to 0}\frac{\tan u}{u} = 1$",
            solution=r"$$\lim_{x \to 0} \frac{\sin(5x)}{5x} \cdot \frac{2x}{\tan(2x)} \cdot \frac{5}{2} = \frac{5}{2}$$",
        ),
        Question(
            id=f"{t3_id}-q5", number=5, subject="Mathematics", topic="Definite Integration", qtype="SCQ",
            text=r"Find the area bounded between the parabola $y = x^2$ and the line $y = 2x$.",
            options={"A": r"$\frac{4}{3}$", "B": r"$\frac{2}{3}$", "C": r"$\frac{8}{3}$", "D": "$1$"},
            source_page=1, positive_marks=4.0, negative_marks=1.0, correct_answer="A", answer_source="pdf",
            key_concept=r"$\int_0^2 (2x - x^2)\,dx$",
            solution=r"$$\int_0^2 (2x - x^2)\,dx = \left[x^2 - \frac{x^3}{3}\right]_0^2 = 4 - \frac{8}{3} = \frac{4}{3}$$",
        ),
        Question(
            id=f"{t3_id}-q6", number=6, subject="Mathematics", topic="Limits, Continuity & Differentiation", qtype="NUMERICAL",
            text=r"If $f(x) = x^3 - 6x^2 + 9x + 5$, find $f'(2)$.",
            options={}, source_page=1, positive_marks=4.0, negative_marks=0.0, correct_answer=-3, answer_source="pdf",
            key_concept=r"Power rule differentiation",
            solution=r"$f'(x) = 3x^2 - 12x + 9 \implies f'(2) = 3(4) - 24 + 9 = -3$.",
        ),
    ]
    _attach_real_diagrams(t3_pdf, t3_id, t3_questions, {2: 1, 5: 1})

    save_test(
        TestPaper(
            id=t3_id,
            title="Class 11 Mechanics & Calculus Coaching DPP",
            description="Targeted Class 11 worksheet covering Projectile Motion, Inclined Plane Pulleys, Work-Energy, Limits, Differentiation, and Area Under Curves.",
            exam_type="JEE_MAIN",
            duration_minutes=21,
            time_source="default_3.5_min_per_q",
            marking_source="default_jee",
            answer_key_source="pdf",
            pdf_filename=t3_pdf.name,
            pdf_url=f"/api/tests/{t3_id}/pdf",
            page_count=1,
            subjects=["Physics", "Mathematics"],
            difficulty="Easy",
            source_tag="Featured",
            published=True,
            attempts_count=15,
            avg_score_pct=78.4,
            created_at=(now - timedelta(days=1)).isoformat(),
            questions=t3_questions,
        )
    )

    # ------------------------------------------------------------------
    # 4. Organic Chemistry & Electromagnetism Sprint Test (6 Questions)
    # ------------------------------------------------------------------
    t4_id = "organic-em-sprint-test"
    t4_pdf = STORAGE_DIR / "pdfs" / f"{t4_id}.pdf"
    _build_pdf_file(
        t4_pdf,
        "Organic Chemistry & Electromagnetism Sprint Test",
        "Time: 25 Minutes  |  JEE Advanced Pattern",
        [
            {
                "items": [
                    {
                        "section": "CHEMISTRY — ORGANIC",
                        "head": "Q.1 (SCQ +3/-1) Electrophilic Aromatic Substitution",
                        "lines": ["Anisole reacts with Br2/FeBr3. Identify the major regioisomer formed."],
                        "draw_fn": _draw_benzene_reaction,
                        "opts": ["(A) ortho-Bromoanisole   (B) meta-Bromoanisole   (C) para-Bromoanisole   (D) Phenol"],
                    },
                    {
                        "head": "Q.2 (SCQ +3/-1) Aldol Condensation",
                        "lines": [
                            "Which of the following aldehydes does NOT undergo self-aldol condensation in dilute NaOH?",
                        ],
                        "opts": ["(A) Acetaldehyde   (B) Propanal   (C) Benzaldehyde   (D) Phenylacetaldehyde"],
                    },
                    {
                        "head": "Q.3 (Numerical +4/0) Isomerism",
                        "lines": ["How many structural isomers of molecular formula C4H10O are alcohols?"],
                    },
                    {
                        "section": "PHYSICS — ELECTROMAGNETISM",
                        "head": "Q.4 (SCQ +3/-1) DC Circuits",
                        "lines": ["In the 16 V circuit with R1=6 ohm and R2=R3=4 ohm, what is the current through R2?"],
                        "draw_fn": _draw_circuit,
                        "opts": ["(A) 0.5 A    (B) 1.0 A    (C) 1.5 A    (D) 2.0 A"],
                    },
                    {
                        "head": "Q.5 (SCQ +3/-1) Capacitor Combination",
                        "lines": ["Find the equivalent capacitance between A and B in the given capacitor network."],
                        "draw_fn": _draw_capacitor_network,
                        "opts": ["(A) 2 uF    (B) 4 uF    (C) 6 uF    (D) 13 uF"],
                    },
                    {
                        "head": "Q.6 (Numerical +4/0) Electromagnetic Induction",
                        "lines": ["Magnetic flux through a 5-turn coil changes from 0.8 Wb to 0.2 Wb in 0.1 s. Find induced EMF (V)."],
                    },
                ]
            }
        ],
    )

    t4_questions = [
        Question(
            id=f"{t4_id}-q1", number=1, subject="Chemistry", topic="Aromatic Compounds", qtype="SCQ",
            text=r"Anisole reacts with $\text{Br}_2/\text{FeBr}_3$. Identify the major regioisomer formed.",
            options={"A": "ortho-Bromoanisole", "B": "meta-Bromoanisole", "C": "para-Bromoanisole", "D": "Phenol"},
            source_page=1, positive_marks=3.0, negative_marks=1.0, correct_answer="C", answer_source="pdf",
            key_concept=r"Steric & $+M$ directing effects in anisole",
            solution=r"The $-\text{OCH}_3$ group activates ortho/para positions; para-substitution suffers minimal steric hindrance, yielding **para-Bromoanisole** as major product.",
        ),
        Question(
            id=f"{t4_id}-q2", number=2, subject="Chemistry", topic="Carbonyls & Biomolecules", qtype="SCQ",
            text=r"Which of the following aldehydes does **NOT** undergo self-aldol condensation in dilute $\text{NaOH}$?",
            options={"A": "Acetaldehyde", "B": "Propanal", "C": "Benzaldehyde", "D": "Phenylacetaldehyde"},
            source_page=1, positive_marks=3.0, negative_marks=1.0, correct_answer="C", answer_source="pdf",
            key_concept=r"Aldol requires at least one $\alpha$-hydrogen",
            solution=r"Benzaldehyde ($\text{C}_6\text{H}_5\text{CHO}$) has no $\alpha$-hydrogen on the carbon adjacent to $-\text{CHO}$, so it undergoes Cannizzaro reaction instead of self-aldol.",
        ),
        Question(
            id=f"{t4_id}-q3", number=3, subject="Chemistry", topic="Organic Reaction Mechanisms", qtype="NUMERICAL",
            text=r"How many structural isomers of molecular formula $\text{C}_4\text{H}_{10}\text{O}$ are alcohols?",
            options={}, source_page=1, positive_marks=4.0, negative_marks=0.0, correct_answer=4, answer_source="pdf",
            key_concept="Butanol constitutional isomers",
            solution=r"There are $4$ alcoholic structural isomers: Butan-1-ol, Butan-2-ol, 2-Methylpropan-1-ol, and 2-Methylpropan-2-ol.",
        ),
        Question(
            id=f"{t4_id}-q4", number=4, subject="Physics", topic="Current Electricity", qtype="SCQ",
            text=r"In the $16\text{ V}$ circuit with $R_1 = 6\,\Omega$ and $R_2 = R_3 = 4\,\Omega$, what is the current through $R_2$?",
            options={"A": r"$0.5\text{ A}$", "B": r"$1.0\text{ A}$", "C": r"$1.5\text{ A}$", "D": r"$2.0\text{ A}$"},
            source_page=1, positive_marks=3.0, negative_marks=1.0, correct_answer="B", answer_source="pdf",
            key_concept="Current division in equal parallel resistors",
            solution=r"Total $R_{eq} = 6 + (4 \parallel 4) = 8\,\Omega \implies I_{\text{total}} = 2\text{ A}$. Since $R_2 = R_3 = 4\,\Omega$, current splits equally: $I_{R_2} = 1.0\text{ A}$.",
        ),
        Question(
            id=f"{t4_id}-q5", number=5, subject="Physics", topic="Electrostatics & Capacitors", qtype="SCQ",
            text=r"Find the equivalent capacitance between terminals $A$ and $B$ in the given capacitor network.",
            options={"A": r"$2\,\mu\text{F}$", "B": r"$4\,\mu\text{F}$", "C": r"$6\,\mu\text{F}$", "D": r"$13\,\mu\text{F}$"},
            source_page=1, positive_marks=3.0, negative_marks=1.0, correct_answer="C", answer_source="pdf",
            key_concept=r"$C_{\text{series}} = \frac{C_1 C_2}{C_1 + C_2},\; C_{\text{parallel}} = C_a + C_b$",
            solution=r"Series $6\,\mu\text{F}$ and $3\,\mu\text{F}$ give $2\,\mu\text{F}$; parallel with $4\,\mu\text{F}$ yields $2 + 4 = 6\,\mu\text{F}$.",
        ),
        Question(
            id=f"{t4_id}-q6", number=6, subject="Physics", topic="Magnetism & EMI", qtype="NUMERICAL",
            text=r"Magnetic flux through each turn of a $5$-turn coil changes uniformly from $0.8\text{ Wb}$ to $0.2\text{ Wb}$ in $0.1\text{ s}$. Find the magnitude of induced EMF (in $\text{V}$).",
            options={}, source_page=1, positive_marks=4.0, negative_marks=0.0, correct_answer=30, answer_source="pdf",
            key_concept=r"$|\varepsilon| = N\left|\frac{\Delta\Phi}{\Delta t}\right|$",
            solution=r"$$|\varepsilon| = 5 \times \frac{0.8 - 0.2}{0.1} = 5 \times 6 = 30\text{ V}$$",
        ),
    ]
    _attach_real_diagrams(t4_pdf, t4_id, t4_questions, {1: 1, 4: 1, 5: 1})

    save_test(
        TestPaper(
            id=t4_id,
            title="Organic Chemistry & Electromagnetism Sprint Test",
            description="High-yield JEE sprint covering Aromatic Substitution, Aldol/Isomerism, DC Circuits, Capacitor Networks, and Faraday EMI.",
            exam_type="JEE_ADVANCED",
            duration_minutes=25,
            time_source="pdf",
            marking_source="pdf",
            answer_key_source="pdf",
            pdf_filename=t4_pdf.name,
            pdf_url=f"/api/tests/{t4_id}/pdf",
            page_count=1,
            subjects=["Chemistry", "Physics"],
            difficulty="Moderate",
            source_tag="Featured",
            published=True,
            attempts_count=11,
            avg_score_pct=68.9,
            created_at=(now - timedelta(days=2)).isoformat(),
            questions=t4_questions,
        )
    )
