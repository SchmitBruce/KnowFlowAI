import React, { Suspense, lazy, useCallback, useEffect, useRef, useState } from 'react';
import { getDocumentPreview } from '../data';
import { apiErrorMessage } from '../auth';
import { FILE_TYPE_LABELS, localizeServerMessage } from '../labels';
import { InlineErrorPanel, SkeletonBlock } from './WorkspaceStates';

// PDF 渲染单独分包：首屏不加载 pdfjs，只有真正打开 PDF 时才拉取。
const PdfPageCanvas = lazy(() => import('./PdfPageCanvas'));

const ZOOM_LEVELS = [0.75, 1, 1.25, 1.5, 2];
const MAX_SELECTION_LENGTH = 1500;
const HIGHLIGHT_MARGIN = 48;

// Reader 模式预览按 (document_id, updated_at) 记忆；模块级缓存让阅读器在
// 分栏折叠、切换模块后重新挂载时不必再解析一遍文件。测试通过
// clearReaderPreviewCache() 复位。
const previewCache = new Map();

function previewCacheKey(documentId, updatedAt) {
  return `${documentId || ''}::${updatedAt || ''}`;
}

export function clearReaderPreviewCache() {
  previewCache.clear();
}

/** 把字符串压缩成单空格文本，同时记录每个归一化字符对应的原始下标。 */
function collapseWithMap(text) {
  let normalized = '';
  const map = [];
  for (let index = 0; index < text.length; index += 1) {
    const char = text[index];
    if (/\s/.test(char)) {
      if (normalized === '' || normalized.endsWith(' ')) continue;
      normalized += ' ';
      map.push(index);
    } else {
      normalized += char;
      map.push(index);
    }
  }
  while (normalized.endsWith(' ')) {
    normalized = normalized.slice(0, -1);
    map.pop();
  }
  return { normalized, map };
}

/**
 * 纯 React 文本切分：把命中区间包进 <mark>，不拼接 innerHTML。
 * 空白归一化保证跨换行或多余空格的摘录也能匹配。
 */
function renderHighlightedText(text, snippet) {
  if (!text || !snippet) return text;
  const needle = snippet.replace(/\s+/g, ' ').trim();
  if (!needle) return text;
  const { normalized, map } = collapseWithMap(text);
  const matchIndex = normalized.toLowerCase().indexOf(needle.toLowerCase());
  if (matchIndex === -1) return text;
  const start = map[matchIndex];
  const end = map[matchIndex + needle.length - 1] + 1;
  if (start === undefined || Number.isNaN(end)) return text;
  return (
    <>
      {text.slice(0, start)}
      <mark className="reader-text-highlight">{text.slice(start, end)}</mark>
      {text.slice(end)}
    </>
  );
}

/** 把 `|` 分隔的连续行渲染成轻量表格，其余行保持段落。 */
function DocumentText({ text, snippet }) {
  const lines = String(text || '').split(/\r?\n/);
  const blocks = [];
  let tableRows = [];

  const flushTable = (key) => {
    if (tableRows.length === 0) return;
    const rows = tableRows;
    tableRows = [];
    blocks.push(
      <table className="reader-table" key={key}>
        <tbody>
          {rows.map((cells, rowIndex) => (
            <tr key={`row-${rowIndex}`}>
              {cells.map((cell, cellIndex) => (
                <td key={`cell-${cellIndex}`}>{renderHighlightedText(cell, snippet)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    );
  };

  lines.forEach((line, index) => {
    if (line.includes('|')) {
      const cells = line.split('|').map((cell) => cell.trim());
      if (cells[0] === '') cells.shift();
      if (cells.length > 0 && cells[cells.length - 1] === '') cells.pop();
      if (cells.length > 0) tableRows.push(cells);
      return;
    }
    flushTable(`table-${index}`);
    if (line.trim() === '') return;
    blocks.push(<p key={`line-${index}`}>{renderHighlightedText(line, snippet)}</p>);
  });
  flushTable(`table-${lines.length}`);

  if (blocks.length === 0) {
    return <p className="reader-empty-text">该页没有可提取的文字内容。</p>;
  }
  return blocks;
}

export function DocumentReader({
  document,
  citationTarget,
  selectionActions = [],
  onClose,
  onReindex,
}) {
  const [page, setPage] = useState(1);
  const [zoom, setZoom] = useState(1);
  const [preview, setPreview] = useState(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState('');
  const [previewReload, setPreviewReload] = useState(0);
  const [selection, setSelection] = useState(null);
  const [citationDismissed, setCitationDismissed] = useState(false);
  const [activeCitation, setActiveCitation] = useState(null);

  const bodyRef = useRef(null);
  const contentRef = useRef(null);
  const lastCitationSeq = useRef(0);
  const lastCitationTarget = useRef(null);

  const documentId = document ? document.id : null;
  const updatedAt = document ? document.updated_at : null;
  const fileType = document ? document.file_type || '' : '';
  const isPdf = fileType === 'pdf';
  // 未提供状态时按可读处理，兼容引用跳转只带最小文档信息的场景。
  const isReady =
    Boolean(document) && document.status !== 'processing' && document.status !== 'failed';
  const needsPreview = isReady && !isPdf && Boolean(documentId);
  const hasPageNumbers = isPdf ? true : preview ? preview.has_page_numbers !== false : true;
  const documentPageCount = document ? Number(document.page_count) || 0 : 0;
  const totalPages = isPdf
    ? documentPageCount
    : Number(preview && preview.page_count) || documentPageCount;
  const selectionEnabled = isReady && selectionActions.length > 0;
  const citationMatchesDocument =
    !activeCitation ||
    !activeCitation.documentId ||
    !documentId ||
    activeCitation.documentId === documentId;

  useEffect(() => {
    setPage(1);
    setZoom(1);
    setSelection(null);
    setCitationDismissed(false);
    setActiveCitation(null);
    setPreview(null);
    setPreviewError('');
    setPreviewLoading(false);
    lastCitationSeq.current = 0;
    lastCitationTarget.current = null;
  }, [documentId]);

  useEffect(() => {
    if (!needsPreview) {
      setPreview(null);
      setPreviewLoading(false);
      setPreviewError('');
      return undefined;
    }
    const key = previewCacheKey(documentId, updatedAt);
    const cached = previewCache.get(key);
    if (cached) {
      setPreview(cached);
      setPreviewLoading(false);
      setPreviewError('');
      return undefined;
    }
    let cancelled = false;
    setPreview(null);
    setPreviewLoading(true);
    setPreviewError('');
    getDocumentPreview(documentId, { mode: 'reader' })
      .then((data) => {
        if (cancelled) return;
        previewCache.set(key, data);
        setPreview(data);
        setPreviewLoading(false);
      })
      .catch((error) => {
        if (cancelled) return;
        setPreviewError(apiErrorMessage(error));
        setPreviewLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [needsPreview, documentId, updatedAt, previewReload]);

  useEffect(() => {
    if (!citationTarget) return;
    // 同一个 citationTarget 可能因 totalPages 变化重跑；对象身份相同就跳过。
    if (lastCitationTarget.current === citationTarget) return;
    lastCitationTarget.current = citationTarget;

    const seq = Number(citationTarget.seq) || 0;
    if (seq > 0 && seq <= lastCitationSeq.current) return;
    if (seq > 0) lastCitationSeq.current = seq;

    setActiveCitation(citationTarget);
    setCitationDismissed(false);

    // 已删除的源文档只展示历史摘录快照，不拿当前文档的页码做跳转。
    if (citationTarget.missingSource) return;
    if (citationTarget.documentId && documentId && citationTarget.documentId !== documentId) {
      return;
    }
    const targetPage = Number(citationTarget.page);
    if (Number.isFinite(targetPage) && targetPage > 0) {
      setPage(totalPages > 0 ? Math.min(Math.floor(targetPage), totalPages) : Math.floor(targetPage));
    }
  }, [citationTarget, documentId, totalPages]);

  const activeSnippet =
    activeCitation && citationMatchesDocument && !activeCitation.missingSource
      ? activeCitation.snippet || ''
      : '';

  useEffect(() => {
    if (isPdf || !activeSnippet || !contentRef.current) return;
    const mark = contentRef.current.querySelector('mark.reader-text-highlight');
    if (mark && typeof mark.scrollIntoView === 'function') {
      mark.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  }, [isPdf, activeSnippet, page, preview]);

  const captureSelection = useCallback(() => {
    if (!selectionEnabled) return;
    const content = contentRef.current;
    const body = bodyRef.current;
    const browserSelection =
      typeof window !== 'undefined' && typeof window.getSelection === 'function'
        ? window.getSelection()
        : null;
    if (
      !content ||
      !body ||
      !browserSelection ||
      browserSelection.rangeCount === 0 ||
      browserSelection.isCollapsed
    ) {
      setSelection(null);
      return;
    }
    const range = browserSelection.getRangeAt(0);
    const anchor = range.commonAncestorContainer;
    if (!anchor || !content.contains(anchor)) {
      setSelection(null);
      return;
    }
    const text = browserSelection.toString().replace(/\s+/g, ' ').trim();
    if (!text) {
      setSelection(null);
      return;
    }
    const rect = range.getBoundingClientRect();
    const bodyRect = body.getBoundingClientRect();
    const topInBody = rect.top - bodyRect.top;
    const flipped = topInBody < HIGHLIGHT_MARGIN;
    setSelection({
      text,
      tooLong: text.length > MAX_SELECTION_LENGTH,
      left: Math.max(rect.left - bodyRect.left, 8),
      top: flipped ? rect.bottom - bodyRect.top + 8 : topInBody,
      flipped,
      page: hasPageNumbers ? page : null,
    });
  }, [selectionEnabled, hasPageNumbers, page]);

  const handleSelectionEvent = useCallback(() => {
    if (!selectionEnabled) return;
    if (typeof window !== 'undefined' && typeof window.requestAnimationFrame === 'function') {
      window.requestAnimationFrame(captureSelection);
    } else {
      captureSelection();
    }
  }, [selectionEnabled, captureSelection]);

  useEffect(() => {
    if (!selection) return undefined;
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') setSelection(null);
    };
    // 选区被浏览器折叠（点击空白处、方向键）后浮层随即收起。
    const handleSelectionChange = () => {
      const browserSelection =
        typeof window !== 'undefined' && typeof window.getSelection === 'function'
          ? window.getSelection()
          : null;
      if (!browserSelection || browserSelection.isCollapsed) setSelection(null);
    };
    window.addEventListener('keydown', handleKeyDown);
    window.document.addEventListener('selectionchange', handleSelectionChange);
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      window.document.removeEventListener('selectionchange', handleSelectionChange);
    };
  }, [selection]);

  const runSelectionAction = useCallback(
    (action) => {
      if (!selection) return;
      if (typeof action.onSelect === 'function') {
        action.onSelect({ text: selection.text, page: selection.page, document });
      }
      setSelection(null);
    },
    [selection, document]
  );

  const goPrev = useCallback(() => {
    setSelection(null);
    setPage((current) => Math.max(1, current - 1));
  }, []);

  const goNext = useCallback(() => {
    setSelection(null);
    setPage((current) => (totalPages ? Math.min(totalPages, current + 1) : current + 1));
  }, [totalPages]);

  const retryPreview = useCallback(() => {
    previewCache.delete(previewCacheKey(documentId, updatedAt));
    setPreviewReload((value) => value + 1);
  }, [documentId, updatedAt]);

  const title = document ? document.filename || '未命名文档' : '文档阅读器';
  const formatLabel = FILE_TYPE_LABELS[fileType] || (fileType ? fileType.toUpperCase() : '文档');
  const failed = Boolean(document) && document.status === 'failed';
  const pagingDisabled = !isReady || !hasPageNumbers || previewLoading || (needsPreview && !preview);
  const pageIndicator = hasPageNumbers ? `${page} / ${totalPages || '—'}` : '全文流式';

  const statusTray = document && !isReady ? (
    <div className={`reader-status-tray${failed ? ' is-failed' : ''}`} role="status">
      <span className={`status-pill status-pill-${document.status}`}>
        {failed ? '索引失败' : '索引中'}
      </span>
      <h2 className="reader-status-title">{failed ? '文档索引失败' : '文档正在后台索引'}</h2>
      <p className="reader-status-description">
        {failed
          ? '修复文件或稍后重试，重新索引完成后即可继续阅读。'
          : '索引完成后即可在此阅读全文、定位引用与划词提问。'}
      </p>
      {failed && document.error_message ? (
        <p className="reader-status-error">{localizeServerMessage(document.error_message)}</p>
      ) : null}
      {failed && onReindex ? (
        <button type="button" className="primary-button" onClick={() => onReindex(document)}>
          重新索引
        </button>
      ) : null}
    </div>
  ) : null;

  let bodyContent = null;
  if (!document) {
    bodyContent = (
      <div className="reader-status-tray" role="status">
        <h2 className="reader-status-title">未选择文档</h2>
        <p className="reader-status-description">从知识库或对话中选择一份文档即可开始阅读。</p>
      </div>
    );
  } else if (!isReady) {
    bodyContent = statusTray;
  } else if (isPdf) {
    bodyContent = (
      <Suspense fallback={<SkeletonBlock width="100%" height={480} />}>
        <PdfPageCanvas
          documentId={documentId}
          pageNumber={page}
          zoom={zoom}
          highlightSnippet={activeSnippet}
        />
      </Suspense>
    );
  } else if (previewLoading) {
    bodyContent = (
      <div className="reader-loading" aria-busy="true">
        <SkeletonBlock width="70%" height={20} />
        <SkeletonBlock width="100%" height={14} />
        <SkeletonBlock width="96%" height={14} />
        <SkeletonBlock width="88%" height={14} />
      </div>
    );
  } else if (previewError) {
    bodyContent = <InlineErrorPanel message={previewError} onRetry={retryPreview} />;
  } else if (!preview) {
    bodyContent = <SkeletonBlock width="100%" height={480} />;
  } else if (!hasPageNumbers) {
    const fullText = (preview.pages || []).map((item) => item.text).join('\n');
    bodyContent = (
      <div className="reader-page" style={{ fontSize: `calc(1rem * ${zoom})` }}>
        <DocumentText text={fullText} snippet={activeSnippet} />
      </div>
    );
  } else {
    const pages = preview.pages || [];
    const current = pages.find((item) => item.page_number === page) || pages[page - 1];
    bodyContent = (
      <div className="reader-page" style={{ fontSize: `calc(1rem * ${zoom})` }}>
        {current ? (
          <DocumentText text={current.text} snippet={activeSnippet} />
        ) : (
          <p className="reader-empty-text">该页没有可提取的文字内容。</p>
        )}
      </div>
    );
  }

  const citationIndex = activeCitation ? activeCitation.citationIndex ?? 1 : 1;
  const showCitation =
    Boolean(activeCitation) &&
    !citationDismissed &&
    (activeCitation.missingSource || citationMatchesDocument);

  return (
    <section className="document-reader" aria-label="文档阅读器">
      <header className="reader-toolbar">
        <div className="reader-toolbar-left">
          <span className="reader-title" title={title}>
            {title}
          </span>
          <span className="reader-badges">
            {document && document.category ? (
              <span className="reader-category-pill">{document.category}</span>
            ) : null}
            <span className={`reader-format-badge reader-format-${fileType || 'unknown'}`}>
              {formatLabel}
            </span>
          </span>
        </div>
        <div className="reader-toolbar-right">
          <div className="reader-pager" role="group" aria-label="翻页">
            <button
              type="button"
              className="reader-control-button"
              aria-label="上一页"
              disabled={pagingDisabled || page <= 1}
              onClick={goPrev}
            >
              ‹
            </button>
            <span className="reader-page-indicator">{pageIndicator}</span>
            <button
              type="button"
              className="reader-control-button"
              aria-label="下一页"
              disabled={pagingDisabled || (totalPages > 0 && page >= totalPages)}
              onClick={goNext}
            >
              ›
            </button>
          </div>
          <div className="reader-zoom" role="group" aria-label="缩放档位">
            {ZOOM_LEVELS.map((level) => (
              <button
                key={level}
                type="button"
                className={`reader-zoom-button${zoom === level ? ' is-active' : ''}`}
                aria-pressed={zoom === level}
                disabled={!isReady}
                onClick={() => setZoom(level)}
              >
                {Math.round(level * 100)}%
              </button>
            ))}
          </div>
          {onClose ? (
            <button type="button" className="reader-collapse-button" onClick={onClose}>
              收起
            </button>
          ) : null}
        </div>
      </header>

      {showCitation ? (
        <div className="reader-citation-bar" role="note">
          <span className="reader-citation-label">当前定位引用 [{citationIndex}]</span>
          <span className="reader-citation-snippet">
            {activeCitation.snippet || '未提供摘录'}
          </span>
          {activeCitation.missingSource ? (
            <span className="reader-citation-missing">
              源文档已不在知识库中，当前展示历史检索片段
            </span>
          ) : null}
          <button
            type="button"
            className="reader-citation-close"
            aria-label="关闭引用对照"
            onClick={() => setCitationDismissed(true)}
          >
            ×
          </button>
        </div>
      ) : null}

      <div className="reader-body" ref={bodyRef}>
        {isReady ? (
          <div
            className={`reader-content${selectionEnabled ? ' is-selectable' : ''}`}
            ref={contentRef}
            tabIndex={selectionEnabled ? 0 : undefined}
            onMouseUp={selectionEnabled ? handleSelectionEvent : undefined}
            onKeyUp={selectionEnabled ? handleSelectionEvent : undefined}
            onScroll={() => setSelection(null)}
          >
            {bodyContent}
          </div>
        ) : (
          <div className="reader-content">{bodyContent}</div>
        )}

        {selection ? (
          <div
            className={`reader-selection-toolbar${selection.flipped ? ' is-flipped' : ''}`}
            style={{ top: selection.top, left: selection.left }}
            role="toolbar"
            aria-label="划词操作"
          >
            {selection.tooLong ? (
              <span className="reader-selection-hint">选区超过 1,500 字，请精简后再操作。</span>
            ) : (
              selectionActions.map((action, index) => (
                <button
                  key={action.key || action.label || index}
                  type="button"
                  className="reader-selection-action"
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => runSelectionAction(action)}
                >
                  {action.label}
                </button>
              ))
            )}
          </div>
        ) : null}
      </div>
    </section>
  );
}

export default DocumentReader;
