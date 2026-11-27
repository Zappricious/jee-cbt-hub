import React, { useState } from 'react';
import { fetchTest } from './api';
import { Navbar } from './components/Navbar';
import { PdfViewerDrawer } from './components/PdfViewerDrawer';
import { ThemeProvider } from './context/ThemeContext';
import { AnalysisPage } from './pages/AnalysisPage';
import { CbtExamPage } from './pages/CbtExamPage';
import { ConfigureTestPage } from './pages/ConfigureTestPage';
import { HomePage } from './pages/HomePage';
import { LibraryPage } from './pages/LibraryPage';
import { AttemptAnalysis, TestPaper, TestSummary } from './types';

type ViewState =
  | { name: 'home' }
  | { name: 'library' }
  | { name: 'configure'; paper: TestPaper }
  | { name: 'exam'; paper: TestPaper; filterIds?: string[] }
  | { name: 'analysis'; analysis: AttemptAnalysis };

function AppContent() {
  const [view, setView] = useState<ViewState>({ name: 'home' });
  const [pdfModal, setPdfModal] = useState<TestSummary | null>(null);
  const [loadingMsg, setLoadingMsg] = useState('');

  const openExamById = async (testId: string, filterIds?: string[]) => {
    setLoadingMsg('Loading CBT Test...');
    try {
      const paper = await fetchTest(testId);
      setView({ name: 'exam', paper, filterIds });
    } finally {
      setLoadingMsg('');
    }
  };

  const openConfigureById = async (testId: string) => {
    setLoadingMsg('Loading Test Configuration...');
    try {
      const paper = await fetchTest(testId);
      setView({ name: 'configure', paper });
    } finally {
      setLoadingMsg('');
    }
  };

  if (view.name === 'exam') {
    return (
      <CbtExamPage
        paper={view.paper}
        filterQuestionIds={view.filterIds}
        onSubmitted={(analysis) => setView({ name: 'analysis', analysis })}
        onExit={() => setView({ name: 'library' })}
      />
    );
  }

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100">
      <Navbar
        currentPage={view.name}
        onNavigate={(p) => setView(p === 'home' ? { name: 'home' } : { name: 'library' })}
      />

      <main className="flex-1">
        {loadingMsg && (
          <div className="fixed bottom-4 right-4 z-50 px-4 py-2 rounded-xl bg-slate-900 text-white text-xs font-semibold shadow-lg">
            {loadingMsg}
          </div>
        )}

        {view.name === 'home' && (
          <HomePage
            onConverted={(paper) => setView({ name: 'configure', paper })}
            onStartExam={(id) => openExamById(id)}
            onOpenLibrary={() => setView({ name: 'library' })}
            onViewPdf={(t) => setPdfModal(t)}
          />
        )}

        {view.name === 'library' && (
          <LibraryPage
            onStartExam={(id) => openExamById(id)}
            onConfigure={(id) => openConfigureById(id)}
            onViewPdf={(t) => setPdfModal(t)}
          />
        )}

        {view.name === 'configure' && (
          <ConfigureTestPage
            paper={view.paper}
            onPaperUpdated={(paper) => setView({ name: 'configure', paper })}
            onStartExam={(paper) => setView({ name: 'exam', paper })}
            onBackToLibrary={() => setView({ name: 'library' })}
          />
        )}

        {view.name === 'analysis' && (
          <AnalysisPage
            analysis={view.analysis}
            onRetakeFull={(id) => openExamById(id)}
            onRetakeWrong={(id, wrongIds) => openExamById(id, wrongIds)}
            onBackToLibrary={() => setView({ name: 'library' })}
          />
        )}
      </main>

      {pdfModal && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="w-full max-w-4xl h-[88vh] rounded-2xl overflow-hidden shadow-2xl border border-slate-300 dark:border-slate-700">
            <PdfViewerDrawer
              open={true}
              onClose={() => setPdfModal(null)}
              testId={pdfModal.id}
              title={pdfModal.title}
              pageCount={pdfModal.page_count}
              initialPage={1}
            />
          </div>
        </div>
      )}
    </div>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <AppContent />
    </ThemeProvider>
  );
}
