import React, { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, ExternalLink, FileText, X, ZoomIn, ZoomOut } from 'lucide-react';

interface PdfViewerDrawerProps {
  open: boolean;
  onClose: () => void;
  testId: string;
  title: string;
  pageCount: number;
  initialPage?: number;
}

export const PdfViewerDrawer: React.FC<PdfViewerDrawerProps> = ({
  open,
  onClose,
  testId,
  title,
  pageCount,
  initialPage = 1,
}) => {
  const [page, setPage] = useState(initialPage);
  const [zoom, setZoom] = useState(100);

  useEffect(() => {
    if (initialPage >= 1 && initialPage <= Math.max(1, pageCount)) {
      setPage(initialPage);
    }
  }, [initialPage, pageCount]);

  if (!open) return null;

  const safeMax = Math.max(1, pageCount);

  return (
    <div className="flex flex-col h-full bg-slate-100 dark:bg-slate-950 border-l border-slate-300 dark:border-slate-700">
      <div className="flex items-center justify-between gap-2 px-3 py-2.5 bg-white dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800">
        <div className="flex items-center gap-2 min-w-0">
          <FileText className="w-4 h-4 text-blue-600 shrink-0" />
          <span className="text-xs font-semibold text-slate-800 dark:text-slate-100 truncate">
            PDF View — {title}
          </span>
        </div>
        <div className="flex items-center gap-1 shrink-0">
          <button
            type="button"
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            disabled={page <= 1}
            aria-label="Previous PDF page"
            className="p-1.5 rounded hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 text-slate-700 dark:text-slate-200"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>
          <span className="text-xs font-mono px-1.5 text-slate-700 dark:text-slate-200">
            {page} / {safeMax}
          </span>
          <button
            type="button"
            onClick={() => setPage((p) => Math.min(safeMax, p + 1))}
            disabled={page >= safeMax}
            aria-label="Next PDF page"
            className="p-1.5 rounded hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 text-slate-700 dark:text-slate-200"
          >
            <ChevronRight className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(60, z - 20))}
            aria-label="Zoom out PDF"
            className="p-1.5 rounded hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-200"
          >
            <ZoomOut className="w-4 h-4" />
          </button>
          <span className="text-xs font-mono w-10 text-center text-slate-600 dark:text-slate-300">{zoom}%</span>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(200, z + 20))}
            aria-label="Zoom in PDF"
            className="p-1.5 rounded hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-200"
          >
            <ZoomIn className="w-4 h-4" />
          </button>
          <a
            href={`/api/tests/${encodeURIComponent(testId)}/pdf`}
            target="_blank"
            rel="noreferrer"
            title="Open Raw PDF in New Tab"
            className="p-1.5 rounded hover:bg-slate-100 dark:hover:bg-slate-800 text-blue-600 dark:text-blue-400"
          >
            <ExternalLink className="w-4 h-4" />
          </a>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close PDF Drawer"
            className="p-1.5 rounded hover:bg-red-50 dark:hover:bg-red-950 text-slate-500 hover:text-red-600"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-auto p-3 flex justify-center items-start">
        <img
          src={`/api/tests/${encodeURIComponent(testId)}/pages/${page}`}
          alt={`PDF Page ${page}`}
          style={{ width: `${zoom}%`, maxWidth: 'none' }}
          className="rounded-lg shadow-md bg-white border border-slate-200 dark:border-slate-700"
        />
      </div>
    </div>
  );
};
