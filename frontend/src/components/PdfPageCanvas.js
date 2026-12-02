import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Document, Page, pdfjs } from 'react-pdf';
import 'react-pdf/dist/Page/TextLayer.css';
import 'react-pdf/dist/Page/AnnotationLayer.css';
import pdfWorkerSrc from '../pdfWorkerSrc';
import { apiUrl } from '../config';
import { buildAuthHeader, clearSession, getAccessToken } from '../auth';
import { SkeletonBlock } from './WorkspaceStates';

pdfjs.GlobalWorkerOptions.workerSrc = pdfWorkerSrc;

const HIGHLIGHT_CLASS = 'reader-text-highlight';

/**
 * 在文本层中做空白归一化区间匹配，并给命中的 span 加类。
 * 这里只改 DOM class，不拼接 innerHTML，避免任何 XSS 注入面。
 */
function applyTextLayerHighlight(root, snippet) {
  if (!root) return;
  root.querySelectorAll(`.${HIGHLIGHT_CLASS}`).forEach((node) => {
    node.classList.remove(HIGHLIGHT_CLASS);
  });

  const needle = String(snippet || '')
    .replace(/\s+/g, ' ')
    .trim();
  if (!needle) return;

  const spans = Array.from(root.querySelectorAll('.textLayer span'));
  if (spans.length === 0) return;

  // 归一化整层文本，并把每个归一化字符映射回它的 span 下标。
  let normalized = '';
  const spanMap = [];
  spans.forEach((span, spanIndex) => {
    const text = span.textContent || '';
    for (let index = 0; index < text.length; index += 1) {
      const char = text[index];
      if (/\s/.test(char)) {
        if (normalized === '' || normalized.endsWith(' ')) continue;
        normalized += ' ';
        spanMap.push(spanIndex);
      } else {
        normalized += char;
        spanMap.push(spanIndex);
      }
    }
    if (normalized !== '' && !normalized.endsWith(' ')) {
      normalized += ' ';
      spanMap.push(spanIndex);
    }
  });
  while (normalized.endsWith(' ')) {
    normalized = normalized.slice(0, -1);
    spanMap.pop();
  }

  const matchIndex = normalized.toLowerCase().indexOf(needle.toLowerCase());
  if (matchIndex === -1) return;

  const matchedSpans = new Set();
  for (let index = matchIndex; index < matchIndex + needle.length; index += 1) {
    const spanIndex = spanMap[index];
    if (spanIndex === undefined) continue;
    matchedSpans.add(spans[spanIndex]);
  }

  matchedSpans.forEach((span) => span.classList.add(HIGHLIGHT_CLASS));

  const first = matchedSpans.values().next().value;
  if (first && typeof first.scrollIntoView === 'function') {
    first.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }
}

function PdfPageCanvas({ documentId, pageNumber, zoom = 1, highlightSnippet = '' }) {
  const containerRef = useRef(null);
  const [baseWidth, setBaseWidth] = useState(null);
  const [loadError, setLoadError] = useState('');

  const file = useMemo(() => {
    const token = getAccessToken();
    return {
      url: apiUrl(`/api/documents/${encodeURIComponent(documentId)}/file`),
      httpHeaders: buildAuthHeader(token),
    };
  }, [documentId]);

  useEffect(() => {
    const node = containerRef.current;
    if (!node) return undefined;
    if (node.clientWidth > 0) setBaseWidth(Math.floor(node.clientWidth));
    if (typeof ResizeObserver === 'undefined') return undefined;
    const observer = new ResizeObserver((entries) => {
      const entry = entries[0];
      const width = entry && entry.contentRect ? entry.contentRect.width : node.clientWidth;
      if (width > 0) setBaseWidth(Math.floor(width));
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  const handleLoadError = useCallback((error) => {
    if (error && error.status === 401) {
      clearSession('expired');
      return;
    }
    setLoadError('PDF 加载失败，请稍后重试。');
  }, []);

  const handleLoadSuccess = useCallback(() => {
    setLoadError('');
  }, []);

  const handleTextLayerSuccess = useCallback(() => {
    applyTextLayerHighlight(containerRef.current, highlightSnippet);
  }, [highlightSnippet]);

  // 同一页内切换引用时文本层不会重建，需要按新摘录重新着色。
  useEffect(() => {
    applyTextLayerHighlight(containerRef.current, highlightSnippet);
  }, [highlightSnippet]);

  return (
    <div className="pdf-page-canvas" ref={containerRef}>
      {loadError ? (
        <p className="pdf-load-error" role="alert">
          {loadError}
        </p>
      ) : null}
      {baseWidth ? (
        <Document
          file={file}
          onLoadError={handleLoadError}
          onLoadSuccess={handleLoadSuccess}
          loading={<SkeletonBlock width="100%" height={baseWidth * 1.3} />}
          error={
            <p className="pdf-load-error" role="alert">
              PDF 加载失败，请稍后重试。
            </p>
          }
        >
          <Page
            pageNumber={pageNumber}
            width={baseWidth}
            scale={zoom}
            onRenderTextLayerSuccess={handleTextLayerSuccess}
            loading={<SkeletonBlock width="100%" height={baseWidth * 1.3} />}
          />
        </Document>
      ) : (
        <SkeletonBlock width="100%" height={480} />
      )}
    </div>
  );
}

export default PdfPageCanvas;
