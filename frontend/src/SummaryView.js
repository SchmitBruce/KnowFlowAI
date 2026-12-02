import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Markdown from './Markdown';
import DocumentReader from './components/DocumentReader';
import {
  EmptyStatePanel,
  InlineErrorPanel,
  OfflineModeBadge,
  SkeletonBlock,
} from './components/WorkspaceStates';
import { apiErrorMessage } from './auth';
import {
  deleteDocumentSummary,
  getChatModels,
  listDocuments,
  saveDocumentSummary,
} from './data';
import { streamDocumentSummary } from './summaryStream';

const MAX_INSIGHTS = 15;
const DOCUMENT_PAGE_SIZE = 100;
const DIRTY_SWITCH_MESSAGE = '当前总结草稿尚未保存，切换文档将丢失草稿，是否继续？';
const DIRTY_REGENERATE_MESSAGE = '当前草稿尚未保存，重新生成将覆盖草稿，是否继续？';

function stripExtension(filename) {
  const name = String(filename || '').trim() || '文档';
  return name.replace(/\.[^./\\]+$/, '') || '文档';
}

export function buildSummaryFilename(filename) {
  return `${stripExtension(filename)}-总结.md`;
}

export function buildSummaryMarkdown({
  filename,
  category,
  tags,
  status,
  fullSummary,
  insights,
}) {
  const tagText = Array.isArray(tags) && tags.length > 0 ? tags.join('、') : '无';
  const insightLines =
    Array.isArray(insights) && insights.length > 0
      ? insights
          .map((item, index) => {
            const page = item.page ? `（第 ${item.page} 页）` : '';
            return `${index + 1}. ${String(item.text || '').trim()}${page}`;
          })
          .join('\n')
      : '（暂无核心洞察）';

  return [
    `# ${stripExtension(filename)} 文档总结`,
    '',
    `- 分类：${category || '未分类'}`,
    `- 标签：${tagText}`,
    `- 状态：${status}`,
    '',
    '## 全文总结',
    '',
    String(fullSummary || '').trim() || '（暂无内容）',
    '',
    '## 核心洞察',
    '',
    insightLines,
    '',
  ].join('\n');
}

function normalizeInsight(item) {
  const page = Number(item && item.page);
  return {
    text: item && typeof item.text === 'string' ? item.text : '',
    page: Number.isInteger(page) && page > 0 ? page : null,
  };
}

function normalizeInsights(items) {
  return Array.isArray(items) ? items.map(normalizeInsight) : [];
}

function insightsEqual(left, right) {
  if (left.length !== right.length) return false;
  return left.every(
    (item, index) =>
      item.text === right[index].text &&
      (item.page === null ? null : item.page) ===
        (right[index].page === null ? null : right[index].page)
  );
}

function normalizeModelCatalog(data) {
  const models = data && Array.isArray(data.models) ? data.models : [];
  return {
    default_provider: (data && data.default_provider) || null,
    offline_mode: Boolean(data && data.offline_mode) || models.every((model) => !model.available),
    models,
  };
}

function pickProvider(models, { manualProvider, preferredProvider, defaultProvider }) {
  const available = (provider) =>
    Boolean(provider) && models.some((model) => model.provider === provider && model.available);
  if (available(manualProvider)) return manualProvider;
  if (available(preferredProvider)) return preferredProvider;
  if (available(defaultProvider)) return defaultProvider;
  return models.find((model) => model.available)?.provider || null;
}

function SummaryView({
  initialDocumentId = null,
  preferredProvider = null,
  onDocumentsChanged,
  onDirtyChange,
  onDocumentChange,
  onNavigate,
}) {
  const [documents, setDocuments] = useState([]);
  const [documentsLoading, setDocumentsLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [reloadToken, setReloadToken] = useState(0);
  const [activeDocumentId, setActiveDocumentId] = useState(null);
  // A draft lives only in memory until the user saves it; generation itself
  // never writes to the database (T5).
  const [draft, setDraft] = useState(null);
  const [generating, setGenerating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [mode, setMode] = useState('preview');
  const [jumpTarget, setJumpTarget] = useState(null);
  const [modelCatalog, setModelCatalog] = useState(null);
  const [manualProvider, setManualProvider] = useState(null);

  const abortRef = useRef(null);
  const initialCandidateRef = useRef(false);

  const activeDocument = useMemo(
    () => documents.find((document) => document.id === activeDocumentId) || null,
    [documents, activeDocumentId]
  );
  const activeDraft = draft && draft.documentId === activeDocumentId ? draft : null;
  const savedFullSummary = (activeDocument && activeDocument.full_summary) || '';
  const savedInsights = useMemo(
    () => normalizeInsights(activeDocument && activeDocument.key_insights),
    [activeDocument]
  );
  const hasSavedSummary = Boolean(savedFullSummary.trim() || savedInsights.length > 0);
  const displayFullSummary = activeDraft ? activeDraft.fullSummary : savedFullSummary;
  const displayInsights = activeDraft ? activeDraft.insights : savedInsights;
  const hasContent = Boolean(displayFullSummary.trim() || displayInsights.length > 0);
  const isDirty = Boolean(activeDraft) &&
    (activeDraft.fullSummary !== savedFullSummary ||
      !insightsEqual(activeDraft.insights, savedInsights));

  const models = (modelCatalog && modelCatalog.models) || [];
  const catalogOffline = Boolean(
    modelCatalog &&
      (modelCatalog.offline_mode || models.every((model) => !model.available))
  );
  const selectedProvider = pickProvider(models, {
    manualProvider,
    preferredProvider,
    defaultProvider: modelCatalog && modelCatalog.default_provider,
  });

  useEffect(() => {
    let cancelled = false;
    setDocumentsLoading(true);
    setLoadError('');
    listDocuments({ page: 1, pageSize: DOCUMENT_PAGE_SIZE, status: 'ready' })
      .then((page) => {
        if (cancelled) return;
        const list = page && Array.isArray(page.documents) ? page.documents : [];
        setDocuments(list);
        setDocumentsLoading(false);
      })
      .catch((loadFailure) => {
        if (cancelled) return;
        setDocumentsLoading(false);
        setLoadError(apiErrorMessage(loadFailure));
      });
    return () => {
      cancelled = true;
    };
  }, [reloadToken]);

  useEffect(() => {
    let cancelled = false;
    Promise.resolve()
      .then(() => getChatModels())
      .then((data) => {
        if (!cancelled) setModelCatalog(normalizeModelCatalog(data));
      })
      .catch(() => {
        if (!cancelled) {
          setModelCatalog({ default_provider: null, offline_mode: true, models: [] });
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (documentsLoading) return;
    const currentReady =
      activeDocumentId && documents.some((document) => document.id === activeDocumentId);
    if (currentReady) {
      initialCandidateRef.current = true;
      return;
    }

    let candidate = null;
    if (!initialCandidateRef.current && initialDocumentId) {
      const requested = documents.find((document) => document.id === initialDocumentId);
      if (requested) candidate = requested.id;
    }
    if (!candidate) candidate = documents.length > 0 ? documents[0].id : null;
    initialCandidateRef.current = true;

    if (candidate !== activeDocumentId) {
      setDraft(null);
      setActiveDocumentId(candidate);
    }
  }, [documents, documentsLoading, activeDocumentId, initialDocumentId]);

  useEffect(() => {
    if (onDirtyChange) onDirtyChange(isDirty);
  }, [isDirty, onDirtyChange]);

  useEffect(
    () => () => {
      if (onDirtyChange) onDirtyChange(false);
    },
    [onDirtyChange]
  );

  useEffect(() => {
    if (!isDirty) return undefined;
    const handleBeforeUnload = (event) => {
      event.preventDefault();
      event.returnValue = '';
      return '';
    };
    window.addEventListener('beforeunload', handleBeforeUnload);
    return () => window.removeEventListener('beforeunload', handleBeforeUnload);
  }, [isDirty]);

  useEffect(
    () => () => {
      if (abortRef.current) abortRef.current.abort();
    },
    []
  );

  const stopStream = useCallback(() => {
    if (abortRef.current) abortRef.current.abort();
    setGenerating(false);
  }, []);

  const baseDraft = useCallback(
    () => ({
      documentId: activeDocumentId,
      fullSummary: savedFullSummary,
      insights: savedInsights.map((item) => ({ ...item })),
      offlineFallback: false,
      coverage: null,
      providerModel: null,
    }),
    [activeDocumentId, savedFullSummary, savedInsights]
  );

  const editDraft = useCallback(
    (updater) => {
      if (!activeDocumentId) return;
      setDraft((previous) => {
        const base =
          previous && previous.documentId === activeDocumentId ? previous : baseDraft();
        return updater(base);
      });
    },
    [activeDocumentId, baseDraft]
  );

  const addInsight = useCallback(
    (item) => {
      if (displayInsights.length >= MAX_INSIGHTS) {
        setError(`核心洞察最多 ${MAX_INSIGHTS} 条。`);
        return;
      }
      editDraft((base) => ({
        ...base,
        insights: [...base.insights, normalizeInsight(item)],
      }));
    },
    [editDraft, displayInsights.length]
  );

  const selectionActions = useMemo(
    () => [
      {
        id: 'add-insight',
        label: '添加为核心洞察',
        onSelect: ({ text, page }) => {
          const value = String(text || '').trim();
          if (!value) return;
          addInsight({ text: value, page });
        },
      },
    ],
    [addInsight]
  );

  const runGeneration = async () => {
    if (!activeDocument || generating) return;
    const documentId = activeDocument.id;
    const controller = new AbortController();
    abortRef.current = controller;

    setGenerating(true);
    setError('');
    setNotice('');
    setJumpTarget(null);
    setMode('preview');
    setDraft({
      documentId,
      fullSummary: '',
      insights: [],
      offlineFallback: false,
      coverage: null,
      providerModel: null,
    });

    try {
      await streamDocumentSummary({
        documentId,
        provider: selectedProvider || null,
        signal: controller.signal,
        onStart: (data) => {
          if (controller.signal.aborted) return;
          setDraft((previous) =>
            previous && previous.documentId === documentId
              ? {
                  ...previous,
                  coverage: data.coverage || null,
                  offlineFallback: Boolean(data.offline_fallback),
                  providerModel: data.provider_model || null,
                }
              : previous
          );
        },
        onToken: (text) => {
          if (controller.signal.aborted) return;
          setDraft((previous) =>
            previous && previous.documentId === documentId
              ? { ...previous, fullSummary: previous.fullSummary + text }
              : previous
          );
        },
        onInsights: (items) => {
          if (controller.signal.aborted) return;
          setDraft((previous) =>
            previous && previous.documentId === documentId
              ? { ...previous, insights: normalizeInsights(items) }
              : previous
          );
        },
        onError: (data) => {
          if (controller.signal.aborted) return;
          setError((data && data.message) || '总结生成失败，请稍后重试。');
        },
        onClose: (data) => {
          if (controller.signal.aborted) return;
          if (data && data.finish_reason && data.finish_reason !== 'complete') {
            setError((previous) => previous || '总结生成未能完成，请重试。');
          }
        },
      });
    } catch (streamError) {
      if (streamError && streamError.name === 'AbortError') {
        // Aborting before the first token should fall back to the saved view
        // instead of presenting an empty draft over an existing summary.
        setDraft((previous) =>
          previous &&
          previous.documentId === documentId &&
          !previous.fullSummary.trim() &&
          previous.insights.length === 0
            ? null
            : previous
        );
      } else {
        setError(apiErrorMessage(streamError));
      }
    } finally {
      if (abortRef.current === controller) abortRef.current = null;
      setGenerating(false);
    }
  };

  const handleGenerate = () => {
    if (generating) return;
    if (isDirty && !window.confirm(DIRTY_REGENERATE_MESSAGE)) return;
    runGeneration();
  };

  const handleDocumentSelect = (event) => {
    const nextDocumentId = event.target.value;
    if (!nextDocumentId || nextDocumentId === activeDocumentId) return;
    if (isDirty && !window.confirm(DIRTY_SWITCH_MESSAGE)) return;

    stopStream();
    setDraft(null);
    setActiveDocumentId(nextDocumentId);
    setMode('preview');
    setJumpTarget(null);
    setError('');
    setNotice('');
    if (onDocumentChange) onDocumentChange(nextDocumentId);
  };

  const handleFullSummaryChange = (event) => {
    const value = event.target.value;
    editDraft((base) => ({ ...base, fullSummary: value }));
  };

  const handleInsightTextChange = (index, event) => {
    const value = event.target.value;
    editDraft((base) => ({
      ...base,
      insights: base.insights.map((item, itemIndex) =>
        itemIndex === index ? { ...item, text: value } : item
      ),
    }));
  };

  const handleInsightPageChange = (index, event) => {
    const raw = event.target.value;
    const parsed = raw === '' ? null : Math.floor(Number(raw));
    const page = Number.isInteger(parsed) && parsed > 0 ? parsed : null;
    editDraft((base) => ({
      ...base,
      insights: base.insights.map((item, itemIndex) =>
        itemIndex === index ? { ...item, page } : item
      ),
    }));
  };

  const removeInsight = (index) => {
    editDraft((base) => ({
      ...base,
      insights: base.insights.filter((item, itemIndex) => itemIndex !== index),
    }));
  };

  const moveInsight = (index, offset) => {
    editDraft((base) => {
      const target = index + offset;
      if (target < 0 || target >= base.insights.length) return base;
      const insights = base.insights.slice();
      [insights[index], insights[target]] = [insights[target], insights[index]];
      return { ...base, insights };
    });
  };

  const jumpToInsight = (insight) => {
    if (!activeDocument || !insight.page) return;
    setJumpTarget({
      documentId: activeDocument.id,
      page: insight.page,
      snippet: insight.text,
      citationIndex: 1,
      seq: Date.now(),
    });
  };

  const handleSave = async () => {
    if (!activeDocument || saving) return;
    const fullSummary = displayFullSummary.trim();
    if (!fullSummary) {
      setError('全文总结不能为空，请先生成或输入内容。');
      return;
    }
    const keyInsights = displayInsights
      .map((item) => ({
        text: String(item.text || '').trim(),
        page: item.page || null,
      }))
      .filter((item) => item.text);
    if (keyInsights.length > MAX_INSIGHTS) {
      setError(`核心洞察最多 ${MAX_INSIGHTS} 条。`);
      return;
    }

    setSaving(true);
    setError('');
    setNotice('');
    try {
      const updated = await saveDocumentSummary(activeDocument.id, {
        fullSummary,
        keyInsights,
      });
      const savedDocument =
        updated && updated.id === activeDocument.id
          ? updated
          : {
              ...activeDocument,
              full_summary: fullSummary,
              key_insights: keyInsights,
              has_summary: true,
              summary_updated_at: new Date().toISOString(),
            };
      setDocuments((previous) =>
        previous.map((document) =>
          document.id === savedDocument.id ? savedDocument : document
        )
      );
      setDraft(null);
      setNotice('总结已保存。');
      if (onDocumentsChanged) {
        try {
          await onDocumentsChanged();
        } catch {
          // The saved row is already reflected locally; a sidebar refresh
          // failure must not make the save look unsuccessful.
        }
      }
    } catch (saveError) {
      setError(apiErrorMessage(saveError));
    } finally {
      setSaving(false);
    }
  };

  const handleClear = async () => {
    if (!activeDocument || saving) return;
    if (!window.confirm('确定清空该文档的总结与核心洞察？此操作无法撤销。')) return;

    setSaving(true);
    setError('');
    setNotice('');
    try {
      const updated = await deleteDocumentSummary(activeDocument.id);
      const clearedDocument =
        updated && updated.id === activeDocument.id
          ? updated
          : {
              ...activeDocument,
              full_summary: null,
              key_insights: [],
              has_summary: false,
              summary_updated_at: null,
            };
      setDocuments((previous) =>
        previous.map((document) =>
          document.id === clearedDocument.id ? clearedDocument : document
        )
      );
      setDraft(null);
      setMode('preview');
      setJumpTarget(null);
      setNotice('总结已清空。');
      if (onDocumentsChanged) {
        try {
          await onDocumentsChanged();
        } catch {
          // Clearing already succeeded; ignore a failed sidebar refresh.
        }
      }
    } catch (clearError) {
      setError(apiErrorMessage(clearError));
    } finally {
      setSaving(false);
    }
  };

  const handleExport = () => {
    if (!activeDocument || !hasContent) return;
    const markdown = buildSummaryMarkdown({
      filename: activeDocument.filename,
      category: activeDocument.category,
      tags: activeDocument.tags,
      status: isDirty ? '未保存草稿' : '已保存',
      fullSummary: displayFullSummary,
      insights: displayInsights,
    });
    const blob = new Blob([markdown], { type: 'text/markdown;charset=utf-8' });
    const objectUrl = URL.createObjectURL(blob);
    try {
      const link = document.createElement('a');
      link.href = objectUrl;
      link.download = buildSummaryFilename(activeDocument.filename);
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
    } finally {
      URL.revokeObjectURL(objectUrl);
    }
    setNotice('Markdown 已导出。');
  };

  const retryDocuments = () => {
    initialCandidateRef.current = false;
    setReloadToken((value) => value + 1);
  };

  const coverage = activeDraft && activeDraft.coverage;

  return (
    <div className="summary-page">
      <header className="summary-topbar">
        <div className="summary-topbar-main">
          <div className="summary-heading">
            <h1>全文总结与核心洞察</h1>
            <p className="summary-subtitle">对照原文生成、编辑并保存文档总结。</p>
          </div>
          <label className="summary-document-picker">
            <span>文档</span>
            <select
              aria-label="选择总结文档"
              value={activeDocumentId || ''}
              onChange={handleDocumentSelect}
              disabled={saving || documentsLoading}
            >
              {activeDocumentId ? null : <option value="">选择文档</option>}
              {documents.map((document) => (
                <option key={document.id} value={document.id}>
                  {document.filename}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="summary-topbar-actions">
          {modelCatalog === null ? (
            <SkeletonBlock width={120} height={28} />
          ) : catalogOffline || !selectedProvider ? (
            <OfflineModeBadge />
          ) : (
            <label className="model-picker">
              <span className="model-picker-label">模型</span>
              <select
                className="model-picker-select"
                aria-label="选择总结模型"
                value={selectedProvider}
                onChange={(event) => setManualProvider(event.target.value || null)}
                disabled={generating || saving}
              >
                {models.map((model) => (
                  <option
                    key={model.provider}
                    value={model.provider}
                    disabled={!model.available}
                  >
                    {model.label}
                    {model.available ? '' : '（未配置密钥）'}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
      </header>

      {error ? (
        <div className="banner banner-error summary-banner" role="alert">
          <span>{error}</span>
          <button
            type="button"
            className="icon-button"
            aria-label="关闭错误提示"
            onClick={() => setError('')}
          >
            ×
          </button>
        </div>
      ) : null}
      {notice ? (
        <div className="banner banner-info summary-banner" role="status">
          <span>{notice}</span>
          <button
            type="button"
            className="icon-button"
            aria-label="关闭提示"
            onClick={() => setNotice('')}
          >
            ×
          </button>
        </div>
      ) : null}

      {documentsLoading ? (
        <div className="summary-loading" aria-busy="true">
          <SkeletonBlock width="40%" height={22} />
          <SkeletonBlock width="100%" height={360} />
        </div>
      ) : loadError ? (
        <div className="summary-loading">
          <InlineErrorPanel message={loadError} onRetry={retryDocuments} />
        </div>
      ) : documents.length === 0 ? (
        <div className="summary-loading">
          <EmptyStatePanel
            title="知识库还没有可用于总结的文档"
            description="上传 PDF、Word 或 PPT 并完成索引后，即可在此生成全文总结与核心洞察。"
            actionLabel="前往知识库上传"
            onAction={onNavigate ? () => onNavigate('knowledge') : undefined}
          />
        </div>
      ) : !activeDocument ? (
        <div className="summary-loading" aria-busy="true">
          <SkeletonBlock width="100%" height={360} />
        </div>
      ) : (
        <div className="summary-split">
          <div className="summary-reader-pane">
            <DocumentReader
              document={activeDocument}
              citationTarget={jumpTarget}
              selectionActions={selectionActions}
            />
          </div>

          <section className="summary-workbench" aria-label="总结工作台">
            {!hasContent && !generating ? (
              <EmptyStatePanel
                title="尚未为该文档生成总结"
                description="一次生成全文总结与带页码的核心洞察，可随时修改并保存。"
                actionLabel="生成全文总结与核心洞察"
                onAction={handleGenerate}
              />
            ) : (
              <>
                <div className="summary-workbench-head">
                  <div className="summary-status-line">
                    {isDirty ? (
                      <span className="summary-status-pill is-draft">未保存草稿</span>
                    ) : hasSavedSummary ? (
                      <span className="summary-status-pill is-saved">已保存</span>
                    ) : null}
                    {generating ? (
                      <span className="summary-streaming-label">正在生成…</span>
                    ) : null}
                    {activeDraft && activeDraft.providerModel ? (
                      <span className="summary-model-signature">
                        {activeDraft.providerModel}
                      </span>
                    ) : null}
                  </div>
                  <div className="summary-actions">
                    {generating ? (
                      <button type="button" className="ghost-button" onClick={stopStream}>
                        停止生成
                      </button>
                    ) : (
                      <button type="button" className="ghost-button" onClick={handleGenerate}>
                        重新生成
                      </button>
                    )}
                    <button
                      type="button"
                      className="ghost-button"
                      onClick={handleExport}
                      disabled={!hasContent}
                    >
                      导出 Markdown
                    </button>
                    <button
                      type="button"
                      className="primary-button"
                      onClick={handleSave}
                      disabled={!hasContent || saving || generating}
                    >
                      {saving ? '保存中…' : '保存总结'}
                    </button>
                    <button
                      type="button"
                      className="ghost-button summary-clear-button"
                      onClick={handleClear}
                      disabled={saving || generating}
                    >
                      清空总结
                    </button>
                  </div>
                </div>

                {activeDraft && activeDraft.offlineFallback ? (
                  <div className="banner banner-info summary-banner" role="status">
                    <span>
                      当前使用离线检索模式，总结由确定性抽取生成，未调用大语言模型。
                    </span>
                  </div>
                ) : null}
                {coverage && coverage.complete === false ? (
                  <div className="banner banner-info summary-banner" role="status">
                    <span>
                      本次总结为抽样生成：覆盖 {coverage.included_chunks}/{coverage.total_chunks}{' '}
                      个内容分块，可能未涵盖全文。
                    </span>
                  </div>
                ) : null}

                <section className="summary-section" aria-labelledby="summary-full-heading">
                  <div className="summary-section-head">
                    <h2 id="summary-full-heading">全文总结</h2>
                    <div className="summary-mode-toggle" role="group" aria-label="全文总结显示模式">
                      <button
                        type="button"
                        aria-pressed={mode === 'preview'}
                        onClick={() => setMode('preview')}
                      >
                        预览
                      </button>
                      <button
                        type="button"
                        aria-pressed={mode === 'edit'}
                        onClick={() => setMode('edit')}
                      >
                        编辑
                      </button>
                    </div>
                  </div>
                  {mode === 'edit' ? (
                    <textarea
                      className="summary-full-editor"
                      aria-label="全文总结"
                      value={displayFullSummary}
                      onChange={handleFullSummaryChange}
                      placeholder="输入全文总结，支持 Markdown 语法。"
                    />
                  ) : (
                    <div className="summary-markdown">
                      <Markdown>
                        {displayFullSummary || (generating ? '正在生成总结…' : '（暂无内容）')}
                      </Markdown>
                    </div>
                  )}
                </section>

                <section className="summary-section" aria-labelledby="summary-insights-heading">
                  <div className="summary-section-head">
                    <h2 id="summary-insights-heading">核心洞察</h2>
                    <button
                      type="button"
                      className="ghost-button"
                      onClick={() => addInsight({ text: '', page: null })}
                      disabled={generating}
                    >
                      新增洞察
                    </button>
                  </div>
                  {displayInsights.length === 0 ? (
                    <p className="summary-empty-hint">
                      {generating
                        ? '正在生成核心洞察…'
                        : '还没有核心洞察，可在左侧选中原文后添加。'}
                    </p>
                  ) : (
                    <ol className="summary-insight-list">
                      {displayInsights.map((insight, index) => (
                        <li className="summary-insight-item" key={index}>
                          <div className="summary-insight-head">
                            <span className="summary-insight-index">{index + 1}</span>
                            <button
                              type="button"
                              className="summary-insight-page"
                              onClick={() => jumpToInsight(insight)}
                              disabled={!insight.page}
                              aria-label={
                                insight.page
                                  ? `跳转到第 ${insight.page} 页`
                                  : `第 ${index + 1} 条洞察未标注页码`
                              }
                            >
                              {insight.page ? `第 ${insight.page} 页` : '未标注页码'}
                            </button>
                            <input
                              className="summary-page-input"
                              type="number"
                              min="1"
                              aria-label={`第 ${index + 1} 条洞察页码`}
                              value={insight.page === null ? '' : insight.page}
                              onChange={(event) => handleInsightPageChange(index, event)}
                              disabled={generating}
                            />
                            <div className="summary-insight-order">
                              <button
                                type="button"
                                aria-label={`上移第 ${index + 1} 条洞察`}
                                onClick={() => moveInsight(index, -1)}
                                disabled={generating || index === 0}
                              >
                                ↑
                              </button>
                              <button
                                type="button"
                                aria-label={`下移第 ${index + 1} 条洞察`}
                                onClick={() => moveInsight(index, 1)}
                                disabled={generating || index === displayInsights.length - 1}
                              >
                                ↓
                              </button>
                              <button
                                type="button"
                                className="summary-insight-remove"
                                aria-label={`删除第 ${index + 1} 条洞察`}
                                onClick={() => removeInsight(index)}
                                disabled={generating}
                              >
                                删除
                              </button>
                            </div>
                          </div>
                          <textarea
                            className="summary-insight-editor"
                            aria-label={`第 ${index + 1} 条洞察内容`}
                            rows={2}
                            value={insight.text}
                            onChange={(event) => handleInsightTextChange(index, event)}
                            placeholder="输入这条核心洞察。"
                            disabled={generating}
                          />
                        </li>
                      ))}
                    </ol>
                  )}
                </section>
              </>
            )}
          </section>
        </div>
      )}
    </div>
  );
}

export default SummaryView;
