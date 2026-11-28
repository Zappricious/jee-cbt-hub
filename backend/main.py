"""FastAPI entry point for JEE CBT Studio."""
from __future__ import annotations

import gc
import shutil
import uuid
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.database import (
    STORAGE_DIR,
    delete_test,
    ensure_storage_dirs,
    get_attempt,
    get_test,
    init_db,
    list_attempts,
    list_tests,
    save_attempt,
    save_test,
)
from backend.models import AttemptAnalysis, AttemptSubmission, ExamType, TestPaper, TestSummary, TestUpdateRequest
from backend.services.answer_key_service import (
    apply_answer_key_pdf_to_paper,
    extract_answer_key_from_pdf,
    generate_answers_and_solutions,
)
from backend.services.cloud_sync import ensure_remote_file, is_sync_enabled, schedule_sync_up, sync_down_on_startup
from backend.services.diagram_extractor import render_pdf_page_image
from backend.services.pdf_parser import parse_jee_pdf
from backend.services.scoring_engine import evaluate_attempt
from backend.services.seed_library import seed_database_if_empty

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"

app = FastAPI(title="JEE CBT Studio API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    ensure_storage_dirs()
    sync_down_on_startup()
    init_db()
    seed_database_if_empty()


ensure_storage_dirs()


@app.get("/storage/{file_path:path}")
def serve_storage_file(file_path: str) -> FileResponse:
    local = ensure_remote_file(file_path)
    if not local or not local.is_file():
        raise HTTPException(status_code=404, detail="Storage file not found")
    return FileResponse(path=str(local))


@app.get("/api/health")
def health_check() -> dict:
    return {"status": "ok", "service": "jee-cbt-studio", "cloud_sync": is_sync_enabled()}


@app.post("/api/tests/upload", response_model=TestPaper)
def upload_pdf_test(
    file: UploadFile = File(...),
    answer_key_file: Optional[UploadFile] = File(None),
    title: Optional[str] = Form(None),
    exam_type: Optional[str] = Form(None),
    auto_generate_answers: bool = Form(False),
    x_gemini_key: Optional[str] = Header(default=None),
) -> TestPaper:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Please upload a valid .pdf question paper.")

    test_id = f"test-{uuid.uuid4().hex[:10]}"
    pdf_path = STORAGE_DIR / "pdfs" / f"{test_id}.pdf"
    with pdf_path.open("wb") as out:
        shutil.copyfileobj(file.file, out)

    et_override: Optional[ExamType] = exam_type if exam_type in ("JEE_MAIN", "JEE_ADVANCED") else None
    try:
        paper = parse_jee_pdf(
            pdf_path=pdf_path,
            test_id=test_id,
            title_override=title,
            exam_type_override=et_override,
            gemini_api_key=x_gemini_key,
        )
    except Exception as exc:
        pdf_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=f"Failed to parse PDF: {exc}") from exc
    finally:
        gc.collect()

    # Optional Tier 2: Separate Answer Key PDF uploaded alongside paper
    if answer_key_file is not None and answer_key_file.filename:
        ak_path = STORAGE_DIR / "pdfs" / f"{test_id}_key.pdf"
        with ak_path.open("wb") as ak_out:
            shutil.copyfileobj(answer_key_file.file, ak_out)
        apply_answer_key_pdf_to_paper(paper, ak_path)

    # Optional Tier 3: Auto-generate missing answers & solutions
    if auto_generate_answers:
        paper = generate_answers_and_solutions(paper, gemini_api_key=x_gemini_key, force=False)

    saved = save_test(paper)
    schedule_sync_up(test_id=test_id)
    return saved


@app.get("/api/tests", response_model=List[TestSummary])
def get_tests(
    search: str = "",
    exam_type: str = "",
    subject: str = "",
    difficulty: str = "",
    sort: str = "newest",
    include_unpublished: bool = False,
) -> List[TestSummary]:
    return list_tests(
        search=search,
        exam_type=exam_type,
        subject=subject,
        difficulty=difficulty,
        sort=sort,
        include_unpublished=include_unpublished,
    )


@app.get("/api/tests/{test_id}", response_model=TestPaper)
def get_test_detail(test_id: str) -> TestPaper:
    paper = get_test(test_id)
    if not paper:
        raise HTTPException(status_code=404, detail="Test not found")
    return paper


@app.put("/api/tests/{test_id}", response_model=TestPaper)
def update_test_detail(test_id: str, payload: TestUpdateRequest) -> TestPaper:
    paper = get_test(test_id)
    if not paper:
        raise HTTPException(status_code=404, detail="Test not found")

    if payload.title is not None:
        paper.title = payload.title.strip() or paper.title
    if payload.description is not None:
        paper.description = payload.description
    if payload.exam_type is not None:
        paper.exam_type = payload.exam_type
    if payload.duration_minutes is not None:
        paper.duration_minutes = max(1, payload.duration_minutes)
        paper.time_source = payload.time_source or "manual"
    if payload.marking_source is not None:
        paper.marking_source = payload.marking_source
    if payload.difficulty is not None:
        paper.difficulty = payload.difficulty
    if payload.published is not None:
        paper.published = payload.published
    if payload.questions is not None:
        paper.questions = payload.questions
        subjs = []
        for q in paper.questions:
            if q.subject not in subjs:
                subjs.append(q.subject)
        if subjs:
            paper.subjects = subjs
    saved = save_test(paper)
    schedule_sync_up(test_id=test_id)
    return saved


@app.delete("/api/tests/{test_id}")
def remove_test(test_id: str) -> dict:
    if not delete_test(test_id):
        raise HTTPException(status_code=404, detail="Test not found")
    schedule_sync_up(test_id=test_id, deleted=True)
    return {"deleted": True, "id": test_id}


@app.post("/api/tests/{test_id}/answer-key-pdf", response_model=TestPaper)
def upload_answer_key_pdf(
    test_id: str,
    file: UploadFile = File(...),
) -> TestPaper:
    paper = get_test(test_id)
    if not paper:
        raise HTTPException(status_code=404, detail="Test not found")
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Please upload a valid .pdf answer key.")

    ak_path = STORAGE_DIR / "pdfs" / f"{test_id}_key.pdf"
    with ak_path.open("wb") as out:
        shutil.copyfileobj(file.file, out)

    applied = apply_answer_key_pdf_to_paper(paper, ak_path)
    if applied == 0:
        raise HTTPException(status_code=422, detail="Could not detect any question-answer pairs in the uploaded Answer Key PDF.")
    saved = save_test(paper)
    schedule_sync_up(test_id=test_id)
    return saved


@app.post("/api/tests/{test_id}/generate-answers", response_model=TestPaper)
def ai_generate_answers(
    test_id: str,
    force: bool = False,
    x_gemini_key: Optional[str] = Header(default=None),
) -> TestPaper:
    paper = get_test(test_id)
    if not paper:
        raise HTTPException(status_code=404, detail="Test not found")
    updated = generate_answers_and_solutions(paper, gemini_api_key=x_gemini_key, force=force)
    saved = save_test(updated)
    schedule_sync_up(test_id=test_id)
    return saved


@app.get("/api/tests/{test_id}/pdf")
def serve_test_pdf(test_id: str) -> FileResponse:
    pdf_path = ensure_remote_file(f"pdfs/{test_id}.pdf") or (STORAGE_DIR / "pdfs" / f"{test_id}.pdf")
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="PDF file not found")
    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{test_id}.pdf"'},
    )


@app.get("/api/tests/{test_id}/pages/{page_num}")
def serve_pdf_page_image(test_id: str, page_num: int) -> FileResponse:
    pdf_path = ensure_remote_file(f"pdfs/{test_id}.pdf") or (STORAGE_DIR / "pdfs" / f"{test_id}.pdf")
    img_path = render_pdf_page_image(test_id, pdf_path, page_num)
    if not img_path or not img_path.exists():
        raise HTTPException(status_code=404, detail="PDF page image not found")
    return FileResponse(path=str(img_path), media_type="image/png")


@app.post("/api/tests/{test_id}/submit", response_model=AttemptAnalysis)
def submit_test_attempt(test_id: str, submission: AttemptSubmission) -> AttemptAnalysis:
    paper = get_test(test_id)
    if not paper:
        raise HTTPException(status_code=404, detail="Test not found")
    # Ensure solutions exist for review if any were blank
    if any(not q.solution.strip() for q in paper.questions):
        paper = generate_answers_and_solutions(paper, force=False)
        save_test(paper)
    analysis = evaluate_attempt(paper, submission)
    saved = save_attempt(analysis)
    schedule_sync_up()
    return saved


@app.get("/api/attempts")
def get_recent_attempts(test_id: str = "", limit: int = 30) -> List[dict]:
    return list_attempts(test_id=test_id, limit=limit)


@app.get("/api/attempts/{attempt_id}", response_model=AttemptAnalysis)
def get_attempt_detail(attempt_id: str) -> AttemptAnalysis:
    att = get_attempt(attempt_id)
    if not att:
        raise HTTPException(status_code=404, detail="Attempt not found")
    return att


# SPA Static serving for Render / production single-service deployment
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str) -> FileResponse:
        if full_path.startswith("api/") or full_path.startswith("storage/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
