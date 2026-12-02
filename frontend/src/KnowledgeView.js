import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  deleteDocument,
  downloadDocumentFile,
  getDocumentPreview,
  getDocumentStats,
  listDocuments,
  reindexDocument,
  renameDocumentCategory,
  updateDocumentMetadata,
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
import { replaceLocation } from './routing';
import { EmptyStatePanel, InlineErrorPanel, SkeletonBlock } from './components/WorkspaceStates';

const PAGE_SIZE = 10;
const KNOWLEDGE_PATH = '/knowledge';

// Sentinel used in the category <select> and URL for the "未分类" bucket, which
// the API takes as `uncategorized=true` rather than a literal category name.
const UNCATEGORIZED = '__uncategorized__';
export const DEFAULT_CATEGORIES = ['课程讲义', '学术论文', '技术文档', '项目资料', '个人笔记'];
const CATEGORY_MAX_LENGTH = 24;
const MAX_TAGS = 10;
const TAG_MAX_LENGTH = 24;

const STATUS_OPTIONS = [
  { value: '', label: '全部状态' },
  { value: 'ready', label: STATUS_LABELS.ready },
  { value: 'processing', label: STATUS_LABELS.processing },
  { value: 'failed', label: STATUS_LABELS.failed },
];

const EMPTY_STATS = {
  total: 0,
  ready: 0,
  processing: 0,
  failed: 0,
  total_size_bytes: 0,
  total_pages: 0,
  total_chunks: 0,
  by_type: {},
  summarized: 0,
  categories: [],
  tags: [],
};

function readFiltersFromUrl() {
  const params = new URLSearchParams(window.location.search);
  const pageValue = Number(params.get('page'));
  const hasSummary = params.get('has_summary');
  return {
    query: params.get('q') || '',
    category: params.get('category') || '',
    tags: params.getAll('tags').filter(Boolean),
    fileType: params.get('file_type') || '',
    status: params.get('status') || '',
    onlySummarized: hasSummary === '1' || hasSummary === 'true',
    page: Number.isFinite(pageValue) && pageValue >= 1 ? pageValue : 1,
  };
}

/** 逗号（中英文）分隔的标签输入解析，忽略大小写去重并保留原大小写。 */
function parseTags(raw) {
  const seen = new Set();
  const result = [];
  raw.split(/[,，]/).forEach((part) => {
    const tag = part.trim();
    if (!tag) return;
    const key = tag.toLowerCase();
    if (seen.has(key)) return;
    seen.add(key);
    result.push(tag);
  });
  return result;
}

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
  // Read the URL once so a refresh restores the full filter set. The page
  // counter is owned separately because it changes without touching filters.
  const initialRef = useRef(null);
  if (initialRef.current === null) initialRef.current = readFiltersFromUrl();
  const initial = initialRef.current;

  const [filters, setFilters] = useState({
    query: initial.query,
    category: initial.category,
    tags: initial.tags,
    fileType: initial.fileType,
    status: initial.status,
    onlySummarized: initial.onlySummarized,
  });
  const [queryInput, setQueryInput] = useState(initial.query);
  const [page, setPage] = useState(initial.page);

  const [stats, setStats] = useState(EMPTY_STATS);
  const [rows, setRows] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [fetchError, setFetchError] = useState(null);
  const [reloadToken, setReloadToken] = useState(0);

  const [uploading, setUploading] = useState(false);
  const [busyId, setBusyId] = useState(null);
  const [preview, setPreview] = useState(null);
  const [actionError, setActionError] = useState(null);

  const [editingId, setEditingId] = useState(null);
  const [editCategory, setEditCategory] = useState('');
  const [editTags, setEditTags] = useState('');
  const [editError, setEditError] = useState(null);

  const [renameOpen, setRenameOpen] = useState(false);
  const [renameFrom, setRenameFrom] = useState('');
  const [renameTo, setRenameTo] = useState('');
  const [renameBusy, setRenameBusy] = useState(false);

  const fileInputRef = useRef(null);
  const requestIdRef = useRef(0);

  const requestReload = useCallback(() => {
    setReloadToken((token) => token + 1);
  }, []);

  // Bundle the fetch inputs so the effect has one honest dependency: `token`
  // is a manual refresh trigger that must re-run the fetch without changing
  // any filter or page value.
  const request = useMemo(
    () => ({ filters, page, token: reloadToken }),
    [filters, page, reloadToken]
  );

  // ---- data loading -----------------------------------------------------
  useEffect(() => {
    const { filters: activeFilters, page: activePage } = request;
    const requestId = ++requestIdRef.current;
    let cancelled = false;
    setLoading(true);

    (async () => {
      try {
        const [list, stat] = await Promise.all([
          listDocuments({
            page: activePage,
            pageSize: PAGE_SIZE,
            query: activeFilters.query,
            fileType: activeFilters.fileType,
            category: activeFilters.category === UNCATEGORIZED ? '' : activeFilters.category,
            uncategorized: activeFilters.category === UNCATEGORIZED,
            tags: activeFilters.tags,
            status: activeFilters.status,
            hasSummary: activeFilters.onlySummarized ? true : null,
          }),
          getDocumentStats(),
        ]);
        if (cancelled || requestId !== requestIdRef.current) return;

        const normalized = {
          ...EMPTY_STATS,
          ...(stat || {}),
          categories: (stat && stat.categories) || [],
          tags: (stat && stat.tags) || [],
        };

        // A category or tag can disappear when the last document using it is
        // removed or relabelled. Drop the stale filter and refetch rather than
        // leaving the list stuck on a filter that can never match again.
        const categoryNames = normalized.categories.map((item) => item.name);
        const tagNames = new Set(normalized.tags.map((item) => item.name));
        // Built-in recommended categories are always selectable, so only a
        // non-default category that vanished from the aggregate is stale.
        const invalidCategory =
          activeFilters.category !== '' &&
          activeFilters.category !== UNCATEGORIZED &&
          !DEFAULT_CATEGORIES.includes(activeFilters.category) &&
          !categoryNames.includes(activeFilters.category);
        const remainingTags = activeFilters.tags.filter((tag) => tagNames.has(tag));
        const tagsChanged = remainingTags.length !== activeFilters.tags.length;

        setStats(normalized);
        if (invalidCategory || tagsChanged) {
          setFilters((previous) => ({
            ...previous,
            category: invalidCategory ? '' : previous.category,
            tags: tagsChanged ? remainingTags : previous.tags,
          }));
          return;
        }

        setRows(list.documents || []);
        setTotal(list.total || 0);
        setFetchError(null);
      } catch (error) {
        if (cancelled || requestId !== requestIdRef.current) return;
        if (getAccessToken()) setFetchError({ message: apiErrorMessage(error) });
      } finally {
        if (!cancelled && requestId === requestIdRef.current) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [request]);

  // Keep window.location.search in step with the active filters (replaceState
  // so typing a query does not flood browser history).
  useEffect(() => {
    const params = new URLSearchParams();
    if (filters.query) params.set('q', filters.query);
    if (filters.category === UNCATEGORIZED) params.set('category', UNCATEGORIZED);
    else if (filters.category) params.set('category', filters.category);
    filters.tags.forEach((tag) => params.append('tags', tag));
    if (filters.fileType) params.set('file_type', filters.fileType);
    if (filters.status) params.set('status', filters.status);
    if (filters.onlySummarized) params.set('has_summary', '1');
    if (page > 1) params.set('page', String(page));
    const query = params.toString();
    replaceLocation(query ? `${KNOWLEDGE_PATH}?${query}` : KNOWLEDGE_PATH);
  }, [filters, page]);

  // Debounce the search box before it becomes a committed filter.
  useEffect(() => {
    if (queryInput === filters.query) return undefined;
    const timer = setTimeout(() => {
      setPage(1);
      setFilters((previous) => ({ ...previous, query: queryInput }));
    }, 300);
    return () => clearTimeout(timer);
  }, [queryInput, filters.query]);

  // Back/forward should restore whatever filter set the URL now points at.
  useEffect(() => {
    const handlePopState = () => {
      const next = readFiltersFromUrl();
      setQueryInput(next.query);
      setPage(next.page);
      setFilters({
        query: next.query,
        category: next.category,
        tags: next.tags,
        fileType: next.fileType,
        status: next.status,
        onlySummarized: next.onlySummarized,
      });
    };
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, []);

  const updateFilter = (patch) => {
    setPage(1);
    setFilters((previous) => ({ ...previous, ...patch }));
  };

  const toggleTag = (tag) => {
    const active = filters.tags.includes(tag);
    updateFilter({
      tags: active ? filters.tags.filter((item) => item !== tag) : [...filters.tags, tag],
    });
  };

  const clearFilters = () => {
    setQueryInput('');
    setPage(1);
    setFilters({
      query: '',
      category: '',
      tags: [],
      fileType: '',
      status: '',
      onlySummarized: false,
    });
  };

  const hasActiveFilters = Boolean(
    filters.query ||
      filters.category ||
      filters.tags.length ||
      filters.fileType ||
      filters.status ||
      filters.onlySummarized
  );

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  const categoryChoices = useMemo(() => {
    const counts = new Map((stats.categories || []).map((item) => [item.name, item.count]));
    const names = [...DEFAULT_CATEGORIES];
    (stats.categories || []).forEach((item) => {
      if (!names.includes(item.name)) names.push(item.name);
    });
    return names.map((name) => ({ name, count: counts.get(name) || 0 }));
  }, [stats.categories]);

  // ---- actions ----------------------------------------------------------
  const handleUpload = async (file) => {
    if (!file) return;
    const extension = `.${file.name.split('.').pop().toLowerCase()}`;
    if (!['.pdf', '.docx', '.pptx'].includes(extension)) {
      setActionError({ message: '请上传 PDF、Word 或 PPT 文件。' });
      return;
    }
    setUploading(true);
    setActionError(null);
    try {
      await uploadDocument(file);
      setPage(1);
      requestReload();
      if (onDocumentsChanged) await onDocumentsChanged();
    } catch (uploadError) {
      if (getAccessToken()) {
        setActionError({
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
    setActionError(null);
    try {
      await deleteDocument(document.id);
      requestReload();
      if (onDocumentsChanged) await onDocumentsChanged();
    } catch (deleteError) {
      if (getAccessToken()) setActionError({ message: apiErrorMessage(deleteError) });
    } finally {
      setBusyId(null);
    }
  };

  const handleReindex = async (document) => {
    setBusyId(document.id);
    setActionError(null);
    try {
      await reindexDocument(document.id);
      requestReload();
      if (onDocumentsChanged) await onDocumentsChanged();
    } catch (reindexError) {
      if (getAccessToken()) setActionError({ message: apiErrorMessage(reindexError) });
    } finally {
      setBusyId(null);
    }
  };

  const handlePreview = async (document) => {
    setBusyId(document.id);
    setActionError(null);
    try {
      const data = await getDocumentPreview(document.id);
      setPreview(data);
    } catch (previewError) {
      if (getAccessToken()) {
        setActionError({ message: localizeServerMessage(apiErrorMessage(previewError)) });
      }
    } finally {
      setBusyId(null);
    }
  };

  const handleDownload = async (document) => {
    setBusyId(document.id);
    setActionError(null);
    try {
      await downloadDocumentFile(document.id, document.filename);
    } catch (downloadError) {
      // 401 already cleared the session in data.js; keep the rest on this page.
      if (getAccessToken()) {
        const message =
          downloadError && downloadError.message
            ? localizeServerMessage(downloadError.message)
            : '下载失败，请稍后重试。';
        setActionError({ message });
      }
    } finally {
      setBusyId(null);
    }
  };

  const openEditor = (document) => {
    setEditingId(document.id);
    setEditCategory(document.category || '');
    setEditTags((document.tags || []).join(', '));
    setEditError(null);
    setActionError(null);
  };

  const handleSaveMetadata = async (document) => {
    const tags = parseTags(editTags);
    if (tags.length > MAX_TAGS) {
      setEditError(`最多只能添加 ${MAX_TAGS} 个标签。`);
      return;
    }
    if (tags.some((tag) => tag.length > TAG_MAX_LENGTH)) {
      setEditError(`单个标签不能超过 ${TAG_MAX_LENGTH} 个字符。`);
      return;
    }
    const category = editCategory.trim();
    if (category.length > CATEGORY_MAX_LENGTH) {
      setEditError(`分类名不能超过 ${CATEGORY_MAX_LENGTH} 个字符。`);
      return;
    }
    setBusyId(document.id);
    setEditError(null);
    try {
      await updateDocumentMetadata(document.id, { category: category || null, tags });
      setEditingId(null);
      requestReload();
      if (onDocumentsChanged) await onDocumentsChanged();
    } catch (saveError) {
      if (getAccessToken()) setEditError(apiErrorMessage(saveError));
    } finally {
      setBusyId(null);
    }
  };

  const handleRenameSubmit = async () => {
    const from = renameFrom.trim();
    const to = renameTo.trim();
    if (!from || !to) return;
    setRenameBusy(true);
    setActionError(null);
    try {
      await renameDocumentCategory(from, to);
      // Keep the visible filter pointing at the renamed category instead of
      // letting the empty-fallback clear it on the next stats refresh.
      if (filters.category === from) updateFilter({ category: to });
      else requestReload();
      setRenameOpen(false);
      setRenameFrom('');
      setRenameTo('');
      if (onDocumentsChanged) await onDocumentsChanged();
    } catch (renameError) {
      if (getAccessToken()) setActionError({ message: apiErrorMessage(renameError) });
    } finally {
      setRenameBusy(false);
    }
  };

  return (
    <div className="page-container knowledge-page">
      <header className="page-header">
        <div>
          <h1>知识库</h1>
          <p className="page-subtitle">管理已导入的文档，让对话、总结和出题都能检索它们。</p>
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
        <StatCard label="已总结文档" value={stats.summarized} hint="含全文总结" />
        <StatCard label="索引中" value={stats.processing} hint={`失败 ${stats.failed}`} />
        <StatCard label="总页数" value={stats.total_pages} />
        <StatCard
          label="总大小"
          value={formatBytes(stats.total_size_bytes)}
          hint={`共 ${stats.total_chunks} 个分块`}
        />
      </div>

      {actionError ? (
        <div className="banner banner-error" role="alert">
          <span>{actionError.message}</span>
          <button
            type="button"
            className="icon-button"
            aria-label="关闭错误提示"
            onClick={() => setActionError(null)}
          >
            ×
          </button>
        </div>
      ) : null}

      <div className="filter-bar">
        <input
          type="search"
          className="search-input"
          placeholder="搜索文件名、分类、标签或总结…"
          aria-label="搜索文档"
          value={queryInput}
          onChange={(event) => setQueryInput(event.target.value)}
        />
        <select
          className="type-select"
          aria-label="按分类筛选"
          value={filters.category}
          onChange={(event) => updateFilter({ category: event.target.value })}
        >
          <option value="">全部分类</option>
          <option value={UNCATEGORIZED}>未分类</option>
          {categoryChoices.map((item) => (
            <option key={item.name} value={item.name}>
              {item.count > 0 ? `${item.name}（${item.count}）` : item.name}
            </option>
          ))}
        </select>
        <select
          className="type-select"
          aria-label="按类型筛选"
          value={filters.fileType}
          onChange={(event) => updateFilter({ fileType: event.target.value })}
        >
          {FILE_TYPE_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
        <select
          className="type-select"
          aria-label="按状态筛选"
          value={filters.status}
          onChange={(event) => updateFilter({ status: event.target.value })}
        >
          {STATUS_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
        <label className="toggle-field">
          <input
            type="checkbox"
            checked={filters.onlySummarized}
            onChange={(event) => updateFilter({ onlySummarized: event.target.checked })}
          />
          仅看已总结
        </label>
        <button
          type="button"
          className="ghost-button"
          onClick={() => setRenameOpen((open) => !open)}
        >
          批量改名分类
        </button>
      </div>

      {renameOpen ? (
        <div className="rename-bar" role="group" aria-label="批量改名分类">
          <select
            aria-label="选择要改名的分类"
            value={renameFrom}
            onChange={(event) => setRenameFrom(event.target.value)}
          >
            <option value="">选择分类</option>
            {stats.categories.map((item) => (
              <option key={item.name} value={item.name}>
                {item.name}（{item.count}）
              </option>
            ))}
          </select>
          <input
            type="text"
            aria-label="新分类名"
            placeholder="新的分类名"
            maxLength={CATEGORY_MAX_LENGTH}
            value={renameTo}
            onChange={(event) => setRenameTo(event.target.value)}
          />
          <button
            type="button"
            className="primary-button"
            disabled={renameBusy || !renameFrom || !renameTo.trim()}
            onClick={handleRenameSubmit}
          >
            {renameBusy ? '改名中…' : '确认改名'}
          </button>
          <button type="button" className="ghost-button" onClick={() => setRenameOpen(false)}>
            取消
          </button>
        </div>
      ) : null}

      {stats.tags.length > 0 ? (
        <div className="tag-filter-row" role="group" aria-label="按标签筛选">
          <span className="filter-label">标签</span>
          {stats.tags.map((item) => {
            const active = filters.tags.includes(item.name);
            return (
              <button
                key={item.name}
                type="button"
                className={`tag-toggle${active ? ' is-active' : ''}`}
                aria-pressed={active}
                onClick={() => toggleTag(item.name)}
              >
                {item.name}（{item.count}）
              </button>
            );
          })}
        </div>
      ) : null}

      <datalist id="knowledge-category-options">
        {categoryChoices.map((item) => (
          <option key={item.name} value={item.name} />
        ))}
      </datalist>

      {fetchError ? (
        <InlineErrorPanel message={fetchError.message} onRetry={requestReload} />
      ) : null}

      {fetchError && rows.length === 0 ? null : loading && rows.length === 0 ? (
        <div className="document-skeleton" role="status" aria-label="正在加载文档">
          <SkeletonBlock height={52} style={{ marginBottom: 10 }} />
          <SkeletonBlock height={52} style={{ marginBottom: 10 }} />
          <SkeletonBlock height={52} />
        </div>
      ) : !loading && stats.total === 0 ? (
        <EmptyStatePanel
          title="知识库还是空的"
          description="上传一份 PDF / Word / PPT 文档，开启问答、总结与自测。"
          actionLabel="上传第一份文档"
          onAction={() => fileInputRef.current && fileInputRef.current.click()}
        />
      ) : !loading && rows.length === 0 && hasActiveFilters ? (
        <div className="filter-empty">
          <p>未找到匹配当前筛选条件的文档</p>
          <button type="button" className="ghost-button" onClick={clearFilters}>
            清空筛选条件
          </button>
        </div>
      ) : (
        <div className="document-table-wrap">
          <table className="document-table">
            <thead>
              <tr>
                <th scope="col">文档</th>
                <th scope="col">分类</th>
                <th scope="col">标签</th>
                <th scope="col">状态</th>
                <th scope="col">页数</th>
                <th scope="col">分块</th>
                <th scope="col">大小</th>
                <th scope="col">导入时间</th>
                <th scope="col">操作</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((document) => {
                const isEditing = editingId === document.id;
                return (
                  <React.Fragment key={document.id}>
                    <tr className={busyId === document.id ? 'is-busy' : undefined}>
                      <td>
                        <div className="doc-title-line">
                          <span className="doc-name" title={document.filename}>
                            {document.filename}
                          </span>
                          <span className="format-badge">
                            {FILE_TYPE_LABELS[document.file_type] || document.file_type || '—'}
                          </span>
                          {document.has_summary ? (
                            <span className="summary-badge">已总结</span>
                          ) : null}
                        </div>
                        {document.summary_excerpt ? (
                          <span className="doc-excerpt" title={document.summary_excerpt}>
                            {document.summary_excerpt}
                          </span>
                        ) : null}
                        {document.status === 'failed' && document.error_message ? (
                          <span className="doc-error">{document.error_message}</span>
                        ) : null}
                      </td>
                      <td>
                        {document.category ? (
                          <span className="meta-pill">{document.category}</span>
                        ) : (
                          <span className="meta-pill is-muted">未分类</span>
                        )}
                      </td>
                      <td>
                        {(document.tags || []).length > 0 ? (
                          <span className="tag-chips">
                            {(document.tags || []).map((tag) => (
                              <span key={tag} className="tag-chip">
                                {tag}
                              </span>
                            ))}
                          </span>
                        ) : (
                          <span className="cell-muted">—</span>
                        )}
                      </td>
                      <td>
                        <StatusPill status={document.status} />
                      </td>
                      <td>{document.page_count}</td>
                      <td>{document.chunk_count}</td>
                      <td>{formatBytes(document.file_size_bytes)}</td>
                      <td>{formatDateTime(document.created_at)}</td>
                      <td className="row-actions-cell">
                        <div className="row-actions">
                          <button
                            type="button"
                            className="link-button"
                            disabled={busyId === document.id}
                            onClick={() => openEditor(document)}
                          >
                            编辑分类/标签
                          </button>
                          <button
                            type="button"
                            className="link-button"
                            disabled={busyId === document.id}
                            onClick={() => handleDownload(document)}
                          >
                            下载原文件
                          </button>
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
                            重建索引
                          </button>
                          <button
                            type="button"
                            className="link-button danger"
                            disabled={busyId === document.id}
                            onClick={() => handleDelete(document)}
                          >
                            删除
                          </button>
                        </div>
                      </td>
                    </tr>
                    {isEditing ? (
                      <tr className="doc-editor-row">
                        <td colSpan={9}>
                          <div className="doc-editor">
                            <label className="doc-editor-field">
                              <span>分类</span>
                              <input
                                type="text"
                                list="knowledge-category-options"
                                aria-label="分类"
                                placeholder="未分类（可留空）"
                                maxLength={CATEGORY_MAX_LENGTH}
                                value={editCategory}
                                onChange={(event) => setEditCategory(event.target.value)}
                              />
                            </label>
                            <label className="doc-editor-field doc-editor-field-wide">
                              <span>标签</span>
                              <input
                                type="text"
                                aria-label="标签"
                                placeholder="用逗号分隔，例如：重点, 复习"
                                value={editTags}
                                onChange={(event) => setEditTags(event.target.value)}
                              />
                              <span className="field-hint">
                                最多 {MAX_TAGS} 个标签，单个标签不超过 {TAG_MAX_LENGTH} 个字符。
                              </span>
                            </label>
                            {editError ? (
                              <span className="editor-error" role="alert">
                                {editError}
                              </span>
                            ) : null}
                            <div className="editor-actions">
                              <button
                                type="button"
                                className="primary-button"
                                disabled={busyId === document.id}
                                onClick={() => handleSaveMetadata(document)}
                              >
                                保存
                              </button>
                              <button
                                type="button"
                                className="ghost-button"
                                onClick={() => setEditingId(null)}
                              >
                                取消
                              </button>
                            </div>
                          </div>
                        </td>
                      </tr>
                    ) : null}
                  </React.Fragment>
                );
              })}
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
            onClick={() => setPage((current) => Math.max(1, current - 1))}
          >
            上一页
          </button>
          <button
            type="button"
            className="ghost-button"
            disabled={page >= totalPages || loading}
            onClick={() => setPage((current) => current + 1)}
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
