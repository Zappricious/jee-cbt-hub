"""SQLite persistence layer for JEE CBT Studio."""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import List, Optional

from backend.models import AttemptAnalysis, TestPaper, TestSummary

BASE_DIR = Path(__file__).resolve().parent
STORAGE_DIR = Path(os.environ.get("JEE_CBT_STORAGE_DIR", str(BASE_DIR / "storage")))
DB_PATH = STORAGE_DIR / "jee_cbt.db"


def ensure_storage_dirs() -> None:
    for sub in ("pdfs", "diagrams", "pages", "crops"):
        (STORAGE_DIR / sub).mkdir(parents=True, exist_ok=True)


def get_conn() -> sqlite3.Connection:
    ensure_storage_dirs()
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_conn()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS tests (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                exam_type TEXT NOT NULL,
                duration_minutes INTEGER NOT NULL,
                time_source TEXT NOT NULL,
                marking_source TEXT NOT NULL,
                answer_key_source TEXT NOT NULL,
                pdf_filename TEXT NOT NULL DEFAULT '',
                pdf_url TEXT NOT NULL DEFAULT '',
                page_count INTEGER NOT NULL DEFAULT 1,
                subjects_json TEXT NOT NULL,
                difficulty TEXT NOT NULL DEFAULT 'Moderate',
                source_tag TEXT NOT NULL DEFAULT 'Community',
                published INTEGER NOT NULL DEFAULT 1,
                attempts_count INTEGER NOT NULL DEFAULT 0,
                avg_score_pct REAL NOT NULL DEFAULT 0.0,
                created_at TEXT NOT NULL,
                questions_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS attempts (
                id TEXT PRIMARY KEY,
                test_id TEXT NOT NULL,
                test_title TEXT NOT NULL,
                exam_type TEXT NOT NULL,
                student_name TEXT NOT NULL,
                submitted_at TEXT NOT NULL,
                total_marks REAL NOT NULL,
                max_marks REAL NOT NULL,
                percentage REAL NOT NULL,
                analysis_json TEXT NOT NULL,
                FOREIGN KEY (test_id) REFERENCES tests(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_tests_published ON tests(published);
            CREATE INDEX IF NOT EXISTS idx_tests_created ON tests(created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_attempts_test ON attempts(test_id);
            """
        )
        conn.commit()
    finally:
        conn.close()


def _row_to_test(row: sqlite3.Row) -> TestPaper:
    return TestPaper(
        id=row["id"],
        title=row["title"],
        description=row["description"],
        exam_type=row["exam_type"],
        duration_minutes=row["duration_minutes"],
        time_source=row["time_source"],
        marking_source=row["marking_source"],
        answer_key_source=row["answer_key_source"],
        pdf_filename=row["pdf_filename"],
        pdf_url=row["pdf_url"],
        page_count=row["page_count"],
        subjects=json.loads(row["subjects_json"]),
        difficulty=row["difficulty"],
        source_tag=row["source_tag"],
        published=bool(row["published"]),
        attempts_count=row["attempts_count"],
        avg_score_pct=row["avg_score_pct"],
        created_at=row["created_at"],
        questions=json.loads(row["questions_json"]),
    )


def save_test(paper: TestPaper) -> TestPaper:
    conn = get_conn()
    try:
        conn.execute(
            """
            INSERT INTO tests (
                id, title, description, exam_type, duration_minutes,
                time_source, marking_source, answer_key_source,
                pdf_filename, pdf_url, page_count, subjects_json,
                difficulty, source_tag, published, attempts_count,
                avg_score_pct, created_at, questions_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                title=excluded.title,
                description=excluded.description,
                exam_type=excluded.exam_type,
                duration_minutes=excluded.duration_minutes,
                time_source=excluded.time_source,
                marking_source=excluded.marking_source,
                answer_key_source=excluded.answer_key_source,
                pdf_filename=excluded.pdf_filename,
                pdf_url=excluded.pdf_url,
                page_count=excluded.page_count,
                subjects_json=excluded.subjects_json,
                difficulty=excluded.difficulty,
                source_tag=excluded.source_tag,
                published=excluded.published,
                attempts_count=excluded.attempts_count,
                avg_score_pct=excluded.avg_score_pct,
                questions_json=excluded.questions_json
            """,
            (
                paper.id,
                paper.title,
                paper.description,
                paper.exam_type,
                paper.duration_minutes,
                paper.time_source,
                paper.marking_source,
                paper.answer_key_source,
                paper.pdf_filename,
                paper.pdf_url,
                paper.page_count,
                json.dumps(paper.subjects),
                paper.difficulty,
                paper.source_tag,
                1 if paper.published else 0,
                paper.attempts_count,
                paper.avg_score_pct,
                paper.created_at,
                json.dumps([q.model_dump() for q in paper.questions]),
            ),
        )
        conn.commit()
        return paper
    finally:
        conn.close()


def get_test(test_id: str) -> Optional[TestPaper]:
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM tests WHERE id = ?", (test_id,)).fetchone()
        if not row:
            return None
        return _row_to_test(row)
    finally:
        conn.close()


def delete_test(test_id: str) -> bool:
    conn = get_conn()
    try:
        cur = conn.execute("DELETE FROM tests WHERE id = ?", (test_id,))
        conn.commit()
        deleted = cur.rowcount > 0
    finally:
        conn.close()
    if deleted:
        import shutil

        for sub in ("diagrams", "pages", "crops"):
            shutil.rmtree(STORAGE_DIR / sub / test_id, ignore_errors=True)
        for p in (STORAGE_DIR / "pdfs" / f"{test_id}.pdf", STORAGE_DIR / "pdfs" / f"{test_id}_key.pdf"):
            p.unlink(missing_ok=True)
    return deleted


def list_tests(
    search: str = "",
    exam_type: str = "",
    subject: str = "",
    difficulty: str = "",
    sort: str = "newest",
    include_unpublished: bool = False,
) -> List[TestSummary]:
    conn = get_conn()
    try:
        rows = conn.execute("SELECT * FROM tests ORDER BY created_at DESC").fetchall()
        summaries: List[TestSummary] = []
        q = search.strip().lower()
        for row in rows:
            paper = _row_to_test(row)
            if not include_unpublished and not paper.published:
                continue
            if exam_type and paper.exam_type != exam_type:
                continue
            if difficulty and paper.difficulty != difficulty:
                continue
            if subject and subject not in paper.subjects:
                continue
            if q:
                hay = f"{paper.title} {paper.description} {' '.join(paper.subjects)} {paper.exam_type}".lower()
                if q not in hay:
                    continue
            diagram_count = sum(len(item.diagrams) for item in paper.questions)
            answered_key_count = sum(
                1 for item in paper.questions if item.correct_answer is not None and item.correct_answer != ""
            )
            total_marks = round(sum(item.positive_marks for item in paper.questions), 2)
            summaries.append(
                TestSummary(
                    id=paper.id,
                    title=paper.title,
                    description=paper.description,
                    exam_type=paper.exam_type,
                    duration_minutes=paper.duration_minutes,
                    time_source=paper.time_source,
                    marking_source=paper.marking_source,
                    answer_key_source=paper.answer_key_source,
                    pdf_filename=paper.pdf_filename,
                    pdf_url=paper.pdf_url,
                    page_count=paper.page_count,
                    subjects=paper.subjects,
                    difficulty=paper.difficulty,
                    source_tag=paper.source_tag,
                    published=paper.published,
                    attempts_count=paper.attempts_count,
                    avg_score_pct=paper.avg_score_pct,
                    created_at=paper.created_at,
                    question_count=len(paper.questions),
                    diagram_count=diagram_count,
                    answered_key_count=answered_key_count,
                    total_marks=total_marks,
                )
            )
        if sort == "most_attempted":
            summaries.sort(key=lambda s: (s.attempts_count, s.created_at), reverse=True)
        elif sort == "duration":
            summaries.sort(key=lambda s: s.duration_minutes, reverse=True)
        elif sort == "featured":
            summaries.sort(key=lambda s: (1 if s.source_tag == "Featured" else 0, s.attempts_count), reverse=True)
        else:
            summaries.sort(key=lambda s: s.created_at, reverse=True)
        return summaries
    finally:
        conn.close()


def count_tests() -> int:
    conn = get_conn()
    try:
        row = conn.execute("SELECT COUNT(*) AS c FROM tests").fetchone()
        return int(row["c"]) if row else 0
    finally:
        conn.close()


def save_attempt(analysis: AttemptAnalysis) -> AttemptAnalysis:
    conn = get_conn()
    try:
        conn.execute(
            """
            INSERT INTO attempts (
                id, test_id, test_title, exam_type, student_name,
                submitted_at, total_marks, max_marks, percentage, analysis_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                analysis.attempt_id,
                analysis.test_id,
                analysis.test_title,
                analysis.exam_type,
                analysis.student_name,
                analysis.submitted_at,
                analysis.total_marks,
                analysis.max_marks,
                analysis.percentage,
                analysis.model_dump_json(),
            ),
        )
        # Incrementally update test stats so seeded baseline counts aren't wiped out
        row = conn.execute(
            "SELECT attempts_count, avg_score_pct FROM tests WHERE id = ?",
            (analysis.test_id,),
        ).fetchone()
        old_cnt = int(row["attempts_count"]) if row else 0
        old_avg = float(row["avg_score_pct"] or 0.0) if row else 0.0
        new_cnt = old_cnt + 1
        new_avg = round(((old_avg * old_cnt) + float(analysis.percentage)) / new_cnt, 1)
        conn.execute(
            "UPDATE tests SET attempts_count = ?, avg_score_pct = ? WHERE id = ?",
            (new_cnt, new_avg, analysis.test_id),
        )
        conn.commit()
        return analysis
    finally:
        conn.close()


def get_attempt(attempt_id: str) -> Optional[AttemptAnalysis]:
    conn = get_conn()
    try:
        row = conn.execute("SELECT analysis_json FROM attempts WHERE id = ?", (attempt_id,)).fetchone()
        if not row:
            return None
        return AttemptAnalysis.model_validate_json(row["analysis_json"])
    finally:
        conn.close()


def list_attempts(test_id: str = "", limit: int = 30) -> List[dict]:
    conn = get_conn()
    try:
        if test_id:
            rows = conn.execute(
                "SELECT id, test_id, test_title, exam_type, student_name, submitted_at, total_marks, max_marks, percentage "
                "FROM attempts WHERE test_id = ? ORDER BY submitted_at DESC LIMIT ?",
                (test_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, test_id, test_title, exam_type, student_name, submitted_at, total_marks, max_marks, percentage "
                "FROM attempts ORDER BY submitted_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
