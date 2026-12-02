import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import DocumentReader from './components/DocumentReader';
import {
  EmptyStatePanel,
  InlineErrorPanel,
  OfflineModeBadge,
  SkeletonBlock,
} from './components/WorkspaceStates';
import { apiErrorMessage } from './auth';
import {
  abandonQuizAttempt,
  deleteQuiz,
  generateQuiz,
  getActiveQuizAttempt,
  getChatModels,
  getQuizAttempt,
  getQuizStats,
  listDocuments,
  listQuizzes,
  patchQuizAttempt,
  startQuizAttempt,
  submitQuizAttempt,
  uploadDocument,
} from './data';
import { DIFFICULTY_LABELS, formatDateTime, localizeServerMessage } from './labels';
import { buildViewUrl, pushLocation, replaceLocation } from './routing';

const OPTION_LETTERS = ['A', 'B', 'C', 'D', 'E', 'F'];
const QUESTION_MIN_COUNT = 1;
const QUESTION_MAX_COUNT = 20;
const CUSTOM_TEXT_MIN_CHARS = 50;
const CUSTOM_TEXT_MAX_CHARS = 20000;
const TIME_LIMIT_MIN_MINUTES = 1;
const TIME_LIMIT_MAX_MINUTES = 120;
const UPLOAD_POLL_INTERVAL_MS = 1500;
const UPLOAD_POLL_MAX_ATTEMPTS = 120;
const PATCH_THROTTLE_MS = 350;
const ALLOWED_UPLOAD_EXTENSIONS = ['.pdf', '.docx', '.pptx'];

const QUESTION_TYPE_BADGES = {
  single_choice: '单选题',
  multiple_choice: '多选题 · 漏选得半分',
  true_false: '判断题',
};

const QUESTION_TYPE_OPTIONS = [
  { value: 'single_choice', label: '单选题' },
  { value: 'multiple_choice', label: '多选题' },
  { value: 'true_false', label: '判断题' },
];

const SOURCE_MODE_OPTIONS = [
  { value: 'knowledge_base', label: '知识库文档' },
  { value: 'upload', label: '直接上传新文档' },
  { value: 'custom_text', label: '自定义文本' },
];

const VERDICT_LABELS = {
  correct: '全对',
  partial: '半对',
  wrong: '答错',
  unanswered: '未作答',
};

const MISSING_ATTEMPT_NOTICE = '该测验作答记录不存在或已放弃，已返回测验主页';

function normalizeFilter(value) {
  return value === 'mistakes' ? 'mistakes' : null;
}

function cleanFilenamePart(value) {
  const cleaned = String(value || '测验')
    .replace(/[\\/:*?"<>|]/g, '-')
    .replace(/\s+/g, ' ')
    .trim();
  return cleaned || '测验';
}

export function buildPracticeFilename(sourceLabel) {
  return `${cleanFilenamePart(sourceLabel)}-练习卷.md`;
}

export function buildReviewFilename(sourceLabel) {
  return `${cleanFilenamePart(sourceLabel)}-复盘解析.md`;
}

function questionTypeOf(question) {
  return question.question_type || question.type || 'single_choice';
}

function typeLabelOf(question) {
  return QUESTION_TYPE_BADGES[questionTypeOf(question)] || '题目';
}

function optionLine(index, option) {
  return `- ${OPTION_LETTERS[index] || index + 1}. ${option}`;
}

function answerLabel(indices) {
  if (!Array.isArray(indices) || indices.length === 0) return '未作答';
  return indices.map((index) => OPTION_LETTERS[index] || String(index + 1)).join('、');
}

export function buildPracticeMarkdown(quiz = {}, questions = []) {
  const source = quiz.source_label || quiz.title || '测验';
  const timeLimit = quiz.time_limit_seconds
    ? `${Math.round(quiz.time_limit_seconds / 60)} 分钟`
    : '不限时';
  const lines = [
    `# ${quiz.title || source} 练习卷`,
    '',
    `- 来源：${source}`,
    `- 难度：${DIFFICULTY_LABELS[quiz.difficulty] || '中等'}`,
    `- 题量：${questions.length} 题`,
    `- 限时：${timeLimit}`,
    '',
    '---',
    '',
  ];
  questions.forEach((question, index) => {
    lines.push(`## 第 ${index + 1} 题 · ${typeLabelOf(question)}`);
    lines.push('');
    lines.push(String(question.question || '').trim());
    lines.push('');
    (question.options || []).forEach((option, optionIndex) => {
      lines.push(optionLine(optionIndex, option));
    });
    lines.push('');
    lines.push('作答：');
    lines.push('');
  });
  lines.push('---', '', '本练习卷仅含题目，提交后在测验页查看判分与解析。', '');
  return lines.join('\n');
}

export function buildReviewMarkdown(attempt = {}) {
  const questions = Array.isArray(attempt.review_questions) ? attempt.review_questions : [];
  const lines = [
    `# ${attempt.quiz_title || attempt.source_label || '测验'} 复盘解析`,
    '',
    `- 来源：${attempt.source_label || '未知来源'}`,
    `- 得分：${attempt.score_percent == null ? '—' : attempt.score_percent} 分`,
    `- 用时：${formatDuration(attempt.duration_seconds)}`,
    `- 全对 ${attempt.correct_count || 0} 题 · 半对 ${attempt.partial_count || 0} 题 · 答错 ${
      attempt.wrong_count || 0
    } 题`,
    '',
    '---',
    '',
  ];
  questions.forEach((question, index) => {
    const verdict = VERDICT_LABELS[question.verdict] || '答错';
    lines.push(`## 第 ${index + 1} 题 · ${typeLabelOf(question)} · ${verdict}`);
    lines.push('');
    lines.push(String(question.question || '').trim());
    lines.push('');
    (question.options || []).forEach((option, optionIndex) => {
      lines.push(optionLine(optionIndex, option));
    });
    lines.push('');
    lines.push(`- 你的答案：${answerLabel(question.user_indices)}`);
    lines.push(`- 正确答案：${answerLabel(question.answer_indices)}`);
    lines.push(
      `- 得分：${Number(question.earned_points) || 0} / 1`
    );
    lines.push(`- 解析：${String(question.explanation || '').trim() || '暂无解析'}`);
    if (question.citation) {
      const citation = question.citation;
      const page = citation.page ? `第 ${citation.page} 页` : '';
      lines.push(
        `- 来源：《${citation.document_name || '未知文档'}》${page}${
          citation.text_snippet ? `：${citation.text_snippet}` : ''
        }`
      );
    }
    lines.push('');
  });
  return lines.join('\n');
}

export function formatDuration(totalSeconds) {
  const seconds = Math.max(0, Math.floor(Number(totalSeconds) || 0));
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const rest = seconds % 60;
  if (hours > 0) return `${hours} 小时 ${minutes} 分`;
  if (minutes > 0) return `${minutes} 分 ${rest} 秒`;
  return `${rest} 秒`;
}

function formatClock(totalSeconds) {
  const safe = Math.max(0, Math.floor(Number(totalSeconds) || 0));
  const hours = Math.floor(safe / 3600);
  const minutes = Math.floor((safe % 3600) / 60);
  const seconds = safe % 60;
  const pad = (value) => String(value).padStart(2, '0');
  return hours > 0 ? `${pad(hours)}:${pad(minutes)}:${pad(seconds)}` : `${pad(minutes)}:${pad(seconds)}`;
}

function downloadMarkdown(filename, markdown) {
  const blob = new Blob([markdown], { type: 'text/markdown;charset=utf-8' });
  const objectUrl = URL.createObjectURL(blob);
  try {
    const link = document.createElement('a');
    link.href = objectUrl;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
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

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function errorDetail(error) {
  return error && error.response && error.response.data ? error.response.data.detail : null;
}

function activeAttemptFromError(error) {
  const detail = errorDetail(error);
  if (detail && typeof detail === 'object' && detail.active_attempt) {
    return detail.active_attempt;
  }
  return null;
}

function errorMessageOf(error) {
  const detail = errorDetail(error);
  if (typeof detail === 'string') return localizeServerMessage(detail);
  if (detail && typeof detail === 'object' && typeof detail.message === 'string') {
    return localizeServerMessage(detail.message);
  }
  return localizeServerMessage(apiErrorMessage(error));
}

function StatsBoard({ stats }) {
  const totalQuizzes = Number(stats && stats.total_quizzes) || 0;
  const completedQuizzes = Number(stats && stats.completed_quizzes) || 0;
  const completion = totalQuizzes > 0 ? Math.round((Number(stats.completion_rate) || 0) * 100) : null;
  const averageScore =
    stats && stats.average_best_score != null ? Number(stats.average_best_score) : null;
  const duration =
    stats && completedQuizzes > 0 ? Number(stats.total_duration_seconds) || 0 : null;
  const distribution = (stats && stats.difficulty_distribution) || {};
  const distributionTotal = Object.values(distribution).reduce(
    (sum, value) => sum + (Number(value) || 0),
    0
  );

  return (
    <section className="quiz-stat-grid" aria-label="学习统计看板">
      <article className="quiz-stat-card">
        <p className="quiz-stat-label">完成率</p>
        <p className="quiz-stat-value">{completion == null ? '—' : `${completion}%`}</p>
        <p className="quiz-stat-meta">
          {totalQuizzes > 0 ? `已完成 ${completedQuizzes} / ${totalQuizzes} 套` : '暂无测验数据'}
        </p>
      </article>
      <article className="quiz-stat-card">
        <p className="quiz-stat-label">掌握度平均分</p>
        <p className="quiz-stat-value">
          {averageScore == null ? '—' : Number(averageScore.toFixed(1))}
        </p>
        <p className="quiz-stat-meta">每套题取最高分后平均</p>
      </article>
      <article className="quiz-stat-card">
        <p className="quiz-stat-label">累计学习用时</p>
        <p className="quiz-stat-value">{duration == null ? '—' : formatDuration(duration)}</p>
        <p className="quiz-stat-meta">仅统计已交卷的作答</p>
      </article>
      <article className="quiz-stat-card">
        <p className="quiz-stat-label">难度分布</p>
        <p className="quiz-stat-value quiz-stat-distribution">
          {distributionTotal === 0 ? (
            '—'
          ) : (
            <>
              <span>简单 {distribution.easy || 0}</span>
              <span>中等 {distribution.medium || 0}</span>
              <span>较难 {distribution.hard || 0}</span>
            </>
          )}
        </p>
        <p className="quiz-stat-meta">按题卷套数统计</p>
      </article>
    </section>
  );
}

function QuizHome({
  documents,
  initialDocumentId,
  home,
  preferredProvider,
  modelCatalog,
  manualProvider,
  onSelectProvider,
  onRefresh,
  onOpenAttempt,
  onNotice,
  onDocumentsChanged,
}) {
  const readyDocuments = useMemo(
    () => documents.filter((document) => document.status === 'ready'),
    [documents]
  );
  const [sourceMode, setSourceMode] = useState('knowledge_base');
  const [documentId, setDocumentId] = useState('');
  const [count, setCount] = useState(5);
  const [difficulty, setDifficulty] = useState('medium');
  const [questionTypes, setQuestionTypes] = useState(['single_choice', 'multiple_choice', 'true_false']);
  const [timeLimited, setTimeLimited] = useState(false);
  const [minutes, setMinutes] = useState(10);
  const [customText, setCustomText] = useState('');
  const [uploadFile, setUploadFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState('');
  const [formError, setFormError] = useState('');
  const [historyError, setHistoryError] = useState('');
  const [exportingId, setExportingId] = useState(null);
  const [retakingId, setRetakingId] = useState(null);
  const fileInputRef = useRef(null);

  useEffect(() => {
    if (!initialDocumentId) return;
    const exists = readyDocuments.some((document) => document.id === initialDocumentId);
    if (exists) setDocumentId((current) => current || initialDocumentId);
  }, [initialDocumentId, readyDocuments]);

  const models = (modelCatalog && modelCatalog.models) || [];
  const catalogueOffline = Boolean(
    modelCatalog &&
      (modelCatalog.offline_mode || models.every((model) => !model.available))
  );
  const selectedProvider = pickProvider(models, {
    manualProvider,
    preferredProvider,
    defaultProvider: modelCatalog && modelCatalog.default_provider,
  });

  const toggleQuestionType = (value) => {
    setQuestionTypes((previous) =>
      previous.includes(value)
        ? previous.filter((item) => item !== value)
        : [...previous, value]
    );
  };

  const handleFileChange = (event) => {
    const file = event.target.files && event.target.files[0];
    if (!file) {
      setUploadFile(null);
      return;
    }
    const extension = `.${file.name.split('.').pop().toLowerCase()}`;
    if (!ALLOWED_UPLOAD_EXTENSIONS.includes(extension)) {
      setFormError('请上传 PDF、Word 或 PPT 文件。');
      setUploadFile(null);
      return;
    }
    setFormError('');
    setUploadFile(file);
  };

  const waitForReadyDocument = async (targetId) => {
    for (let attempt = 0; attempt < UPLOAD_POLL_MAX_ATTEMPTS; attempt += 1) {
      const page = await listDocuments({ page: 1, pageSize: 100 });
      const target = (page.documents || []).find((document) => document.id === targetId);
      if (target) {
        if (target.status === 'ready') return target;
        if (target.status === 'failed') {
          throw new Error('文档索引失败，请检查文件后重试。');
        }
      }
      await delay(UPLOAD_POLL_INTERVAL_MS);
    }
    throw new Error('文档索引超时，请稍后到知识库页重试。');
  };

  const requestGeneration = async (payload, { allowAbandon = true } = {}) => {
    try {
      return await generateQuiz(payload);
    } catch (error) {
      const active = activeAttemptFromError(error);
      if (active && allowAbandon) {
        const confirmed = window.confirm(
          `已有进行中的作答“${active.quiz_title || '未命名题卷'}”，是否放弃它并生成新题卷？`
        );
        if (!confirmed) return null;
        return requestGeneration({ ...payload, abandon_active: true }, { allowAbandon: false });
      }
      throw error;
    }
  };

  const validate = () => {
    if (questionTypes.length === 0) return '至少选择一种题型。';
    if (!Number.isInteger(count) || count < QUESTION_MIN_COUNT || count > QUESTION_MAX_COUNT) {
      return `题目数量需为 ${QUESTION_MIN_COUNT} 到 ${QUESTION_MAX_COUNT} 题。`;
    }
    if (sourceMode === 'custom_text') {
      const length = customText.trim().length;
      if (length < CUSTOM_TEXT_MIN_CHARS || length > CUSTOM_TEXT_MAX_CHARS) {
        return `自定义文本需为 ${CUSTOM_TEXT_MIN_CHARS} 到 ${CUSTOM_TEXT_MAX_CHARS} 个字符。`;
      }
    }
    if (sourceMode === 'upload' && !uploadFile) {
      return '请选择要上传的 PDF、Word 或 PPT 文件。';
    }
    if (timeLimited) {
      if (
        !Number.isInteger(minutes) ||
        minutes < TIME_LIMIT_MIN_MINUTES ||
        minutes > TIME_LIMIT_MAX_MINUTES
      ) {
        return `限时需为 ${TIME_LIMIT_MIN_MINUTES} 到 ${TIME_LIMIT_MAX_MINUTES} 分钟。`;
      }
    }
    return '';
  };

  const handleGenerate = async () => {
    if (busy) return;
    setFormError('');
    setHistoryError('');
    const validation = validate();
    if (validation) {
      setFormError(validation);
      return;
    }

    const basePayload = {
      count,
      difficulty,
      question_types: questionTypes,
      time_limit_seconds: timeLimited ? minutes * 60 : null,
      provider: selectedProvider || undefined,
    };

    setBusy(true);
    try {
      let payload = { ...basePayload };
      if (sourceMode === 'custom_text') {
        payload.source_type = 'custom_text';
        payload.custom_text = customText.trim();
        setProgress('正在根据自定义文本出题…');
      } else if (sourceMode === 'upload') {
        setProgress('正在上传新文档…');
        const created = await uploadDocument(uploadFile);
        const newDocumentId = created && created.document_id;
        if (!newDocumentId) throw new Error('上传成功但没有返回文档编号，请稍后重试。');
        if (onRefresh) {
          try {
            await onRefresh();
          } catch {
            // The upload itself succeeded; a sidebar refresh is best-effort.
          }
        }
        if (onDocumentsChanged) {
          try {
            await onDocumentsChanged();
          } catch {
            // Keep the upload flow moving even if the shell list refresh fails.
          }
        }
        setProgress('已提交索引，等待解析完成后自动出题…');
        await waitForReadyDocument(newDocumentId);
        if (onDocumentsChanged) {
          try {
            await onDocumentsChanged();
          } catch {
            // The indexing result is already in hand; refresh is best-effort.
          }
        }
        payload = { ...payload, source_type: 'document', document_id: newDocumentId };
        setProgress('文档已就绪，正在出题…');
      } else {
        payload.source_type = documentId ? 'document' : 'knowledge_base';
        if (documentId) payload.document_id = documentId;
        setProgress('正在根据知识库内容出题…');
      }

      const response = await requestGeneration(payload);
      if (!response) {
        setProgress('');
        return;
      }
      if (response.message) onNotice(response.message);
      const attemptId = response.attempt && response.attempt.id;
      if (!attemptId) throw new Error('出题成功但没有返回作答记录，请稍后重试。');
      onOpenAttempt(attemptId);
    } catch (error) {
      setFormError(errorMessageOf(error));
    } finally {
      setBusy(false);
      setProgress('');
    }
  };

  const handleResume = (attempt) => {
    if (!attempt) return;
    onOpenAttempt(attempt.id);
  };

  const handleRetake = async (quiz) => {
    if (retakingId) return;
    setHistoryError('');
    setRetakingId(quiz.id);
    try {
      let attempt;
      try {
        attempt = await startQuizAttempt(quiz.id);
      } catch (error) {
        const active = activeAttemptFromError(error);
        if (!active) throw error;
        const confirmed = window.confirm(
          `已有进行中的作答“${active.quiz_title || '未命名题卷'}”，是否放弃它并重考本套题？`
        );
        if (!confirmed) return;
        // 重考接口不接收 abandon_active，先显式放弃当前作答再新建重考。
        if (active.id) await abandonQuizAttempt(active.id);
        attempt = await startQuizAttempt(quiz.id);
      }
      if (attempt && attempt.id) onOpenAttempt(attempt.id);
    } catch (error) {
      setHistoryError(errorMessageOf(error));
    } finally {
      setRetakingId(null);
    }
  };

  const handleDelete = async (quiz) => {
    if (!window.confirm(`确定删除“${quiz.title || quiz.source_label}”？此操作会同时删除其作答记录。`)) {
      return;
    }
    setHistoryError('');
    try {
      await deleteQuiz(quiz.id);
      await onRefresh();
      onNotice('题卷已删除。');
    } catch (error) {
      setHistoryError(errorMessageOf(error));
    }
  };

  const handleExportPractice = async (quiz) => {
    if (exportingId) return;
    const active = home.active && home.active.quiz_id === quiz.id ? home.active : null;
    const attemptId = (quiz.attempts && quiz.attempts[0] && quiz.attempts[0].id) || (active && active.id);
    if (!attemptId) {
      onNotice('该题卷暂无可导出的题目，请先完成一次作答。');
      return;
    }
    setExportingId(quiz.id);
    setHistoryError('');
    try {
      const attempt = await getQuizAttempt(attemptId);
      downloadMarkdown(
        buildPracticeFilename(quiz.source_label || quiz.title),
        buildPracticeMarkdown(quiz, attempt.questions || [])
      );
      onNotice('空白练习卷已导出。');
    } catch (error) {
      setHistoryError(errorMessageOf(error));
    } finally {
      setExportingId(null);
    }
  };

  const quizzes = home.quizzes || [];

  return (
    <div className="quiz-home">
      <header className="quiz-home-header">
        <div>
          <p className="quiz-kicker">学习测验</p>
          <h1>学习测验</h1>
          <p className="quiz-subtitle">出题、闭卷作答并复盘，把阅读过的内容真正变成掌握的知识。</p>
        </div>
      </header>

      {home.error ? (
        <InlineErrorPanel message={home.error} onRetry={onRefresh} />
      ) : home.loading && !home.stats ? (
        <div className="quiz-stat-grid" aria-busy="true">
          <SkeletonBlock height={104} />
          <SkeletonBlock height={104} />
          <SkeletonBlock height={104} />
          <SkeletonBlock height={104} />
        </div>
      ) : (
        <StatsBoard stats={home.stats} />
      )}

      {home.active ? (
        <section className="quiz-resume-banner" role="status">
          <div>
            <strong>你有一份进行中的作答</strong>
            <p>
              {home.active.quiz_title || '未命名题卷'} · 开始于{' '}
              {formatDateTime(home.active.started_at)}
            </p>
          </div>
          <button
            type="button"
            className="primary-button"
            onClick={() => handleResume(home.active)}
          >
            继续作答
          </button>
        </section>
      ) : null}

      <div className="quiz-home-grid">
        <section className="quiz-setup-panel" aria-labelledby="quiz-setup-heading">
          <div className="quiz-panel-head">
            <h2 id="quiz-setup-heading">新建测验</h2>
            <p>选择出题来源，设置题量与限制后开始。</p>
          </div>

          {formError ? (
            <div className="banner banner-error" role="alert">
              <span>{formError}</span>
              <button
                type="button"
                className="icon-button"
                aria-label="关闭错误提示"
                onClick={() => setFormError('')}
              >
                ×
              </button>
            </div>
          ) : null}

          <div className="quiz-source-tabs" role="group" aria-label="出题来源">
            {SOURCE_MODE_OPTIONS.map((option) => (
              <button
                key={option.value}
                type="button"
                className={`quiz-source-tab${sourceMode === option.value ? ' is-active' : ''}`}
                aria-pressed={sourceMode === option.value}
                onClick={() => {
                  setSourceMode(option.value);
                  setFormError('');
                }}
                disabled={busy}
              >
                {option.label}
              </button>
            ))}
          </div>

          {sourceMode === 'knowledge_base' ? (
            <label className="quiz-field">
              <span>出题范围</span>
              <select
                aria-label="出题文档"
                value={documentId}
                onChange={(event) => setDocumentId(event.target.value)}
                disabled={busy}
              >
                <option value="">全部知识库</option>
                {readyDocuments.map((document) => (
                  <option key={document.id} value={document.id}>
                    {document.filename}
                  </option>
                ))}
              </select>
              {readyDocuments.length === 0 ? (
                <small className="quiz-field-hint">
                  知识库还没有已就绪的文档，可改用上传新文档或自定义文本。
                </small>
              ) : null}
            </label>
          ) : null}

          {sourceMode === 'upload' ? (
            <div className="quiz-upload-field">
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,.docx,.pptx"
                aria-label="上传新文档"
                className="quiz-file-input"
                onChange={handleFileChange}
                disabled={busy}
              />
              <button
                type="button"
                className="ghost-button"
                onClick={() => fileInputRef.current && fileInputRef.current.click()}
                disabled={busy}
              >
                选择文件
              </button>
              <span className="quiz-upload-name">
                {uploadFile ? uploadFile.name : '支持 PDF、Word、PPT，索引完成后自动出题'}
              </span>
            </div>
          ) : null}

          {sourceMode === 'custom_text' ? (
            <label className="quiz-field">
              <span>自定义文本</span>
              <textarea
                aria-label="自定义文本"
                rows={6}
                value={customText}
                onChange={(event) => setCustomText(event.target.value)}
                placeholder="粘贴一段 50 到 20,000 字的文本，题目将只依据这段内容生成。"
                disabled={busy}
              />
              <small className="quiz-field-hint">
                {customText.trim().length} / {CUSTOM_TEXT_MAX_CHARS} 字（至少 {CUSTOM_TEXT_MIN_CHARS} 字）
              </small>
            </label>
          ) : null}

          <div className="quiz-config-grid">
            <label className="quiz-field">
              <span>题目数量</span>
              <input
                type="number"
                aria-label="题目数量"
                min={QUESTION_MIN_COUNT}
                max={QUESTION_MAX_COUNT}
                value={count}
                disabled={busy}
                onChange={(event) => {
                  const next = Number(event.target.value);
                  setCount(Number.isNaN(next) ? QUESTION_MIN_COUNT : next);
                }}
              />
            </label>

            <label className="quiz-field">
              <span>难度</span>
              <select
                aria-label="难度"
                value={difficulty}
                onChange={(event) => setDifficulty(event.target.value)}
                disabled={busy}
              >
                {Object.entries(DIFFICULTY_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>

            <fieldset className="quiz-type-field">
              <legend>题型</legend>
              <div className="quiz-type-options">
                {QUESTION_TYPE_OPTIONS.map((option) => (
                  <label key={option.value} className="quiz-checkbox">
                    <input
                      type="checkbox"
                      checked={questionTypes.includes(option.value)}
                      onChange={() => toggleQuestionType(option.value)}
                      disabled={busy}
                    />
                    <span>{option.label}</span>
                  </label>
                ))}
              </div>
            </fieldset>

            <fieldset className="quiz-time-field">
              <legend>限时</legend>
              <label className="quiz-checkbox">
                <input
                  type="checkbox"
                  checked={timeLimited}
                  onChange={(event) => setTimeLimited(event.target.checked)}
                  disabled={busy}
                />
                <span>启用限时</span>
              </label>
              <input
                type="number"
                aria-label="限时分钟"
                min={TIME_LIMIT_MIN_MINUTES}
                max={TIME_LIMIT_MAX_MINUTES}
                value={minutes}
                disabled={busy || !timeLimited}
                onChange={(event) => {
                  const next = Number(event.target.value);
                  setMinutes(Number.isNaN(next) ? TIME_LIMIT_MIN_MINUTES : next);
                }}
              />
            </fieldset>
          </div>

          <div className="quiz-setup-footer">
            <div className="quiz-provider">
              <span className="quiz-field-label">出题模型</span>
              {modelCatalog === null ? (
                <SkeletonBlock width={120} height={28} />
              ) : catalogueOffline || !selectedProvider ? (
                <OfflineModeBadge />
              ) : (
                <select
                  aria-label="选择出题模型"
                  value={selectedProvider}
                  onChange={(event) => onSelectProvider(event.target.value || null)}
                  disabled={busy}
                >
                  {models.map((model) => (
                    <option key={model.provider} value={model.provider} disabled={!model.available}>
                      {model.label}
                      {model.available ? '' : '（未配置密钥）'}
                    </option>
                  ))}
                </select>
              )}
            </div>
            <button
              type="button"
              className="primary-button"
              onClick={handleGenerate}
              disabled={busy}
            >
              {busy ? '正在出题…' : '开始出题'}
            </button>
          </div>

          {progress ? (
            <p className="quiz-progress-note" role="status">
              {progress}
            </p>
          ) : null}
        </section>

        <section className="quiz-history-panel" aria-labelledby="quiz-history-heading">
          <div className="quiz-panel-head">
            <h2 id="quiz-history-heading">历史测验</h2>
            <p>重考、删除或导出空白练习卷。</p>
          </div>

          {historyError ? (
            <div className="banner banner-error" role="alert">
              <span>{historyError}</span>
              <button
                type="button"
                className="icon-button"
                aria-label="关闭历史错误提示"
                onClick={() => setHistoryError('')}
              >
                ×
              </button>
            </div>
          ) : null}

          {home.loading && quizzes.length === 0 ? (
            <div className="quiz-history-loading" aria-busy="true">
              <SkeletonBlock height={90} />
              <SkeletonBlock height={90} />
            </div>
          ) : quizzes.length === 0 ? (
            <EmptyStatePanel
              title="还没有历史测验"
              description="在左侧选择文档或粘贴文本，生成第一套题卷。"
            />
          ) : (
            <ul className="quiz-history-list">
              {quizzes.map((quiz) => {
                const bestScore = (quiz.attempts || []).reduce(
                  (best, attempt) =>
                    attempt.score_percent != null
                      ? Math.max(best, attempt.score_percent)
                      : best,
                  -1
                );
                const isActive = Boolean(home.active && home.active.quiz_id === quiz.id);
                return (
                  <li key={quiz.id} className="quiz-history-item">
                    <div className="quiz-history-main">
                      <div className="quiz-history-title-row">
                        <h3>{quiz.title || quiz.source_label}</h3>
                        {isActive ? <span className="quiz-pill is-active">进行中</span> : null}
                        {quiz.generated_by === 'fallback' ? (
                          <span className="quiz-pill">离线出题</span>
                        ) : null}
                      </div>
                      <p className="quiz-history-meta">
                        <span>{quiz.source_label}</span>
                        <span>{DIFFICULTY_LABELS[quiz.difficulty] || '中等'}</span>
                        <span>{quiz.question_count} 题</span>
                        <span>{quiz.time_limit_seconds ? '限时' : '不限时'}</span>
                        <span>{formatDateTime(quiz.created_at)}</span>
                      </p>
                      <p className="quiz-history-score">
                        最高分
                        <strong>{bestScore >= 0 ? `${bestScore}` : '—'}</strong>
                      </p>
                    </div>
                    <div className="quiz-history-actions">
                      {isActive ? (
                        <button
                          type="button"
                          className="primary-button"
                          onClick={() => handleResume(home.active)}
                        >
                          继续作答
                        </button>
                      ) : (
                        <button
                          type="button"
                          className="primary-button"
                          onClick={() => handleRetake(quiz)}
                          disabled={retakingId === quiz.id}
                        >
                          {retakingId === quiz.id ? '正在重考…' : '重考'}
                        </button>
                      )}
                      <button
                        type="button"
                        className="ghost-button"
                        onClick={() => handleExportPractice(quiz)}
                        disabled={exportingId === quiz.id}
                      >
                        {exportingId === quiz.id ? '正在导出…' : '导出练习卷'}
                      </button>
                      <button
                        type="button"
                        className="ghost-button quiz-danger-button"
                        onClick={() => handleDelete(quiz)}
                      >
                        删除
                      </button>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}

function QuestionNavigator({ questions, answers, visited, currentIndex, onJump }) {
  const visitedSet = new Set(visited);
  return (
    <section className="quiz-navigator" aria-label="题号导航">
      <h2>题号导航</h2>
      <div className="quiz-navigator-grid">
        {questions.map((question, index) => {
          const answered = (answers[index] || []).length > 0;
          let state = 'unvisited';
          if (index === currentIndex) state = 'current';
          else if (answered) state = 'answered';
          else if (visitedSet.has(index)) state = 'skipped';
          const stateLabel = {
            current: '当前',
            answered: '已答',
            skipped: '已浏览',
            unvisited: '未浏览',
          }[state];
          return (
            <button
              key={index}
              type="button"
              className={`quiz-number is-${state}`}
              aria-label={`第 ${index + 1} 题（${stateLabel}）`}
              aria-current={index === currentIndex ? 'true' : undefined}
              onClick={() => onJump(index)}
            >
              {index + 1}
            </button>
          );
        })}
      </div>
      <ul className="quiz-navigator-legend">
        <li className="is-current">当前</li>
        <li className="is-answered">已答</li>
        <li className="is-skipped">已浏览</li>
        <li className="is-unvisited">未浏览</li>
      </ul>
    </section>
  );
}

function AttemptSession({ attempt, onCompleted, onLeave, onNotice }) {
  const questions = useMemo(() => attempt.questions || [], [attempt.questions]);
  const initialAnswers = useMemo(() => {
    const source = Array.isArray(attempt.answers) ? attempt.answers : [];
    return questions.map((question, index) =>
      Array.isArray(source[index]) ? source[index].slice() : []
    );
  }, [attempt.answers, questions]);
  const initialVisited = useMemo(() => {
    const source = Array.isArray(attempt.visited_indices) ? attempt.visited_indices : [0];
    return Array.from(new Set(source.filter((index) => index >= 0 && index < questions.length)));
  }, [attempt.visited_indices, questions.length]);

  const [answers, setAnswers] = useState(initialAnswers);
  const [currentIndex, setCurrentIndex] = useState(() => {
    const index = Number(attempt.current_index);
    return Number.isInteger(index) && index >= 0 && index < questions.length ? index : 0;
  });
  const [visited, setVisited] = useState(initialVisited);
  const [clock, setClock] = useState(() => Date.now());
  const [submitting, setSubmitting] = useState(false);
  const [sessionError, setSessionError] = useState('');

  const answersRef = useRef(initialAnswers);
  const currentRef = useRef(currentIndex);
  const visitedRef = useRef(initialVisited);
  const pendingPatchRef = useRef(null);
  const patchTimerRef = useRef(null);
  const submittedRef = useRef(false);
  const submittingRef = useRef(false);

  useEffect(() => {
    const timer = setInterval(() => setClock(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  const activeSeconds = useCallback(() => {
    const started = Date.parse(attempt.started_at);
    if (Number.isNaN(started)) return 0;
    return Math.max(0, Math.floor((Date.now() - started) / 1000));
  }, [attempt.started_at]);

  const sendPatch = useCallback(
    (payload) => {
      pendingPatchRef.current = { ...(pendingPatchRef.current || {}), ...payload };
      if (patchTimerRef.current) return;
      patchTimerRef.current = setTimeout(() => {
        patchTimerRef.current = null;
        const pending = pendingPatchRef.current;
        pendingPatchRef.current = null;
        if (!pending) return;
        patchQuizAttempt(attempt.id, pending).catch(() => {
          // Draft sync is best-effort; the submit call still carries the full
          // answer sheet, so a lost patch never loses the user's answers.
        });
      }, PATCH_THROTTLE_MS);
    },
    [attempt.id]
  );

  const flushPatch = useCallback(async () => {
    if (patchTimerRef.current) {
      clearTimeout(patchTimerRef.current);
      patchTimerRef.current = null;
    }
    const pending = pendingPatchRef.current;
    pendingPatchRef.current = null;
    if (!pending) return null;
    try {
      return await patchQuizAttempt(attempt.id, pending);
    } catch {
      return null;
    }
  }, [attempt.id]);

  useEffect(
    () => () => {
      if (patchTimerRef.current) clearTimeout(patchTimerRef.current);
      patchTimerRef.current = null;
      pendingPatchRef.current = null;
    },
    []
  );

  const submit = useCallback(
    async (reason) => {
      if (submittingRef.current || submittedRef.current) return;
      submittingRef.current = true;
      setSubmitting(true);
      setSessionError('');
      try {
        const result = await submitQuizAttempt(attempt.id, {
          reason,
          answers: answersRef.current,
          active_seconds: activeSeconds(),
        });
        submittedRef.current = true;
        if (result && result.status === 'completed') {
          onCompleted(result);
          return;
        }
        onLeave();
      } catch (error) {
        if (error && error.response && error.response.status === 409) {
          try {
            const fresh = await getQuizAttempt(attempt.id);
            if (fresh && fresh.status === 'completed') {
              submittedRef.current = true;
              onCompleted(fresh);
              return;
            }
            if (fresh && fresh.status === 'abandoned') {
              submittedRef.current = true;
              onLeave();
              return;
            }
          } catch {
            // Fall through to the inline error below.
          }
        }
        setSessionError(errorMessageOf(error));
      } finally {
        submittingRef.current = false;
        setSubmitting(false);
      }
    },
    [activeSeconds, attempt.id, onCompleted, onLeave]
  );

  const expiresAt = attempt.expires_at ? Date.parse(attempt.expires_at) : null;
  const limited = Boolean(attempt.time_limit_seconds && expiresAt && !Number.isNaN(expiresAt));
  const remaining = limited ? Math.max(0, Math.ceil((expiresAt - clock) / 1000)) : 0;
  const startedAt = Date.parse(attempt.started_at);
  const elapsed = Number.isNaN(startedAt)
    ? 0
    : Math.max(0, Math.floor((clock - startedAt) / 1000));

  useEffect(() => {
    if (!limited || remaining > 0 || submittedRef.current) return;
    submit('timeout');
  }, [limited, remaining, submit]);

  const updatePatch = (patch) => {
    sendPatch({
      answers: patch.answers || answersRef.current,
      current_index: patch.currentIndex ?? currentRef.current,
      visited_indices: patch.visited || visitedRef.current,
      active_seconds: activeSeconds(),
    });
  };

  const selectOption = (optionIndex) => {
    const question = questions[currentIndex];
    if (!question) return;
    const type = questionTypeOf(question);
    const previous = answersRef.current[currentIndex] || [];
    let next;
    if (type === 'multiple_choice') {
      next = previous.includes(optionIndex)
        ? previous.filter((index) => index !== optionIndex)
        : [...previous, optionIndex].sort((a, b) => a - b);
    } else {
      next = previous.includes(optionIndex) ? [] : [optionIndex];
    }
    const nextAnswers = answersRef.current.map((list, index) =>
      index === currentIndex ? next : list
    );
    answersRef.current = nextAnswers;
    setAnswers(nextAnswers);
    updatePatch({ answers: nextAnswers });
  };

  const jumpTo = (index) => {
    if (index < 0 || index >= questions.length) return;
    currentRef.current = index;
    setCurrentIndex(index);
    const nextVisited = Array.from(new Set([...visitedRef.current, index])).sort((a, b) => a - b);
    visitedRef.current = nextVisited;
    setVisited(nextVisited);
    updatePatch({ currentIndex: index, visited: nextVisited });
  };

  const handleLeave = async () => {
    await flushPatch();
    onLeave();
  };

  const handleSubmitClick = () => {
    const unanswered = answersRef.current.reduce(
      (sum, list) => sum + (list.length === 0 ? 1 : 0),
      0
    );
    const question =
      unanswered > 0
        ? `还有 ${unanswered} 题未作答，确定现在交卷吗？`
        : '确定交卷并查看结果吗？';
    if (!window.confirm(question)) return;
    flushPatch();
    submit('manual');
  };

  const handleAbandon = async () => {
    if (!window.confirm('确定放弃本次作答？放弃后不会计入学习统计。')) return;
    try {
      await abandonQuizAttempt(attempt.id);
      onNotice('作答已放弃。');
      onLeave();
    } catch (error) {
      setSessionError(errorMessageOf(error));
    }
  };

  const question = questions[currentIndex];
  if (!question) {
    return (
      <div className="quiz-attempt">
        <EmptyStatePanel title="该题卷没有可用题目" description="请返回测验主页重新出题。" />
      </div>
    );
  }

  return (
    <div className="quiz-attempt">
      <header className="quiz-attempt-header">
        <div>
          <p className="quiz-kicker">闭卷专注答题</p>
          <h1>{attempt.quiz_title || '学习测验'}</h1>
          <p className="quiz-subtitle">
            {attempt.source_label} · 第 {currentIndex + 1} / {questions.length} 题
          </p>
        </div>
      </header>

      {sessionError ? (
        <div className="banner banner-error" role="alert">
          <span>{sessionError}</span>
          <button
            type="button"
            className="icon-button"
            aria-label="关闭答题错误提示"
            onClick={() => setSessionError('')}
          >
            ×
          </button>
        </div>
      ) : null}

      <div className="quiz-attempt-body">
        <section className="quiz-attempt-main" aria-label="当前题目">
          <article className="quiz-question-card">
            <p className="quiz-question-type">【{typeLabelOf(question)}】</p>
            <h2 className="quiz-question-title">{question.question}</h2>
            <div className="quiz-answer-options">
              {(question.options || []).map((option, optionIndex) => {
                const selected = (answers[currentIndex] || []).includes(optionIndex);
                return (
                  <button
                    key={optionIndex}
                    type="button"
                    className={`quiz-answer-option${selected ? ' is-selected' : ''}`}
                    aria-pressed={selected}
                    aria-label={`选项 ${OPTION_LETTERS[optionIndex]}：${option}`}
                    onClick={() => selectOption(optionIndex)}
                    disabled={submitting}
                  >
                    <span className="option-letter" aria-hidden="true">
                      {OPTION_LETTERS[optionIndex]}
                    </span>
                    <span className="option-text">{option}</span>
                  </button>
                );
              })}
            </div>
            <div className="quiz-question-nav">
              <button
                type="button"
                className="ghost-button"
                onClick={() => jumpTo(currentIndex - 1)}
                disabled={currentIndex === 0 || submitting}
              >
                上一题
              </button>
              <button
                type="button"
                className="ghost-button"
                onClick={() => jumpTo(currentIndex + 1)}
                disabled={currentIndex >= questions.length - 1 || submitting}
              >
                下一题
              </button>
            </div>
          </article>
        </section>

        <aside className="quiz-attempt-rail" aria-label="作答工具">
          <section className={`quiz-timer${limited && remaining <= 60 ? ' is-urgent' : ''}`}>
            <p className="quiz-timer-label">{limited ? '剩余时间' : '已用时间'}</p>
            <p className="quiz-timer-value" role="timer">
              {formatClock(limited ? remaining : elapsed)}
            </p>
            <p className="quiz-timer-meta">
              {limited ? `限时 ${Math.round((attempt.time_limit_seconds || 0) / 60)} 分钟` : '不限时'}
            </p>
          </section>

          <QuestionNavigator
            questions={questions}
            answers={answers}
            visited={visited}
            currentIndex={currentIndex}
            onJump={jumpTo}
          />

          <div className="quiz-attempt-actions">
            <button type="button" className="ghost-button" onClick={handleLeave} disabled={submitting}>
              暂离返回
            </button>
            <button
              type="button"
              className="primary-button"
              onClick={handleSubmitClick}
              disabled={submitting}
            >
              {submitting ? '正在交卷…' : '交卷'}
            </button>
            <button
              type="button"
              className="ghost-button quiz-danger-button"
              onClick={handleAbandon}
              disabled={submitting}
            >
              放弃
            </button>
          </div>
        </aside>
      </div>
    </div>
  );
}

function ReviewView({ attempt, documents, filter, onFilterChange, onExport }) {
  const questions = useMemo(
    () => (Array.isArray(attempt.review_questions) ? attempt.review_questions : []),
    [attempt.review_questions]
  );
  const mistakeCount = questions.filter((question) => question.verdict !== 'correct').length;
  const visibleQuestions = questions
    .map((question, index) => ({ question, index }))
    .filter(({ question }) => (filter === 'mistakes' ? question.verdict !== 'correct' : true));

  const [readerDocumentId, setReaderDocumentId] = useState(null);
  const [readerTarget, setReaderTarget] = useState(null);

  useEffect(() => {
    setReaderDocumentId(null);
    setReaderTarget(null);
  }, [attempt.id]);

  const readerDocument = useMemo(() => {
    if (!readerDocumentId) return null;
    const found = documents.find((document) => document.id === readerDocumentId);
    if (found) return found;
    const citation = questions
      .map((question) => question.citation)
      .find((item) => item && item.document_id === readerDocumentId);
    if (!citation) return null;
    return {
      id: readerDocumentId,
      filename: citation.document_name || '文档',
      file_type: '',
      status: 'ready',
      page_count: 0,
    };
  }, [documents, readerDocumentId, questions]);

  const openCitation = (citation, index) => {
    if (!citation) return;
    const document = citation.document_id
      ? documents.find((item) => item.id === citation.document_id)
      : null;
    if (!document) return;
    setReaderDocumentId(document.id);
    setReaderTarget({
      documentId: document.id,
      page: citation.page || 1,
      snippet: citation.text_snippet || '',
      chunkIndex: citation.chunk_index,
      citationIndex: index + 1,
      seq: Date.now(),
    });
  };

  const matrixCell = (question) => {
    if (question.verdict === 'correct') return 'is-correct';
    if (question.verdict === 'partial') return 'is-partial';
    return 'is-wrong';
  };

  return (
    <div className={`quiz-review${readerDocumentId ? ' is-reader-open' : ''}`}>
      <div className="quiz-review-layout">
        {readerDocumentId && readerDocument ? (
          <div className="quiz-review-reader-pane">
            <DocumentReader
              document={readerDocument}
              citationTarget={readerTarget}
              selectionActions={[]}
            />
          </div>
        ) : null}

        <div className="quiz-review-workbench">
          <header className="quiz-review-header">
            <div>
              <p className="quiz-kicker">交卷复盘</p>
              <h1>{attempt.quiz_title || '学习测验'}</h1>
              <p className="quiz-subtitle">
                {attempt.source_label}
                {attempt.submitted_reason === 'timeout' ? ' · 限时自动交卷' : ''}
              </p>
            </div>
            <button type="button" className="ghost-button" onClick={onExport}>
              导出复盘解析
            </button>
          </header>

          <section className="quiz-result-board" aria-label="测验结果">
            <div className="quiz-result-score">
              <span className="quiz-result-label">总分</span>
              <strong>{attempt.score_percent == null ? '—' : attempt.score_percent}</strong>
              <span className="quiz-result-unit">分</span>
            </div>
            <div className="quiz-result-meta">
              <p>
                用时 <span className="quiz-mono">{formatDuration(attempt.duration_seconds)}</span>
              </p>
              <p>
                全对 {attempt.correct_count || 0} · 半对 {attempt.partial_count || 0} · 答错{' '}
                {attempt.wrong_count || 0}
              </p>
            </div>
            <div className="quiz-result-matrix" aria-label="题号对错矩阵">
              {questions.map((question, index) => (
                <span
                  key={index}
                  className={`quiz-matrix-cell ${matrixCell(question)}`}
                  title={`第 ${index + 1} 题：${VERDICT_LABELS[question.verdict] || '答错'}`}
                >
                  {index + 1}
                </span>
              ))}
            </div>
          </section>

          <div className="quiz-review-filter" role="group" aria-label="复盘题目筛选">
            <button
              type="button"
              aria-pressed={filter !== 'mistakes'}
              onClick={() => onFilterChange(null)}
            >
              全部题目（{questions.length}）
            </button>
            <button
              type="button"
              aria-pressed={filter === 'mistakes'}
              onClick={() => onFilterChange('mistakes')}
            >
              仅看错题（含半对）（{mistakeCount}）
            </button>
          </div>

          {visibleQuestions.length === 0 ? (
            <EmptyStatePanel
              title="本次没有错题"
              description="全部题目都答对了，可以返回测验主页挑战新的题卷。"
            />
          ) : (
            <ol className="quiz-review-list">
              {visibleQuestions.map(({ question, index }) => {
                const citation = question.citation;
                const sourceExists = Boolean(
                  citation &&
                    citation.document_id &&
                    documents.some((document) => document.id === citation.document_id)
                );
                const showSnapshot = Boolean(citation) && !sourceExists;
                return (
                  <li className="quiz-review-card" key={index}>
                    <div className="quiz-review-card-head">
                      <span className="quiz-review-index">第 {index + 1} 题</span>
                      <span className="quiz-question-type">【{typeLabelOf(question)}】</span>
                      <span className={`quiz-verdict-pill ${matrixCell(question)}`}>
                        {VERDICT_LABELS[question.verdict] || '答错'}
                      </span>
                      <span className="quiz-earned">
                        {Number(question.earned_points) || 0} / 1 分
                      </span>
                    </div>
                    <h3 className="quiz-review-question">{question.question}</h3>
                    <ul className="quiz-review-options">
                      {(question.options || []).map((option, optionIndex) => {
                        const correct = (question.answer_indices || []).includes(optionIndex);
                        const chosen = (question.user_indices || []).includes(optionIndex);
                        let className = 'quiz-review-option';
                        if (correct) className += ' is-correct';
                        if (chosen) className += ' is-chosen';
                        if (chosen && !correct) className += ' is-wrong';
                        return (
                          <li key={optionIndex} className={className}>
                            <span className="option-letter" aria-hidden="true">
                              {OPTION_LETTERS[optionIndex]}
                            </span>
                            <span className="option-text">{option}</span>
                            {correct ? <span className="quiz-option-tag">正确答案</span> : null}
                            {chosen ? <span className="quiz-option-tag is-chosen">你的选择</span> : null}
                          </li>
                        );
                      })}
                    </ul>
                    <p className="quiz-review-explanation">
                      <strong>解析：</strong>
                      {question.explanation || '暂无解析。'}
                    </p>

                    {citation && sourceExists ? (
                      <button
                        type="button"
                        className="quiz-citation-chip"
                        onClick={() => openCitation(citation, index)}
                      >
                        <span>来源：《{citation.document_name || '文档'}》</span>
                        {citation.page ? <span>第 {citation.page} 页</span> : null}
                        <span className="quiz-citation-hint">点击展开原文</span>
                      </button>
                    ) : null}

                    {showSnapshot ? (
                      <div className="quiz-citation-snapshot">
                        <p className="quiz-citation-snapshot-head">
                          原文快照 · 《{citation.document_name || '未知来源'}》
                          {citation.page ? ` 第 ${citation.page} 页` : ''}
                          {!citation.document_id ? ' · 自定义文本' : ' · 源文档已删除'}
                        </p>
                        <p className="quiz-citation-snapshot-text">
                          {citation.text_snippet || '源文档未保留可展示的摘录。'}
                        </p>
                      </div>
                    ) : null}
                  </li>
                );
              })}
            </ol>
          )}
        </div>
      </div>
    </div>
  );
}

function QuizView({
  documents = [],
  initialDocumentId = null,
  attemptId = null,
  initialFilter = null,
  preferredProvider = null,
  onDocumentsChanged,
  onNavigate,
} = {}) {
  const [activeAttemptId, setActiveAttemptId] = useState(attemptId || null);
  const [attempt, setAttempt] = useState(null);
  const [attemptLoading, setAttemptLoading] = useState(Boolean(attemptId));
  const [attemptError, setAttemptError] = useState('');
  const [filter, setFilter] = useState(() => normalizeFilter(initialFilter));
  const [notice, setNotice] = useState('');
  const [home, setHome] = useState({
    loading: true,
    error: '',
    quizzes: [],
    stats: null,
    active: null,
  });
  const [modelCatalog, setModelCatalog] = useState(null);
  const [manualProvider, setManualProvider] = useState(null);
  const [reloadToken, setReloadToken] = useState(0);
  const filterRef = useRef(filter);

  useEffect(() => {
    filterRef.current = filter;
  }, [filter]);

  useEffect(() => {
    setActiveAttemptId(attemptId || null);
  }, [attemptId]);

  useEffect(() => {
    const next = normalizeFilter(initialFilter);
    setFilter(next);
    filterRef.current = next;
  }, [initialFilter]);

  const openAttempt = useCallback(
    (nextAttemptId, { nextFilter = null } = {}) => {
      if (!nextAttemptId) return;
      setActiveAttemptId(nextAttemptId);
      setAttempt(null);
      setAttemptLoading(true);
      setAttemptError('');
      setFilter(nextFilter);
      filterRef.current = nextFilter;
      // Write the URL locally so the deep link is correct even when the host
      // shell keeps its own router state; onNavigate then syncs App.
      pushLocation(buildViewUrl('quiz', { attemptId: nextAttemptId, filter: nextFilter }));
      if (onNavigate) {
        onNavigate('quiz', { attemptId: nextAttemptId, filter: nextFilter });
      }
    },
    [onNavigate]
  );

  const goHome = useCallback(
    (message) => {
      if (message) setNotice(message);
      setActiveAttemptId(null);
      setAttempt(null);
      setAttemptLoading(false);
      setAttemptError('');
      setFilter(null);
      filterRef.current = null;
      replaceLocation(buildViewUrl('quiz'));
      if (onNavigate) {
        onNavigate('quiz', { replace: true });
      }
    },
    [onNavigate]
  );

  const syncAttemptUrl = useCallback(
    (nextFilter, { replace = false } = {}) => {
      if (!activeAttemptId) return;
      const url = buildViewUrl('quiz', { attemptId: activeAttemptId, filter: nextFilter });
      if (replace) replaceLocation(url);
      else pushLocation(url);
      if (onNavigate) {
        onNavigate('quiz', { attemptId: activeAttemptId, filter: nextFilter, replace });
      }
    },
    [activeAttemptId, onNavigate]
  );

  const refreshHome = useCallback(async () => {
    setReloadToken((value) => value + 1);
  }, []);

  useEffect(() => {
    if (activeAttemptId) return undefined;
    let cancelled = false;
    setHome((previous) => ({ ...previous, loading: true, error: '' }));
    Promise.all([listQuizzes(), getQuizStats(), getActiveQuizAttempt()])
      .then(([quizData, statsData, activeData]) => {
        if (cancelled) return;
        setHome({
          loading: false,
          error: '',
          quizzes: (quizData && quizData.quizzes) || [],
          stats: statsData || null,
          active: activeData || null,
        });
      })
      .catch((error) => {
        if (cancelled) return;
        setHome((previous) => ({
          ...previous,
          loading: false,
          error: errorMessageOf(error),
        }));
      });
    return () => {
      cancelled = true;
    };
  }, [activeAttemptId, reloadToken]);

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
    if (!activeAttemptId) return undefined;
    let cancelled = false;
    setAttemptLoading(true);
    setAttemptError('');
    getQuizAttempt(activeAttemptId)
      .then((data) => {
        if (cancelled) return;
        if (!data || data.status === 'abandoned') {
          goHome(MISSING_ATTEMPT_NOTICE);
          return;
        }
        setAttempt(data);
        setAttemptLoading(false);
        if (data.status === 'in_progress' && filterRef.current === 'mistakes') {
          setFilter(null);
          filterRef.current = null;
          syncAttemptUrl(null, { replace: true });
        }
      })
      .catch((error) => {
        if (cancelled) return;
        if (error && error.response && error.response.status === 404) {
          goHome(MISSING_ATTEMPT_NOTICE);
          return;
        }
        setAttemptLoading(false);
        setAttemptError(errorMessageOf(error));
      });
    return () => {
      cancelled = true;
    };
  }, [activeAttemptId, reloadToken, goHome, syncAttemptUrl]);

  const handleCompleted = useCallback(
    (completed) => {
      setAttempt(completed);
      setAttemptLoading(false);
      setFilter(null);
      filterRef.current = null;
      replaceLocation(buildViewUrl('quiz', { attemptId: completed.id }));
      if (onNavigate) {
        onNavigate('quiz', { attemptId: completed.id, filter: null, replace: true });
      }
    },
    [onNavigate]
  );

  const handleFilterChange = useCallback(
    (nextFilter) => {
      const normalized = normalizeFilter(nextFilter);
      setFilter(normalized);
      filterRef.current = normalized;
      syncAttemptUrl(normalized, { replace: true });
    },
    [syncAttemptUrl]
  );

  const handleExportReview = useCallback(() => {
    if (!attempt) return;
    downloadMarkdown(
      buildReviewFilename(attempt.source_label || attempt.quiz_title),
      buildReviewMarkdown(attempt)
    );
    setNotice('复盘解析已导出。');
  }, [attempt]);

  const handleLeaveAttempt = useCallback(() => {
    if (onNavigate) onNavigate('quiz');
    else replaceLocation(buildViewUrl('quiz'));
    setActiveAttemptId(null);
    setAttempt(null);
  }, [onNavigate]);

  return (
    <div className="quiz-page">
      {notice ? (
        <div className="banner banner-info quiz-notice" role="status">
          <span>{notice}</span>
          <button
            type="button"
            className="icon-button"
            aria-label="关闭测验提示"
            onClick={() => setNotice('')}
          >
            ×
          </button>
        </div>
      ) : null}

      {activeAttemptId ? (
        attemptLoading ? (
          <div className="quiz-attempt-loading" aria-busy="true">
            <SkeletonBlock width="46%" height={28} />
            <SkeletonBlock width="100%" height={360} />
          </div>
        ) : attemptError ? (
          <div className="quiz-attempt-loading">
            <InlineErrorPanel
              message={attemptError}
              onRetry={() => setReloadToken((value) => value + 1)}
            />
          </div>
        ) : attempt && attempt.status === 'completed' ? (
          <ReviewView
            key={attempt.id}
            attempt={attempt}
            documents={documents}
            filter={filter}
            onFilterChange={handleFilterChange}
            onExport={handleExportReview}
          />
        ) : attempt ? (
          <AttemptSession
            key={attempt.id}
            attempt={attempt}
            onCompleted={handleCompleted}
            onLeave={handleLeaveAttempt}
            onNotice={setNotice}
          />
        ) : (
          <div className="quiz-attempt-loading" aria-busy="true">
            <SkeletonBlock width="100%" height={360} />
          </div>
        )
      ) : (
        <QuizHome
          documents={documents}
          initialDocumentId={initialDocumentId}
          home={home}
          preferredProvider={preferredProvider}
          modelCatalog={modelCatalog}
          manualProvider={manualProvider}
          onSelectProvider={setManualProvider}
          onRefresh={refreshHome}
          onOpenAttempt={openAttempt}
          onNotice={setNotice}
          onDocumentsChanged={onDocumentsChanged}
        />
      )}
    </div>
  );
}

export default QuizView;
