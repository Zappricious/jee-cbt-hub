import { AttemptAnalysis, QuestionResponseInput, TestPaper, TestSummary } from './types';

function getGeminiHeaders(): Record<string, string> {
  const key = localStorage.getItem('jee_gemini_key') || '';
  return key ? { 'X-Gemini-Key': key } : {};
}

async function handleJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      msg = data.detail || msg;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export async function uploadPdfTest(params: {
  file: File;
  answerKeyFile?: File | null;
  title?: string;
  examType?: string;
  autoGenerateAnswers?: boolean;
}): Promise<TestPaper> {
  const fd = new FormData();
  fd.append('file', params.file);
  if (params.answerKeyFile) fd.append('answer_key_file', params.answerKeyFile);
  if (params.title) fd.append('title', params.title);
  if (params.examType) fd.append('exam_type', params.examType);
  fd.append('auto_generate_answers', params.autoGenerateAnswers ? 'true' : 'false');

  const res = await fetch('/api/tests/upload', {
    method: 'POST',
    headers: getGeminiHeaders(),
    body: fd,
  });
  return handleJson<TestPaper>(res);
}

export async function fetchTests(filters?: {
  search?: string;
  exam_type?: string;
  subject?: string;
  difficulty?: string;
  sort?: string;
}): Promise<TestSummary[]> {
  const qs = new URLSearchParams();
  if (filters?.search) qs.set('search', filters.search);
  if (filters?.exam_type) qs.set('exam_type', filters.exam_type);
  if (filters?.subject) qs.set('subject', filters.subject);
  if (filters?.difficulty) qs.set('difficulty', filters.difficulty);
  if (filters?.sort) qs.set('sort', filters.sort);
  const res = await fetch(`/api/tests?${qs.toString()}`);
  return handleJson<TestSummary[]>(res);
}

export async function fetchTest(testId: string): Promise<TestPaper> {
  const res = await fetch(`/api/tests/${encodeURIComponent(testId)}`);
  return handleJson<TestPaper>(res);
}

export async function updateTest(testId: string, payload: Partial<TestPaper>): Promise<TestPaper> {
  const res = await fetch(`/api/tests/${encodeURIComponent(testId)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return handleJson<TestPaper>(res);
}

export async function deleteTest(testId: string): Promise<void> {
  const res = await fetch(`/api/tests/${encodeURIComponent(testId)}`, { method: 'DELETE' });
  await handleJson(res);
}

export async function uploadAnswerKeyPdf(testId: string, file: File): Promise<TestPaper> {
  const fd = new FormData();
  fd.append('file', file);
  const res = await fetch(`/api/tests/${encodeURIComponent(testId)}/answer-key-pdf`, {
    method: 'POST',
    body: fd,
  });
  return handleJson<TestPaper>(res);
}

export async function generateAnswers(testId: string, force = false): Promise<TestPaper> {
  const res = await fetch(`/api/tests/${encodeURIComponent(testId)}/generate-answers?force=${force}`, {
    method: 'POST',
    headers: getGeminiHeaders(),
  });
  return handleJson<TestPaper>(res);
}

export async function submitAttempt(
  testId: string,
  payload: {
    student_name: string;
    total_time_seconds: number;
    responses: QuestionResponseInput[];
  },
): Promise<AttemptAnalysis> {
  const res = await fetch(`/api/tests/${encodeURIComponent(testId)}/submit`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return handleJson<AttemptAnalysis>(res);
}

export async function fetchAttempt(attemptId: string): Promise<AttemptAnalysis> {
  const res = await fetch(`/api/attempts/${encodeURIComponent(attemptId)}`);
  return handleJson<AttemptAnalysis>(res);
}
