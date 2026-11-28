"""PyMuPDF raster + vector diagram extraction, question cropping, and PDF page rendering."""
from __future__ import annotations

import io
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pymupdf
from PIL import Image

from backend.database import STORAGE_DIR


@dataclass
class ExtractedDiagram:
    page_num: int  # 1-indexed
    rect: Tuple[float, float, float, float]  # x0, y0, x1, y1 in PDF points
    url: str
    width: int
    height: int
    kind: str  # "raster" | "vector"


def _rects_overlap_or_near(
    a: Tuple[float, float, float, float],
    b: Tuple[float, float, float, float],
    margin_x: float = 16.0,
    margin_y: float = 14.0,
) -> bool:
    return not (
        a[2] + margin_x < b[0]
        or b[2] + margin_x < a[0]
        or a[3] + margin_y < b[1]
        or b[3] + margin_y < a[1]
    )


def _merge_rects(
    a: Tuple[float, float, float, float],
    b: Tuple[float, float, float, float],
) -> Tuple[float, float, float, float]:
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def _rect_area(r: Tuple[float, float, float, float]) -> float:
    return max(0.0, r[2] - r[0]) * max(0.0, r[3] - r[1])


def _is_whitespace_or_flat(png_path: Path) -> bool:
    """Check if rendered crop has meaningful non-white visual content."""
    try:
        with Image.open(png_path) as im:
            rgb = im.convert("RGB")
            w, h = rgb.size
            if w < 20 or h < 20:
                return True
            step_x = max(1, w // 40)
            step_y = max(1, h // 40)
            non_white = 0
            total = 0
            px = rgb.load()
            for y in range(0, h, step_y):
                for x in range(0, w, step_x):
                    r, g, b = px[x, y]
                    total += 1
                    if r < 242 or g < 242 or b < 242:
                        non_white += 1
            return (non_white / max(1, total)) < 0.008
    except Exception:
        return False


_PROSE_OR_OPT_RE = re.compile(r"^\s*(?:Q\.?\s*\d+|\([A-D1-4]\)|[A-D]\s*[\.\)])", re.IGNORECASE)


def _expand_for_diagram_labels(
    page: pymupdf.Page,
    bbox: Tuple[float, float, float, float],
) -> Tuple[float, float, float, float]:
    """Expand a vector diagram bbox carefully to capture short diagram labels without clipping prose/options."""
    pw, ph = page.rect.width, page.rect.height
    x0, y0, x1, y1 = bbox
    pad_x = 5.0
    pad_y = 4.0
    ex = (max(4.0, x0 - pad_x), max(4.0, y0 - pad_y), min(pw - 4.0, x1 + pad_x), min(ph - 4.0, y1 + pad_y))
    try:
        words = page.get_text("words")  # (x0, y0, x1, y1, word, block_no, line_no, word_no)
        # Group by line so we can inspect full line length & avoid pulling in option lines
        lines_map = {}
        for w in words:
            key = (w[5], w[6])
            lines_map.setdefault(key, []).append(w)

        for _, wlist in lines_map.items():
            line_txt = " ".join(w[4] for w in wlist).strip()
            lx0 = min(w[0] for w in wlist)
            ly0 = min(w[1] for w in wlist)
            lx1 = max(w[2] for w in wlist)
            ly1 = max(w[3] for w in wlist)
            lw = lx1 - lx0
            lh = ly1 - ly0
            if not line_txt or _PROSE_OR_OPT_RE.match(line_txt):
                continue
            # Only absorb compact labels closely hugging or inside the diagram
            if len(line_txt) <= 18 and lw < 95 and lh < 20:
                if _rects_overlap_or_near(bbox, (lx0, ly0, lx1, ly1), margin_x=10.0, margin_y=8.0):
                    ex = _merge_rects(
                        ex,
                        (max(4.0, lx0 - 2.0), max(4.0, ly0 - 2.0), min(pw - 4.0, lx1 + 2.0), min(ph - 4.0, ly1 + 2.0)),
                    )
    except Exception:
        pass
    return ex


def _is_non_question_page(page: pymupdf.Page) -> bool:
    low = (page.get_text("text") or "").replace("\xa0", " ").lower()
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


def extract_page_diagrams(
    page: pymupdf.Page,
    test_id: str,
    page_num: int,
    dpi_scale: float = 2.5,
    repeated_xrefs: Optional[set[int]] = None,
    max_y: Optional[float] = None,
) -> List[ExtractedDiagram]:
    """Extract both raster images and clustered vector diagrams from a PDF page."""
    if _is_non_question_page(page):
        return []
    out_dir = STORAGE_DIR / "diagrams" / test_id
    out_dir.mkdir(parents=True, exist_ok=True)

    pw = float(page.rect.width)
    ph = float(page.rect.height)
    results: List[ExtractedDiagram] = []
    occupied_rects: List[Tuple[float, float, float, float]] = []

    # Collect page text lines once for watermark overlay & promo-footer checks
    text_lines_bboxes: List[Tuple[float, float, float, float, str]] = []
    try:
        for blk in page.get_text("dict").get("blocks", []):
            if blk.get("type") != 0:
                continue
            for ln in blk.get("lines", []):
                t = "".join(sp.get("text", "") for sp in ln.get("spans", [])).strip()
                if t:
                    lb = ln["bbox"]
                    text_lines_bboxes.append((float(lb[0]), float(lb[1]), float(lb[2]), float(lb[3]), t.lower()))
    except Exception:
        pass

    # 1. Raster images — prefer watermark-free raw image extraction via doc.extract_image(xref)
    doc = page.parent
    try:
        imgs = page.get_images(full=True)
        idx = 0
        for img in imgs:
            xref = img[0]
            if repeated_xrefs and xref in repeated_xrefs:
                continue
            smask_xref = img[1] if len(img) > 1 else 0
            rects = page.get_image_rects(xref)
            for rect in rects:
                r = (float(rect.x0), float(rect.y0), float(rect.x1), float(rect.y1))
                w, h = r[2] - r[0], r[3] - r[1]
                # Reject tiny square UI/bullet icons (<42x42), while preserving genuine diagrams and wide inline equation rasters (e.g. UrbanPro Q6)
                is_equation_strip = w >= 60 and h >= 12
                if not is_equation_strip and (w < 42 and h < 42 or w < 24 or h < 20):
                    continue
                if w > pw * 0.92 and h > ph * 0.85:
                    continue
                if max_y is not None and r[1] >= max_y - 4.0:
                    continue
                if (r[3] < ph * 0.115 and h <= 56) or (r[3] < 95.0 and h <= 56) or (r[1] > ph * 0.92):
                    continue
                # Skip background watermarks that sit underneath >= 5 body text lines
                if w > 120 and h > 120:
                    overlay_cnt = sum(
                        1
                        for tx0, ty0, tx1, ty1, _ in text_lines_bboxes
                        if tx1 > r[0] + 8 and tx0 < r[2] - 8 and ty1 > r[1] + 8 and ty0 < r[3] - 8
                    )
                    if overlay_cnt >= 5:
                        continue
                # Skip bottom promotional banners & QR/mascot footers paired with URLs
                if r[1] > ph - 140:
                    near_promo = any(
                        ty0 >= r[1] - 24
                        and any(
                            tok in t
                            for tok in (
                                "http://",
                                "https://",
                                "pw web",
                                "smart.link",
                                "library-",
                                "t.me/",
                                "telemanas",
                                "urbanpro.com",
                                "urbanpro app",
                                "download the",
                                "free worksheets",
                            )
                        )
                        for _, ty0, _, _, t in text_lines_bboxes
                    )
                    if near_promo:
                        continue

                fname = f"p{page_num}_r{idx}.png"
                fpath = out_dir / fname
                saved_w, saved_h = 0, 0
                extracted_clean = False

                if doc is not None:
                    try:
                        base_info = doc.extract_image(xref)
                        raw_bytes = base_info.get("image")
                        if raw_bytes:
                            im = Image.open(io.BytesIO(raw_bytes))
                            if smask_xref and smask_xref > 0:
                                mask_info = doc.extract_image(smask_xref)
                                if mask_info and mask_info.get("image"):
                                    mask_im = Image.open(io.BytesIO(mask_info["image"])).convert("L")
                                    if mask_im.size != im.size:
                                        mask_im = mask_im.resize(im.size)
                                    im = im.convert("RGBA")
                                    im.putalpha(mask_im)
                            if im.mode in ("RGBA", "LA", "P"):
                                im_rgba = im.convert("RGBA")
                                bg = Image.new("RGB", im_rgba.size, (255, 255, 255))
                                bg.paste(im_rgba, mask=im_rgba.split()[3])
                                im_rgb = bg
                            else:
                                im_rgb = im.convert("RGB")
                            if (im_rgb.width >= 60 and im_rgb.height >= 16) or (im_rgb.width >= 42 and im_rgb.height >= 28) or (im_rgb.width >= 28 and im_rgb.height >= 42):
                                im_rgb.save(str(fpath), format="PNG")
                                saved_w, saved_h = im_rgb.width, im_rgb.height
                                extracted_clean = True
                    except Exception:
                        extracted_clean = False

                if not extracted_clean:
                    clip = pymupdf.Rect(max(0, r[0] - 3), max(0, r[1] - 3), min(pw, r[2] + 3), min(ph, r[3] + 3))
                    pix = page.get_pixmap(matrix=pymupdf.Matrix(dpi_scale, dpi_scale), clip=clip, alpha=False)
                    pix.save(str(fpath))
                    saved_w, saved_h = pix.width, pix.height

                idx += 1
                if _is_whitespace_or_flat(fpath):
                    fpath.unlink(missing_ok=True)
                    continue
                occupied_rects.append(r)
                results.append(
                    ExtractedDiagram(
                        page_num=page_num,
                        rect=r,
                        url=f"/storage/diagrams/{test_id}/{fname}",
                        width=saved_w,
                        height=saved_h,
                        kind="raster",
                    )
                )
    except Exception:
        pass

    # 2. Vector drawings (circuits, pulleys, optics rays, benzene rings, graphs)
    try:
        drawings = page.get_drawings()
        # Detect tiled watermark vectors (identical shape+color repeating >= 10 times across the page)
        sig_rects: Dict[tuple, List[Tuple[float, float, float, float]]] = defaultdict(list)
        for d in drawings:
            dr = d.get("rect")
            if not dr:
                continue
            r = (float(dr.x0), float(dr.y0), float(dr.x1), float(dr.y1))
            fill = d.get("fill")
            color = d.get("color")
            f_sig = tuple(round(float(x), 2) for x in fill[:3]) if isinstance(fill, (tuple, list)) else None
            c_sig = tuple(round(float(x), 2) for x in color[:3]) if isinstance(color, (tuple, list)) else None
            sig = (round(r[2] - r[0], 1), round(r[3] - r[1], 1), f_sig, c_sig)
            sig_rects[sig].append(r)

        watermark_sigs = set()
        for sig, rlist in sig_rects.items():
            if len(rlist) >= 10:
                ys = [r[1] for r in rlist]
                xs = [r[0] for r in rlist]
                if (max(ys) - min(ys) > ph * 0.35) or (max(xs) - min(xs) > pw * 0.35):
                    watermark_sigs.add(sig)

        primitives: List[Tuple[float, float, float, float]] = []
        for d in drawings:
            dr = d.get("rect")
            if not dr:
                continue
            r = (float(dr.x0), float(dr.y0), float(dr.x1), float(dr.y1))
            w = r[2] - r[0]
            h = r[3] - r[1]
            fill = d.get("fill")
            color = d.get("color")
            f_sig = tuple(round(float(x), 2) for x in fill[:3]) if isinstance(fill, (tuple, list)) else None
            c_sig = tuple(round(float(x), 2) for x in color[:3]) if isinstance(color, (tuple, list)) else None
            sig = (round(w, 1), round(h, 1), f_sig, c_sig)
            if sig in watermark_sigs:
                continue
            # Filter page frames / border boxes
            if w > pw * 0.88 and h > ph * 0.82:
                continue
            # Filter long horizontal/vertical page divider rules or header underlines
            if (w > pw * 0.65 and h < 4.5) or (h > ph * 0.70 and w < 4.5):
                continue
            if max_y is not None and r[1] >= max_y - 4.0:
                continue
            # Filter horizontal math fraction bars and filled MathType √ glyphs (keep vertical diagram arrows/vectors!)
            items = d.get("items") or []
            if fill is not None and len(items) == 1 and items[0][0] == "re" and 0.1 < h <= 2.5 and w <= 260.0:
                continue
            if items and all(it[0] == "l" for it in items) and len(items) <= 2 and h <= 2.5 and w <= 260.0:
                continue
            if fill is not None and len(items) >= 8 and all(it[0] == "l" for it in items) and max(fill[:3]) < 0.28 and w <= 120.0 and h <= 38.0:
                continue
            if w < 1.5 and h < 1.5:
                continue
            # Filter top/bottom header & footer vector outlines (except tall drawings)
            if (r[3] < ph * 0.125 or r[1] > ph * 0.915) and h < 48:
                continue
            primitives.append(r)

        # Iterative spatial clustering; wider horizontal margin (30pt) keeps reaction arrows + rings together
        # Track count of axis-aligned thin grid borders (w <= 3.0 or h <= 3.0) per cluster for table filtering
        clusters: List[Tuple[Tuple[float, float, float, float], int, int]] = [
            (p, 1, 1 if ((p[2] - p[0]) <= 3.2 or (p[3] - p[1]) <= 3.2) else 0)
            for p in primitives
        ]
        changed = True
        while changed:
            changed = False
            next_clusters: List[Tuple[Tuple[float, float, float, float], int, int]] = []
            used = [False] * len(clusters)
            for i in range(len(clusters)):
                if used[i]:
                    continue
                cur_rect, cur_cnt, cur_grid_cnt = clusters[i]
                used[i] = True
                merged_any = True
                while merged_any:
                    merged_any = False
                    for j in range(len(clusters)):
                        if used[j]:
                            continue
                        other_rect, other_cnt, other_grid_cnt = clusters[j]
                        gap_y = max(cur_rect[1] - other_rect[3], other_rect[1] - cur_rect[3])
                        cur_w, cur_h = cur_rect[2] - cur_rect[0], cur_rect[3] - cur_rect[1]
                        oth_w, oth_h = other_rect[2] - other_rect[0], other_rect[3] - other_rect[1]
                        if gap_y > 2.0 and cur_w >= 38.0 and cur_h >= 38.0 and oth_w >= 38.0 and oth_h >= 38.0:
                            continue
                        if _rects_overlap_or_near(cur_rect, other_rect, margin_x=30.0, margin_y=14.0):
                            candidate = _merge_rects(cur_rect, other_rect)
                            if (candidate[2] - candidate[0]) < pw * 0.86 and (candidate[3] - candidate[1]) < ph * 0.55:
                                cur_rect = candidate
                                cur_cnt += other_cnt
                                cur_grid_cnt += other_grid_cnt
                                used[j] = True
                                merged_any = True
                                changed = True
                next_clusters.append((cur_rect, cur_cnt, cur_grid_cnt))
            clusters = next_clusters

        v_idx = 0
        for crect, count, grid_cnt in clusters:
            cw = crect[2] - crect[0]
            ch = crect[3] - crect[1]
            if cw < 32 or ch < 24:
                continue
            if count < 3 and (cw < 55 or ch < 40):
                continue
            if count <= 2 and cw > pw * 0.35 and ch > 100:
                continue
            # Filter axis-aligned table grid borders (e.g., Matrix Match tables)
            if grid_cnt == count and cw > pw * 0.38 and ch > 50 and count >= 4:
                continue
            if grid_cnt >= max(3, int(count * 0.65)) and ch > 45:
                band_txt = page.get_text("text", clip=pymupdf.Rect(0, max(0, crect[1] - 18.0), pw, min(ph, crect[1] + 45.0))).lower()
                if "column-i" in band_txt or "column i" in band_txt:
                    continue
            if any(
                _rects_overlap_or_near(crect, occ, margin_x=4.0, margin_y=4.0)
                and _rect_area(crect) < _rect_area(occ) * 1.4
                for occ in occupied_rects
            ):
                continue

            try:
                enclosed_txt = page.get_text("text", clip=pymupdf.Rect(*crect)).strip()
                low_enc = enclosed_txt.lower()
                if any(
                    kw in low_enc
                    for kw in (
                        "column-i",
                        "column-ii",
                        "column i",
                        "column ii",
                        "section-",
                        "maximum marks",
                        "single correct",
                        "multiple correct",
                        "answer type",
                        "comprehension",
                        "numerical grid",
                        "matrix match",
                    )
                ):
                    continue
                if ch < 48 and cw > 140 and len(enclosed_txt) >= 8:
                    continue
                if (
                    ch < 52
                    and cw <= 115
                    and count <= 10
                    and len(enclosed_txt) >= 2
                    and grid_cnt == 0
                    and not (ch >= 34.0 and cw * ch >= 2400.0 and len(enclosed_txt) <= 12 and "=" not in enclosed_txt)
                ):
                    continue
                if len(enclosed_txt.split()) >= 16 and (cw > pw * 0.55 or len(enclosed_txt) > 120):
                    continue
                if len(enclosed_txt) > 260 and count < 8:
                    continue
            except Exception:
                pass

            padded = _expand_for_diagram_labels(page, crect)
            clip = pymupdf.Rect(*padded)
            pix = page.get_pixmap(matrix=pymupdf.Matrix(dpi_scale, dpi_scale), clip=clip, alpha=False)
            fname = f"p{page_num}_v{v_idx}.png"
            fpath = out_dir / fname
            pix.save(str(fpath))
            v_idx += 1
            if _is_whitespace_or_flat(fpath):
                fpath.unlink(missing_ok=True)
                continue
            results.append(
                ExtractedDiagram(
                    page_num=page_num,
                    rect=padded,
                    url=f"/storage/diagrams/{test_id}/{fname}",
                    width=pix.width,
                    height=pix.height,
                    kind="vector",
                )
            )
    except Exception:
        pass

    results.sort(key=lambda d: (round(d.rect[1] / 20), d.rect[0]))
    return results


def render_question_crop(
    page: pymupdf.Page,
    test_id: str,
    q_num: int,
    bbox: Tuple[float, float, float, float],
    dpi_scale: float = 2.0,
) -> Optional[str]:
    """Render a crisp PNG snapshot of the question's original region in the PDF."""
    out_dir = STORAGE_DIR / "crops" / test_id
    out_dir.mkdir(parents=True, exist_ok=True)
    pw, ph = float(page.rect.width), float(page.rect.height)
    x0 = max(4.0, bbox[0] - 8.0)
    y0 = max(4.0, bbox[1] - 6.0)
    x1 = min(pw - 4.0, bbox[2] + 8.0)
    y1 = min(ph - 4.0, bbox[3] + 6.0)
    if x1 - x0 < 30 or y1 - y0 < 20:
        return None
    clip = pymupdf.Rect(x0, y0, x1, y1)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(dpi_scale, dpi_scale), clip=clip, alpha=False)
    fname = f"q{q_num}.png"
    fpath = out_dir / fname
    pix.save(str(fpath))
    return f"/storage/crops/{test_id}/{fname}"


def render_pdf_page_image(test_id: str, pdf_path: Path, page_num: int, dpi_scale: float = 2.0) -> Optional[Path]:
    """Render and cache a high-DPI PNG of a single PDF page for the View PDF drawer."""
    out_dir = STORAGE_DIR / "pages" / test_id
    out_dir.mkdir(parents=True, exist_ok=True)
    fpath = out_dir / f"page_{page_num}.png"
    if fpath.exists():
        return fpath
    if not pdf_path.exists():
        return None
    doc = pymupdf.open(str(pdf_path))
    try:
        if page_num < 1 or page_num > len(doc):
            return None
        page = doc[page_num - 1]
        pix = page.get_pixmap(matrix=pymupdf.Matrix(dpi_scale, dpi_scale), alpha=False)
        pix.save(str(fpath))
        return fpath
    finally:
        doc.close()
