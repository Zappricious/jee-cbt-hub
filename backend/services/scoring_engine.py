"""Exact NTA JEE Main & JEE Advanced Scoring Engine + Weak-Topic & Mistake Analysis."""
from __future__ import annotations

import re
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple, Union

from backend.models import (
    AttemptAnalysis,
    AttemptSubmission,
    MistakeAnalysisItem,
    Question,
    QuestionResponseInput,
    QuestionResult,
    SubjectBreakdown,
    SubjectType,
    TestPaper,
    TopicDiagnostic,
)


def _is_empty_answer(ans: object) -> bool:
    if ans is None:
        return True
    if isinstance(ans, str):
        return ans.strip() == ""
    if isinstance(ans, list):
        return len(ans) == 0
    if isinstance(ans, dict):
        return len(ans) == 0
    return False


def _score_question(q: Question, selected: object) -> Tuple[str, float]:
    """Return (status, marks_awarded) using authentic NTA JEE Main / Advanced rules."""
    if _is_empty_answer(selected):
        return "unattempted", 0.0

    correct = q.correct_answer
    if _is_empty_answer(correct):
        # Cannot evaluate if answer key is missing
        return "unattempted", 0.0

    pos = float(q.positive_marks)
    neg = float(q.negative_marks)

    if q.qtype == "SCQ":
        sel_str = str(selected).strip().upper()
        cor_str = str(correct[0] if isinstance(correct, list) else correct).strip().upper()
        if sel_str == cor_str:
            return "correct", pos
        return "incorrect", -neg

    if q.qtype == "MCQ":
        sel_set = set(str(x).strip().upper() for x in (selected if isinstance(selected, list) else [selected]))
        cor_set = set(str(x).strip().upper() for x in (correct if isinstance(correct, list) else [correct]))
        if sel_set == cor_set:
            return "correct", pos
        # Any wrong option selected => full negative marks
        if sel_set - cor_set:
            return "incorrect", -neg
        # Partial marking (JEE Advanced rule: +4 all, +3 for 3/4, +2 for 2/3+, +1 for 1 correct with 0 wrong)
        if q.partial_marking and len(sel_set) > 0 and sel_set.issubset(cor_set):
            if len(cor_set) == 4 and len(sel_set) == 3:
                return "partial", 3.0
            if len(cor_set) >= 3 and len(sel_set) == 2:
                return "partial", 2.0
            if len(cor_set) >= 2 and len(sel_set) == 1:
                return "partial", 1.0
            return "partial", float(len(sel_set))
        return "incorrect", -neg

    if q.qtype == "NUMERICAL":
        try:
            u_val = float(str(selected).strip())
            c_raw = str(correct[0] if isinstance(correct, list) else correct).strip()
            m_rng = re.match(r"^(-?\d+(?:\.\d+)?)\s*(?:to|[-–])\s*(-?\d+(?:\.\d+)?)$", c_raw, re.IGNORECASE)
            if m_rng:
                lo = min(float(m_rng.group(1)), float(m_rng.group(2)))
                hi = max(float(m_rng.group(1)), float(m_rng.group(2)))
                if lo - 1e-6 <= u_val <= hi + 1e-6:
                    return "correct", pos
                return "incorrect", (-neg if neg != 0 else 0.0)
            c_val = float(c_raw)
            tol = max(0.02, 0.01 * abs(c_val))
            if abs(u_val - c_val) <= tol:
                return "correct", pos
            return "incorrect", (-neg if neg != 0 else 0.0)
        except (ValueError, TypeError):
            return "incorrect", (-neg if neg != 0 else 0.0)

    if q.qtype == "MATRIX":
        def _norm_cell(v: object) -> str:
            letters = sorted({ch for ch in str(v or "").upper() if ch in "PQRSTABCDE12345"})
            return "".join(letters)

        if isinstance(selected, dict) and isinstance(correct, dict):
            s_norm = {str(k).strip().upper(): _norm_cell(v) for k, v in selected.items() if _norm_cell(v)}
            c_norm = {str(k).strip().upper(): _norm_cell(v) for k, v in correct.items() if _norm_cell(v)}
            if not s_norm:
                return "unattempted", 0.0
            if s_norm == c_norm:
                return "correct", pos
            if q.partial_marking and c_norm:
                per_entry = round(pos / max(1, len(c_norm)), 2)
                earned = 0.0
                for k, c_val in c_norm.items():
                    if s_norm.get(k) == c_val:
                        earned += per_entry
                if earned > 0:
                    return ("correct", pos) if abs(earned - pos) < 1e-6 else ("partial", round(earned, 2))
        return "incorrect", (-neg if neg != 0 else 0.0)

    return "incorrect", -neg


def _diagnose_mistake(
    q: Question,
    status: str,
    selected: object,
    time_spent: float,
    ideal_time: float,
) -> Optional[MistakeAnalysisItem]:
    if status == "correct":
        return None

    if status == "unattempted":
        if time_spent >= ideal_time * 1.4:
            return MistakeAnalysisItem(
                category="Time Trap (Skipped After Long Effort)",
                explanation=f"You spent {int(time_spent)}s on Q.{q.number} ({q.topic}) before leaving it blank — consuming valuable exam time without scoring.",
                tip=f"Use a 90-second checkpoint on {q.topic} problems; mark for review early if the approach does not click.",
            )
        return MistakeAnalysisItem(
            category="Unattempted Concept / Time Shortage",
            explanation=f"Q.{q.number} ({q.topic}) was left unattempted ({int(time_spent)}s spent).",
            tip=f"Revise core formulas and standard PYQs in {q.topic} so you can convert similar questions into quick marks.",
        )

    if status == "partial":
        return MistakeAnalysisItem(
            category="Incomplete Multiple-Correct Evaluation",
            explanation=f"You earned partial credit on Q.{q.number} ({q.topic}), missing at least one valid option.",
            tip="In JEE Advanced multi-correct questions, explicitly test every option (A–D) independently rather than stopping after finding one match.",
        )

    # Incorrect
    if time_spent > 0 and time_spent < 25:
        return MistakeAnalysisItem(
            category="Rushed / Careless Mistake",
            explanation=f"Answered in just {int(time_spent)}s and lost {q.negative_marks:g} mark(s) due to negative marking.",
            tip="Slow down for 10 seconds to double-check signs, units, and what the question actually asks (e.g., incorrect vs correct statement).",
        )
    if time_spent >= ideal_time * 1.6:
        return MistakeAnalysisItem(
            category="High-Time Trap + Conceptual Error",
            explanation=f"Spent {int(time_spent)}s (well above the {int(ideal_time)}s pace) on {q.topic} and still hit negative marking (-{q.negative_marks:g}).",
            tip=f"Revisit the step-by-step derivation for {q.topic} below to spot where your assumption or calculation diverged.",
        )
    return MistakeAnalysisItem(
        category="Conceptual / Calculation Gap",
        explanation=f"Selected `{selected}` instead of `{q.correct_answer}` in {q.topic}, costing {q.negative_marks:g} negative mark(s).",
        tip=f"Review '{q.key_concept or q.topic}' and note the trap option you picked in your mistake notebook.",
    )


def evaluate_attempt(paper: TestPaper, submission: AttemptSubmission) -> AttemptAnalysis:
    resp_map: Dict[str, QuestionResponseInput] = {r.question_id: r for r in submission.responses}
    n_q = max(1, len(paper.questions))
    ideal_time = (paper.duration_minutes * 60.0) / n_q

    q_results: List[QuestionResult] = []
    total_marks = 0.0
    max_marks = 0.0
    pos_earned = 0.0
    neg_lost = 0.0
    correct_cnt = partial_cnt = incorrect_cnt = unattempted_cnt = 0

    subj_buckets: Dict[SubjectType, List[QuestionResult]] = defaultdict(list)
    topic_buckets: Dict[Tuple[SubjectType, str], List[QuestionResult]] = defaultdict(list)

    for q in paper.questions:
        resp = resp_map.get(q.id)
        sel = resp.selected_answer if resp else None
        t_spent = float(resp.time_spent_seconds) if resp else 0.0

        status, marks = _score_question(q, sel)
        if marks == 0:
            marks = 0.0
        max_marks += float(q.positive_marks)
        total_marks += marks
        if marks > 0:
            pos_earned += marks
        elif marks < 0:
            neg_lost += abs(marks)

        if status == "correct":
            correct_cnt += 1
        elif status == "partial":
            partial_cnt += 1
        elif status == "incorrect":
            incorrect_cnt += 1
        else:
            unattempted_cnt += 1

        mistake = _diagnose_mistake(q, status, sel, t_spent, ideal_time)
        qr = QuestionResult(
            question_id=q.id,
            number=q.number,
            section=q.section,
            section_q_num=q.section_q_num,
            paragraph=q.paragraph,
            subject=q.subject,
            topic=q.topic,
            qtype=q.qtype,
            text=q.text,
            options=q.options,
            matrix=q.matrix,
            diagrams=q.diagrams,
            question_crop_url=q.question_crop_url,
            source_page=q.source_page,
            positive_marks=q.positive_marks,
            negative_marks=q.negative_marks,
            partial_marking=q.partial_marking,
            selected_answer=sel,
            correct_answer=q.correct_answer,
            status=status,
            marks_awarded=round(marks, 2),
            max_marks=float(q.positive_marks),
            time_spent_seconds=round(t_spent, 1),
            solution=q.solution,
            key_concept=q.key_concept,
            mistake_analysis=mistake,
        )
        q_results.append(qr)
        subj_buckets[q.subject].append(qr)
        topic_buckets[(q.subject, q.topic)].append(qr)

    attempted_total = correct_cnt + partial_cnt + incorrect_cnt
    pct = round((total_marks / max_marks) * 100.0, 1) if max_marks > 0 else 0.0
    accuracy = round(((correct_cnt + 0.5 * partial_cnt) / attempted_total) * 100.0, 1) if attempted_total > 0 else 0.0
    attempt_rate = round((attempted_total / len(paper.questions)) * 100.0, 1) if paper.questions else 0.0

    # Subject breakdown always ordered Physics -> Chemistry -> Mathematics for subjects present
    subj_order: List[SubjectType] = ["Physics", "Chemistry", "Mathematics"]
    subject_breakdown: List[SubjectBreakdown] = []
    for subj in subj_order:
        items = subj_buckets.get(subj)
        if not items:
            continue
        s_marks = round(sum(i.marks_awarded for i in items), 2)
        s_max = round(sum(i.max_marks for i in items), 2)
        s_cor = sum(1 for i in items if i.status == "correct")
        s_par = sum(1 for i in items if i.status == "partial")
        s_inc = sum(1 for i in items if i.status == "incorrect")
        s_una = sum(1 for i in items if i.status == "unattempted")
        s_att = s_cor + s_par + s_inc
        s_time = round(sum(i.time_spent_seconds for i in items), 1)
        subject_breakdown.append(
            SubjectBreakdown(
                subject=subj,
                marks_obtained=s_marks,
                max_marks=s_max,
                percentage=round((s_marks / s_max) * 100.0, 1) if s_max > 0 else 0.0,
                total_questions=len(items),
                attempted=s_att,
                correct=s_cor,
                partial=s_par,
                incorrect=s_inc,
                unattempted=s_una,
                accuracy_pct=round(((s_cor + 0.5 * s_par) / s_att) * 100.0, 1) if s_att > 0 else 0.0,
                avg_time_seconds=round(s_time / len(items), 1),
                total_time_seconds=s_time,
            )
        )

    # Topic diagnostics & weak topics
    topic_diagnostics: List[TopicDiagnostic] = []
    for (subj, topic), items in topic_buckets.items():
        t_marks = round(sum(i.marks_awarded for i in items), 2)
        t_max = round(sum(i.max_marks for i in items), 2)
        t_cor = sum(1 for i in items if i.status == "correct")
        t_par = sum(1 for i in items if i.status == "partial")
        t_inc = sum(1 for i in items if i.status == "incorrect")
        t_una = sum(1 for i in items if i.status == "unattempted")
        t_att = t_cor + t_par + t_inc
        t_acc = round(((t_cor + 0.5 * t_par) / t_att) * 100.0, 1) if t_att > 0 else 0.0
        t_avg_time = round(sum(i.time_spent_seconds for i in items) / len(items), 1)

        if t_inc > 0 and (t_acc < 55.0 or t_marks <= 0):
            strength = "Weak"
            rec = f"High priority: {t_inc} incorrect in {topic}. Re-solve wrong questions and review core formulas."
        elif t_att == 0 or t_acc < 75.0:
            strength = "Weak" if t_att == 0 else "Moderate"
            rec = (
                f"Unattempted topic ({topic}) — practice 10–15 timed PYQs to build confidence."
                if t_att == 0
                else f"Moderate accuracy ({t_acc}%) in {topic}; tighten calculation speed."
            )
        else:
            strength = "Strong"
            rec = f"Strong hold ({t_acc}% accuracy) in {topic}. Maintain speed."

        topic_diagnostics.append(
            TopicDiagnostic(
                topic=topic,
                subject=subj,
                total_questions=len(items),
                correct=t_cor,
                partial=t_par,
                incorrect=t_inc,
                unattempted=t_una,
                marks_obtained=t_marks,
                max_marks=t_max,
                accuracy_pct=t_acc,
                avg_time_seconds=t_avg_time,
                strength=strength,
                recommendation=rec,
            )
        )

    topic_diagnostics.sort(key=lambda d: (0 if d.strength == "Weak" else (1 if d.strength == "Moderate" else 2), d.accuracy_pct))
    weak_topics = [d for d in topic_diagnostics if d.strength == "Weak"]

    total_time = float(submission.total_time_seconds) if submission.total_time_seconds > 0 else sum(r.time_spent_seconds for r in q_results)
    avg_time_q = round(total_time / len(paper.questions), 1) if paper.questions else 0.0

    insights: List[str] = []
    if neg_lost > 0:
        insights.append(f"You lost {neg_lost:g} marks to negative marking across {incorrect_cnt} wrong question(s). Eliminating rushed guesses raises your score to {total_marks + neg_lost:g}/{max_marks:g}.")
    if weak_topics:
        top_weak = ", ".join(f"{w.topic} ({w.subject})" for w in weak_topics[:3])
        insights.append(f"Weak topics flagged for immediate revision: {top_weak}.")
    if subject_breakdown:
        best_s = max(subject_breakdown, key=lambda s: s.percentage)
        insights.append(f"Strongest subject: {best_s.subject} ({best_s.marks_obtained:g}/{best_s.max_marks:g}, {best_s.accuracy_pct}% accuracy).")

    return AttemptAnalysis(
        attempt_id=f"att-{uuid.uuid4().hex[:10]}",
        test_id=paper.id,
        test_title=paper.title,
        exam_type=paper.exam_type,
        student_name=submission.student_name or "JEE Aspirant",
        submitted_at=datetime.now(timezone.utc).isoformat(),
        total_marks=round(total_marks, 2),
        max_marks=round(max_marks, 2),
        percentage=pct,
        accuracy_pct=accuracy,
        attempt_rate_pct=attempt_rate,
        positive_marks_earned=round(pos_earned, 2),
        negative_marks_lost=round(neg_lost, 2),
        total_questions=len(paper.questions),
        correct_count=correct_cnt,
        partial_count=partial_cnt,
        incorrect_count=incorrect_cnt,
        unattempted_count=unattempted_cnt,
        total_time_seconds=round(total_time, 1),
        avg_time_per_question=avg_time_q,
        ideal_time_per_question=round(ideal_time, 1),
        subject_breakdown=subject_breakdown,
        topic_diagnostics=topic_diagnostics,
        weak_topics=weak_topics,
        question_results=q_results,
        summary_insights=insights,
    )
