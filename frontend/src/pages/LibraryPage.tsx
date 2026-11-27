import React, { useEffect, useState } from 'react';
import {
  BookOpen,
  Clock,
  FileText,
  Image as ImageIcon,
  Play,
  Search,
  Settings2,
  SlidersHorizontal,
  TrendingUp,
} from 'lucide-react';
import { fetchTests } from '../api';
import { TestSummary } from '../types';

interface LibraryPageProps {
  onStartExam: (testId: string) => void;
  onConfigure: (testId: string) => void;
  onViewPdf: (test: TestSummary) => void;
}

export const LibraryPage: React.FC<LibraryPageProps> = ({ onStartExam, onConfigure, onViewPdf }) => {
  const [tests, setTests] = useState<TestSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [examType, setExamType] = useState('');
  const [subject, setSubject] = useState('');
  const [sort, setSort] = useState('newest');

  const load = async () => {
    setLoading(true);
    try {
      const data = await fetchTests({ search, exam_type: examType, subject, sort });
      setTests(data);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const timer = window.setTimeout(() => {
      load();
    }, 220);
    return () => window.clearTimeout(timer);
  }, [search, examType, subject, sort]);

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-slate-900 dark:text-white flex items-center gap-2.5">
            <BookOpen className="w-6 h-6 text-blue-600" />
            Public JEE CBT Test Library
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
            Every PDF worksheet converted by students is indexed here for anyone to practice in authentic NTA CBT mode.
          </p>
        </div>
        <div className="text-xs font-semibold px-3 py-1.5 rounded-full bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-800 self-start">
          {tests.length} Tests Available
        </div>
      </div>

      {/* Filters Toolbar */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm flex flex-wrap items-center gap-3">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            load();
          }}
          className="flex-1 min-w-[220px] relative"
        >
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search papers, topics, coaching sheets..."
            className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-sm text-slate-900 dark:text-white"
          />
        </form>

        <div className="flex items-center gap-1.5 bg-slate-100 dark:bg-slate-800 p-1 rounded-xl">
          {[
            { label: 'All', val: '' },
            { label: 'JEE Main', val: 'JEE_MAIN' },
            { label: 'JEE Advanced', val: 'JEE_ADVANCED' },
          ].map((tab) => (
            <button
              key={tab.label}
              type="button"
              onClick={() => setExamType(tab.val)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                examType === tab.val
                  ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-sm'
                  : 'text-slate-600 dark:text-slate-300'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <select
          value={subject}
          onChange={(e) => setSubject(e.target.value)}
          aria-label="Filter by subject"
          className="px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-xs font-semibold text-slate-700 dark:text-slate-200"
        >
          <option value="">All Subjects</option>
          <option value="Physics">Physics</option>
          <option value="Chemistry">Chemistry</option>
          <option value="Mathematics">Mathematics</option>
        </select>

        <div className="flex items-center gap-1.5">
          <SlidersHorizontal className="w-3.5 h-3.5 text-slate-400" />
          <select
            value={sort}
            onChange={(e) => setSort(e.target.value)}
            aria-label="Sort tests"
            className="px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-xs font-semibold text-slate-700 dark:text-slate-200"
          >
            <option value="newest">Newest First</option>
            <option value="most_attempted">Most Attempted</option>
            <option value="featured">Featured</option>
            <option value="duration">Longest Duration</option>
          </select>
        </div>
      </div>

      {loading ? (
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-5">
          {[1, 2, 3].map((n) => (
            <div key={n} className="h-56 rounded-2xl bg-slate-200/70 dark:bg-slate-800/60 animate-pulse" />
          ))}
        </div>
      ) : tests.length === 0 ? (
        <div className="text-center py-16 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl">
          <p className="text-slate-600 dark:text-slate-300 font-medium">No tests match your current filters.</p>
        </div>
      ) : (
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-5">
          {tests.map((t) => (
            <div
              key={t.id}
              className="flex flex-col justify-between p-5 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-sm hover:shadow-md transition"
            >
              <div className="space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5">
                    <span
                      className={`text-[11px] font-bold px-2.5 py-0.5 rounded-full ${
                        t.exam_type === 'JEE_ADVANCED'
                          ? 'bg-purple-100 text-purple-700 dark:bg-purple-950/70 dark:text-purple-300'
                          : 'bg-blue-100 text-blue-700 dark:bg-blue-950/70 dark:text-blue-300'
                      }`}
                    >
                      {t.exam_type === 'JEE_ADVANCED' ? 'JEE Advanced' : 'JEE Main'}
                    </span>
                    <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                      {t.source_tag}
                    </span>
                  </div>
                  <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-400">
                    {t.difficulty}
                  </span>
                </div>

                <h2 className="font-bold text-base text-slate-900 dark:text-white leading-snug">{t.title}</h2>
                <p className="text-xs text-slate-500 dark:text-slate-400 line-clamp-2">{t.description}</p>

                <div className="flex flex-wrap gap-1.5">
                  {t.subjects.map((s) => (
                    <span
                      key={s}
                      className="text-[11px] font-medium px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-200"
                    >
                      {s}
                    </span>
                  ))}
                </div>

                <div className="grid grid-cols-3 gap-2 pt-2 text-xs text-slate-600 dark:text-slate-300">
                  <div className="p-2 rounded-lg bg-slate-50 dark:bg-slate-800/70">
                    <div className="text-[10px] text-slate-400">Questions</div>
                    <div className="font-bold">
                      {t.question_count} {t.question_count === 1 ? 'Q' : 'Qs'} ({t.total_marks}m)
                    </div>
                  </div>
                  <div className="p-2 rounded-lg bg-slate-50 dark:bg-slate-800/70">
                    <div className="text-[10px] text-slate-400 flex items-center gap-1">
                      <Clock className="w-3 h-3" /> Time
                    </div>
                    <div className="font-bold">{t.duration_minutes} mins</div>
                  </div>
                  <div className="p-2 rounded-lg bg-slate-50 dark:bg-slate-800/70">
                    <div className="text-[10px] text-slate-400 flex items-center gap-1">
                      <ImageIcon className="w-3 h-3" /> Diagrams
                    </div>
                    <div className="font-bold">
                      {t.diagram_count} {t.diagram_count === 1 ? 'fig' : 'figs'}
                    </div>
                  </div>
                </div>

                <div className="flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400">
                  <span className="flex items-center gap-1">
                    <TrendingUp className="w-3.5 h-3.5 text-emerald-500" />
                    Avg Score: {t.avg_score_pct}% ({t.attempts_count} attempts)
                  </span>
                  <span>Keys: {t.answered_key_count}/{t.question_count}</span>
                </div>
              </div>

              <div className="flex items-center gap-2 mt-4 pt-3 border-t border-slate-100 dark:border-slate-800">
                <button
                  type="button"
                  onClick={() => onStartExam(t.id)}
                  className="flex-1 inline-flex items-center justify-center gap-1.5 py-2.5 px-3 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold transition"
                >
                  <Play className="w-3.5 h-3.5" />
                  <span>Start CBT Test</span>
                </button>
                <button
                  type="button"
                  onClick={() => onViewPdf(t)}
                  title="View Source PDF"
                  className="p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  <FileText className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  onClick={() => onConfigure(t.id)}
                  title="Configure / Answer Keys"
                  className="p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  <Settings2 className="w-4 h-4" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
