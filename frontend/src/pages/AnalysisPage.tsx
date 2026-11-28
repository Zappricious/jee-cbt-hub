import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  Award,
  BookOpen,
  CheckCircle2,
  Clock,
  Lightbulb,
  RotateCcw,
  Target,
  XCircle,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { MathRenderer } from '../components/MathRenderer';
import { AnswerValue, AttemptAnalysis } from '../types';

interface AnalysisPageProps {
  analysis: AttemptAnalysis;
  onRetakeFull: (testId: string) => void;
  onRetakeWrong: (testId: string, wrongIds: string[]) => void;
  onBackToLibrary: () => void;
}

function fmtAns(val: AnswerValue): string {
  if (val === null || val === undefined || val === '') return 'Unattempted';
  if (Array.isArray(val)) return val.join(', ');
  if (typeof val === 'object') {
    return Object.entries(val as Record<string, string>)
      .map(([k, v]) => `${k}→${v}`)
      .join(', ');
  }
  return String(val);
}

export const AnalysisPage: React.FC<AnalysisPageProps> = ({
  analysis,
  onRetakeFull,
  onRetakeWrong,
  onBackToLibrary,
}) => {
  const [statusFilter, setStatusFilter] = useState<'all' | 'incorrect' | 'unattempted' | 'correct' | 'partial'>('all');
  const [subjectFilter, setSubjectFilter] = useState<string>('ALL');

  const wrongIds = useMemo(
    () =>
      analysis.question_results
        .filter((q) => q.status === 'incorrect' || q.status === 'partial' || q.status === 'unattempted')
        .map((q) => q.question_id),
    [analysis],
  );

  const filteredQuestions = useMemo(() => {
    return analysis.question_results.filter((q) => {
      if (subjectFilter !== 'ALL' && q.subject !== subjectFilter) return false;
      if (statusFilter !== 'all' && q.status !== statusFilter) return false;
      return true;
    });
  }, [analysis, statusFilter, subjectFilter]);

  const timeChartData = useMemo(
    () =>
      analysis.question_results.map((q) => ({
        name: `Q.${q.number}`,
        seconds: q.time_spent_seconds,
        status: q.status,
        subject: q.subject,
      })),
    [analysis],
  );

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-8">
      {/* Top Banner & Actions */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-6 shadow-sm">
        <div>
          <div className="inline-flex items-center gap-1.5 text-xs font-bold px-2.5 py-0.5 rounded-full bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 mb-2">
            <Award className="w-3.5 h-3.5" />
            {analysis.exam_type === 'JEE_ADVANCED' ? 'JEE Advanced Scorecard' : 'NTA JEE Main Scorecard'}
          </div>
          <h1 className="text-2xl font-extrabold text-slate-900 dark:text-white">{analysis.test_title}</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Submitted by {analysis.student_name} • Total Time: {Math.floor(analysis.total_time_seconds / 60)}m{' '}
            {Math.round(analysis.total_time_seconds % 60)}s
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {wrongIds.length > 0 && (
            <button
              type="button"
              onClick={() => onRetakeWrong(analysis.test_id, wrongIds)}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-600 text-slate-950 text-xs font-bold"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Re-practice {wrongIds.length} Missed/Wrong Qs</span>
            </button>
          )}
          <button
            type="button"
            onClick={() => onRetakeFull(analysis.test_id)}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs font-semibold hover:bg-slate-50 dark:hover:bg-slate-700"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <span>Retake Full Test</span>
          </button>
          <button
            type="button"
            onClick={onBackToLibrary}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold"
          >
            <BookOpen className="w-3.5 h-3.5" />
            <span>Test Library</span>
          </button>
        </div>
      </div>

      {/* KPI Scorecard Grid */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        <div className="p-4 rounded-2xl bg-gradient-to-br from-blue-600 to-indigo-700 text-white shadow-md">
          <div className="text-xs text-blue-100 font-medium">Total Score</div>
          <div className="text-2xl sm:text-3xl font-extrabold mt-1">
            {analysis.total_marks} <span className="text-base font-semibold opacity-80">/ {analysis.max_marks}</span>
          </div>
          <div className="text-xs text-blue-100 mt-1">{analysis.percentage}% Overall</div>
        </div>

        <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="text-xs text-slate-500 dark:text-slate-400 font-medium">Accuracy</div>
          <div className="text-2xl font-extrabold text-emerald-600 dark:text-emerald-400 mt-1">
            {analysis.accuracy_pct}%
          </div>
          <div className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Attempt rate: {analysis.attempt_rate_pct}%
          </div>
        </div>

        <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="text-xs text-slate-500 dark:text-slate-400 font-medium">Question Split</div>
          <div className="flex items-center gap-2.5 mt-2 text-sm font-bold">
            <span className="text-emerald-600">{analysis.correct_count} ✓</span>
            {analysis.partial_count > 0 && <span className="text-amber-500">{analysis.partial_count} ◐</span>}
            <span className="text-red-600">{analysis.incorrect_count} ✗</span>
            <span className="text-slate-400">{analysis.unattempted_count} –</span>
          </div>
          <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">
            Out of {analysis.total_questions} questions
          </div>
        </div>

        <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="text-xs text-slate-500 dark:text-slate-400 font-medium">Positive vs Negative</div>
          <div className="text-lg font-extrabold mt-1">
            <span className="text-emerald-600">+{analysis.positive_marks_earned}</span>{' '}
            <span className="text-slate-400">/</span>{' '}
            <span className="text-red-600">-{analysis.negative_marks_lost}</span>
          </div>
          <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">Marks lost to penalties</div>
        </div>

        <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="text-xs text-slate-500 dark:text-slate-400 font-medium">Avg Time / Question</div>
          <div className="text-2xl font-extrabold text-slate-900 dark:text-white mt-1 flex items-center gap-1.5">
            <Clock className="w-5 h-5 text-blue-600" />
            {analysis.avg_time_per_question}s
          </div>
          <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">
            Target pace: {analysis.ideal_time_per_question}s / Q
          </div>
        </div>
      </div>

      {/* Key Insights */}
      {analysis.summary_insights.length > 0 && (
        <div className="p-4 rounded-2xl bg-indigo-50/70 dark:bg-indigo-950/30 border border-indigo-200 dark:border-indigo-800 space-y-1.5">
          <div className="text-xs font-bold uppercase tracking-wider text-indigo-700 dark:text-indigo-300 flex items-center gap-1.5">
            <Lightbulb className="w-4 h-4" /> AI Performance Takeaways
          </div>
          <ul className="text-xs sm:text-sm text-slate-700 dark:text-slate-200 space-y-1 list-disc pl-5">
            {analysis.summary_insights.map((ins, i) => (
              <li key={i}>{ins}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Subject-Wise Breakdown (Physics / Chemistry / Maths) & Time-Per-Question Charts */}
      <div className="grid lg:grid-cols-2 gap-6">
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 shadow-sm space-y-4">
          <h2 className="text-base font-bold text-slate-900 dark:text-white">
            Subject-Wise Marks (Physics, Chemistry, Mathematics)
          </h2>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={analysis.subject_breakdown}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                <XAxis dataKey="subject" tick={{ fontSize: 12 }} />
                <YAxis tick={{ fontSize: 12 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="marks_obtained" name="Marks Obtained" fill="#2563eb" radius={[6, 6, 0, 0]} isAnimationActive={false} />
                <Bar dataKey="max_marks" name="Max Marks" fill="#94a3b8" radius={[6, 6, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="text-slate-500 border-b border-slate-200 dark:border-slate-800">
                <tr>
                  <th className="py-2">Subject</th>
                  <th className="py-2">Score</th>
                  <th className="py-2">Accuracy</th>
                  <th className="py-2">C / W / U</th>
                  <th className="py-2">Avg Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {analysis.subject_breakdown.map((s) => (
                  <tr key={s.subject}>
                    <td className="py-2 font-bold">{s.subject}</td>
                    <td className="py-2 font-mono">{s.marks_obtained} / {s.max_marks}</td>
                    <td className="py-2">{s.accuracy_pct}%</td>
                    <td className="py-2 font-mono">{s.correct} / {s.incorrect} / {s.unattempted}</td>
                    <td className="py-2">{s.avg_time_seconds}s</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Time Per Question Chart */}
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 shadow-sm space-y-4">
          <h2 className="text-base font-bold text-slate-900 dark:text-white">
            Time Spent Per Question (seconds)
          </h2>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={timeChartData}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis
                  tick={{ fontSize: 11 }}
                  domain={[0, (dataMax: number) => Math.max(dataMax, Math.ceil(analysis.ideal_time_per_question * 1.15))]}
                />
                <Tooltip />
                <ReferenceLine y={analysis.ideal_time_per_question} stroke="#f59e0b" strokeDasharray="4 4" label="Ideal Pace" />
                <Bar dataKey="seconds" name="Time (s)" radius={[4, 4, 0, 0]} isAnimationActive={false}>
                  {timeChartData.map((entry, index) => (
                    <Cell
                      key={index}
                      fill={
                        entry.status === 'correct'
                          ? '#16a34a'
                          : entry.status === 'incorrect'
                          ? '#dc2626'
                          : entry.status === 'partial'
                          ? '#f59e0b'
                          : '#94a3b8'
                      }
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="flex flex-wrap gap-3 text-[11px] text-slate-500 dark:text-slate-400">
            <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-sm bg-emerald-600 inline-block" /> Correct</span>
            <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-sm bg-red-600 inline-block" /> Wrong</span>
            <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-sm bg-amber-500 inline-block" /> Partial</span>
            <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-sm bg-slate-400 inline-block" /> Unattempted</span>
          </div>
        </div>
      </div>

      {/* Weak Topics Diagnostic */}
      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 shadow-sm space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <Target className="w-5 h-5 text-red-500" />
            Topic-Wise Mastery &amp; Weak Topics Diagnostic
          </h2>
          <span className="text-xs font-semibold text-red-600 dark:text-red-400">
            {analysis.weak_topics.length} Weak Topic(s) Flagged
          </span>
        </div>

        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-3">
          {analysis.topic_diagnostics.map((td) => (
            <div
              key={`${td.subject}-${td.topic}`}
              className={`p-3.5 rounded-xl border space-y-2 ${
                td.strength === 'Weak'
                  ? 'border-red-200 dark:border-red-900/70 bg-red-50/60 dark:bg-red-950/25'
                  : td.strength === 'Moderate'
                  ? 'border-amber-200 dark:border-amber-900/70 bg-amber-50/50 dark:bg-amber-950/20'
                  : 'border-emerald-200 dark:border-emerald-900/70 bg-emerald-50/50 dark:bg-emerald-950/20'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-bold text-slate-900 dark:text-white">{td.topic}</span>
                <span
                  className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                    td.strength === 'Weak'
                      ? 'bg-red-600 text-white'
                      : td.strength === 'Moderate'
                      ? 'bg-amber-500 text-slate-950'
                      : 'bg-emerald-600 text-white'
                  }`}
                >
                  {td.strength}
                </span>
              </div>
              <div className="text-[11px] text-slate-600 dark:text-slate-300 flex justify-between">
                <span>{td.subject}</span>
                <span>Accuracy: <strong>{td.accuracy_pct}%</strong> ({td.marks_obtained}/{td.max_marks}m)</span>
              </div>
              <p className="text-[11px] text-slate-600 dark:text-slate-300 leading-snug">{td.recommendation}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Question-by-Question Review, Solutions & Mistake Analysis */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-bold text-slate-900 dark:text-white">
            Detailed Question Review, Solutions &amp; Mistake Analysis
          </h2>

          <div className="flex flex-wrap items-center gap-2">
            <select
              value={subjectFilter}
              onChange={(e) => setSubjectFilter(e.target.value)}
              className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-semibold"
            >
              <option value="ALL">All Subjects</option>
              <option value="Physics">Physics</option>
              <option value="Chemistry">Chemistry</option>
              <option value="Mathematics">Mathematics</option>
            </select>

            {[
              { key: 'all', label: 'All' },
              { key: 'incorrect', label: `Wrong (${analysis.incorrect_count})` },
              ...(analysis.partial_count > 0 ? [{ key: 'partial', label: `Partial (${analysis.partial_count})` }] : []),
              { key: 'unattempted', label: `Unattempted (${analysis.unattempted_count})` },
              { key: 'correct', label: `Correct (${analysis.correct_count})` },
            ].map((f) => (
              <button
                key={f.key}
                type="button"
                onClick={() => setStatusFilter(f.key as typeof statusFilter)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                  statusFilter === f.key
                    ? 'bg-blue-600 text-white'
                    : 'bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300'
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-4">
          {filteredQuestions.map((q) => (
            <div
              key={q.question_id}
              className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 shadow-sm space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-100 dark:border-slate-800">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-bold text-sm">Q.{q.number}</span>
                  {q.section && (
                    <span className="text-[11px] px-2 py-0.5 rounded bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 font-semibold">
                      {q.section}
                    </span>
                  )}
                  <span className="text-xs px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 font-semibold">
                    {q.subject} • {q.topic}
                  </span>
                  <span
                    className={`inline-flex items-center gap-1 text-xs font-bold px-2.5 py-0.5 rounded-full ${
                      q.status === 'correct'
                        ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/70 dark:text-emerald-300'
                        : q.status === 'partial'
                        ? 'bg-amber-100 text-amber-800 dark:bg-amber-950/70 dark:text-amber-300'
                        : q.status === 'incorrect'
                        ? 'bg-red-100 text-red-700 dark:bg-red-950/70 dark:text-red-300'
                        : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
                    }`}
                  >
                    {q.status === 'correct' ? (
                      <CheckCircle2 className="w-3.5 h-3.5" />
                    ) : q.status === 'incorrect' ? (
                      <XCircle className="w-3.5 h-3.5" />
                    ) : (
                      <AlertTriangle className="w-3.5 h-3.5" />
                    )}
                    {q.status.toUpperCase()} ({q.marks_awarded >= 0 ? `+${q.marks_awarded}` : q.marks_awarded} / {q.max_marks})
                  </span>
                </div>
                <span className="text-xs font-mono text-slate-500 dark:text-slate-400">
                  Time Spent: {q.time_spent_seconds}s
                </span>
              </div>

              {q.paragraph && (
                <details className="p-3 rounded-xl bg-indigo-50/50 dark:bg-indigo-950/30 border border-indigo-200 dark:border-indigo-900 text-xs">
                  <summary className="cursor-pointer font-bold text-indigo-700 dark:text-indigo-300">
                    Show Comprehension Passage
                  </summary>
                  <div className="mt-2 text-slate-700 dark:text-slate-200 leading-relaxed">
                    <MathRenderer content={q.paragraph} />
                  </div>
                </details>
              )}

              <div className="text-sm text-slate-800 dark:text-slate-100">
                <MathRenderer content={q.text} />
              </div>

              {q.matrix && (q.matrix.list1.length > 0 || q.matrix.list2.length > 0) && (
                <div className="grid sm:grid-cols-2 gap-2 text-xs">
                  <div className="p-3 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/60 space-y-1">
                    <div className="font-bold text-slate-700 dark:text-slate-200">Column-I</div>
                    {q.matrix.list1.map((item, mIdx) => (
                      <div key={mIdx}><MathRenderer content={item} /></div>
                    ))}
                  </div>
                  <div className="p-3 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/60 space-y-1">
                    <div className="font-bold text-slate-700 dark:text-slate-200">Column-II</div>
                    {q.matrix.list2.map((item, mIdx) => (
                      <div key={mIdx}><MathRenderer content={item} /></div>
                    ))}
                  </div>
                </div>
              )}

              {q.diagrams.length > 0 && (
                <div className="flex flex-wrap gap-3">
                  {q.diagrams.map((d, i) => (
                    <img
                      key={i}
                      src={d.url}
                      alt={d.caption}
                      className="max-h-40 object-contain rounded-lg border border-slate-200 dark:border-slate-700 bg-white p-2"
                    />
                  ))}
                </div>
              )}

              <div className="grid sm:grid-cols-2 gap-3 text-xs">
                <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/70 border border-slate-200 dark:border-slate-700">
                  <div className="text-slate-400 font-semibold">Your Response</div>
                  <div className="font-mono font-bold text-sm mt-0.5">{fmtAns(q.selected_answer)}</div>
                </div>
                <div className="p-3 rounded-xl bg-emerald-50/70 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800">
                  <div className="text-emerald-700 dark:text-emerald-300 font-semibold">Correct Answer</div>
                  <div className="font-mono font-bold text-sm mt-0.5 text-emerald-800 dark:text-emerald-200">
                    {fmtAns(q.correct_answer)}
                  </div>
                </div>
              </div>

              {/* Mistake Analysis Box */}
              {q.mistake_analysis && (
                <div className="p-3.5 rounded-xl bg-amber-50/80 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 space-y-1">
                  <div className="text-xs font-bold text-amber-800 dark:text-amber-300 flex items-center gap-1.5">
                    <AlertTriangle className="w-3.5 h-3.5" />
                    Mistake Analysis: {q.mistake_analysis.category}
                  </div>
                  <div className="text-xs text-slate-700 dark:text-slate-200">
                    <MathRenderer content={q.mistake_analysis.explanation} />
                  </div>
                  <div className="text-xs text-amber-900 dark:text-amber-200 font-medium">
                    <strong>Actionable Tip:</strong> <MathRenderer content={q.mistake_analysis.tip} />
                  </div>
                </div>
              )}

              {/* Step-by-Step Solution */}
              <div className="p-4 rounded-xl bg-blue-50/60 dark:bg-slate-800/60 border border-blue-100 dark:border-slate-700 space-y-1.5">
                <div className="text-xs font-bold text-blue-700 dark:text-blue-300">Step-by-Step Solution</div>
                <div className="text-xs sm:text-sm text-slate-800 dark:text-slate-100">
                  <MathRenderer content={q.solution || 'Solution not provided.'} />
                </div>
                {q.key_concept && (
                  <div className="text-[11px] text-slate-500 dark:text-slate-400 pt-1">
                    <strong>Key Concept:</strong> <MathRenderer content={q.key_concept} />
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
};
