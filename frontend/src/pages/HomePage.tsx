import React, { useEffect, useState } from 'react';
import {
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Clock,
  FileText,
  FileUp,
  Image as ImageIcon,
  Layers,
  Play,
  Sparkles,
  UploadCloud,
} from 'lucide-react';
import { fetchTests, uploadPdfTest } from '../api';
import { TestPaper, TestSummary } from '../types';

interface HomePageProps {
  onConverted: (paper: TestPaper) => void;
  onStartExam: (testId: string) => void;
  onOpenLibrary: () => void;
  onViewPdf: (test: TestSummary) => void;
}

export const HomePage: React.FC<HomePageProps> = ({
  onConverted,
  onStartExam,
  onOpenLibrary,
  onViewPdf,
}) => {
  const [paperFile, setPaperFile] = useState<File | null>(null);
  const [keyFile, setKeyFile] = useState<File | null>(null);
  const [title, setTitle] = useState('');
  const [examType, setExamType] = useState<'AUTO' | 'JEE_MAIN' | 'JEE_ADVANCED'>('AUTO');
  const [autoGenAnswers, setAutoGenAnswers] = useState(true);
  const [dragOver, setDragOver] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [stageText, setStageText] = useState('');
  const [error, setError] = useState('');
  const [featured, setFeatured] = useState<TestSummary[]>([]);

  useEffect(() => {
    fetchTests({ sort: 'featured' })
      .then((list) => setFeatured(list.slice(0, 4)))
      .catch(() => {});
  }, []);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!paperFile) {
      setError('Please select a JEE worksheet or question paper PDF first.');
      return;
    }
    setError('');
    setUploading(true);
    setStageText('Extracting layout, LaTeX math, and vector/raster diagrams...');
    try {
      const timer = setTimeout(() => {
        setStageText('Detecting marking scheme, time limit & answer key...');
      }, 900);
      const paper = await uploadPdfTest({
        file: paperFile,
        answerKeyFile: keyFile,
        title: title.trim() || undefined,
        examType: examType === 'AUTO' ? undefined : examType,
        autoGenerateAnswers: autoGenAnswers,
      });
      clearTimeout(timer);
      onConverted(paper);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'PDF conversion failed.');
    } finally {
      setUploading(false);
      setStageText('');
    }
  };

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-8 sm:py-10 space-y-12">
      {/* Hero + Upload Card */}
      <section className="grid lg:grid-cols-12 gap-8 items-start">
        <div className="lg:col-span-6 space-y-5 pt-2">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-blue-50 dark:bg-blue-950/60 border border-blue-200 dark:border-blue-800 text-blue-700 dark:text-blue-300 text-xs font-semibold">
            <Sparkles className="w-3.5 h-3.5" />
            PDF Coaching Worksheets → Authentic NTA JEE CBT
          </div>
          <h1 className="text-3xl sm:text-4xl lg:text-[2.65rem] font-extrabold tracking-tight text-slate-900 dark:text-white leading-tight">
            Turn Any JEE PDF Worksheet into a Real{' '}
            <span className="text-transparent bg-clip-text bg-gradient-to-r from-blue-600 to-indigo-600 dark:from-blue-400 dark:to-indigo-400">
              NTA Computer-Based Test
            </span>
          </h1>
          <p className="text-base text-slate-600 dark:text-slate-300 leading-relaxed">
            Upload your Class 11 or 12 coaching DPP, Allen/Resonance sheet, or mock PDF. We extract questions, LaTeX equations, Physics circuits &amp; Organic diagrams, marking scheme, time limit, and answer keys — then publish it to the shared Student Test Library.
          </p>

          <div className="grid sm:grid-cols-2 gap-3 pt-2">
            {[
              { icon: ImageIcon, title: 'Vector & Diagram Cropping', desc: 'Circuits, pulleys, optics & benzene rings auto-cropped at high DPI' },
              { icon: Clock, title: 'Smart Time & Marking', desc: 'Reads PDF rules or defaults to 3.5 min/Q & +3/-1 or +4/-1 JEE rules' },
              { icon: CheckCircle2, title: '3-Tier Answer Key Engine', desc: 'Embedded key, separate Key PDF upload, or AI/SymPy key + solutions' },
              { icon: Layers, title: 'Deep Post-Test Analytics', desc: 'PCM breakdown, weak topics, time-per-Q & personalized mistake analysis' },
            ].map((item) => (
              <div
                key={item.title}
                className="p-3.5 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 shadow-sm"
              >
                <item.icon className="w-5 h-5 text-blue-600 dark:text-blue-400 mb-1.5" />
                <div className="font-semibold text-sm text-slate-900 dark:text-white">{item.title}</div>
                <div className="text-xs text-slate-500 dark:text-slate-400 mt-0.5 leading-snug">{item.desc}</div>
              </div>
            ))}
          </div>
        </div>

        {/* Upload Form Card */}
        <form
          onSubmit={handleUpload}
          className="lg:col-span-6 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-6 shadow-lg space-y-4"
        >
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-bold text-slate-900 dark:text-white flex items-center gap-2">
              <FileUp className="w-5 h-5 text-blue-600" />
              Convert PDF to CBT Test
            </h2>
            <span className="text-xs font-medium text-emerald-600 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-950/60 px-2.5 py-1 rounded-full">
              Auto-saves to Library
            </span>
          </div>

          {/* Drag-drop zone */}
          <label
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragOver(false);
              const f = e.dataTransfer.files?.[0];
              if (f) setPaperFile(f);
            }}
            className={`block border-2 border-dashed rounded-xl p-6 text-center cursor-pointer transition ${
              dragOver
                ? 'border-blue-500 bg-blue-50/70 dark:bg-blue-950/40'
                : paperFile
                ? 'border-emerald-500 bg-emerald-50/40 dark:bg-emerald-950/20'
                : 'border-slate-300 dark:border-slate-700 hover:border-blue-400 dark:hover:border-blue-500 bg-slate-50/60 dark:bg-slate-800/40'
            }`}
          >
            <input
              type="file"
              accept=".pdf,application/pdf"
              className="hidden"
              onChange={(e) => setPaperFile(e.target.files?.[0] || null)}
            />
            <UploadCloud className="w-10 h-10 mx-auto text-blue-600 dark:text-blue-400 mb-2" />
            {paperFile ? (
              <div>
                <div className="font-semibold text-sm text-slate-900 dark:text-white">{paperFile.name}</div>
                <div className="text-xs text-slate-500 dark:text-slate-400 mt-1">
                  {(paperFile.size / 1024).toFixed(1)} KB — Click or drop to replace
                </div>
              </div>
            ) : (
              <div>
                <div className="font-semibold text-sm text-slate-800 dark:text-slate-100">
                  Drop your JEE Question Paper PDF here, or click to browse
                </div>
                <div className="text-xs text-slate-500 dark:text-slate-400 mt-1">
                  Supports 1-column &amp; 2-column coaching worksheets, Physics/Chem/Math diagrams &amp; equations
                </div>
              </div>
            )}
          </label>

          <div className="grid sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Test Title (optional)
              </label>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. Allen Electrostatics DPP-4"
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-sm text-slate-900 dark:text-white"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Exam Pattern
              </label>
              <select
                value={examType}
                onChange={(e) => setExamType(e.target.value as 'AUTO' | 'JEE_MAIN' | 'JEE_ADVANCED')}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-sm text-slate-900 dark:text-white"
              >
                <option value="AUTO">Auto-Detect from PDF</option>
                <option value="JEE_MAIN">JEE (Main) NTA Pattern (+4 / -1)</option>
                <option value="JEE_ADVANCED">JEE (Advanced) Pattern (+3/-1 &amp; Partial)</option>
              </select>
            </div>
          </div>

          <div className="grid sm:grid-cols-2 gap-3 items-center">
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Separate Answer Key PDF (optional)
              </label>
              <input
                type="file"
                accept=".pdf,application/pdf"
                onChange={(e) => setKeyFile(e.target.files?.[0] || null)}
                className="block w-full text-xs text-slate-600 dark:text-slate-300 file:mr-2 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-slate-100 file:text-slate-700 dark:file:bg-slate-800 dark:file:text-slate-200 hover:file:bg-slate-200"
              />
            </div>

            <label className="flex items-start gap-2 pt-3 sm:pt-4 cursor-pointer">
              <input
                type="checkbox"
                checked={autoGenAnswers}
                onChange={(e) => setAutoGenAnswers(e.target.checked)}
                className="mt-0.5 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
              />
              <span className="text-xs text-slate-600 dark:text-slate-300">
                Auto-generate AI answer key &amp; step-by-step solutions if missing from PDF
              </span>
            </label>
          </div>

          {error && (
            <div className="p-3 rounded-lg bg-red-50 dark:bg-red-950/50 border border-red-200 dark:border-red-800 text-xs text-red-700 dark:text-red-300">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={uploading}
            className="w-full py-3 px-4 rounded-xl font-semibold text-sm text-white bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 disabled:opacity-60 shadow-md flex items-center justify-center gap-2 transition"
          >
            {uploading ? (
              <>
                <span className="w-4 h-4 border-2 border-white/40 border-t-white rounded-full animate-spin" />
                <span>{stageText || 'Converting PDF...'}</span>
              </>
            ) : (
              <>
                <span>Convert PDF to Interactive CBT</span>
                <ArrowRight className="w-4 h-4" />
              </>
            )}
          </button>
        </form>
      </section>

      {/* Featured Marketplace Preview */}
      <section className="space-y-4">
        <div className="flex items-center justify-between gap-4">
          <div>
            <h2 className="text-xl font-bold text-slate-900 dark:text-white flex items-center gap-2">
              <BookOpen className="w-5 h-5 text-blue-600" />
              Public CBT Test Library
            </h2>
            <p className="text-sm text-slate-500 dark:text-slate-400">
              Ready-to-attempt JEE Main &amp; Advanced papers plus student-uploaded worksheets.
            </p>
          </div>
          <button
            type="button"
            onClick={onOpenLibrary}
            className="inline-flex items-center gap-1.5 text-sm font-semibold text-blue-600 dark:text-blue-400 hover:underline"
          >
            <span>Browse Full Library</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>

        <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-4">
          {featured.map((t) => (
            <div
              key={t.id}
              className="flex flex-col justify-between p-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-sm hover:shadow-md transition"
            >
              <div className="space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`text-[11px] font-bold px-2 py-0.5 rounded-full ${
                      t.exam_type === 'JEE_ADVANCED'
                        ? 'bg-purple-100 text-purple-700 dark:bg-purple-950/70 dark:text-purple-300'
                        : 'bg-blue-100 text-blue-700 dark:bg-blue-950/70 dark:text-blue-300'
                    }`}
                  >
                    {t.exam_type === 'JEE_ADVANCED' ? 'JEE Advanced' : 'JEE Main'}
                  </span>
                  <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
                    {t.attempts_count} attempts
                  </span>
                </div>
                <h3 className="font-bold text-sm text-slate-900 dark:text-white line-clamp-2">{t.title}</h3>
                <div className="flex flex-wrap gap-1">
                  {t.subjects.map((s) => (
                    <span
                      key={s}
                      className="text-[10px] font-semibold px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300"
                    >
                      {s}
                    </span>
                  ))}
                </div>
                <div className="text-xs text-slate-500 dark:text-slate-400 flex items-center gap-3 pt-1">
                  <span>{t.question_count} Qs</span>
                  <span>•</span>
                  <span>{t.duration_minutes} min</span>
                  <span>•</span>
                  <span>{t.diagram_count} figs</span>
                </div>
              </div>

              <div className="flex items-center gap-2 mt-4 pt-3 border-t border-slate-100 dark:border-slate-800">
                <button
                  type="button"
                  onClick={() => onStartExam(t.id)}
                  className="flex-1 inline-flex items-center justify-center gap-1.5 py-2 px-3 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold transition"
                >
                  <Play className="w-3.5 h-3.5" />
                  <span>Start CBT</span>
                </button>
                <button
                  type="button"
                  onClick={() => onViewPdf(t)}
                  title="View Original PDF"
                  className="p-2 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  <FileText className="w-4 h-4" />
                </button>
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
};
