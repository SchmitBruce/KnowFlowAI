import React, { useCallback, useEffect, useRef, useState } from 'react';
import { apiErrorMessage } from './auth';
import { getWorkspaceOverview, startQuizAttempt } from './data';
import { FILE_TYPE_LABELS, STATUS_LABELS } from './labels';
import { InlineErrorPanel, SkeletonBlock } from './components/WorkspaceStates';

// 首页是只读聚合页：只有后台还在建立索引时才需要轮询。
const POLL_INTERVAL_MS = 2000;
const POLL_MAX_ATTEMPTS = 90;
const RECENT_DOCUMENT_LIMIT = 5;
const REVIEW_ATTEMPT_LIMIT = 3;
const LOCKED_ASK_HINT = '上传并等待至少 1 份文档解析就绪后，即可向知识库提问';

const EMPTY_OVERVIEW = {
  metrics: {
    document_total: 0,
    document_ready: 0,
    conversation_total: 0,
    summarized_total: 0,
    completed_quiz_count: 0,
    completed_attempt_count: 0,
  },
  health: { total: 0, ready: 0, processing: 0, failed: 0, health_percent: null },
  recent_documents: [],
  review_attempts: [],
};

function pad2(value) {
  return String(value).padStart(2, '0');
}

/** 最近文档只显示月-日短日期，完整时间仍在知识库表格里。 */
function formatShortDate(value) {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '—';
  return `${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`;
}

/** 后端字段缺失或请求降级时回退到全零快照，渲染层无需到处判空。 */
function normalizeOverview(data) {
  const metrics = data && data.metrics ? data.metrics : {};
  const health = data && data.health ? data.health : {};
  return {
    metrics: { ...EMPTY_OVERVIEW.metrics, ...metrics },
    health: { ...EMPTY_OVERVIEW.health, ...health },
    recent_documents: data && Array.isArray(data.recent_documents) ? data.recent_documents : [],
    review_attempts: data && Array.isArray(data.review_attempts) ? data.review_attempts : [],
  };
}

function HomeSkeleton() {
  return (
    <div className="home-skeleton" aria-busy="true">
      <div className="home-metrics">
        {[0, 1, 2, 3].map((index) => (
          <div key={index} className="home-metric">
            <SkeletonBlock height={88} />
          </div>
        ))}
      </div>
      <div className="home-grid">
        <div className="home-main">
          <SkeletonBlock height={172} />
          <SkeletonBlock height={296} />
        </div>
        <div className="home-aside">
          <SkeletonBlock height={280} />
          <SkeletonBlock height={220} />
        </div>
      </div>
    </div>
  );
}

function MetricsStrip({ metrics }) {
  return (
    <section className="home-metrics" aria-label="工作空间指标">
      <article className="home-metric">
        <p className="home-metric-label">文档总数</p>
        <p className="home-metric-value" data-testid="metric-document-total">
          {metrics.document_total}
        </p>
        <p className="home-metric-hint">其中 {metrics.document_ready} 份已就绪</p>
      </article>
      <article className="home-metric">
        <p className="home-metric-label">AI 对话数</p>
        <p className="home-metric-value" data-testid="metric-conversation-total">
          {metrics.conversation_total}
        </p>
      </article>
      <article className="home-metric">
        <p className="home-metric-label">已总结文档数</p>
        <p className="home-metric-value" data-testid="metric-summarized-total">
          {metrics.summarized_total}
        </p>
      </article>
      <article className="home-metric">
        <p className="home-metric-label">已完成测验数</p>
        <p className="home-metric-value" data-testid="metric-completed-quiz-count">
          {metrics.completed_quiz_count}
        </p>
        <p className="home-metric-hint">累计作答 {metrics.completed_attempt_count} 次</p>
      </article>
    </section>
  );
}

function DocumentRow({ document, onOpenChat, onOpenSummary, onOpenQuiz, onNavigate }) {
  const status = document.status || 'processing';
  const isReady = status === 'ready';
  const isProcessing = status === 'processing';
  const isFailed = status === 'failed';

  return (
    <li className="home-doc-row" data-testid={`recent-document-${document.id}`}>
      <div className="home-doc-info">
        <div className="home-doc-title-line">
          <span className="home-doc-name" title={document.filename}>
            {document.filename}
          </span>
          <span className="format-badge">
            {FILE_TYPE_LABELS[document.file_type] || document.file_type || '—'}
          </span>
          <span className={`status-pill status-pill-${status}`}>
            {STATUS_LABELS[status] || status}
          </span>
          {document.has_summary ? <span className="summary-badge">已总结</span> : null}
        </div>
        <div className="home-doc-meta">
          <span className="meta-pill">{document.category || '未分类'}</span>
          <span className="home-doc-date">
            {formatShortDate(document.updated_at || document.created_at)}
          </span>
        </div>
      </div>

      <div className="home-doc-actions">
        {isReady ? (
          <>
            <button type="button" className="link-button" onClick={() => onOpenChat(document.id)}>
              对话
            </button>
            <button
              type="button"
              className="link-button"
              onClick={() => onOpenSummary(document.id)}
            >
              总结
            </button>
            <button type="button" className="link-button" onClick={() => onOpenQuiz(document.id)}>
              测验
            </button>
          </>
        ) : null}
        {isProcessing ? <span className="home-doc-processing">解析索引中…</span> : null}
        {isFailed ? (
          <button
            type="button"
            className="link-button danger"
            onClick={() => onNavigate('knowledge', { url: '/knowledge?status=failed' })}
          >
            前往处理
          </button>
        ) : null}
      </div>
    </li>
  );
}

function RecentDocuments({ documents, total, onOpenChat, onOpenSummary, onOpenQuiz, onNavigate }) {
  return (
    <section className="home-recent" aria-labelledby="home-recent-title">
      <div className="home-section-head">
        <h2 id="home-recent-title">最近文档</h2>
        <button type="button" className="home-text-link" onClick={() => onNavigate('knowledge')}>
          查看知识库
        </button>
      </div>

      {total === 0 ? (
        <div className="home-cold">
          <p>知识库尚无文档，上传 PDF / DOCX / PPTX 开启问答、总结与自测。</p>
          <button type="button" className="primary-button" onClick={() => onNavigate('knowledge')}>
            上传第一份文档
          </button>
        </div>
      ) : documents.length === 0 ? (
        <p className="home-hint">暂无最近文档。</p>
      ) : (
        <ul className="home-doc-list">
          {documents.slice(0, RECENT_DOCUMENT_LIMIT).map((document) => (
            <DocumentRow
              key={document.id}
              document={document}
              onOpenChat={onOpenChat}
              onOpenSummary={onOpenSummary}
              onOpenQuiz={onOpenQuiz}
              onNavigate={onNavigate}
            />
          ))}
        </ul>
      )}
    </section>
  );
}

function HealthRing({ health, onNavigate }) {
  const radius = 54;
  const circumference = 2 * Math.PI * radius;
  const hasData = health.total > 0 && health.health_percent != null;
  const percent = hasData ? Math.max(0, Math.min(100, health.health_percent)) : 0;
  const offset = hasData ? circumference - (percent / 100) * circumference : 0;

  return (
    <section className="home-health" aria-labelledby="home-health-title">
      <h2 id="home-health-title">Knowledge Health</h2>
      <div className="home-ring-wrap">
        <svg
          className="home-ring"
          viewBox="0 0 132 132"
          role="img"
          aria-label="知识健康度"
        >
          <circle className="home-ring-track" cx="66" cy="66" r={radius} />
          {hasData ? (
            <circle
              className="home-ring-arc"
              cx="66"
              cy="66"
              r={radius}
              strokeDasharray={circumference}
              strokeDashoffset={offset}
              transform="rotate(-90 66 66)"
            />
          ) : null}
          <text
            className="home-ring-value"
            data-testid="health-value"
            x="66"
            y="66"
            textAnchor="middle"
            dominantBaseline="central"
          >
            {hasData ? `${percent}%` : '—'}
          </text>
        </svg>
      </div>
      <p className="home-health-caption">
        就绪 {health.ready} · 索引中 {health.processing} · 失败 {health.failed}
      </p>
      {health.failed > 0 ? (
        <button
          type="button"
          className="home-health-action"
          onClick={() => onNavigate('knowledge', { url: '/knowledge?status=failed' })}
        >
          去处理 {health.failed} 份异常文档
        </button>
      ) : null}
    </section>
  );
}

function ReviewSection({
  attempts,
  completedQuizCount,
  onNavigate,
  onRetake,
  retakingQuizId,
  actionError,
}) {
  return (
    <section className="home-review" aria-labelledby="home-review-title">
      <h2 id="home-review-title">近期测验错题巩固</h2>
      {actionError ? (
        <p className="home-action-error" role="alert">
          {actionError}
        </p>
      ) : null}

      {attempts.length === 0 ? (
        completedQuizCount === 0 ? (
          <div className="home-review-empty">
            <p>还没有完成过测验，去学习测验生成第一套题卷吧。</p>
            <button
              type="button"
              className="ghost-button"
              onClick={() => onNavigate('quiz', { url: '/quiz' })}
            >
              前往学习测验
            </button>
          </div>
        ) : (
          <p className="home-hint">已完成测验均已满分，暂无需要巩固的错题。</p>
        )
      ) : (
        <ul className="home-review-list">
          {attempts.slice(0, REVIEW_ATTEMPT_LIMIT).map((attempt) => (
            <li key={attempt.attempt_id} className="home-review-item">
              <button
                type="button"
                className="home-review-main"
                onClick={() => onNavigate('quiz', { attemptId: attempt.attempt_id, filter: 'mistakes' })}
              >
                <span className="home-review-title">{attempt.quiz_title}</span>
                <span className="home-review-score">{attempt.score_percent} 分</span>
                <span className="home-review-mistakes">
                  待巩固 {attempt.mistake_count} 题（错题 + 半对）
                </span>
              </button>
              <button
                type="button"
                className="ghost-button home-review-retake"
                disabled={retakingQuizId === attempt.quiz_id}
                onClick={() => onRetake(attempt)}
              >
                {retakingQuizId === attempt.quiz_id ? '正在重测…' : '重测'}
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export default function HomeView({
  onLaunchChat,
  onNavigate,
  onOpenChat,
  onOpenSummary,
  onOpenQuiz,
}) {
  const [overview, setOverview] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [retakingQuizId, setRetakingQuizId] = useState(null);
  const [actionError, setActionError] = useState('');
  const pollAttemptsRef = useRef(0);

  const load = useCallback(async ({ silent = false } = {}) => {
    if (!silent) setLoading(true);
    try {
      const data = await getWorkspaceOverview();
      setOverview(normalizeOverview(data));
      if (!silent) setError('');
    } catch (loadError) {
      // 轮询失败保持上一份真实快照，避免首页在索引期间闪回错误或骨架。
      if (!silent) setError(apiErrorMessage(loadError));
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const view = overview || EMPTY_OVERVIEW;
  const processing = overview ? overview.health.processing : 0;

  // 计数只在轮询会话之间累计；处理归零后重置，下一次上传重新获得 90 次额度。
  useEffect(() => {
    if (processing <= 0) pollAttemptsRef.current = 0;
  }, [processing]);

  useEffect(() => {
    if (processing <= 0) return undefined;
    let cancelled = false;
    let timer = null;

    const isVisible = () =>
      typeof document === 'undefined' || document.visibilityState === 'visible';

    const tick = async () => {
      timer = null;
      if (cancelled || !isVisible()) return;
      pollAttemptsRef.current += 1;
      await load({ silent: true });
      if (cancelled) return;
      if (pollAttemptsRef.current >= POLL_MAX_ATTEMPTS) return;
      if (isVisible()) timer = setTimeout(tick, POLL_INTERVAL_MS);
    };

    const ensureScheduled = () => {
      if (cancelled || timer || !isVisible()) return;
      if (pollAttemptsRef.current >= POLL_MAX_ATTEMPTS) return;
      timer = setTimeout(tick, POLL_INTERVAL_MS);
    };

    ensureScheduled();
    if (typeof document !== 'undefined') {
      document.addEventListener('visibilitychange', ensureScheduled);
    }
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
      if (typeof document !== 'undefined') {
        document.removeEventListener('visibilitychange', ensureScheduled);
      }
    };
  }, [processing, load]);

  const askLocked = view.health.ready === 0;

  const handleAskSubmit = (event) => {
    event.preventDefault();
    if (askLocked) return;
    const text = message.trim();
    if (!text) return;
    onLaunchChat({ message: text, documentId: null, provider: null });
    setMessage('');
  };

  const handleRetake = async (attempt) => {
    if (retakingQuizId) return;
    setActionError('');
    setRetakingQuizId(attempt.quiz_id);
    try {
      let next;
      try {
        next = await startQuizAttempt(attempt.quiz_id);
      } catch (retakeError) {
        const status = retakeError && retakeError.response ? retakeError.response.status : null;
        if (status !== 409) throw retakeError;
        const confirmed = window.confirm('已有进行中的作答，是否放弃它并重考本套题？');
        if (!confirmed) return;
        next = await startQuizAttempt(attempt.quiz_id, { abandonActive: true });
      }
      if (!next || !next.id) throw new Error('未能创建新的作答，请稍后重试。');
      onNavigate('quiz', { attemptId: next.id });
    } catch (retakeError) {
      setActionError(apiErrorMessage(retakeError));
    } finally {
      setRetakingQuizId(null);
    }
  };

  return (
    <div className="home-view">
      <header className="home-header">
        <h1 className="home-title">工作空间首页</h1>
        <p className="home-subtitle">汇总文档健康度、最近文档与错题巩固，从这里进入全部模块。</p>
      </header>

      {loading && !overview ? (
        <HomeSkeleton />
      ) : error && !overview ? (
        <InlineErrorPanel message={error} onRetry={() => load()} />
      ) : (
        <>
          {error ? <InlineErrorPanel message={error} onRetry={() => load()} /> : null}

          <MetricsStrip metrics={view.metrics} />

          <div className="home-grid">
            <div className="home-main">
              <section className="home-ask" aria-labelledby="home-ask-title">
                <h2 id="home-ask-title">向你的知识库提问</h2>
                <form className="home-ask-form" onSubmit={handleAskSubmit}>
                  <label className="visually-hidden" htmlFor="home-ask-input">
                    提问内容
                  </label>
                  <textarea
                    id="home-ask-input"
                    className="home-ask-input"
                    value={askLocked ? LOCKED_ASK_HINT : message}
                    readOnly={askLocked}
                    onChange={(event) => setMessage(event.target.value)}
                    placeholder="输入你的问题，例如：这份材料的核心结论是什么？"
                    rows={3}
                  />
                  {askLocked ? (
                    <button
                      type="button"
                      className="primary-button"
                      onClick={() => onNavigate('knowledge')}
                    >
                      前往上传文档
                    </button>
                  ) : (
                    <button type="submit" className="primary-button" disabled={!message.trim()}>
                      向知识库提问
                    </button>
                  )}
                </form>
              </section>

              <RecentDocuments
                documents={view.recent_documents}
                total={view.metrics.document_total}
                onOpenChat={onOpenChat}
                onOpenSummary={onOpenSummary}
                onOpenQuiz={onOpenQuiz}
                onNavigate={onNavigate}
              />
            </div>

            <aside className="home-aside">
              <HealthRing health={view.health} onNavigate={onNavigate} />
              <ReviewSection
                attempts={view.review_attempts}
                completedQuizCount={view.metrics.completed_quiz_count}
                onNavigate={onNavigate}
                onRetake={handleRetake}
                retakingQuizId={retakingQuizId}
                actionError={actionError}
              />
            </aside>
          </div>
        </>
      )}
    </div>
  );
}
