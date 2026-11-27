"""Generate synthetic JEE PDFs for QA testing."""
from __future__ import annotations

import math
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)


def _draw_wrapped_text(c: canvas.Canvas, x: float, y: float, text: str, max_w: float, font="Helvetica", size=9.5, leading=12.5) -> float:
    c.setFont(font, size)
    words = text.split()
    line = ""
    for w in words:
        cand = f"{line} {w}".strip()
        if c.stringWidth(cand, font, size) <= max_w:
            line = cand
        else:
            c.drawString(x, y, line)
            y -= leading
            line = w
    if line:
        c.drawString(x, y, line)
        y -= leading
    return y


def _draw_pulley_diagram(c: canvas.Canvas, x: float, y_top: float) -> float:
    """Draw a crisp vector pulley system in [x, x+170] x [y_top-105, y_top]. Returns y_bottom."""
    cx = x + 85
    c.saveState()
    c.setStrokeColor(colors.black)
    c.setLineWidth(1.5)
    # Ceiling support
    c.line(cx - 45, y_top - 6, cx + 45, y_top - 6)
    for hx in range(int(cx - 42), int(cx + 45), 9):
        c.line(hx, y_top - 6, hx + 5, y_top)
    # Axle & pulley wheel
    py = y_top - 28
    c.line(cx, y_top - 6, cx, py)
    c.setFillColor(colors.lightgrey)
    c.circle(cx, py, 16, stroke=1, fill=1)
    c.setFillColor(colors.black)
    c.circle(cx, py, 2.5, stroke=1, fill=1)
    # Strings
    lx, rx = cx - 16, cx + 16
    c.line(lx, py, lx, y_top - 72)
    c.line(rx, py, rx, y_top - 84)
    # Mass m1 (left)
    c.setFillColor(colors.whitesmoke)
    c.rect(lx - 14, y_top - 92, 28, 20, stroke=1, fill=1)
    # Mass m2 (right)
    c.rect(rx - 15, y_top - 106, 30, 22, stroke=1, fill=1)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 8)
    c.drawCentredString(lx, y_top - 85, "m1=2kg")
    c.drawCentredString(rx, y_top - 98, "m2=3kg")
    # Gravity arrow
    c.line(rx + 28, y_top - 45, rx + 28, y_top - 72)
    c.line(rx + 25, y_top - 67, rx + 28, y_top - 72)
    c.line(rx + 31, y_top - 67, rx + 28, y_top - 72)
    c.drawString(rx + 32, y_top - 60, "g")
    c.restoreState()
    return y_top - 124


def _draw_circuit_diagram(c: canvas.Canvas, x: float, y_top: float) -> float:
    """Draw a closed DC circuit with battery and two resistors. Returns y_bottom."""
    c.saveState()
    c.setStrokeColor(colors.black)
    c.setLineWidth(1.4)
    x0, x1 = x + 20, x + 190
    y0, y1 = y_top - 85, y_top - 18

    # Top wire with zigzag R1
    c.line(x0, y1, x0 + 45, y1)
    zx = x0 + 45
    pts = [(zx, y1), (zx + 6, y1 + 6), (zx + 14, y1 - 6), (zx + 22, y1 + 6), (zx + 30, y1 - 6), (zx + 38, y1 + 6), (zx + 44, y1)]
    for i in range(len(pts) - 1):
        c.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])
    c.line(zx + 44, y1, x1, y1)

    # Right wire with zigzag R2
    c.line(x1, y1, x1, y1 - 18)
    zy = y1 - 18
    vpts = [(x1, zy), (x1 + 6, zy - 5), (x1 - 6, zy - 11), (x1 + 6, zy - 17), (x1 - 6, zy - 23), (x1 + 6, zy - 29), (x1, zy - 34)]
    for i in range(len(vpts) - 1):
        c.line(vpts[i][0], vpts[i][1], vpts[i + 1][0], vpts[i + 1][1])
    c.line(x1, zy - 34, x1, y0)

    # Bottom wire
    c.line(x0, y0, x1, y0)

    # Left wire with battery
    mid_y = (y0 + y1) / 2
    c.line(x0, y0, x0, mid_y - 6)
    c.line(x0, mid_y + 6, x0, y1)
    c.setLineWidth(2.0)
    c.line(x0 - 11, mid_y + 6, x0 + 11, mid_y + 6)  # long + plate
    c.line(x0 - 6, mid_y - 6, x0 + 6, mid_y - 6)    # short - plate
    c.setLineWidth(1.2)

    # Current arrow on bottom wire
    c.line(x0 + 65, y0, x0 + 100, y0)
    c.line(x0 + 70, y0 + 3, x0 + 65, y0)
    c.line(x0 + 70, y0 - 3, x0 + 65, y0)

    c.setFont("Helvetica-Bold", 8)
    c.drawString(x0 + 50, y1 + 9, "R1 = 4 ohm")
    c.drawString(x1 + 9, mid_y - 3, "R2 = 2 ohm")
    c.drawString(x0 - 16, mid_y - 18, "12V")
    c.drawString(x0 + 80, y0 - 11, "I")
    c.restoreState()
    return y0 - 26


def _draw_benzene_reaction(c: canvas.Canvas, x: float, y_top: float) -> float:
    """Draw benzene nitration reaction with vector hexagons and arrow."""
    c.saveState()
    c.setStrokeColor(colors.black)
    c.setLineWidth(1.3)

    def draw_benzene(cx: float, cy: float, r: float = 20.0):
        verts = []
        for k in range(6):
            ang = math.radians(60 * k + 30)
            verts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
        for k in range(6):
            p1, p2 = verts[k], verts[(k + 1) % 6]
            c.line(p1[0], p1[1], p2[0], p2[1])
        c.circle(cx, cy, r * 0.56, stroke=1, fill=0)

    cy = y_top - 36
    draw_benzene(x + 38, cy, 20.0)
    # Reaction arrow
    ax0, ax1 = x + 70, x + 135
    c.line(ax0, cy, ax1, cy)
    c.line(ax1 - 6, cy + 4, ax1, cy)
    c.line(ax1 - 6, cy - 4, ax1, cy)
    c.setFont("Helvetica-Bold", 7.5)
    c.drawCentredString((ax0 + ax1) / 2, cy + 7, "HNO3 / H2SO4")
    c.drawCentredString((ax0 + ax1) / 2, cy - 11, "330 K")

    # Product nitrobenzene
    px = x + 168
    draw_benzene(px, cy, 20.0)
    c.line(px + 17.3, cy + 10, px + 30, cy + 17)
    c.drawString(px + 32, cy + 15, "NO2")
    c.restoreState()
    return y_top - 72


def _draw_calculus_graph(c: canvas.Canvas, x: float, y_top: float) -> float:
    """Draw y = x^2 curve with shaded area from x=0 to x=2."""
    c.saveState()
    c.setStrokeColor(colors.black)
    c.setLineWidth(1.2)
    ox, oy = x + 28, y_top - 88
    # Axes
    c.line(ox - 10, oy, ox + 130, oy)  # x-axis
    c.line(ox, oy - 10, ox, oy + 72)   # y-axis
    # Arrowheads
    c.line(ox + 125, oy + 3, ox + 130, oy)
    c.line(ox + 125, oy - 3, ox + 130, oy)
    c.line(ox - 3, oy + 67, ox, oy + 72)
    c.line(ox + 3, oy + 67, ox, oy + 72)

    # Curve y = x^2 scaled: x in [0, 2.2] -> 45 px per unit; y in [0, 4.8] -> 14 px per unit
    pts = []
    for i in range(23):
        xv = i * 0.1
        yv = xv * xv
        pts.append((ox + xv * 45, oy + yv * 14))
    c.setLineWidth(1.6)
    for i in range(len(pts) - 1):
        c.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])

    # Vertical boundary at x = 2 and hatch lines
    x2 = ox + 2 * 45
    y2 = oy + 4 * 14
    c.setLineWidth(1.1)
    c.line(x2, oy, x2, y2)
    c.setLineWidth(0.7)
    for step in range(4, 90, 7):
        xv = step / 45.0
        yh = oy + (xv * xv) * 14
        c.line(ox + step, oy, ox + step, yh)

    c.setFont("Helvetica-Bold", 8)
    c.drawString(ox + 132, oy - 3, "x")
    c.drawString(ox - 8, oy + 72, "y")
    c.drawString(x2 - 4, oy - 11, "2")
    c.drawString(ox - 4, oy - 11, "0")
    c.drawString(ox + 68, oy + 58, "y = x^2")
    c.restoreState()
    return y_top - 120


def build_synthetic_2col() -> Path:
    out = ARTIFACTS_DIR / "synthetic_2col_worksheet.pdf"
    w, h = A4
    c = canvas.Canvas(str(out), pagesize=A4)

    # Header (no time, no marking scheme!)
    c.setFont("Helvetica-Bold", 13)
    c.drawCentredString(w / 2, h - 42, "KOTA COACHING DAILY PRACTICE WORKSHEET - SET A")
    c.setFont("Helvetica", 9)
    c.drawCentredString(w / 2, h - 56, "Physics, Chemistry & Mathematics | Practice Sheet")
    c.line(28, h - 64, w - 28, h - 64)
    # Column divider
    c.line(w / 2, h - 72, w / 2, 36)

    # LEFT COLUMN
    lx = 32
    lw = w / 2 - 46
    y = h - 84

    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(lx, y, "SECTION: PHYSICS")
    y -= 18

    # Q1
    y = _draw_wrapped_text(c, lx, y, "Q.1 Two blocks of masses m1 = 2 kg and m2 = 3 kg are connected over a smooth massless pulley as shown. Find the acceleration of the system.", lw, font="Helvetica", size=9.2)
    y = _draw_pulley_diagram(c, lx + 15, y)
    y = _draw_wrapped_text(c, lx, y, "(A) g/5   (B) g/2   (C) 2g/5   (D) g", lw, size=9.0)
    y -= 14

    # Q2
    y = _draw_wrapped_text(c, lx, y, "Q.2 In the DC resistor circuit shown below, a 12 V battery is connected to resistors R1 = 4 ohm and R2 = 2 ohm in series. Find the current I.", lw, size=9.2)
    y = _draw_circuit_diagram(c, lx + 8, y)
    y = _draw_wrapped_text(c, lx, y, "(A) 2 A   (B) 3 A   (C) 4 A   (D) 6 A", lw, size=9.0)
    y -= 16

    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(lx, y, "SECTION: CHEMISTRY")
    y -= 18

    # Q3
    y = _draw_wrapped_text(c, lx, y, "Q.3 Identify the major aromatic organic product formed when benzene undergoes electrophilic substitution in the reaction shown:", lw, size=9.2)
    y = _draw_benzene_reaction(c, lx + 4, y)
    y = _draw_wrapped_text(c, lx, y, "(A) Nitrobenzene   (B) Aniline   (C) Phenol   (D) Benzoic acid", lw, size=9.0)

    # RIGHT COLUMN
    rx = w / 2 + 16
    rw = w / 2 - 46
    y = h - 84

    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(rx, y, "SECTION: MATHEMATICS")
    y -= 18

    # Q4
    y = _draw_wrapped_text(c, rx, y, "Q.4 The shaded region bounded by the curve y = x^2, the x-axis, and x = 2 is shown below. Evaluate \\int_{0}^{2} x^2 dx.", lw, size=9.2)
    y = _draw_calculus_graph(c, rx + 10, y)
    y = _draw_wrapped_text(c, rx, y, "(A) 4/3   (B) 8/3   (C) 4   (D) 2", lw, size=9.0)
    y -= 16

    # Q5
    y = _draw_wrapped_text(c, rx, y, "Q.5 For the quadratic equation x^2 - 5x + 6 = 0, determine the sum of roots.", lw, size=9.2)
    y = _draw_wrapped_text(c, rx, y, "(A) 5   (B) -5   (C) 6   (D) -6", lw, size=9.0)
    y -= 16

    # Q6 (Numerical)
    y = _draw_wrapped_text(c, rx, y, "Q.6 A 12 V battery is connected across a single 4 ohm resistor (V = IR). Calculate the steady current in amperes.", lw, size=9.2)

    c.save()
    return out


def build_answer_key_pdf() -> Path:
    out = ARTIFACTS_DIR / "synthetic_answer_key.pdf"
    w, h = A4
    c = canvas.Canvas(str(out), pagesize=A4)
    c.setFont("Helvetica-Bold", 14)
    c.drawCentredString(w / 2, h - 55, "OFFICIAL ANSWER KEY - SET A")
    c.setFont("Helvetica", 11)
    y = h - 100
    rows = [
        "1. (A)",
        "2. (A)",
        "3. (A)",
        "4. (B)",
        "5. (A)",
        "6. 3",
    ]
    for r in rows:
        c.drawString(72, y, r)
        y -= 24
    c.save()
    return out


def build_synthetic_1col_explicit() -> Path:
    out = ARTIFACTS_DIR / "synthetic_1col_explicit.pdf"
    w, h = A4
    c = canvas.Canvas(str(out), pagesize=A4)

    c.setFont("Helvetica-Bold", 14)
    c.drawCentredString(w / 2, h - 48, "JEE MAIN FULL PATTERN TEST - EXPLICIT METADATA")
    c.setFont("Helvetica-Bold", 10.5)
    c.drawCentredString(w / 2, h - 66, "Time: 90 Minutes | Marking Scheme: +4, -1")
    c.line(40, h - 76, w - 40, h - 76)

    y = h - 98
    x = 46
    mw = w - 92

    c.setFont("Helvetica-Bold", 11)
    c.drawString(x, y, "PHYSICS")
    y -= 18
    y = _draw_wrapped_text(c, x, y, "1. A particle starts from rest with uniform acceleration 2 m/s^2. Find its velocity after 5 seconds.", mw, size=10)
    y = _draw_wrapped_text(c, x, y, "(A) 5 m/s   (B) 10 m/s   (C) 15 m/s   (D) 20 m/s", mw, size=10)
    y -= 14

    c.setFont("Helvetica-Bold", 11)
    c.drawString(x, y, "CHEMISTRY")
    y -= 18
    y = _draw_wrapped_text(c, x, y, "2. Which reagent converts benzene into nitrobenzene via nitration?", mw, size=10)
    y = _draw_wrapped_text(c, x, y, "(A) KMnO4   (B) NaBH4   (C) Conc. HNO3 + Conc. H2SO4   (D) Br2 / FeBr3", mw, size=10)
    y -= 14

    c.setFont("Helvetica-Bold", 11)
    c.drawString(x, y, "MATHEMATICS")
    y -= 18
    y = _draw_wrapped_text(c, x, y, "3. Evaluate the integral \\int_{0}^{3} x^2 dx.", mw, size=10)
    y = _draw_wrapped_text(c, x, y, "(A) 3   (B) 6   (C) 8   (D) 9", mw, size=10)
    y -= 14

    y = _draw_wrapped_text(c, x, y, "4. Find the determinant of a 2x2 diagonal matrix with diagonal entries 5 and 5.", mw, size=10)
    y -= 28

    c.line(40, y + 10, w - 40, y + 10)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(x, y - 6, "ANSWER KEY")
    y -= 24
    c.setFont("Helvetica", 10.5)
    c.drawString(x, y, "1. (B)   2. (C)   3. (D)   4. 25")

    c.save()
    return out


if __name__ == "__main__":
    p1 = build_synthetic_2col()
    p2 = build_answer_key_pdf()
    p3 = build_synthetic_1col_explicit()
    print("Generated:", p1, p2, p3)
