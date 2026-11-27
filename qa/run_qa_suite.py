"""Round 1 PDF & Diagram Extraction QA Suite against http://127.0.0.1:8000."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from PIL import Image

BASE_URL = "http://127.0.0.1:8000"
ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
INSPECT_DIR = ARTIFACTS_DIR / "inspected_crops"
INSPECT_DIR.mkdir(parents=True, exist_ok=True)

created_test_ids: List[str] = []


def is_non_blank_image(path: Path) -> Tuple[bool, int, int, float]:
    with Image.open(path) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        px = rgb.load()
        non_white = 0
        total = 0
        step_x = max(1, w // 50)
        step_y = max(1, h // 50)
        for y in range(0, h, step_y):
            for x in range(0, w, step_x):
                r, g, b = px[x, y]
                total += 1
                if r < 245 or g < 245 or b < 245:
                    non_white += 1
        ratio = non_white / max(1, total)
        return (w >= 40 and h >= 40 and ratio >= 0.005), w, h, ratio


def download_image(url_path: str, dest: Path) -> bool:
    resp = requests.get(f"{BASE_URL}{url_path}", timeout=15)
    if resp.status_code != 200:
        return False
    dest.write_bytes(resp.content)
    return True


def upload_pdf(pdf_path: Path, auto_generate_answers: bool = False, title: Optional[str] = None) -> Dict[str, Any]:
    with pdf_path.open("rb") as f:
        files = {"file": (pdf_path.name, f, "application/pdf")}
        data = {"auto_generate_answers": "true" if auto_generate_answers else "false"}
        if title:
            data["title"] = title
        resp = requests.post(f"{BASE_URL}/api/tests/upload", files=files, data=data, timeout=60)
    resp.raise_for_status()
    payload = resp.json()
    created_test_ids.append(payload["id"])
    return payload


def summarize_paper(label: str, paper: Dict[str, Any]) -> Dict[str, Any]:
    qs = paper.get("questions", [])
    total_diagrams = sum(len(q.get("diagrams", [])) for q in qs)
    diag_checks = []
    for q in qs:
        for idx, d in enumerate(q.get("diagrams", [])):
            url = d["url"]
            fname = f"{label}_q{q['number']}_d{idx}.png"
            dest = INSPECT_DIR / fname
            ok_dl = download_image(url, dest)
            if ok_dl:
                ok_img, w, h, ratio = is_non_blank_image(dest)
                diag_checks.append({
                    "q": q["number"],
                    "url": url,
                    "local_path": str(dest),
                    "reported_w": d.get("width"),
                    "reported_h": d.get("height"),
                    "natural_w": w,
                    "natural_h": h,
                    "non_white_ratio": round(ratio, 4),
                    "valid": ok_img,
                })
            else:
                diag_checks.append({"q": q["number"], "url": url, "valid": False, "error": "HTTP download failed"})

    crop_checks = []
    for q in qs:
        curl = q.get("question_crop_url")
        if curl:
            fname = f"{label}_q{q['number']}_crop.png"
            dest = INSPECT_DIR / fname
            ok_dl = download_image(curl, dest)
            if ok_dl:
                ok_img, w, h, ratio = is_non_blank_image(dest)
                crop_checks.append({
                    "q": q["number"],
                    "url": curl,
                    "local_path": str(dest),
                    "natural_w": w,
                    "natural_h": h,
                    "non_white_ratio": round(ratio, 4),
                    "valid": ok_img,
                })

    return {
        "label": label,
        "id": paper["id"],
        "title": paper["title"],
        "exam_type": paper["exam_type"],
        "duration_minutes": paper["duration_minutes"],
        "time_source": paper["time_source"],
        "marking_source": paper["marking_source"],
        "answer_key_source": paper["answer_key_source"],
        "page_count": paper["page_count"],
        "subjects": paper["subjects"],
        "question_count": len(qs),
        "question_numbers": [q["number"] for q in qs],
        "questions_detail": [
            {
                "number": q["number"],
                "subject": q["subject"],
                "topic": q["topic"],
                "qtype": q["qtype"],
                "pos": q["positive_marks"],
                "neg": q["negative_marks"],
                "partial": q["partial_marking"],
                "correct_answer": q["correct_answer"],
                "answer_source": q["answer_source"],
                "has_solution": bool((q.get("solution") or "").strip()),
                "solution_preview": (q.get("solution") or "")[:140],
                "diagram_count": len(q.get("diagrams", [])),
                "options_keys": list((q.get("options") or {}).keys()),
                "text_preview": q["text"][:140],
            }
            for q in qs
        ],
        "total_diagrams": total_diagrams,
        "diagram_checks": diag_checks,
        "crop_checks": crop_checks,
    }


def main() -> None:
    report: Dict[str, Any] = {}

    # Verify baseline library
    baseline = requests.get(f"{BASE_URL}/api/tests?include_unpublished=true", timeout=15).json()
    report["baseline_test_ids"] = [t["id"] for t in baseline]

    # TEST 1: Synthetic 2-column worksheet (no time, no marking, no answer key)
    p2col = upload_pdf(ARTIFACTS_DIR / "synthetic_2col_worksheet.pdf", auto_generate_answers=False)
    report["test1_2col_upload"] = summarize_paper("t1_2col", p2col)

    # TEST 2: Tier 2 separate Answer Key PDF upload on test1
    ak_path = ARTIFACTS_DIR / "synthetic_answer_key.pdf"
    with ak_path.open("rb") as f:
        resp = requests.post(
            f"{BASE_URL}/api/tests/{p2col['id']}/answer-key-pdf",
            files={"file": (ak_path.name, f, "application/pdf")},
            timeout=30,
        )
    resp.raise_for_status()
    p2col_ak = resp.json()
    report["test2_tier2_answer_key"] = summarize_paper("t2_ak", p2col_ak)

    # TEST 3: Tier 3 AI / solver generation on fresh copy of 2-column worksheet
    p2col_t3 = upload_pdf(ARTIFACTS_DIR / "synthetic_2col_worksheet.pdf", auto_generate_answers=False, title="QA Tier 3 Copy")
    resp = requests.post(f"{BASE_URL}/api/tests/{p2col_t3['id']}/generate-answers", timeout=60)
    resp.raise_for_status()
    p2col_t3_gen = resp.json()
    report["test3_tier3_generate_answers"] = summarize_paper("t3_gen", p2col_t3_gen)

    # TEST 4: Synthetic 1-column PDF WITH explicit duration, marking, and embedded Answer Key
    p1col = upload_pdf(ARTIFACTS_DIR / "synthetic_1col_explicit.pdf", auto_generate_answers=False)
    report["test4_1col_explicit"] = summarize_paper("t4_1col", p1col)

    # TEST 5: Real sample PDFs from PDF to CBT converter
    for sample_name in ["allen_test_sample.pdf", "test_adv_paper.pdf", "test_jee_paper.pdf"]:
        psamp = upload_pdf(ARTIFACTS_DIR / sample_name, auto_generate_answers=False)
        report[f"test5_{sample_name}"] = summarize_paper(sample_name.replace(".pdf", ""), psamp)

    # Clean up all created QA test papers via DELETE /api/tests/{id}
    cleanup = []
    for tid in created_test_ids:
        dresp = requests.delete(f"{BASE_URL}/api/tests/{tid}", timeout=15)
        cleanup.append({"id": tid, "status": dresp.status_code, "body": dresp.json() if dresp.ok else dresp.text})
    report["cleanup"] = cleanup

    # Verify library restored
    after = requests.get(f"{BASE_URL}/api/tests?include_unpublished=true", timeout=15).json()
    report["after_test_ids"] = [t["id"] for t in after]

    out_json = ARTIFACTS_DIR / "qa_results.json"
    out_json.write_text(json.dumps(report, indent=2))
    print("Saved QA report to", out_json)


if __name__ == "__main__":
    main()
