import React, { useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  Eye,
  FileText,
  Image as ImageIcon,
  Play,
  Save,
  Sparkles,
  Upload,
  ZoomIn,
} from 'lucide-react';
import { generateAnswers, updateTest, uploadAnswerKeyPdf } from '../api';
import { MathRenderer } from '../components/MathRenderer';
import { ExamType, Question, TestPaper } from '../types';

interface ConfigureTestPageProps {
  paper: TestPaper;
  onPaperUpdated: (paper: TestPaper) => void;
  onStartExam: (paper: TestPaper) => void;
  onBackToLibrary: () => void;
}

export const ConfigureTestPage: React.FC<ConfigureTestPageProps> = ({
  paper,
  onPaperUpdated,
  onStartExam,
  onBackToLibrary,
}) => {
  const [draft, setDraft] = useState<TestPaper>(paper);
  const [saving, setSaving] = useState(false);
  const [busyAk, setBusyAk] = useState(false);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');
  const [zoomImg, setZoomImg] = useState<string | null>(null);
  const [showCropFor, setShowCropFor] = useState<Record<string, boolean>>({});

  const answeredCount = draft.questions.filter(
    (q) => q.correct_answer !== null && q.correct_answer !== '' && !(Array.isArray(q.correct_answer) && q.correct_answer.length === 0),
  ).length;

  const handleSave = async (launchAfter = false) => {
    setSaving(true);
    setErr('');
    setMsg('');
    try {
      const updated = await updateTest(draft.id, {
        title: draft.title,
        description: draft.description,
        exam_type: draft.exam_type,
        duration_minutes: draft.duration_minutes,
        time_source: draft.time_source,
        marking_source: draft.marking_source,
        difficulty: draft.difficulty,
        published: draft.published,
        questions: draft.questions,
      });
      setDraft(updated);
      onPaperUpdated(updated);
      setMsg('Saved test configuration to Library.');
      if (launchAfter) {
        onStartExam(updated);
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Save failed');
    } finally {
      setSaving(false);
    }
  };

  const handleKeyPdfUpload = async (file: File) => {
    setBusyAk(true);
    setErr('');
    setMsg('');
    try {
      const updated = await uploadAnswerKeyPdf(draft.id, file);
      setDraft(updated);
      onPaperUpdated(updated);
      setMsg('Answer Key PDF parsed and applied!');
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Failed to parse answer key PDF.');
    } finally {
      setBusyAk(false);
    }
  };

  const handleAiGenerate = async () => {
    setBusyAk(true);
    setErr('');
    setMsg('');
    try {
      const updated = await generateAnswers(draft.id, false);
      setDraft(updated);
      onPaperUpdated(updated);
      setMsg('AI Answer Key & Step-by-Step Solutions generated!');
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'AI generation failed.');
    } finally {
      setBusyAk(false);
    }
  };

  const updateQuestion = (idx: number, patch: Partial<Question>) => {
    setDraft((prev) => {
      const qs = [...prev.questions];
      qs[idx] = { ...qs[idx], ...patch };
      return { ...prev, questions: qs };
    });
  };

  const applyDefaultMarkingToAll = (pattern: ExamType) => {
    setDraft((prev) => ({
      ...prev,
      exam_type: pattern,
      marking_source: 'manual',
      questions: prev.questions.map((q) => {
        if (pattern === 'JEE_ADVANCED') {
          if (q.qtype === 'MCQ') return { ...q, positive_marks: 4, negative_marks: 2, partial_marking: true };
          if (q.qtype === 'NUMERICAL') return { ...q, positive_marks: 4, negative_marks: 0, partial_marking: false };
          return { ...q, positive_marks: 3, negative_marks: 1, partial_marking: false };
        }
        if (q.qtype === 'NUMERICAL') return { ...q, positive_marks: 4, negative_marks: 0, partial_marking: false };
        return { ...q, positive_marks: 4, negative_marks: 1, partial_marking: false };
      }),
    }));
  };

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={onBackToLibrary}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 dark:text-slate-300 hover:text-blue-600"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Back to Library</span>
        </button>

        <div className="flex items-center gap-2.5">
          <button
            type="button"
            disabled={saving}
            onClick={() => handleSave(false)}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-sm font-semibold text-slate-800 dark:text-slate-100 hover:bg-slate-50 dark:hover:bg-slate-800"
          >
            <Save className="w-4 h-4" />
            <span>{saving ? 'Saving...' : 'Save to Library'}</span>
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={() => handleSave(true)}
            className="inline-flex items-center gap-1.5 px-5 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold shadow-sm"
          >
            <Play className="w-4 h-4" />
            <span>Publish &amp; Start CBT</span>
          </button>
        </div>
      </div>

      {/* Metadata & Defaults Card */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 shadow-sm space-y-4">
        <div className="grid md:grid-cols-3 gap-4">
          <div className="md:col-span-2">
            <label className="block text-xs font-semibold text-slate-600 dark:text-slate-400 mb-1">
              Test Title (Displayed in Public Library)
            </label>
            <input
              type="text"
              value={draft.title}
              onChange={(e) => setDraft({ ...draft, title: e.target.value })}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-sm font-semibold text-slate-900 dark:text-white"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 dark:text-slate-400 mb-1">
              Exam Pattern (Applies Marking Defaults)
            </label>
            <select
              value={draft.exam_type}
              onChange={(e) => applyDefaultMarkingToAll(e.target.value as ExamType)}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-sm text-slate-900 dark:text-white"
            >
              <option value="JEE_MAIN">JEE (Main) NTA</option>
              <option value="JEE_ADVANCED">JEE (Advanced)</option>
            </select>
          </div>
        </div>

        <div className="grid sm:grid-cols-3 gap-4 items-end">
          <div>
            <label className="flex items-center justify-between text-xs font-semibold text-slate-600 dark:text-slate-400 mb-1">
              <span>Duration (Minutes)</span>
              <span className="text-[11px] font-medium text-blue-600 dark:text-blue-400">
                {draft.time_source === 'pdf'
                  ? 'Detected from PDF'
                  : draft.time_source === 'default_3.5_min_per_q'
                  ? 'Default 3.5 min/Q'
                  : 'Custom'}
              </span>
            </label>
            <div className="flex items-center gap-2">
              <Clock className="w-4 h-4 text-slate-400" />
              <input
                type="number"
                min={5}
                max={360}
                value={draft.duration_minutes}
                onChange={(e) =>
                  setDraft({ ...draft, duration_minutes: Math.max(5, Number(e.target.value) || 30), time_source: 'manual' })
                }
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-sm text-slate-900 dark:text-white"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 dark:text-slate-400 mb-1">
              Marking Rule Source
            </label>
            <div className="px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/70 text-xs font-medium text-slate-700 dark:text-slate-200">
              {draft.marking_source === 'pdf'
                ? 'Extracted from PDF'
                : draft.marking_source === 'default_jee'
                ? `Standard ${draft.exam_type === 'JEE_ADVANCED' ? 'JEE Adv (+3/-1, +4/-2)' : 'JEE Main (+4/-1)'}`
                : 'Customized'}
            </div>
          </div>

          <label className="flex items-center gap-2 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/70 cursor-pointer">
            <input
              type="checkbox"
              checked={draft.published}
              onChange={(e) => setDraft({ ...draft, published: e.target.checked })}
              className="rounded text-blue-600"
            />
            <span className="text-xs font-semibold text-slate-700 dark:text-slate-200">
              Publish to Public Student Library
            </span>
          </label>
        </div>
      </div>

      {/* 3-Tier Answer Key Banner */}
      <div
        className={`rounded-2xl p-4 border flex flex-wrap items-center justify-between gap-4 ${
          answeredCount === draft.questions.length
            ? 'bg-emerald-50/70 dark:bg-emerald-950/30 border-emerald-200 dark:border-emerald-800'
            : 'bg-amber-50/80 dark:bg-amber-950/30 border-amber-200 dark:border-amber-800'
        }`}
      >
        <div className="flex items-start gap-3">
          {answeredCount === draft.questions.length ? (
            <CheckCircle2 className="w-5 h-5 text-emerald-600 dark:text-emerald-400 mt-0.5" />
          ) : (
            <AlertTriangle className="w-5 h-5 text-amber-600 dark:text-amber-400 mt-0.5" />
          )}
          <div>
            <div className="font-bold text-sm text-slate-900 dark:text-white">
              Answer Key Status: {answeredCount} / {draft.questions.length} questions mapped
            </div>
            <div className="text-xs text-slate-600 dark:text-slate-300 mt-0.5">
              Source: <span className="font-semibold">{draft.answer_key_source}</span> — Upload a separate Answer Key PDF or let AI generate keys &amp; solutions.
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-semibold text-slate-800 dark:text-slate-100 cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800">
            <Upload className="w-3.5 h-3.5 text-blue-600" />
            <span>Upload Answer Key PDF</span>
            <input
              type="file"
              accept=".pdf,application/pdf"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) handleKeyPdfUpload(f);
              }}
            />
          </label>
          <button
            type="button"
            disabled={busyAk}
            onClick={handleAiGenerate}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white text-xs font-semibold"
          >
            <Sparkles className="w-3.5 h-3.5" />
            <span>{busyAk ? 'Working...' : 'AI Generate Keys & Solutions'}</span>
          </button>
        </div>
      </div>

      {msg && (
        <div className="p-3 rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800 text-xs font-medium text-emerald-700 dark:text-emerald-300">
          {msg}
        </div>
      )}
      {err && (
        <div className="p-3 rounded-xl bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-800 text-xs font-medium text-red-700 dark:text-red-300">
          {err}
        </div>
      )}

      {/* Extracted Questions List */}
      <div className="space-y-4">
        <h3 className="text-base font-bold text-slate-900 dark:text-white">
          Extracted Questions ({draft.questions.length})
        </h3>

        {draft.questions.map((q, idx) => (
          <div
            key={q.id}
            className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 space-y-3 shadow-sm"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-100 dark:border-slate-800">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-bold text-sm text-slate-900 dark:text-white">Q.{q.number}</span>
                {q.section && (
                  <span className="text-[11px] px-2 py-0.5 rounded bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-200 font-semibold">
                    {q.section}
                    {q.section_q_num && q.section_q_num !== q.number ? ` (#${q.section_q_num})` : ''}
                  </span>
                )}
                <select
                  value={q.subject}
                  onChange={(e) => updateQuestion(idx, { subject: e.target.value as Question['subject'] })}
                  className="text-xs px-2 py-1 rounded-md border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 font-semibold"
                >
                  <option value="Physics">Physics</option>
                  <option value="Chemistry">Chemistry</option>
                  <option value="Mathematics">Mathematics</option>
                </select>
                <span className="text-xs px-2 py-0.5 rounded bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 font-medium">
                  {q.topic}
                </span>
                <span className="text-xs px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 font-mono">
                  {q.qtype} (+{q.positive_marks} / -{q.negative_marks})
                </span>
              </div>

              <div className="flex items-center gap-2">
                {q.question_crop_url && (
                  <button
                    type="button"
                    onClick={() => setShowCropFor((p) => ({ ...p, [q.id]: !p[q.id] }))}
                    className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 dark:text-slate-300 hover:text-blue-600 px-2 py-1 rounded border border-slate-200 dark:border-slate-700"
                  >
                    <Eye className="w-3.5 h-3.5" />
                    <span>{showCropFor[q.id] ? 'Hide PDF Crop' : 'Original PDF Crop'}</span>
                  </button>
                )}
                <div className="flex items-center gap-1 text-xs">
                  <span className="text-slate-500">Key:</span>
                  <input
                    type="text"
                    value={
                      Array.isArray(q.correct_answer)
                        ? q.correct_answer.join(',')
                        : q.correct_answer && typeof q.correct_answer === 'object'
                        ? Object.entries(q.correct_answer as Record<string, string>)
                            .map(([k, v]) => `${k}->${v}`)
                            .join(',')
                        : q.correct_answer !== null && q.correct_answer !== undefined
                        ? String(q.correct_answer)
                        : ''
                    }
                    onChange={(e) => {
                      const v = e.target.value.trim();
                      if (!v) updateQuestion(idx, { correct_answer: null, answer_source: 'missing' });
                      else if (q.qtype === 'MATRIX' || v.includes('->')) {
                        const mat: Record<string, string> = {};
                        v.split(',').forEach((pair) => {
                          const [pk, pv] = pair.split('->');
                          if (pk && pv) mat[pk.trim().toUpperCase()] = pv.trim().toUpperCase();
                        });
                        updateQuestion(idx, { correct_answer: mat, answer_source: 'manual' });
                      } else if (q.qtype === 'MCQ' || v.includes(','))
                        updateQuestion(idx, {
                          correct_answer: v.split(',').map((s) => s.trim().toUpperCase()).filter(Boolean),
                          answer_source: 'manual',
                        });
                      else if (q.qtype === 'NUMERICAL' && !Number.isNaN(Number(v)))
                        updateQuestion(idx, { correct_answer: Number(v), answer_source: 'manual' });
                      else updateQuestion(idx, { correct_answer: v.toUpperCase(), answer_source: 'manual' });
                    }}
                    placeholder="e.g. B or A,C"
                    className="w-28 px-2 py-1 rounded border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-xs font-mono font-bold text-center"
                  />
                </div>
              </div>
            </div>

            {q.paragraph && (
              <div className="p-3 rounded-xl border border-indigo-200 dark:border-indigo-900 bg-indigo-50/50 dark:bg-indigo-950/30 text-xs text-slate-700 dark:text-slate-200 space-y-1">
                <div className="font-bold text-indigo-700 dark:text-indigo-300">Comprehension Passage</div>
                <MathRenderer content={q.paragraph} />
              </div>
            )}

            <div className="text-sm text-slate-800 dark:text-slate-100">
              <MathRenderer content={q.text} />
            </div>

            {q.matrix && (q.matrix.list1.length > 0 || q.matrix.list2.length > 0) && (
              <div className="grid sm:grid-cols-2 gap-2 pt-1 text-xs">
                <div className="p-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-800/50 space-y-1">
                  <div className="font-bold text-slate-700 dark:text-slate-200">Column-I</div>
                  {q.matrix.list1.map((item, mIdx) => (
                    <div key={mIdx}><MathRenderer content={item} /></div>
                  ))}
                </div>
                <div className="p-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-800/50 space-y-1">
                  <div className="font-bold text-slate-700 dark:text-slate-200">Column-II</div>
                  {q.matrix.list2.map((item, mIdx) => (
                    <div key={mIdx}><MathRenderer content={item} /></div>
                  ))}
                </div>
              </div>
            )}

            {q.diagrams.length > 0 && (
              <div className="flex flex-wrap gap-3 pt-1">
                {q.diagrams.map((d, dIdx) => (
                  <button
                    key={dIdx}
                    type="button"
                    onClick={() => setZoomImg(d.url)}
                    className="group relative rounded-xl border border-slate-200 dark:border-slate-700 bg-white p-2 hover:border-blue-500 transition"
                  >
                    <img src={d.url} alt={d.caption || `Diagram ${dIdx + 1}`} className="max-h-40 object-contain rounded" />
                    <span className="absolute bottom-2 right-2 p-1 rounded bg-slate-900/70 text-white opacity-0 group-hover:opacity-100 transition">
                      <ZoomIn className="w-3.5 h-3.5" />
                    </span>
                  </button>
                ))}
              </div>
            )}

            {showCropFor[q.id] && q.question_crop_url && (
              <div className="p-2 rounded-xl border border-dashed border-blue-300 dark:border-blue-700 bg-slate-50 dark:bg-slate-950">
                <div className="text-[11px] font-semibold text-blue-600 dark:text-blue-400 mb-1 flex items-center gap-1">
                  <FileText className="w-3.5 h-3.5" /> Original PDF Snapshot (Page {q.source_page})
                </div>
                <img src={q.question_crop_url} alt={`Original Q.${q.number}`} className="max-h-64 object-contain rounded bg-white" />
              </div>
            )}

            {Object.keys(q.options).length > 0 && (
              <div className="grid sm:grid-cols-2 gap-2 pt-1">
                {Object.entries(q.options).map(([k, v]) => (
                  <div
                    key={k}
                    className="px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-800/50 text-xs flex items-start gap-2"
                  >
                    <span className="font-bold text-blue-600 dark:text-blue-400">({k})</span>
                    <MathRenderer content={v} />
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>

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
