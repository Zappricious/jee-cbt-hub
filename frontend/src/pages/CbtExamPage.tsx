import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertCircle,
  BookOpen,
  ChevronLeft,
  ChevronRight,
  Clock,
  Eye,
  FileText,
  HelpCircle,
  ListChecks,
  Moon,
  PanelRightClose,
  PanelRightOpen,
  Send,
  Sun,
  User,
  ZoomIn,
} from 'lucide-react';
import { submitAttempt } from '../api';
import { MathRenderer } from '../components/MathRenderer';
import { PdfViewerDrawer } from '../components/PdfViewerDrawer';
import { useTheme } from '../context/ThemeContext';
import { AnswerValue, AttemptAnalysis, Question, SubjectType, TestPaper } from '../types';

type PaletteStatus = 'not_visited' | 'not_answered' | 'answered' | 'marked' | 'answered_marked';

interface QuestionState {
  answer: AnswerValue;
  visited: boolean;
  marked: boolean;
  timeSeconds: number;
}

interface CbtExamPageProps {
  paper: TestPaper;
  filterQuestionIds?: string[];
  onSubmitted: (analysis: AttemptAnalysis) => void;
  onExit: () => void;
}

function hasValidAnswer(val: AnswerValue): boolean {
  if (val === null || val === undefined) return false;
  if (typeof val === 'string') return val.trim() !== '';
  if (Array.isArray(val)) return val.length > 0;
  if (typeof val === 'object') return Object.keys(val).length > 0;
  return true;
}

function getPaletteStatus(st: QuestionState): PaletteStatus {
  if (!st.visited) return 'not_visited';
  const ans = hasValidAnswer(st.answer);
  if (ans && st.marked) return 'answered_marked';
  if (ans) return 'answered';
  if (st.marked) return 'marked';
  return 'not_answered';
}

function formatClock(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds));
  const hh = String(Math.floor(s / 3600)).padStart(2, '0');
  const mm = String(Math.floor((s % 3600) / 60)).padStart(2, '0');
  const ss = String(s % 60).padStart(2, '0');
  return `${hh}:${mm}:${ss}`;
}

export const CbtExamPage: React.FC<CbtExamPageProps> = ({
  paper,
  filterQuestionIds,
  onSubmitted,
  onExit,
}) => {
  const { theme, toggleTheme } = useTheme();

  const activeQuestions: Question[] = useMemo(() => {
    if (filterQuestionIds && filterQuestionIds.length > 0) {
      const set = new Set(filterQuestionIds);
      const filtered = paper.questions.filter((q) => set.has(q.id));
      if (filtered.length > 0) return filtered;
    }
    return paper.questions;
  }, [paper, filterQuestionIds]);

  const subjects: SubjectType[] = useMemo(() => {
    const order: SubjectType[] = ['Physics', 'Chemistry', 'Mathematics'];
    const present = order.filter((s) => activeQuestions.some((q) => q.subject === s));
    return present.length > 0 ? present : ['Physics'];
  }, [activeQuestions]);

  const [currentIdx, setCurrentIdx] = useState(0);
  const [qStates, setQStates] = useState<Record<string, QuestionState>>(() => {
    const init: Record<string, QuestionState> = {};
    activeQuestions.forEach((q, idx) => {
      init[q.id] = {
        answer: null,
        visited: idx === 0,
        marked: false,
        timeSeconds: 0,
      };
    });
    return init;
  });

  const [remainingSeconds, setRemainingSeconds] = useState(() =>
    Math.max(60, (filterQuestionIds?.length ? Math.round(filterQuestionIds.length * 3.5) : paper.duration_minutes) * 60),
  );
  const totalExamSeconds = useMemo(
    () => Math.max(60, (filterQuestionIds?.length ? Math.round(filterQuestionIds.length * 3.5) : paper.duration_minutes) * 60),
    [paper.duration_minutes, filterQuestionIds],
  );

  const [showPdfDrawer, setShowPdfDrawer] = useState(false);
  const [showPalette, setShowPalette] = useState(true);
  const [showPaperModal, setShowPaperModal] = useState(false);
  const [showInstrModal, setShowInstrModal] = useState(false);
  const [showSubmitModal, setShowSubmitModal] = useState(false);
  const [showOrigCrop, setShowOrigCrop] = useState(false);
  const [zoomImg, setZoomImg] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState('');

  const currentQ = activeQuestions[currentIdx] || activeQuestions[0];
  const currentIdRef = useRef<string>(currentQ?.id || '');
  currentIdRef.current = currentQ?.id || '';

  // Master 1-second timer + active per-question time tracker
  const autoSubmittedRef = useRef(false);
  useEffect(() => {
    const timer = window.setInterval(() => {
      setRemainingSeconds((prev) => {
        if (prev <= 1) {
          if (!autoSubmittedRef.current) {
            autoSubmittedRef.current = true;
            handleFinalSubmit();
          }
          return 0;
        }
        return prev - 1;
      });
      const qid = currentIdRef.current;
      if (qid) {
        setQStates((prev) => {
          const cur = prev[qid];
          if (!cur) return prev;
          return {
            ...prev,
            [qid]: { ...cur, timeSeconds: cur.timeSeconds + 1 },
          };
        });
      }
    }, 1000);
    return () => window.clearInterval(timer);
  }, []);

  const goToIndex = (targetIdx: number) => {
    if (targetIdx < 0 || targetIdx >= activeQuestions.length) return;
    const targetQ = activeQuestions[targetIdx];
    setQStates((prev) => ({
      ...prev,
      [targetQ.id]: {
        ...(prev[targetQ.id] || { answer: null, marked: false, timeSeconds: 0, visited: true }),
        visited: true,
      },
    }));
    setCurrentIdx(targetIdx);
    setShowOrigCrop(false);
  };

  const setAnswer = (val: AnswerValue) => {
    if (!currentQ) return;
    setQStates((prev) => ({
      ...prev,
      [currentQ.id]: {
        ...prev[currentQ.id],
        visited: true,
        answer: val,
      },
    }));
  };

  const handleToggleMcq = (optKey: string) => {
    if (!currentQ) return;
    const cur = qStates[currentQ.id]?.answer;
    const arr = Array.isArray(cur) ? [...cur] : [];
    const idx = arr.indexOf(optKey);
    if (idx >= 0) arr.splice(idx, 1);
    else arr.push(optKey);
    arr.sort();
    setAnswer(arr.length > 0 ? arr : null);
  };

  const handleToggleMatrixCell = (rowKey: string, colKey: string) => {
    if (!currentQ) return;
    const cur = qStates[currentQ.id]?.answer;
    const base: Record<string, string> =
      cur && typeof cur === 'object' && !Array.isArray(cur) ? { ...(cur as Record<string, string>) } : {};
    const existing = (base[rowKey] || '').toUpperCase().split('').filter(Boolean);
    const idx = existing.indexOf(colKey);
    if (idx >= 0) existing.splice(idx, 1);
    else existing.push(colKey);
    existing.sort();
    if (existing.length > 0) base[rowKey] = existing.join('');
    else delete base[rowKey];
    setAnswer(Object.keys(base).length > 0 ? base : null);
  };

  const handleVirtualKey = (key: string) => {
    const curStr = qStates[currentQ.id]?.answer !== null && qStates[currentQ.id]?.answer !== undefined
      ? String(qStates[currentQ.id].answer)
      : '';
    if (key === 'CLEAR') {
      setAnswer(null);
      return;
    }
    if (key === 'BACK') {
      const next = curStr.slice(0, -1);
      setAnswer(next === '' ? null : next);
      return;
    }
    if (key === '-') {
      if (curStr.startsWith('-')) setAnswer(curStr.slice(1) || null);
      else setAnswer('-' + curStr);
      return;
    }
    if (key === '.') {
      if (curStr.includes('.')) return;
      setAnswer((curStr === '' || curStr === '-' ? curStr + '0' : curStr) + '.');
      return;
    }
    if (curStr.length >= 12) return;
    setAnswer(curStr + key);
  };

  const handleSaveAndNext = () => {
    setQStates((prev) => ({
      ...prev,
      [currentQ.id]: { ...prev[currentQ.id], visited: true, marked: false },
    }));
    if (currentIdx + 1 < activeQuestions.length) goToIndex(currentIdx + 1);
  };

  const handleSaveAndMark = () => {
    setQStates((prev) => ({
      ...prev,
      [currentQ.id]: { ...prev[currentQ.id], visited: true, marked: true },
    }));
  };

  const handleMarkAndNext = () => {
    setQStates((prev) => ({
      ...prev,
      [currentQ.id]: { ...prev[currentQ.id], visited: true, marked: true },
    }));
    if (currentIdx + 1 < activeQuestions.length) goToIndex(currentIdx + 1);
  };

  const handleClearResponse = () => {
    setQStates((prev) => ({
      ...prev,
      [currentQ.id]: { ...prev[currentQ.id], answer: null, marked: false, visited: true },
    }));
  };

  const counts = useMemo(() => {
    const res = {
      not_visited: 0,
      not_answered: 0,
      answered: 0,
      marked: 0,
      answered_marked: 0,
    };
    activeQuestions.forEach((q) => {
      const st = qStates[q.id] || { answer: null, visited: false, marked: false, timeSeconds: 0 };
      res[getPaletteStatus(st)] += 1;
    });
    return res;
  }, [activeQuestions, qStates]);

  const handleFinalSubmit = async () => {
    if (submitting) return;
    setSubmitting(true);
    setSubmitError('');
    try {
      const responses = activeQuestions.map((q) => {
        const st = qStates[q.id] || { answer: null, visited: false, marked: false, timeSeconds: 0 };
        return {
          question_id: q.id,
          selected_answer: st.answer,
          time_spent_seconds: st.timeSeconds,
          marked_for_review: st.marked,
          visited: st.visited,
        };
      });
      const analysis = await submitAttempt(paper.id, {
        student_name: 'JEE Aspirant',
        total_time_seconds: Math.max(1, totalExamSeconds - remainingSeconds),
        responses,
      });
      onSubmitted(analysis);
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : 'Submission failed.');
      setSubmitting(false);
    }
  };

  if (!currentQ) {
    return (
      <div className="p-8 text-center">
        <p className="text-slate-600 dark:text-slate-300">No questions available in this paper.</p>
        <button type="button" onClick={onExit} className="mt-4 px-4 py-2 bg-blue-600 text-white rounded-lg">
          Back
        </button>
      </div>
    );
  }

  const curState = qStates[currentQ.id] || { answer: null, visited: true, marked: false, timeSeconds: 0 };
  const isAdv = paper.exam_type === 'JEE_ADVANCED';
  const timerUrgent = remainingSeconds < 300;
  const timerWarn = remainingSeconds < 900 && !timerUrgent;

  const subjectQuestions = activeQuestions
    .map((q, idx) => ({ q, idx }))
    .filter(({ q }) => q.subject === currentQ.subject);

  return (
    <div className="h-screen flex flex-col bg-slate-100 dark:bg-slate-950 text-slate-900 dark:text-slate-100 overflow-hidden">
      {/* Authentic NTA Header */}
      <header
        className={`shrink-0 px-3 sm:px-5 py-2 flex flex-wrap items-center justify-between gap-2 text-white shadow-md ${
          isAdv
            ? 'bg-gradient-to-r from-slate-900 via-indigo-950 to-slate-900'
            : 'bg-gradient-to-r from-blue-900 via-blue-800 to-indigo-900'
        }`}
      >
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-9 h-9 rounded-lg bg-white/15 border border-white/25 flex items-center justify-center shrink-0">
            <User className="w-5 h-5 text-white" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="text-xs sm:text-sm font-bold truncate max-w-[220px] sm:max-w-md">{paper.title}</span>
              <span className="hidden md:inline-block text-[10px] font-bold px-2 py-0.5 rounded bg-white/20 uppercase tracking-wider">
                {isAdv ? 'JEE (Advanced) CBT' : 'NTA JEE (Main) CBT'}
              </span>
            </div>
            <div className="text-[11px] text-blue-100/90 flex items-center gap-2">
              <span>Candidate: JEE Aspirant</span>
              <span>•</span>
              <span className="font-mono">SYS-ID: NTA-{paper.id.slice(-4).toUpperCase()}</span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1.5 sm:gap-2">
          <button
            type="button"
            onClick={() => setShowPdfDrawer((v) => !v)}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold transition ${
              showPdfDrawer ? 'bg-amber-400 text-slate-950' : 'bg-white/15 hover:bg-white/25 text-white'
            }`}
          >
            <FileText className="w-3.5 h-3.5" />
            <span>{showPdfDrawer ? 'Hide PDF' : 'View PDF'}</span>
          </button>

          <button
            type="button"
            onClick={() => setShowPaperModal(true)}
            title="Question Paper"
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-white/15 hover:bg-white/25 text-xs font-semibold"
          >
            <BookOpen className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Question Paper</span>
          </button>

          <button
            type="button"
            onClick={() => setShowInstrModal(true)}
            title="Instructions"
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-white/15 hover:bg-white/25 text-xs font-semibold"
          >
            <HelpCircle className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Instructions</span>
          </button>

          <button
            type="button"
            onClick={toggleTheme}
            aria-label="Toggle CBT Theme"
            className="p-1.5 rounded-lg bg-white/15 hover:bg-white/25"
          >
            {theme === 'dark' ? <Sun className="w-4 h-4 text-amber-300" /> : <Moon className="w-4 h-4 text-white" />}
          </button>

          <div
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg font-mono text-sm font-bold border ${
              timerUrgent
                ? 'bg-red-600 border-red-300 animate-pulse text-white'
                : timerWarn
                ? 'bg-amber-500 border-amber-200 text-slate-950'
                : 'bg-slate-950/60 border-white/25 text-white'
            }`}
          >
            <Clock className="w-4 h-4" />
            <span>{formatClock(remainingSeconds)}</span>
          </div>

          <button
            type="button"
            onClick={() => setShowPalette((v) => !v)}
            title="Toggle Question Palette"
            className="p-1.5 rounded-lg bg-white/15 hover:bg-white/25 lg:hidden"
          >
            {showPalette ? <PanelRightClose className="w-4 h-4" /> : <PanelRightOpen className="w-4 h-4" />}
          </button>
        </div>
      </header>

      {/* Subject Tabs Bar */}
      <div className="shrink-0 bg-white dark:bg-slate-900 border-b border-slate-300 dark:border-slate-800 px-3 sm:px-5 flex items-center justify-between gap-2">
        <div className="flex items-center gap-1 overflow-x-auto py-1.5">
          {subjects.map((subj) => {
            const firstIdx = activeQuestions.findIndex((q) => q.subject === subj);
            const subjCount = activeQuestions.filter((q) => q.subject === subj).length;
            const active = currentQ.subject === subj;
            return (
              <button
                key={subj}
                type="button"
                onClick={() => firstIdx >= 0 && goToIndex(firstIdx)}
                className={`px-3.5 py-1.5 rounded-lg text-xs sm:text-sm font-bold transition whitespace-nowrap flex items-center gap-1.5 ${
                  active
                    ? 'bg-blue-600 text-white shadow-sm'
                    : 'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700'
                }`}
              >
                <span>{subj}</span>
                <span
                  className={`text-[10px] px-1.5 py-0.5 rounded-full ${
                    active ? 'bg-white/20 text-white' : 'bg-slate-200 dark:bg-slate-700 text-slate-600 dark:text-slate-300'
                  }`}
                >
                  {subjCount}
                </span>
              </button>
            );
          })}
        </div>

        <button
          type="button"
          onClick={onExit}
          className="text-xs font-medium text-slate-500 hover:text-red-600 dark:text-slate-400 shrink-0"
        >
          Exit CBT
        </button>
      </div>

      {/* Main Split Workspace */}
      <div className="flex-1 flex min-h-0 overflow-hidden">
        {/* Question Area + Bottom NTA Action Bar */}
        <div className="flex-1 flex flex-col min-w-0 min-h-0 bg-white dark:bg-slate-900">
          {/* Question Subheader */}
          <div className="shrink-0 px-4 sm:px-6 py-2.5 border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/80 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5 flex-wrap">
              <span className="font-extrabold text-sm sm:text-base text-slate-900 dark:text-white">
                Question No. {currentQ.number}
              </span>
              {currentQ.section && (
                <span className="text-[11px] font-bold px-2 py-0.5 rounded bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-200">
                  {currentQ.section}
                  {currentQ.section_q_num && currentQ.section_q_num !== currentQ.number ? ` • Q.${currentQ.section_q_num}` : ''}
                </span>
              )}
              <span className="text-[11px] font-bold px-2 py-0.5 rounded bg-indigo-100 dark:bg-indigo-950 text-indigo-700 dark:text-indigo-300">
                {currentQ.qtype === 'SCQ'
                  ? 'Single Correct'
                  : currentQ.qtype === 'MCQ'
                  ? 'One or More Correct'
                  : currentQ.qtype === 'NUMERICAL'
                  ? 'Numerical Value'
                  : 'Matrix Match'}
              </span>
              <span className="hidden sm:inline-block text-xs text-slate-500 dark:text-slate-400">
                {currentQ.topic}
              </span>
            </div>

            <div className="flex items-center gap-2 text-xs">
              <span className="font-mono font-bold px-2 py-0.5 rounded bg-emerald-100 dark:bg-emerald-950/70 text-emerald-700 dark:text-emerald-300">
                +{currentQ.positive_marks}
              </span>
              <span className="font-mono font-bold px-2 py-0.5 rounded bg-red-100 dark:bg-red-950/70 text-red-700 dark:text-red-300">
                -{currentQ.negative_marks}
              </span>
              {currentQ.partial_marking && (
                <span className="hidden md:inline-block text-[11px] font-semibold px-2 py-0.5 rounded bg-amber-100 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300">
                  Partial Marking
                </span>
              )}
              {currentQ.question_crop_url && (
                <button
                  type="button"
                  onClick={() => setShowOrigCrop((v) => !v)}
                  className="inline-flex items-center gap-1 px-2 py-1 rounded border border-slate-300 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  <Eye className="w-3.5 h-3.5" />
                  <span>{showOrigCrop ? 'Hide Crop' : 'Original Crop'}</span>
                </button>
              )}
            </div>
          </div>

          {/* Scrollable Question Body */}
          <div className="flex-1 overflow-y-auto px-4 sm:px-8 py-5 space-y-5">
            {currentQ.paragraph && (
              <div className="p-4 rounded-xl border border-indigo-200 dark:border-indigo-900/70 bg-indigo-50/50 dark:bg-indigo-950/30 space-y-1.5">
                <div className="text-xs font-extrabold uppercase tracking-wider text-indigo-700 dark:text-indigo-300">
                  Comprehension Passage
                </div>
                <div className="text-sm text-slate-800 dark:text-slate-200 leading-relaxed">
                  <MathRenderer content={currentQ.paragraph} />
                </div>
              </div>
            )}

            <div className="text-base sm:text-[1.03rem] text-slate-900 dark:text-slate-100 leading-relaxed">
              <MathRenderer content={currentQ.text} />
            </div>

            {currentQ.diagrams.length > 0 && (
              <div className="flex flex-wrap gap-4">
                {currentQ.diagrams.map((d, i) => (
                  <button
                    key={i}
                    type="button"
                    onClick={() => setZoomImg(d.url)}
                    className="group relative rounded-xl border border-slate-200 dark:border-slate-700 bg-white p-3 shadow-sm hover:border-blue-500 transition"
                  >
                    <img
                      src={d.url}
                      alt={d.caption || `Question Diagram ${i + 1}`}
                      className="max-h-56 object-contain rounded"
                    />
                    <span className="mt-1.5 flex items-center justify-center gap-1 text-[11px] font-medium text-slate-500">
                      <ZoomIn className="w-3.5 h-3.5" /> Click to zoom diagram
                    </span>
                  </button>
                ))}
              </div>
            )}

            {showOrigCrop && currentQ.question_crop_url && (
              <div className="p-3 rounded-xl border border-dashed border-blue-400 bg-slate-50 dark:bg-slate-950">
                <div className="text-xs font-semibold text-blue-600 dark:text-blue-400 mb-2">
                  Original PDF Snapshot (Page {currentQ.source_page})
                </div>
                <img
                  src={currentQ.question_crop_url}
                  alt={`Original Q.${currentQ.number}`}
                  className="max-h-72 object-contain rounded bg-white border border-slate-200"
                />
              </div>
            )}

            {/* Answer Controls */}
            {currentQ.qtype === 'SCQ' && (
              <div className="space-y-2.5 pt-2 max-w-2xl">
                {Object.entries(currentQ.options).map(([key, val]) => {
                  const selected = curState.answer === key;
                  return (
                    <label
                      key={key}
                      onClick={() => setAnswer(key)}
                      className={`flex items-start gap-3 p-3.5 rounded-xl border-2 cursor-pointer transition ${
                        selected
                          ? 'border-blue-600 bg-blue-50/80 dark:bg-blue-950/50 dark:border-blue-500'
                          : 'border-slate-200 dark:border-slate-800 hover:border-slate-300 dark:hover:border-slate-700 bg-white dark:bg-slate-900'
                      }`}
                    >
                      <input
                        type="radio"
                        name={`q-${currentQ.id}`}
                        checked={selected}
                        onChange={() => setAnswer(key)}
                        className="mt-1 w-4 h-4 text-blue-600"
                      />
                      <span className="font-bold text-sm text-blue-700 dark:text-blue-400 shrink-0">({key})</span>
                      <div className="text-sm text-slate-800 dark:text-slate-100">
                        <MathRenderer content={val} />
                      </div>
                    </label>
                  );
                })}
              </div>
            )}

            {currentQ.qtype === 'MCQ' && (
              <div className="space-y-2.5 pt-2 max-w-2xl">
                <div className="text-xs font-semibold text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 px-3 py-1.5 rounded-lg inline-block">
                  Select one or more correct options. {currentQ.partial_marking ? 'JEE Advanced partial marking (+4/+3/+2/+1/-2) applies.' : ''}
                </div>
                {Object.entries(currentQ.options).map(([key, val]) => {
                  const selected = Array.isArray(curState.answer) && curState.answer.includes(key);
                  return (
                    <label
                      key={key}
                      className={`flex items-start gap-3 p-3.5 rounded-xl border-2 cursor-pointer transition ${
                        selected
                          ? 'border-blue-600 bg-blue-50/80 dark:bg-blue-950/50 dark:border-blue-500'
                          : 'border-slate-200 dark:border-slate-800 hover:border-slate-300 dark:hover:border-slate-700 bg-white dark:bg-slate-900'
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={selected}
                        onChange={() => handleToggleMcq(key)}
                        className="mt-1 w-4 h-4 rounded text-blue-600"
                      />
                      <span className="font-bold text-sm text-blue-700 dark:text-blue-400 shrink-0">({key})</span>
                      <div className="text-sm text-slate-800 dark:text-slate-100">
                        <MathRenderer content={val} />
                      </div>
                    </label>
                  );
                })}
              </div>
            )}

            {currentQ.qtype === 'NUMERICAL' && (
              <div className="pt-2 max-w-xs space-y-3">
                <label className="block text-xs font-semibold text-slate-600 dark:text-slate-400">
                  Enter Numerical / Integer Answer
                </label>
                <input
                  type="text"
                  value={curState.answer !== null && curState.answer !== undefined ? String(curState.answer) : ''}
                  onChange={(e) => {
                    const v = e.target.value;
                    if (/^-?\d*\.?\d*$/.test(v)) {
                      setAnswer(v === '' ? null : v);
                    }
                  }}
                  placeholder="Use keypad or keyboard"
                  className="w-full px-4 py-2.5 rounded-xl border-2 border-blue-500 bg-slate-50 dark:bg-slate-800 font-mono text-lg font-bold text-slate-900 dark:text-white tracking-wider"
                />
                {/* Authentic NTA Virtual Numeric Keypad */}
                <div className="p-3 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-100 dark:bg-slate-800/80 grid grid-cols-3 gap-2">
                  {['7', '8', '9', '4', '5', '6', '1', '2', '3', '0', '.', '-'].map((k) => (
                    <button
                      key={k}
                      type="button"
                      onClick={() => handleVirtualKey(k)}
                      className="py-2 rounded-lg bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 font-mono font-bold text-sm hover:bg-blue-50 dark:hover:bg-slate-700 active:scale-95 transition"
                    >
                      {k}
                    </button>
                  ))}
                  <button
                    type="button"
                    onClick={() => handleVirtualKey('BACK')}
                    className="col-span-2 py-2 rounded-lg bg-amber-100 dark:bg-amber-950/70 border border-amber-300 dark:border-amber-800 text-xs font-bold text-amber-900 dark:text-amber-200 hover:bg-amber-200"
                  >
                    Backspace
                  </button>
                  <button
                    type="button"
                    onClick={() => handleVirtualKey('CLEAR')}
                    className="py-2 rounded-lg bg-red-100 dark:bg-red-950/70 border border-red-300 dark:border-red-800 text-xs font-bold text-red-700 dark:text-red-200 hover:bg-red-200"
                  >
                    Clear All
                  </button>
                </div>
              </div>
            )}

            {currentQ.qtype === 'MATRIX' && (
              <div className="space-y-5 pt-2 max-w-4xl">
                {currentQ.matrix && (currentQ.matrix.list1.length > 0 || currentQ.matrix.list2.length > 0) && (
                  <div className="overflow-x-auto rounded-xl border border-slate-300 dark:border-slate-700">
                    <table className="w-full text-sm text-left border-collapse">
                      <thead>
                        <tr className="bg-slate-100 dark:bg-slate-800 border-b border-slate-300 dark:border-slate-700">
                          <th className="px-4 py-2.5 font-bold text-slate-800 dark:text-slate-100 border-r border-slate-300 dark:border-slate-700 w-1/3">
                            Column-I
                          </th>
                          <th className="px-4 py-2.5 font-bold text-slate-800 dark:text-slate-100">Column-II</th>
                        </tr>
                      </thead>
                      <tbody>
                        {Array.from({
                          length: Math.max(currentQ.matrix.list1.length, currentQ.matrix.list2.length),
                        }).map((_, rIdx) => (
                          <tr key={rIdx} className="border-b last:border-b-0 border-slate-200 dark:border-slate-800">
                            <td className="px-4 py-2.5 align-top border-r border-slate-200 dark:border-slate-800 text-slate-800 dark:text-slate-100">
                              {currentQ.matrix?.list1[rIdx] ? <MathRenderer content={currentQ.matrix.list1[rIdx]} /> : null}
                            </td>
                            <td className="px-4 py-2.5 align-top text-slate-800 dark:text-slate-100">
                              {currentQ.matrix?.list2[rIdx] ? <MathRenderer content={currentQ.matrix.list2[rIdx]} /> : null}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                <div className="p-4 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/60 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-bold text-slate-700 dark:text-slate-200">
                      Select Matching Entries (one or more per row):
                    </span>
                    <span className="text-xs font-mono font-bold text-blue-600 dark:text-blue-400">
                      {curState.answer && typeof curState.answer === 'object' && !Array.isArray(curState.answer)
                        ? Object.entries(curState.answer as Record<string, string>)
                            .map(([k, v]) => `${k}→${v}`)
                            .join(', ')
                        : 'No pairs selected'}
                    </span>
                  </div>
                  <div className="grid grid-cols-6 gap-2 max-w-md text-center text-xs font-bold">
                    <div />
                    {['P', 'Q', 'R', 'S', 'T'].map((cKey) => (
                      <div key={cKey} className="py-1 text-slate-600 dark:text-slate-300">
                        ({cKey})
                      </div>
                    ))}
                    {['A', 'B', 'C', 'D'].map((rKey) => {
                      const rowVal =
                        curState.answer && typeof curState.answer === 'object' && !Array.isArray(curState.answer)
                          ? ((curState.answer as Record<string, string>)[rKey] || '')
                          : '';
                      return (
                        <React.Fragment key={rKey}>
                          <div className="flex items-center justify-center font-bold text-blue-700 dark:text-blue-400">
                            ({rKey})
                          </div>
                          {['P', 'Q', 'R', 'S', 'T'].map((cKey) => {
                            const checked = rowVal.includes(cKey);
                            return (
                              <button
                                key={`${rKey}-${cKey}`}
                                type="button"
                                aria-label={`Matrix ${rKey}-${cKey}`}
                                onClick={() => handleToggleMatrixCell(rKey, cKey)}
                                className={`py-2 rounded-lg border-2 font-mono font-bold transition ${
                                  checked
                                    ? 'bg-blue-600 border-blue-600 text-white shadow-sm'
                                    : 'bg-white dark:bg-slate-900 border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-300 hover:border-blue-400'
                                }`}
                              >
                                {cKey}
                              </button>
                            );
                          })}
                        </React.Fragment>
                      );
                    })}
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Authentic NTA Bottom Action Bar */}
          <div className="shrink-0 px-3 sm:px-6 py-3 border-t border-slate-300 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/95 flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={handleSaveAndNext}
                className="px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shadow-sm"
              >
                Save &amp; Next
              </button>
              <button
                type="button"
                onClick={handleClearResponse}
                className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-xs font-semibold"
              >
                Clear Response
              </button>
              <button
                type="button"
                onClick={handleSaveAndMark}
                className="px-3 py-2 rounded-lg bg-amber-500 hover:bg-amber-600 text-slate-950 text-xs font-bold"
              >
                Save &amp; Mark for Review
              </button>
              <button
                type="button"
                onClick={handleMarkAndNext}
                className="px-3 py-2 rounded-lg bg-purple-600 hover:bg-purple-700 text-white text-xs font-bold"
              >
                Mark for Review &amp; Next
              </button>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => goToIndex(currentIdx - 1)}
                disabled={currentIdx <= 0}
                className="inline-flex items-center gap-1 px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 disabled:opacity-40 text-xs font-semibold"
              >
                <ChevronLeft className="w-3.5 h-3.5" />
                <span>Previous</span>
              </button>
              <button
                type="button"
                onClick={() => goToIndex(currentIdx + 1)}
                disabled={currentIdx >= activeQuestions.length - 1}
                className="inline-flex items-center gap-1 px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 disabled:opacity-40 text-xs font-semibold"
              >
                <span>Next</span>
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </div>

        {/* Single Responsive View PDF Split Drawer */}
        {showPdfDrawer && (
          <div className="fixed inset-0 z-50 md:static md:z-auto md:w-[38%] md:min-w-[320px] md:max-w-[540px] bg-black/60 md:bg-transparent flex flex-col">
            <PdfViewerDrawer
              open={showPdfDrawer}
              onClose={() => setShowPdfDrawer(false)}
              testId={paper.id}
              title={paper.title}
              pageCount={paper.page_count}
              initialPage={currentQ.source_page}
            />
          </div>
        )}

        {/* Right Collapsible NTA Question Palette */}
        {showPalette && (
          <aside className="w-72 shrink-0 border-l border-slate-300 dark:border-slate-800 bg-slate-50 dark:bg-slate-900 flex flex-col">
            {/* Legend */}
            <div className="p-3 border-b border-slate-200 dark:border-slate-800 grid grid-cols-2 gap-2 text-[11px]">
              <div className="flex items-center gap-2">
                <span className="nta-btn nta-not-visited !w-7 !h-6 !text-[10px]">{counts.not_visited}</span>
                <span>Not Visited</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="nta-btn nta-not-answered !w-7 !h-6 !text-[10px]">{counts.not_answered}</span>
                <span>Not Answered</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="nta-btn nta-answered !w-7 !h-6 !text-[10px]">{counts.answered}</span>
                <span>Answered</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="nta-btn nta-marked !w-7 !h-7 !text-[10px]">{counts.marked}</span>
                <span>Marked</span>
              </div>
              <div className="col-span-2 flex items-center gap-2 pt-0.5">
                <span className="nta-btn nta-answered-marked !w-7 !h-7 !text-[10px] shrink-0">{counts.answered_marked}</span>
                <span className="leading-tight">Answered &amp; Marked for Review (Evaluated)</span>
              </div>
            </div>

            {/* Palette Grid */}
            <div className="flex-1 overflow-y-auto p-3 space-y-2.5">
              <div className="text-xs font-bold uppercase tracking-wider text-blue-700 dark:text-blue-400">
                {currentQ.subject} Palette
              </div>
              <div className="grid grid-cols-5 gap-2">
                {subjectQuestions.map(({ q, idx }) => {
                  const st = qStates[q.id] || { answer: null, visited: false, marked: false, timeSeconds: 0 };
                  const status = getPaletteStatus(st);
                  const cls =
                    status === 'answered_marked'
                      ? 'nta-answered-marked'
                      : status === 'answered'
                      ? 'nta-answered'
                      : status === 'marked'
                      ? 'nta-marked'
                      : status === 'not_answered'
                      ? 'nta-not-answered'
                      : 'nta-not-visited';
                  const isCurrent = idx === currentIdx;
                  return (
                    <button
                      key={q.id}
                      type="button"
                      onClick={() => goToIndex(idx)}
                      className={`nta-btn ${cls} ${isCurrent ? 'ring-2 ring-blue-500 ring-offset-2 dark:ring-offset-slate-900' : ''}`}
                    >
                      {q.number}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="p-3 border-t border-slate-200 dark:border-slate-800">
              <button
                type="button"
                onClick={() => setShowSubmitModal(true)}
                className="w-full py-2.5 px-4 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-bold text-sm flex items-center justify-center gap-2 shadow-sm"
              >
                <Send className="w-4 h-4" />
                <span>Submit Test</span>
              </button>
            </div>
          </aside>
        )}
      </div>

      {/* Question Paper Overview Modal */}
      {showPaperModal && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-2xl max-w-3xl w-full max-h-[85vh] flex flex-col shadow-2xl">
            <div className="p-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
              <h3 className="font-bold text-base flex items-center gap-2">
                <ListChecks className="w-5 h-5 text-blue-600" /> Full Question Paper
              </h3>
              <button type="button" onClick={() => setShowPaperModal(false)} className="text-sm font-semibold text-blue-600">
                Close
              </button>
            </div>
            <div className="p-5 overflow-y-auto space-y-4">
              {activeQuestions.map((q, idx) => (
                <div
                  key={q.id}
                  onClick={() => {
                    goToIndex(idx);
                    setShowPaperModal(false);
                  }}
                  className="p-3.5 rounded-xl border border-slate-200 dark:border-slate-800 hover:border-blue-500 cursor-pointer space-y-1.5"
                >
                  <div className="flex items-center justify-between text-xs font-bold text-blue-600 dark:text-blue-400">
                    <span>Q.{q.number} — {q.subject} ({q.qtype})</span>
                    <span>+{q.positive_marks} / -{q.negative_marks}</span>
                  </div>
                  <div className="text-sm">
                    <MathRenderer content={q.text} />
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Instructions Modal */}
      {showInstrModal && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-2xl max-w-xl w-full p-6 shadow-2xl space-y-3">
            <h3 className="font-bold text-lg">NTA JEE CBT Instructions</h3>
            <ul className="text-xs sm:text-sm space-y-2 text-slate-600 dark:text-slate-300 list-disc pl-5">
              <li>Use <strong>Save &amp; Next</strong> to save your response and advance to the next question.</li>
              <li><strong>Answered &amp; Marked for Review</strong> responses ARE evaluated during final scoring, matching NTA guidelines.</li>
              <li>For Numerical Value questions, use either your keyboard or the on-screen NTA numeric keypad.</li>
              <li>Click <strong>View PDF</strong> anytime to inspect the original uploaded question paper alongside the exam.</li>
            </ul>
            <div className="pt-2 flex justify-end">
              <button
                type="button"
                onClick={() => setShowInstrModal(false)}
                className="px-4 py-2 rounded-xl bg-blue-600 text-white text-xs font-bold"
              >
                Got It
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Submit Confirmation Modal */}
      {showSubmitModal && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-2xl max-w-lg w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-center gap-2.5">
              <AlertCircle className="w-6 h-6 text-blue-600" />
              <h3 className="font-bold text-lg">Submit Examination?</h3>
            </div>
            <div className="grid grid-cols-2 gap-2 text-xs bg-slate-50 dark:bg-slate-800 p-4 rounded-xl">
              <div>Total Questions: <strong>{activeQuestions.length}</strong></div>
              <div>Answered: <strong className="text-emerald-600">{counts.answered + counts.answered_marked}</strong></div>
              <div>Not Answered: <strong className="text-red-600">{counts.not_answered}</strong></div>
              <div>Not Visited: <strong>{counts.not_visited}</strong></div>
              <div className="col-span-2">Marked (Unanswered): <strong className="text-purple-600">{counts.marked}</strong></div>
            </div>
            {submitError && <div className="text-xs text-red-600">{submitError}</div>}
            <div className="flex justify-end gap-2.5">
              <button
                type="button"
                onClick={() => setShowSubmitModal(false)}
                className="px-4 py-2 rounded-xl border border-slate-300 dark:border-slate-700 text-xs font-semibold"
              >
                Resume Test
              </button>
              <button
                type="button"
                disabled={submitting}
                onClick={handleFinalSubmit}
                className="px-5 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold"
              >
                {submitting ? 'Evaluating...' : 'Confirm & Submit'}
              </button>
            </div>
          </div>
        </div>
      )}

      {zoomImg && (
        <div
          onClick={() => setZoomImg(null)}
          className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-6 cursor-zoom-out"
        >
          <img src={zoomImg} alt="Zoomed Diagram" className="max-h-[88vh] max-w-[92vw] rounded-xl bg-white p-3 shadow-2xl" />
        </div>
      )}
    </div>
  );
};
