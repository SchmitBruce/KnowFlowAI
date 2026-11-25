import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  deleteDocument,
  getDocumentPreview,
  getDocumentStats,
  listDocuments,
  reindexDocument,
  uploadDocument,
} from './data';
import { apiErrorMessage, getAccessToken } from './auth';
import {
  FILE_TYPE_LABELS,
  FILE_TYPE_OPTIONS,
  STATUS_LABELS,
  formatBytes,
  formatDateTime,
  localizeServerMessage,
} from './labels';

const PAGE_SIZE = 10;

const EMPTY_STATS = {
  total: 0,
  ready: 0,
  processing: 0,
  failed: 0,
  total_size_bytes: 0,
  total_pages: 0,
  total_chunks: 0,
  by_type: {},
};

function StatCard({ label, value, hint }) {
  return (
    <div className="stat-card">
      <span className="stat-label">{label}</span>
      <span className="stat-value">{value}</span>
      {hint ? <span className="stat-hint">{hint}</span> : null}
    </div>
  );
}

function StatusPill({ status }) {
  return <span className={`status-pill status-pill-${status}`}>{STATUS_LABELS[status] || status}</span>;
}

function PreviewPanel({ preview, onClose }) {
  if (!preview) return null;
  return (
    <div className="preview-overlay" onClick={onClose}>
      <section
        className="preview-panel"
        role="dialog"
        aria-label={`文档预览：${preview.filename}`}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="preview-header">
          <div>
            <h3>{preview.filename}</h3>
            <p className="preview-meta">
              共 {preview.page_count} 页 · 提取前 {preview.pages.length} 页文字
              {preview.truncated ? '（内容较长，仅显示部分）' : ''}
            </p>
          </div>
          <button type="button" className="icon-button" aria-label="关闭预览" onClick={onClose}>
            ×
          </button>
        </header>
        <div className="preview-body">
          {preview.pages.length === 0 ? (
            <p className="preview-empty">这份文档没有可预览的文字内容。</p>
          ) : (
            preview.pages.map((page, index) => (
              <article className="preview-page" key={index}>
                <h4>{page.page_number ? `第 ${page.page_number} 页` : '正文'}</h4>
                <p>{page.text}</p>
              </article>
            ))
          )}
        </div>
      </section>
    </div>
  );
}

function KnowledgeView({ onDocumentsChanged }) {
  const [stats, setStats] = useState(EMPTY_STATS);
  const [rows, setRows] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [query, setQuery] = useState('');
  const [fileType, setFileType] = useState('');
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [busyId, setBusyId] = useState(null);
  const [preview, setPreview] = useState(null);
  const [localError, setLocalError] = useState(null);
  const fileInputRef = useRef(null);
  // The search box debounces itself; the ref keeps the latest text so a slow
  // response for an older query cannot overwrite a newer one.
  const queryRef = useRef('');
  const requestIdRef = useRef(0);

  const refresh = useCallback(
    async ({ page: nextPage = page, query: nextQuery = queryRef.current, fileType: nextType = fileType } = {}) => {
      const requestId = ++requestIdRef.current;
      setLoading(true);
      try {
        const [list, stat] = await Promise.all([
          listDocuments({ page: nextPage, pageSize: PAGE_SIZE, query: nextQuery, fileType: nextType }),
          getDocumentStats(),
        ]);
        if (requestId !== requestIdRef.current) return;
        setRows(list.documents || []);
        setTotal(list.total || 0);
        setPage(list.page || nextPage);
        setStats(stat || EMPTY_STATS);
        setLocalError(null);
      } catch (fetchError) {
        if (requestId !== requestIdRef.current) return;
        if (getAccessToken()) setLocalError({ message: apiErrorMessage(fetchError) });
      } finally {
        if (requestId === requestIdRef.current) setLoading(false);
      }
    },
    [page, fileType]
  );

  useEffect(() => {
    refresh({ page: 1 });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fileType]);

  useEffect(() => {
    const timer = setTimeout(() => {
      if (query !== queryRef.current) {
        queryRef.current = query;
        refresh({ page: 1, query });
      }
    }, 300);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query]);

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  const handleUpload = async (file) => {
    if (!file) return;
    const extension = `.${file.name.split('.').pop().toLowerCase()}`;
    if (!['.pdf', '.docx', '.pptx'].includes(extension)) {
      setLocalError({ message: '请上传 PDF、Word 或 PPT 文件。' });
      return;
    }
    setUploading(true);
    setLocalError(null);
    try {
      await uploadDocument(file);
      await refresh({ page: 1 });
      if (onDocumentsChanged) await onDocumentsChanged();
    } catch (uploadError) {
      if (getAccessToken()) {
        setLocalError({
          message: apiErrorMessage(uploadError, {
            timeoutMessage: '上传超时——文件可能过大，请尝试更小的文件。',
          }),
        });
      }
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (document) => {
    if (!window.confirm(`确定删除“${document.filename}”？此操作无法撤销。`)) return;
    setBusyId(document.id);
    setLocalError(null);
    try {
      await deleteDocument(document.id);
      await refresh();
      if (onDocumentsChanged) await onDocumentsChanged();
    } catch (deleteError) {
      if (getAccessToken()) setLocalError({ message: apiErrorMessage(deleteError) });
    } finally {
      setBusyId(null);
    }
  };

  const handleReindex = async (document) => {
    setBusyId(document.id);
    setLocalError(null);
    try {
      await reindexDocument(document.id);
      await refresh();
      if (onDocumentsChanged) await onDocumentsChanged();
    } catch (reindexError) {
      if (getAccessToken()) setLocalError({ message: apiErrorMessage(reindexError) });
    } finally {
      setBusyId(null);
    }
  };

  const handlePreview = async (document) => {
    setBusyId(document.id);
    setLocalError(null);
    try {
      const data = await getDocumentPreview(document.id);
      setPreview(data);
    } catch (previewError) {
      if (getAccessToken()) {
        setLocalError({
          message: localizeServerMessage(apiErrorMessage(previewError)),
        });
      }
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="page-container knowledge-page">
      <header className="page-header">
        <div>
          <h1>知识库</h1>
          <p className="page-subtitle">管理已导入的文档，让对话和出题都能检索它们。</p>
        </div>
        <div className="page-actions">
          <input
            type="file"
            ref={fileInputRef}
            accept=".pdf,.docx,.pptx"
            className="visually-hidden"
            id="knowledge-file-upload"
            onChange={(event) => {
              const file = event.target.files && event.target.files[0];
              handleUpload(file);
              event.target.value = '';
            }}
          />
          <button
            type="button"
            className="primary-button"
            onClick={() => fileInputRef.current && fileInputRef.current.click()}
            disabled={uploading}
          >
            {uploading ? '上传中…' : '上传文档'}
          </button>
        </div>
      </header>

      <div className="stats-grid">
        <StatCard label="文档总数" value={stats.total} hint={`已就绪 ${stats.ready}`} />
        <StatCard label="索引中" value={stats.processing} hint={`失败 ${stats.failed}`} />
        <StatCard label="总页数" value={stats.total_pages} />
        <StatCard label="总大小" value={formatBytes(stats.total_size_bytes)} hint={`共 ${stats.total_chunks} 个分块`} />
      </div>

      {localError ? (
        <div className="banner banner-error" role="alert">
          <span>{localError.message}</span>
          <button
            type="button"
            className="icon-button"
            aria-label="关闭错误提示"
            onClick={() => setLocalError(null)}
          >
            ×
          </button>
        </div>
      ) : null}

      <div className="toolbar">
        <input
          type="search"
          className="search-input"
          placeholder="搜索文件名…"
          aria-label="搜索文档"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
        <select
          className="type-select"
          aria-label="按类型筛选"
          value={fileType}
          onChange={(event) => setFileType(event.target.value)}
        >
          {FILE_TYPE_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
        <button
          type="button"
          className="ghost-button"
          onClick={() => refresh()}
          disabled={loading}
        >
          {loading ? '刷新中…' : '刷新'}
        </button>
      </div>

      {rows.length === 0 && !loading ? (
        <div className="empty-state">
          <p>
            {query || fileType
              ? '没有符合条件的文档。'
              : '知识库还是空的，先上传一份 PDF / Word / PPT 文档吧。'}
          </p>
        </div>
      ) : (
        <div className="document-table-wrap">
          <table className="document-table">
            <thead>
              <tr>
                <th scope="col">文件名</th>
                <th scope="col">类型</th>
                <th scope="col">状态</th>
                <th scope="col">页数</th>
                <th scope="col">分块</th>
                <th scope="col">大小</th>
                <th scope="col">导入时间</th>
                <th scope="col">操作</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((document) => (
                <tr key={document.id} className={busyId === document.id ? 'is-busy' : undefined}>
                  <td>
                    <span className="doc-name" title={document.filename}>
                      {document.filename}
                    </span>
                    {document.status === 'failed' && document.error_message ? (
                      <span className="doc-error">{document.error_message}</span>
                    ) : null}
                  </td>
                  <td>{FILE_TYPE_LABELS[document.file_type] || document.file_type || '—'}</td>
                  <td>
                    <StatusPill status={document.status} />
                  </td>
                  <td>{document.page_count}</td>
                  <td>{document.chunk_count}</td>
                  <td>{formatBytes(document.file_size_bytes)}</td>
                  <td>{formatDateTime(document.created_at)}</td>
                  <td className="row-actions-cell">
                    <button
                      type="button"
                      className="link-button"
                      disabled={busyId === document.id || document.status !== 'ready'}
                      onClick={() => handlePreview(document)}
                    >
                      预览
                    </button>
                    <button
                      type="button"
                      className="link-button"
                      disabled={busyId === document.id}
                      onClick={() => handleReindex(document)}
                    >
                      重新索引
                    </button>
                    <button
                      type="button"
                      className="link-button danger"
                      disabled={busyId === document.id}
                      onClick={() => handleDelete(document)}
                    >
                      删除
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <footer className="table-footer">
        <span>
          共 {total} 篇文档 · 第 {page}/{totalPages} 页
        </span>
        <span className="pager">
          <button
            type="button"
            className="ghost-button"
            disabled={page <= 1 || loading}
            onClick={() => refresh({ page: page - 1 })}
          >
            上一页
          </button>
          <button
            type="button"
            className="ghost-button"
            disabled={page >= totalPages || loading}
            onClick={() => refresh({ page: page + 1 })}
          >
            下一页
          </button>
        </span>
      </footer>

      <PreviewPanel preview={preview} onClose={() => setPreview(null)} />
    </div>
  );
}

export default KnowledgeView;
