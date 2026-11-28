export type ExamType = 'JEE_MAIN' | 'JEE_ADVANCED';
export type QuestionType = 'SCQ' | 'MCQ' | 'NUMERICAL' | 'MATRIX';
export type SubjectType = 'Physics' | 'Chemistry' | 'Mathematics';
export type DifficultyType = 'Easy' | 'Moderate' | 'Hard';

export interface DiagramItem {
  url: string;
  caption: string;
  width: number;
  height: number;
}

export interface MatrixData {
  list1: string[];
  list2: string[];
}

export type AnswerValue = string | string[] | number | Record<string, string> | null;

export interface Question {
  id: string;
  number: number;
  section?: string;
  section_q_num?: number | null;
  paragraph?: string;
  subject: SubjectType;
  topic: string;
  qtype: QuestionType;
  text: string;
  options: Record<string, string>;
  matrix?: MatrixData | null;
  diagrams: DiagramItem[];
  question_crop_url?: string | null;
  source_page: number;
  positive_marks: number;
  negative_marks: number;
  partial_marking: boolean;
  correct_answer: AnswerValue;
  answer_source: string;
  solution: string;
  key_concept: string;
  difficulty: DifficultyType;
}

export interface TestPaper {
  id: string;
  title: string;
  description: string;
  exam_type: ExamType;
  duration_minutes: number;
  time_source: 'pdf' | 'default_3.5_min_per_q' | 'manual';
  marking_source: 'pdf' | 'default_jee' | 'manual';
  answer_key_source: string;
  pdf_filename: string;
  pdf_url: string;
  page_count: number;
  subjects: SubjectType[];
  difficulty: DifficultyType;
  source_tag: 'Featured' | 'Community';
  published: boolean;
  attempts_count: number;
  avg_score_pct: number;
  created_at: string;
  questions: Question[];
}

export interface TestSummary {
  id: string;
  title: string;
  description: string;
  exam_type: ExamType;
  duration_minutes: number;
  time_source: string;
  marking_source: string;
  answer_key_source: string;
  pdf_filename: string;
  pdf_url: string;
  page_count: number;
  subjects: SubjectType[];
  difficulty: DifficultyType;
  source_tag: 'Featured' | 'Community';
  published: boolean;
  attempts_count: number;
  avg_score_pct: number;
  created_at: string;
  question_count: number;
  diagram_count: number;
  answered_key_count: number;
  total_marks: number;
}

export interface QuestionResponseInput {
  question_id: string;
  selected_answer: AnswerValue;
  time_spent_seconds: number;
  marked_for_review: boolean;
  visited: boolean;
}

export interface MistakeAnalysisItem {
  category: string;
  explanation: string;
  tip: string;
}

export interface QuestionResult {
  question_id: string;
  number: number;
  section?: string;
  section_q_num?: number | null;
  paragraph?: string;
  subject: SubjectType;
  topic: string;
  qtype: QuestionType;
  text: string;
  options: Record<string, string>;
  matrix?: MatrixData | null;
  diagrams: DiagramItem[];
  question_crop_url?: string | null;
  source_page: number;
  positive_marks: number;
  negative_marks: number;
  partial_marking: boolean;
  selected_answer: AnswerValue;
  correct_answer: AnswerValue;
  status: 'correct' | 'incorrect' | 'partial' | 'unattempted';
  marks_awarded: number;
  max_marks: number;
  time_spent_seconds: number;
  solution: string;
  key_concept: string;
  mistake_analysis?: MistakeAnalysisItem | null;
}

export interface SubjectBreakdown {
  subject: SubjectType;
  marks_obtained: number;
  max_marks: number;
  percentage: number;
  total_questions: number;
  attempted: number;
  correct: number;
  partial: number;
  incorrect: number;
  unattempted: number;
  accuracy_pct: number;
  avg_time_seconds: number;
  total_time_seconds: number;
}

export interface TopicDiagnostic {
  topic: string;
  subject: SubjectType;
  total_questions: number;
  correct: number;
  partial: number;
  incorrect: number;
  unattempted: number;
  marks_obtained: number;
  max_marks: number;
  accuracy_pct: number;
  avg_time_seconds: number;
  strength: 'Weak' | 'Moderate' | 'Strong';
  recommendation: string;
}

export interface AttemptAnalysis {
  attempt_id: string;
  test_id: string;
  test_title: string;
  exam_type: ExamType;
  student_name: string;
  submitted_at: string;
  total_marks: number;
  max_marks: number;
  percentage: number;
  accuracy_pct: number;
  attempt_rate_pct: number;
  positive_marks_earned: number;
  negative_marks_lost: number;
  total_questions: number;
  correct_count: number;
  partial_count: number;
  incorrect_count: number;
  unattempted_count: number;
  total_time_seconds: number;
  avg_time_per_question: number;
  ideal_time_per_question: number;
  subject_breakdown: SubjectBreakdown[];
  topic_diagnostics: TopicDiagnostic[];
  weak_topics: TopicDiagnostic[];
  question_results: QuestionResult[];
  summary_insights: string[];
}
