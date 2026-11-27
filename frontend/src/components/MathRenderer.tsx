import React, { useMemo } from 'react';
import katex from 'katex';
import 'katex/dist/katex.min.css';

interface MathRendererProps {
  content: string;
  className?: string;
}

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function renderInlineFormatting(text: string): string {
  let s = escapeHtml(text);
  s = s.replace(/\*\*(.+?)\*\*/g, '<strong class="font-semibold text-slate-900 dark:text-white">$1</strong>');
  s = s.replace(/`([^`]+)`/g, '<code class="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 font-mono text-xs">$1</code>');
  s = s.replace(/\n/g, '<br />');
  return s;
}

export const MathRenderer: React.FC<MathRendererProps> = ({ content, className = '' }) => {
  const html = useMemo(() => {
    if (!content) return '';
    // Normalize stray spaces before period/comma like "FeBr_3 ."
    const normalized = content.replace(/\$\s+([.,;:])/g, '$$$1');
    const pattern = /(\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\$[^$\n]+?\$|\\\([\s\S]+?\\\))/g;
    const renderedTokens: string[] = [];

    // Replace math blocks with placeholders first so **bold** wrapping math tokens renders cleanly
    const withPlaceholders = normalized.replace(pattern, (part) => {
      const isDisplayDollar = part.startsWith('$$') && part.endsWith('$$') && part.length >= 4;
      const isDisplayBracket = part.startsWith('\\[') && part.endsWith('\\]') && part.length >= 4;
      const isInlineDollar = !isDisplayDollar && part.startsWith('$') && part.endsWith('$') && part.length >= 2;
      const isInlineParen = part.startsWith('\\(') && part.endsWith('\\)') && part.length >= 4;
      const displayMode = isDisplayDollar || isDisplayBracket;
      const expr = part.slice(displayMode || isInlineParen ? 2 : 1, -(displayMode || isInlineParen ? 2 : 1)).trim();

      let rendered = '';
      try {
        rendered = katex.renderToString(expr, {
          displayMode,
          throwOnError: false,
          strict: false,
          output: 'htmlAndMathml',
        });
      } catch {
        rendered = `<code>${escapeHtml(expr)}</code>`;
      }
      const idx = renderedTokens.length;
      renderedTokens.push(rendered);
      return `@@MATH_TOKEN_${idx}@@`;
    });

    const formatted = renderInlineFormatting(withPlaceholders);
    // Keep trailing punctuation (e.g. "." or ",") glued to inline KaTeX spans to avoid orphan leading-period line wraps
    const glued = formatted.replace(/@@MATH_TOKEN_(\d+)@@([.,;:!?])/g, '<span class="whitespace-nowrap">@@MATH_TOKEN_$1@@$2</span>');
    return glued.replace(/@@MATH_TOKEN_(\d+)@@/g, (_, idxStr) => renderedTokens[Number(idxStr)] || '');
  }, [content]);

  return <span className={`leading-relaxed break-words ${className}`} dangerouslySetInnerHTML={{ __html: html }} />;
};
