"""Pydantic data models for JEE CBT Studio."""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional, Union
from pydantic import BaseModel, Field

ExamType = Literal["JEE_MAIN", "JEE_ADVANCED"]
QuestionType = Literal["SCQ", "MCQ", "NUMERICAL", "MATRIX"]
SubjectType = Literal["Physics", "Chemistry", "Mathematics"]
AnswerSource = Literal["pdf", "uploaded_key_pdf", "ai_gemini", "ai_solver", "manual", "missing"]
DifficultyType = Literal["Easy", "Moderate", "Hard"]


class DiagramItem(BaseModel):
    url: str
    caption: str = ""
    width: int = 0
    height: int = 0


class MatrixData(BaseModel):
    list1: List[str] = Field(default_factory=list)
    list2: List[str] = Field(default_factory=list)


class Question(BaseModel):
    id: str
    number: int
    section: str = ""
    section_q_num: Optional[int] = None
    paragraph: str = ""
    subject: SubjectType = "Physics"
    topic: str = "General"
    qtype: QuestionType = "SCQ"
    text: str
    options: Dict[str, str] = Field(default_factory=dict)
    matrix: Optional[MatrixData] = None
    diagrams: List[DiagramItem] = Field(default_factory=list)
    question_crop_url: Optional[str] = None
    source_page: int = 1
    positive_marks: float = 4.0
    negative_marks: float = 1.0
    partial_marking: bool = False
    correct_answer: Optional[Union[str, List[str], float, Dict[str, str]]] = None
    answer_source: AnswerSource = "missing"
    solution: str = ""
    key_concept: str = ""
    difficulty: DifficultyType = "Moderate"


class TestPaper(BaseModel):
    id: str
    title: str
    description: str = ""
    exam_type: ExamType = "JEE_MAIN"
    duration_minutes: int = 60
    time_source: Literal["pdf", "default_3.5_min_per_q", "manual"] = "default_3.5_min_per_q"
    marking_source: Literal["pdf", "default_jee", "manual"] = "default_jee"
    answer_key_source: str = "pending"
    pdf_filename: str = ""
    pdf_url: str = ""
    page_count: int = 1
    subjects: List[SubjectType] = Field(default_factory=lambda: ["Physics", "Chemistry", "Mathematics"])
    difficulty: DifficultyType = "Moderate"
    source_tag: Literal["Featured", "Community"] = "Community"
    published: bool = True
    attempts_count: int = 0
    avg_score_pct: float = 0.0
    created_at: str = ""
    questions: List[Question] = Field(default_factory=list)


class TestSummary(BaseModel):
    id: str
    title: str
    description: str = ""
    exam_type: ExamType
    duration_minutes: int
    time_source: str
    marking_source: str
    answer_key_source: str
    pdf_filename: str
    pdf_url: str
    page_count: int
    subjects: List[SubjectType]
    difficulty: DifficultyType
    source_tag: Literal["Featured", "Community"]
    published: bool
    attempts_count: int
    avg_score_pct: float
    created_at: str
    question_count: int
    diagram_count: int
    answered_key_count: int
    total_marks: float


class TestUpdateRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    exam_type: Optional[ExamType] = None
    duration_minutes: Optional[int] = None
    time_source: Optional[Literal["pdf", "default_3.5_min_per_q", "manual"]] = None
    marking_source: Optional[Literal["pdf", "default_jee", "manual"]] = None
    difficulty: Optional[DifficultyType] = None
    published: Optional[bool] = None
    questions: Optional[List[Question]] = None


class QuestionResponseInput(BaseModel):
    question_id: str
    selected_answer: Optional[Union[str, List[str], float, Dict[str, str]]] = None
    time_spent_seconds: float = 0.0
    marked_for_review: bool = False
    visited: bool = True


class AttemptSubmission(BaseModel):
    student_name: str = "JEE Aspirant"
    total_time_seconds: float = 0.0
    responses: List[QuestionResponseInput] = Field(default_factory=list)


class MistakeAnalysisItem(BaseModel):
    category: str
    explanation: str
    tip: str


class QuestionResult(BaseModel):
    question_id: str
    number: int
    section: str = ""
    section_q_num: Optional[int] = None
    paragraph: str = ""
    subject: SubjectType
    topic: str
    qtype: QuestionType
    text: str
    options: Dict[str, str]
    matrix: Optional[MatrixData] = None
    diagrams: List[DiagramItem] = Field(default_factory=list)
    question_crop_url: Optional[str] = None
    source_page: int = 1
    positive_marks: float
    negative_marks: float
    partial_marking: bool
    selected_answer: Optional[Union[str, List[str], float, Dict[str, str]]] = None
    correct_answer: Optional[Union[str, List[str], float, Dict[str, str]]] = None
    status: Literal["correct", "incorrect", "partial", "unattempted"]
    marks_awarded: float
    max_marks: float
    time_spent_seconds: float
    solution: str
    key_concept: str
    mistake_analysis: Optional[MistakeAnalysisItem] = None


class SubjectBreakdown(BaseModel):
    subject: SubjectType
    marks_obtained: float
    max_marks: float
    percentage: float
    total_questions: int
    attempted: int
    correct: int
    partial: int
    incorrect: int
    unattempted: int
    accuracy_pct: float
    avg_time_seconds: float
    total_time_seconds: float


class TopicDiagnostic(BaseModel):
    topic: str
    subject: SubjectType
    total_questions: int
    correct: int
    partial: int
    incorrect: int
    unattempted: int
    marks_obtained: float
    max_marks: float
    accuracy_pct: float
    avg_time_seconds: float
    strength: Literal["Weak", "Moderate", "Strong"]
    recommendation: str


class AttemptAnalysis(BaseModel):
    attempt_id: str
    test_id: str
    test_title: str
    exam_type: ExamType
    student_name: str
    submitted_at: str
    total_marks: float
    max_marks: float
    percentage: float
    accuracy_pct: float
    attempt_rate_pct: float
    positive_marks_earned: float
    negative_marks_lost: float
    total_questions: int
    correct_count: int
    partial_count: int
    incorrect_count: int
    unattempted_count: int
    total_time_seconds: float
    avg_time_per_question: float
    ideal_time_per_question: float
    subject_breakdown: List[SubjectBreakdown]
    topic_diagnostics: List[TopicDiagnostic]
    weak_topics: List[TopicDiagnostic]
    question_results: List[QuestionResult]
    summary_insights: List[str]
