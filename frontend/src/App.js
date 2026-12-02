import React, { useCallback, useEffect, useRef, useState } from 'react';
import './App.css';
import AuthPanel from './AuthPanel';
import Composer from './Composer';
import HomeView from './HomeView';
import KnowledgeView from './KnowledgeView';
import MessageList from './MessageList';
import QuizView from './QuizView';
import Sidebar from './Sidebar';
import SummaryView from './SummaryView';
import AccountSettingsModal from './components/AccountSettingsModal';
import DocumentReader from './components/DocumentReader';
import WorkspaceShell from './components/WorkspaceShell';
import { ErrorBoundary, OfflineModeBadge } from './components/WorkspaceStates';
import {
  apiErrorMessage,
  consumeIntendedUrl,
  fetchCurrentUser,
  getAccessToken,
  loadSession,
  rememberIntendedUrl,
  signOut,
  subscribeSession,
} from './auth';
import { streamAnswer } from './chatStream';
import {
  deleteConversation,
  deleteDocument,
  getChatModels,
  getConversation,
  reindexDocument,
  renameConversation,
  uploadDocument,
} from './data';
import {
  MAX_LOADED_PAGES,
  loadConversationPages,
  loadDocumentPages,
} from './paging';
import {
  HOME_PATH,
  buildChatUrl,
  buildViewUrl,
  currentLocation,
  isSafeInternalUrl,
  parseRoute,
  pushLocation,
  readLocation,
  replaceLocation,
} from './routing';

const ALLOWED_EXTENSIONS = ['.pdf', '.docx', '.pptx'];
// Indexing is asynchronous (ADR-005). Poll only while a document is processing,
// and give up after ~3 minutes so a stuck row cannot hammer the API forever.
const INDEX_POLL_INTERVAL_MS = 1500;
const INDEX_POLL_MAX_ATTEMPTS = 120;
const UNKNOWN_PATH_NOTICE = '未找到对应页面，已返回工作空间首页';

function toMessage(message) {
  return {
    key: message.id,
    role: message.role,
    content: message.content,
    sources: message.sources || [],
    provider_model: message.provider_model || null,
    status: 'done',
  };
}

const QUOTE_INSTRUCTIONS = {
  explain: '请解释这段内容。',
  summarize: '请总结这段内容。',
  rewrite: '请改写这段内容。',
};

/** Build the same Markdown quote block for direct actions and pending quotes. */
function buildQuoteMessage({ filename, page, text, instruction }) {
  const pageLabel = typeof page === 'number' && page > 0 ? `第 ${page} 页` : '';
  const header = `> 摘自《${filename || '未知文档'}》${pageLabel}：`;
  const body = `> “${String(text || '').trim()}”`;
  const suffix = String(instruction || '').trim();
  return suffix ? `${header}\n${body}\n\n${suffix}` : `${header}\n${body}`;
}

function normalizeModelCatalog(data) {
  const models = data && Array.isArray(data.models) ? data.models : [];
  return {
    default_provider: (data && data.default_provider) || null,
    offline_mode: Boolean(data && data.offline_mode) || models.every((model) => !model.available),
    models,
  };
}

function ChatTopbar({
  readerOpen,
  canOpenReader,
  onOpenReader,
  onOpenHistory,
  onNewChat,
  documents,
  activeDocumentId,
  onSelectDocument,
  modelCatalog,
  selectedProvider,
  onSelectProvider,
  busy,
}) {
  const models = (modelCatalog && modelCatalog.models) || [];
  const offline =
    !modelCatalog || modelCatalog.offline_mode || models.every((model) => !model.available);

  return (
    <header className="chat-topbar">
      <div className="chat-topbar-main">
        <button type="button" className="ghost-button" onClick={onNewChat} disabled={busy}>
          + 新建对话
        </button>
        {readerOpen ? (
          <button type="button" className="ghost-button" onClick={onOpenHistory}>
            历史对话
          </button>
        ) : null}
        <select
          className="chat-document-select"
          aria-label="切换文档"
          value={activeDocumentId || ''}
          onChange={(event) => onSelectDocument(event.target.value || null)}
          disabled={busy}
        >
          <option value="">不限定文档</option>
          {documents.map((document) => (
            <option key={document.id} value={document.id}>
              {document.filename}
            </option>
          ))}
        </select>
      </div>

      <div className="chat-topbar-actions">
        {modelCatalog === null ? null : offline ? (
          <OfflineModeBadge />
        ) : (
          <label className="model-picker">
            <span className="model-picker-label">模型</span>
            <select
              className="model-picker-select"
              aria-label="选择模型"
              value={selectedProvider || ''}
              onChange={(event) => onSelectProvider(event.target.value || null)}
            >
              {models.map((model) => (
                <option key={model.provider} value={model.provider} disabled={!model.available}>
                  {model.label}
                  {model.available ? '' : '（未配置密钥）'}
                </option>
              ))}
            </select>
          </label>
        )}
        {readerOpen ? null : (
          <button
            type="button"
            className="ghost-button"
            onClick={onOpenReader}
            disabled={!canOpenReader}
          >
            打开对照阅读器
          </button>
        )}
      </div>
    </header>
  );
}

function App() {
  // 路由只解析一次：初始 URL 决定首屏视图，之后由显式导航和 popstate 驱动。
  const initialRouteRef = useRef(null);
  if (initialRouteRef.current === null) initialRouteRef.current = parseRoute();
  const initialRoute = initialRouteRef.current;

  const [session, setSession] = useState(loadSession);
  const accessToken = session ? session.accessToken : null;
  const [authNotice, setAuthNotice] = useState('');
  const [documents, setDocuments] = useState([]);
  const [documentTotal, setDocumentTotal] = useState(0);
  // How many pages of each list the sidebar is showing. Refresh reloads exactly
  // those pages, so paging state survives uploads and deletes (KF-018).
  const [documentPages, setDocumentPages] = useState(1);
  const [conversations, setConversations] = useState([]);
  const [conversationTotal, setConversationTotal] = useState(0);
  const [conversationPages, setConversationPages] = useState(1);
  // The URL is the source of truth for the open thread, so a refresh, a
  // bookmark or a shared link restores the same conversation (KF-018).
  const [activeDocumentId, setActiveDocumentId] = useState(initialRoute.documentId);
  const [activeConversationId, setActiveConversationId] = useState(
    initialRoute.conversationId
  );
  // Quiz owns two URL pieces: the attempt deep link and the review filter.
  // Keeping them in App makes back/forward and sidebar navigation agree with
  // the address bar even though QuizView renders the detail itself.
  const [quizAttemptId, setQuizAttemptId] = useState(initialRoute.attemptId);
  const [quizFilter, setQuizFilter] = useState(initialRoute.filter);
  const [view, setView] = useState(
    initialRoute.view === 'unknown' ? 'home' : initialRoute.view
  );
  const [routeNotice, setRouteNotice] = useState(
    initialRoute.view === 'unknown' ? UNKNOWN_PATH_NOTICE : ''
  );
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [streaming, setStreaming] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [busyDocumentId, setBusyDocumentId] = useState(null);
  const [loadingConversation, setLoadingConversation] = useState(false);
  const [loadingMore, setLoadingMore] = useState(null);
  const [indexPollAttempts, setIndexPollAttempts] = useState(0);
  const [error, setError] = useState(null);
  // T4 three-pane state: the reader owns its own document scope so a citation
  // from another document never rewrites the conversation's document_id.
  const [readerOpen, setReaderOpen] = useState(false);
  const [readerDocumentId, setReaderDocumentId] = useState(null);
  const [citationTarget, setCitationTarget] = useState(null);
  const [sidebarDrawerOpen, setSidebarDrawerOpen] = useState(false);
  const [pendingQuote, setPendingQuote] = useState(null);
  const [conversationQuery, setConversationQuery] = useState('');
  const [modelCatalog, setModelCatalog] = useState(null);
  const [manualProvider, setManualProvider] = useState(null);
  // T5：总结草稿尚未保存时，左侧模块切换必须先确认。
  const [summaryDirty, setSummaryDirty] = useState(false);

  const abortRef = useRef(null);
  const endRef = useRef(null);
  const uploadInputRef = useRef(null);
  // 首页提问的一次性内存交接槽：进入 /chat 后立即消费并清空，绝不写进 URL。
  const pendingChatLaunch = useRef(null);
  // Read once: after the first load the URL follows state, not the other way.
  const restoreTargetRef = useRef(readLocation());
  // Mirror of the page counters, read by in-flight refreshes to detect that the
  // sidebar grew while they were waiting on the API.
  const documentPagesRef = useRef(1);
  const conversationPagesRef = useRef(1);
  // Search results can arrive out of order; only the latest query may apply.
  const conversationQueryRef = useRef('');
  const searchSeqRef = useRef(0);

  useEffect(() => {
    documentPagesRef.current = documentPages;
  }, [documentPages]);

  useEffect(() => {
    conversationPagesRef.current = conversationPages;
  }, [conversationPages]);

  useEffect(() => {
    conversationQueryRef.current = conversationQuery;
  }, [conversationQuery]);

  const catalogModels = (modelCatalog && modelCatalog.models) || [];
  const isProviderAvailable = (provider) =>
    catalogModels.some((model) => model.provider === provider && model.available);
  const preferredProvider =
    session && session.user ? session.user.preferred_llm_provider || null : null;
  const firstAvailableProvider =
    catalogModels.find((model) => model.available)?.provider || null;
  let selectedProvider = null;
  if (manualProvider && isProviderAvailable(manualProvider)) {
    selectedProvider = manualProvider;
  } else if (preferredProvider && isProviderAvailable(preferredProvider)) {
    selectedProvider = preferredProvider;
  } else if (
    modelCatalog &&
    modelCatalog.default_provider &&
    isProviderAvailable(modelCatalog.default_provider)
  ) {
    selectedProvider = modelCatalog.default_provider;
  } else {
    selectedProvider = firstAvailableProvider;
  }

  const applyDocuments = useCallback((page) => {
    setDocuments(page.documents || []);
    setDocumentTotal(page.total || 0);
  }, []);

  const applyConversations = useCallback((page) => {
    setConversations(page.conversations || []);
    setConversationTotal(page.total || 0);
  }, []);

  const applyConversation = useCallback((conversation) => {
    const documentId = conversation.document_id || null;
    setActiveConversationId(conversation.id);
    setActiveDocumentId(documentId);
    // A stored conversation is already scoped to one document, so opening it
    // lands in the 55:45 reading layout by default.
    setReaderDocumentId(documentId);
    setReaderOpen(Boolean(documentId));
    setSidebarDrawerOpen(false);
    setPendingQuote(null);
    setCitationTarget(null);
    setMessages((conversation.messages || []).map(toMessage));
  }, []);

  useEffect(
    () =>
      subscribeSession((nextSession, reason) => {
        setSession(nextSession);
        if (nextSession) {
          setAuthNotice('');
          return;
        }
        setMessages([]);
        setConversations([]);
        setDocuments([]);
        // Paging and poll state belong to the session that produced it.
        setDocumentPages(1);
        setConversationPages(1);
        setIndexPollAttempts(0);
        setActiveConversationId(null);
        setActiveDocumentId(null);
        setQuizAttemptId(null);
        setQuizFilter(null);
        setError(null);
        setSettingsOpen(false);
        setReaderOpen(false);
        setReaderDocumentId(null);
        setCitationTarget(null);
        setSidebarDrawerOpen(false);
        setPendingQuote(null);
        setConversationQuery('');
        setModelCatalog(null);
        setManualProvider(null);
        setSummaryDirty(false);
        // 交接槽属于上一个会话，登出或过期时必须丢弃，避免串到下一个账号。
        pendingChatLaunch.current = null;
        setView('home');
        if (reason === 'expired') {
          // 保留地址栏的深链，登录成功后据此跳回；不把登录页写进历史。
          rememberIntendedUrl(currentLocation());
          setAuthNotice('登录状态已过期，请重新登录。');
        } else {
          replaceLocation(HOME_PATH);
          setAuthNotice('');
        }
      }),
    []
  );

  // 未登录直接打开深链时，先记下目标地址；登录成功后再消费。
  useEffect(() => {
    if (!session) rememberIntendedUrl(currentLocation());
    // 只在首次挂载时记录，登录成功由 handleAuthenticated 消费。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // 未知路径在挂载时立即回到首页，并保留一次可读的提示。
  useEffect(() => {
    if (initialRoute.view === 'unknown') replaceLocation(HOME_PATH);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // 启动期静默水合：刷新 preferred_llm_provider 并校验 token_version。
  // 401 由 axios 拦截器统一登出；其他错误保持静默，不打断工作台。
  useEffect(() => {
    if (accessToken) fetchCurrentUser().catch(() => undefined);
  }, [accessToken]);

  // The catalog decides whether the topbar shows a selector or the static
  // offline pill. A failed request must not block chat; fall back to offline.
  useEffect(() => {
    if (!accessToken) return undefined;
    let cancelled = false;
    Promise.resolve()
      .then(() => getChatModels())
      .then((data) => {
        if (!cancelled) setModelCatalog(normalizeModelCatalog(data));
      })
      .catch(() => {
        if (!cancelled) setModelCatalog({ default_provider: null, offline_mode: true, models: [] });
      });
    return () => {
      cancelled = true;
    };
  }, [accessToken]);

  useEffect(() => {
    if (!sidebarDrawerOpen) return undefined;
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') setSidebarDrawerOpen(false);
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [sidebarDrawerOpen]);

  useEffect(() => {
    if (!accessToken) return undefined;
    let cancelled = false;

    (async () => {
      try {
        const [documentPage, conversationPage] = await Promise.all([
          loadDocumentPages(1),
          loadConversationPages(1),
        ]);
        if (cancelled) return;
        applyDocuments(documentPage);
        applyConversations(conversationPage);
        setDocumentPages(1);
        setConversationPages(1);

        const target = restoreTargetRef.current;
        restoreTargetRef.current = null;
        if (!target.conversationId) return;
        // Claim the loading state before the fetch so a reloaded deep link
        // shows a loading message instead of the upload prompt.
        setLoadingConversation(true);
        try {
          const conversation = await getConversation(target.conversationId);
          if (!cancelled) applyConversation(conversation);
        } catch (openError) {
          if (cancelled) return;
          if (openError && openError.response && openError.response.status === 404) {
            setActiveConversationId(null);
            setMessages([]);
            setError({ message: '该会话已不存在。' });
            replaceLocation(buildChatUrl({ documentId: target.documentId }));
          } else if (getAccessToken()) {
            setError({ message: apiErrorMessage(openError) });
          }
        } finally {
          if (!cancelled) setLoadingConversation(false);
        }
      } catch (loadError) {
        if (!cancelled && getAccessToken()) {
          setError({ message: apiErrorMessage(loadError) });
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [accessToken, applyDocuments, applyConversations, applyConversation]);

  // Keep the address bar in step with the open thread. `replaceState` keeps the
  // history readable: only explicit navigation (opening a conversation or New
  // Chat) adds an entry. Knowledge, quiz and summary pages own their URL.
  useEffect(() => {
    if (!accessToken) return;
    if (view !== 'chat') return;
    replaceLocation(
      buildChatUrl({ conversationId: activeConversationId, documentId: activeDocumentId })
    );
  }, [accessToken, view, activeConversationId, activeDocumentId]);

  useEffect(() => {
    const node = endRef.current;
    if (node && typeof node.scrollIntoView === 'function') {
      node.scrollIntoView({ behavior: 'smooth' });
    }
  }, [messages]);

  const patchMessage = (key, patch) => {
    setMessages((previous) =>
      previous.map((message) => (message.key === key ? { ...message, ...patch } : message))
    );
  };

  const appendToken = (key, text) => {
    setMessages((previous) =>
      previous.map((message) =>
        message.key === key ? { ...message, content: message.content + text } : message
      )
    );
  };

  const refreshDocuments = useCallback(async () => {
    const requestedPages = documentPagesRef.current;
    const page = await loadDocumentPages(requestedPages);
    // A "Load more" can land while this is in flight; applying the shorter
    // result would silently drop the rows the user just loaded.
    if (requestedPages === documentPagesRef.current) applyDocuments(page);
  }, [applyDocuments]);

  const refreshConversations = useCallback(async () => {
    const requestedPages = conversationPagesRef.current;
    const page = await loadConversationPages(requestedPages, {
      query: conversationQueryRef.current,
    });
    if (requestedPages === conversationPagesRef.current) applyConversations(page);
  }, [applyConversations]);

  const searchConversations = useCallback(
    async (query) => {
      const nextQuery = typeof query === 'string' ? query : '';
      setConversationQuery(nextQuery);
      conversationQueryRef.current = nextQuery;
      setConversationPages(1);
      const seq = searchSeqRef.current + 1;
      searchSeqRef.current = seq;
      try {
        const page = await loadConversationPages(1, { query: nextQuery });
        if (searchSeqRef.current === seq) applyConversations(page);
      } catch (searchError) {
        if (searchSeqRef.current === seq && getAccessToken()) {
          setError({ message: apiErrorMessage(searchError) });
        }
      }
    },
    [applyConversations]
  );

  const send = async (rawText, launch = {}) => {
    const question = rawText.trim();
    if (!question || streaming) return;
    // 首页交接槽可以覆盖本次请求的作用域与模型；普通发送沿用当前会话状态。
    const conversationId =
      launch.conversationId !== undefined ? launch.conversationId : activeConversationId;
    const documentId = launch.documentId !== undefined ? launch.documentId : activeDocumentId;
    const provider = launch.provider !== undefined ? launch.provider : selectedProvider;

    setError(null);
    setInput('');

    const stamp = Date.now();
    const assistantKey = `assistant-${stamp}`;
    setMessages((previous) => [
      ...previous,
      { key: `user-${stamp}`, role: 'user', content: question, sources: [] },
      {
        key: assistantKey,
        role: 'assistant',
        content: '',
        sources: [],
        status: 'streaming',
        question,
      },
    ]);

    const controller = new AbortController();
    abortRef.current = controller;
    setStreaming(true);

    try {
      await streamAnswer({
        message: question,
        conversationId,
        documentId,
        provider,
        signal: controller.signal,
        onEvent: (event, data) => {
          if (!data) return;
          if (event === 'start') {
            setActiveConversationId(data.conversation_id);
            if (data.provider_model) {
              patchMessage(assistantKey, { provider_model: data.provider_model });
            }
          } else if (event === 'sources') {
            patchMessage(assistantKey, { sources: data.sources || [] });
          } else if (event === 'token') {
            appendToken(assistantKey, data.text || '');
          } else if (event === 'error') {
            patchMessage(assistantKey, {
              status: 'error',
              error: data.message || '回答生成失败。',
            });
          } else if (event === 'close') {
            const complete = data.finish_reason === 'complete';
            const closePatch = {
              status: complete ? 'done' : 'error',
              error: complete ? undefined : '回答未能完成。',
              messageId: data.message_id,
            };
            // Leave the start frame's signature in place when close omits it.
            if (data.provider_model) closePatch.provider_model = data.provider_model;
            patchMessage(assistantKey, closePatch);
          }
        },
      });
    } catch (streamError) {
      if (streamError && streamError.name === 'AbortError') {
        patchMessage(assistantKey, { status: 'cancelled' });
      } else if (!getAccessToken()) {
        return; // The session was cleared; the login screen takes over.
      } else {
        patchMessage(assistantKey, {
          status: 'error',
          error: apiErrorMessage(streamError),
        });
      }
    } finally {
      abortRef.current = null;
      setStreaming(false);
      if (getAccessToken()) {
        try {
          await refreshConversations();
        } catch (refreshError) {
          // A failed sidebar refresh must not hide the answer that just arrived.
        }
      }
    }
  };

  // 交接槽只可能是「刚点完首页提问」这一种情况；读取后立即置空，
  // 因此刷新、StrictMode 双挂载和后续重渲染都不会重复发起请求。
  const sendRef = useRef(null);
  sendRef.current = send;

  useEffect(() => {
    if (!accessToken || view !== 'chat') return;
    const launch = pendingChatLaunch.current;
    if (!launch) return;
    pendingChatLaunch.current = null;
    if (sendRef.current) {
      sendRef.current(launch.message, {
        conversationId: null,
        documentId: launch.documentId ?? null,
        provider: launch.provider ?? null,
      });
    }
  }, [accessToken, view]);

  const cancel = () => {
    if (abortRef.current) abortRef.current.abort();
  };

  const retry = (question) => {
    setMessages((previous) => {
      const next = previous.slice();
      const last = next[next.length - 1];
      if (last && last.role === 'assistant' && last.status === 'error') next.pop();
      const lastUser = next[next.length - 1];
      if (lastUser && lastUser.role === 'user') next.pop();
      return next;
    });
    send(question);
  };

  const startNewChat = () => {
    if (streaming) return;
    setMessages([]);
    setActiveConversationId(null);
    setError(null);
    setPendingQuote(null);
    setCitationTarget(null);
    setView('chat');
    pushLocation(buildChatUrl({ documentId: activeDocumentId }));
  };

  const selectDocument = (documentId) => {
    if (streaming) return;
    // A stored conversation cannot switch documents (409), so picking a
    // document starts a fresh blank thread instead of reusing the old one
    // (KF-011 / T4 immutable scope).
    setActiveDocumentId(documentId);
    setActiveConversationId(null);
    setReaderDocumentId(documentId);
    setReaderOpen(Boolean(documentId));
    setCitationTarget(null);
    setMessages([]);
    setPendingQuote(null);
    setSidebarDrawerOpen(false);
    setError(null);
    setView('chat');
  };

  // 首页提问：先清空会话态，把一次性载荷放进交接槽，再切到全库对话。
  const handleHomeLaunchChat = (launch) => {
    pendingChatLaunch.current = {
      message: launch.message,
      documentId: null,
      provider: launch.provider ?? null,
    };
    setMessages([]);
    setActiveConversationId(null);
    setActiveDocumentId(null);
    setReaderDocumentId(null);
    setReaderOpen(false);
    setSidebarDrawerOpen(false);
    setPendingQuote(null);
    setCitationTarget(null);
    setError(null);
    setRouteNotice('');
    setView('chat');
    pushLocation(buildChatUrl({}));
  };

  const handleHomeOpenChat = (documentId) => {
    setActiveDocumentId(documentId);
    setActiveConversationId(null);
    setReaderDocumentId(documentId);
    setReaderOpen(true);
    setMessages([]);
    setSidebarDrawerOpen(false);
    setPendingQuote(null);
    setCitationTarget(null);
    setError(null);
    setRouteNotice('');
    setView('chat');
    pushLocation(buildChatUrl({ documentId }));
  };

  const handleHomeOpenSummary = (documentId) => {
    setActiveDocumentId(documentId);
    setError(null);
    setRouteNotice('');
    setView('summary');
    pushLocation(buildViewUrl('summary', { documentId }));
  };

  const handleHomeOpenQuiz = (documentId) => {
    setActiveDocumentId(documentId);
    setQuizAttemptId(null);
    setQuizFilter(null);
    setError(null);
    setRouteNotice('');
    setView('quiz');
    pushLocation(buildViewUrl('quiz', { documentId }));
  };

  const openConversation = useCallback(
    async (conversationId, { push = false } = {}) => {
      if (streaming || loadingConversation) return;
      setLoadingConversation(true);
      setError(null);
      try {
        const conversation = await getConversation(conversationId);
        applyConversation(conversation);
        if (push) {
          pushLocation(
            buildChatUrl({
              conversationId: conversation.id,
              documentId: conversation.document_id || null,
            })
          );
        }
      } catch (openError) {
        if (!getAccessToken()) return;
        if (openError && openError.response && openError.response.status === 404) {
          setActiveConversationId(null);
          setMessages([]);
          setError({ message: '该会话已不存在。' });
        } else {
          setError({ message: apiErrorMessage(openError) });
        }
      } finally {
        setLoadingConversation(false);
      }
    },
    [streaming, loadingConversation, applyConversation]
  );

  // Back/forward must reopen whatever the URL points at.
  useEffect(() => {
    if (!accessToken) return undefined;
    const handlePopState = () => {
      const route = parseRoute();
      if (!route.known) {
        replaceLocation(HOME_PATH);
        setView('home');
        setRouteNotice(UNKNOWN_PATH_NOTICE);
        setActiveConversationId(null);
        setMessages([]);
        return;
      }
      setRouteNotice('');
      setView(route.view);
      setActiveDocumentId(route.documentId);
      setQuizAttemptId(route.attemptId);
      setQuizFilter(route.filter);
      if (route.view !== 'chat') return;
      if (!route.conversationId) {
        setActiveConversationId(null);
        setMessages([]);
        return;
      }
      if (route.conversationId !== activeConversationId) openConversation(route.conversationId);
    };
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, [accessToken, activeConversationId, openConversation]);

  const navigate = useCallback(
    (nextView, options = {}) => {
      // Quiz has internal routes (/quiz/attempts/{id}?filter=); other views
      // only move between modules, so a same-view click there is a no-op.
      if (nextView === view && nextView !== 'quiz') return;
      // 文档总结的脏草稿必须拦在模块切换之前；其他视图没有这份状态。
      if (view === 'summary' && summaryDirty) {
        if (
          !window.confirm('当前总结草稿尚未保存，切换模块将丢失草稿，是否继续？')
        ) {
          return;
        }
        setSummaryDirty(false);
      }

      let url;
      if (nextView === 'quiz') {
        const nextAttemptId = options.attemptId ?? null;
        const nextFilter = options.filter ?? null;
        setQuizAttemptId(nextAttemptId);
        setQuizFilter(nextFilter);
        url =
          options.url ||
          buildViewUrl('quiz', {
            attemptId: nextAttemptId,
            filter: nextFilter,
            documentId: nextAttemptId ? null : activeDocumentId,
          });
      } else {
        url =
          options.url ||
          buildViewUrl(nextView, {
            documentId: activeDocumentId,
            conversationId: activeConversationId,
          });
      }

      setView(nextView);
      setError(null);
      setRouteNotice('');
      if (options.replace) replaceLocation(url);
      else pushLocation(url);
    },
    [view, activeDocumentId, activeConversationId, summaryDirty]
  );

  const handleSummaryDocumentChange = useCallback((documentId) => {
    setActiveDocumentId(documentId);
    replaceLocation(buildViewUrl('summary', { documentId }));
  }, []);

  const handleUpload = async (file) => {
    if (!file) return;
    const extension = `.${file.name.split('.').pop().toLowerCase()}`;
    if (!ALLOWED_EXTENSIONS.includes(extension)) {
      setError({ message: '请上传 PDF、Word 或 PPT 文件。' });
      return;
    }

    setUploading(true);
    setError(null);
    try {
      const created = await uploadDocument(file);
      await refreshDocuments();
      await refreshConversations();
      setActiveDocumentId(created.document_id);
      setActiveConversationId(null);
      setMessages([]);
      setIndexPollAttempts(0);
    } catch (uploadError) {
      if (getAccessToken()) {
        setError({
          message: apiErrorMessage(uploadError, {
            timeoutMessage: '上传超时——文件可能过大，请尝试更小的文件。',
          }),
        });
      }
    } finally {
      setUploading(false);
    }
  };

  // Uploads return 202 and index in the background, so watch the processing
  // rows until they settle instead of pretending the document is ready.
  const processingIds = documents
    .filter((document) => document.status === 'processing')
    .map((document) => document.id)
    .sort()
    .join(',');

  useEffect(() => {
    if (!processingIds) setIndexPollAttempts(0);
  }, [processingIds]);

  useEffect(() => {
    if (!accessToken || !processingIds || indexPollAttempts >= INDEX_POLL_MAX_ATTEMPTS) {
      return undefined;
    }
    let cancelled = false;
    const timer = setTimeout(async () => {
      try {
        // Reload every page the sidebar is showing: a reindexed document can sit
        // on any of them, and one page of rows per tick is what the default
        // single-page sidebar already cost.
        await refreshDocuments();
      } catch (pollError) {
        // A failed poll leaves the row as it is; the reindex button remains.
      }
      if (!cancelled) setIndexPollAttempts((attempts) => attempts + 1);
    }, INDEX_POLL_INTERVAL_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [accessToken, processingIds, indexPollAttempts, refreshDocuments]);

  const handleDeleteDocument = async (document) => {
    if (!window.confirm(`确定删除“${document.filename}”？此操作无法撤销。`)) return;
    setBusyDocumentId(document.id);
    setError(null);
    try {
      await deleteDocument(document.id);
      await refreshDocuments();
      await refreshConversations();
      if (activeDocumentId === document.id) {
        setActiveDocumentId(null);
        setActiveConversationId(null);
        setMessages([]);
      }
    } catch (deleteError) {
      if (getAccessToken()) setError({ message: apiErrorMessage(deleteError) });
    } finally {
      setBusyDocumentId(null);
    }
  };

  const handleReindexDocument = async (documentId) => {
    setBusyDocumentId(documentId);
    setError(null);
    setIndexPollAttempts(0);
    try {
      await reindexDocument(documentId);
      await refreshDocuments();
    } catch (reindexError) {
      if (getAccessToken()) setError({ message: apiErrorMessage(reindexError) });
    } finally {
      setBusyDocumentId(null);
    }
  };

  const handleRenameConversation = async (conversationId, title) => {
    try {
      await renameConversation(conversationId, title);
      await refreshConversations();
    } catch (renameError) {
      if (getAccessToken()) setError({ message: apiErrorMessage(renameError) });
    }
  };

  const handleDeleteConversation = async (conversation) => {
    if (!window.confirm(`确定删除“${conversation.title}”？此操作无法撤销。`)) return;
    setError(null);
    try {
      await deleteConversation(conversation.id);
      await refreshConversations();
      if (activeConversationId === conversation.id) {
        setActiveConversationId(null);
        setMessages([]);
      }
    } catch (deleteError) {
      if (getAccessToken()) setError({ message: apiErrorMessage(deleteError) });
    }
  };

  const loadMoreDocuments = async () => {
    if (documentPages >= MAX_LOADED_PAGES) return;
    const nextPages = documentPages + 1;
    setLoadingMore('documents');
    try {
      // Refetching pages 1..next keeps the list gap-free: offset appending
      // duplicates or skips rows whenever one is inserted at the top.
      applyDocuments(await loadDocumentPages(nextPages));
      setDocumentPages(nextPages);
    } catch (loadError) {
      if (getAccessToken()) setError({ message: apiErrorMessage(loadError) });
    } finally {
      setLoadingMore(null);
    }
  };

  const loadMoreConversations = async () => {
    if (conversationPages >= MAX_LOADED_PAGES) return;
    const nextPages = conversationPages + 1;
    setLoadingMore('conversations');
    try {
      applyConversations(
        await loadConversationPages(nextPages, { query: conversationQueryRef.current })
      );
      setConversationPages(nextPages);
    } catch (loadError) {
      if (getAccessToken()) setError({ message: apiErrorMessage(loadError) });
    } finally {
      setLoadingMore(null);
    }
  };

  const openReader = () => {
    const documentId = readerDocumentId || activeDocumentId;
    if (!documentId) return;
    setReaderDocumentId(documentId);
    setReaderOpen(true);
    setSidebarDrawerOpen(false);
  };

  const closeReader = () => {
    setReaderOpen(false);
    setSidebarDrawerOpen(false);
  };

  const handleCitationClick = useCallback(
    (source, index) => {
      const documentId = source.document_id || activeDocumentId || readerDocumentId;
      if (!documentId) return;
      // Expand only the reader's document scope; the thread stays on its own.
      setReaderDocumentId(documentId);
      setReaderOpen(true);
      setSidebarDrawerOpen(false);
      setCitationTarget({
        documentId,
        page: typeof source.page === 'number' ? source.page : null,
        snippet: source.text_snippet || '',
        chunkIndex: source.chunk_index === undefined ? null : source.chunk_index,
        filename: source.document_name || '',
        citationIndex: index,
        seq: Date.now(),
      });
    },
    [activeDocumentId, readerDocumentId]
  );

  const handleSend = () => {
    if (streaming) return;
    if (pendingQuote) {
      const typed = input.trim();
      const instruction = [pendingQuote.instruction, typed].filter(Boolean).join('\n\n');
      const question = buildQuoteMessage({ ...pendingQuote, instruction });
      setPendingQuote(null);
      setInput('');
      send(question);
      return;
    }
    send(input);
  };

  const handleAuthenticated = useCallback((nextSession) => {
    setAuthNotice('');
    const email = nextSession && nextSession.user ? nextSession.user.email : '';
    const target = consumeIntendedUrl(email);
    if (target && isSafeInternalUrl(target) && target !== currentLocation()) {
      replaceLocation(target);
    }

    const route = parseRoute();
    const nextView = route.known ? route.view : 'home';
    setView(nextView);
    setActiveDocumentId(route.documentId);
    setActiveConversationId(nextView === 'chat' ? route.conversationId : null);
    setQuizAttemptId(route.attemptId);
    setQuizFilter(route.filter);
    // 让首屏数据加载接手登录前暂存的深链。
    restoreTargetRef.current = {
      conversationId: route.conversationId,
      documentId: route.documentId,
    };

    if (route.known) {
      setRouteNotice('');
    } else {
      replaceLocation(HOME_PATH);
      setRouteNotice(UNKNOWN_PATH_NOTICE);
    }
  }, []);

  const handleSignOut = useCallback(() => {
    setSettingsOpen(false);
    signOut();
  }, []);

  if (!session) {
    return (
      <ErrorBoundary>
        <AuthPanel notice={authNotice} onAuthenticated={handleAuthenticated} />
      </ErrorBoundary>
    );
  }

  const busy = streaming || loadingConversation;
  const activeDocument = documents.find((document) => document.id === activeDocumentId);
  const activeDocumentIndexing = Boolean(
    activeDocument && activeDocument.status === 'processing'
  );

  // Resolve the reader's own document; a citation may point at a document that
  // is not the conversation's active one, and that must not change the thread.
  const readerDocument =
    documents.find((document) => document.id === readerDocumentId) ||
    (readerDocumentId && citationTarget && citationTarget.documentId === readerDocumentId
      ? {
          id: readerDocumentId,
          filename: citationTarget.filename || '文档',
          status: 'ready',
          file_type: '',
          page_count: 0,
        }
      : null);

  const readerReady = Boolean(readerDocument && readerDocument.status === 'ready');
  const quoteSelection = (instruction) => ({ text, page, document }) => {
    const filename =
      (document && document.filename) || (readerDocument && readerDocument.filename) || '未知文档';
    if (!streaming && readerReady) {
      // One click sends the standard quote message; no composer round-trip.
      send(buildQuoteMessage({ filename, page, text, instruction }));
      return;
    }
    // Streaming stays uninterrupted: park the quote above the composer.
    setPendingQuote({ text, page, filename, instruction });
  };

  const selectionActions = [
    { key: 'explain', label: '解释', onSelect: quoteSelection(QUOTE_INSTRUCTIONS.explain) },
    { key: 'summarize', label: '总结', onSelect: quoteSelection(QUOTE_INSTRUCTIONS.summarize) },
    { key: 'rewrite', label: '改写', onSelect: quoteSelection(QUOTE_INSTRUCTIONS.rewrite) },
    {
      key: 'ask',
      label: '引用追问',
      onSelect: ({ text, page, document }) => {
        const filename =
          (document && document.filename) ||
          (readerDocument && readerDocument.filename) ||
          '未知文档';
        setPendingQuote({ text, page, filename, instruction: '' });
      },
    },
  ];

  const sidebarNode = (
    <Sidebar
      embedded
      session={session}
      view={view}
      documents={documents}
      conversations={conversations}
      activeDocumentId={activeDocumentId}
      activeConversationId={activeConversationId}
      uploading={uploading}
      busyDocumentId={busyDocumentId}
      busy={busy}
      hasMoreDocuments={documents.length < documentTotal && documentPages < MAX_LOADED_PAGES}
      hasMoreConversations={
        conversations.length < conversationTotal && conversationPages < MAX_LOADED_PAGES
      }
      loadingMore={loadingMore}
      searchQuery={conversationQuery}
      onSearchChange={searchConversations}
      fileInputRef={uploadInputRef}
      onNavigate={navigate}
      onNewChat={() => {
        setSidebarDrawerOpen(false);
        startNewChat();
      }}
      onUpload={handleUpload}
      onSelectDocument={(documentId) => {
        setSidebarDrawerOpen(false);
        selectDocument(documentId);
      }}
      onDeleteDocument={handleDeleteDocument}
      onReindexDocument={handleReindexDocument}
      onLoadMoreDocuments={loadMoreDocuments}
      onSelectConversation={(conversationId) => {
        setSidebarDrawerOpen(false);
        openConversation(conversationId, { push: true });
      }}
      onRenameConversation={handleRenameConversation}
      onDeleteConversation={handleDeleteConversation}
      onLoadMoreConversations={loadMoreConversations}
      onSignOut={handleSignOut}
    />
  );

  const topbar = (
    <ChatTopbar
      readerOpen={readerOpen}
      canOpenReader={Boolean(readerDocumentId || activeDocumentId)}
      onOpenReader={openReader}
      onOpenHistory={() => setSidebarDrawerOpen(true)}
      onNewChat={() => {
        setSidebarDrawerOpen(false);
        startNewChat();
      }}
      documents={documents}
      activeDocumentId={activeDocumentId}
      onSelectDocument={selectDocument}
      modelCatalog={modelCatalog}
      selectedProvider={selectedProvider}
      onSelectProvider={setManualProvider}
      busy={busy}
    />
  );

  const threadBody = (
    <div className={`chat-thread${readerOpen ? ' is-split' : ''}`}>
      {error ? (
        <div className="banner banner-error" role="alert">
          <span>{error.message}</span>
          <button
            type="button"
            className="icon-button"
            aria-label="关闭错误提示"
            onClick={() => setError(null)}
          >
            ×
          </button>
        </div>
      ) : null}

      <MessageList
        messages={messages}
        onRetry={retry}
        onUploadClick={() => uploadInputRef.current && uploadInputRef.current.click()}
        onCitationClick={handleCitationClick}
        loading={loadingConversation}
        endRef={endRef}
      />

      <Composer
        value={input}
        onChange={setInput}
        onSend={handleSend}
        onCancel={cancel}
        streaming={streaming}
        disabled={loadingConversation || activeDocumentIndexing}
        pendingQuote={pendingQuote}
        onClearQuote={() => setPendingQuote(null)}
        placeholder={
          activeDocumentIndexing ? '正在索引该文档，请稍候…' : '输入消息，询问文档内容…'
        }
      />
    </div>
  );

  return (
    <ErrorBoundary>
      <WorkspaceShell
        view={view}
        session={session}
        onNavigate={navigate}
        onOpenSettings={() => setSettingsOpen(true)}
      >
        <div className="workspace-content">
          {routeNotice ? (
            <div className="workspace-notice" role="status">
              <span>{routeNotice}</span>
              <button
                type="button"
                className="icon-button"
                aria-label="关闭提示"
                onClick={() => setRouteNotice('')}
              >
                ×
              </button>
            </div>
          ) : null}

          {view === 'knowledge' ? (
            <KnowledgeView onDocumentsChanged={refreshDocuments} />
          ) : view === 'quiz' ? (
            <QuizView
              documents={documents}
              initialDocumentId={activeDocumentId}
              attemptId={quizAttemptId}
              initialFilter={quizFilter}
              preferredProvider={preferredProvider}
              onDocumentsChanged={refreshDocuments}
              onNavigate={navigate}
            />
          ) : view === 'home' ? (
            <HomeView
              onLaunchChat={handleHomeLaunchChat}
              onNavigate={navigate}
              onOpenChat={handleHomeOpenChat}
              onOpenSummary={handleHomeOpenSummary}
              onOpenQuiz={handleHomeOpenQuiz}
            />
          ) : view === 'summary' ? (
            <SummaryView
              initialDocumentId={activeDocumentId}
              preferredProvider={preferredProvider}
              onDocumentsChanged={refreshDocuments}
              onDirtyChange={setSummaryDirty}
              onDocumentChange={handleSummaryDocumentChange}
              onNavigate={navigate}
            />
          ) : (
            <div className={`chat-view${readerOpen ? ' is-reader-open' : ''}`}>
              {readerOpen ? (
                <div className="chat-split">
                  <div className="chat-reader-pane">
                    <DocumentReader
                      document={readerDocument}
                      citationTarget={citationTarget}
                      selectionActions={selectionActions}
                      onClose={closeReader}
                      onReindex={handleReindexDocument}
                    />
                  </div>
                  <div className="main-container chat-column">
                    {topbar}
                    {threadBody}
                  </div>
                </div>
              ) : (
                <>
                  {sidebarNode}
                  <div className="main-container chat-column">
                    {topbar}
                    {threadBody}
                  </div>
                </>
              )}

              {readerOpen && sidebarDrawerOpen ? (
                <div className="sidebar-drawer-layer">
                  <button
                    type="button"
                    className="sidebar-drawer-backdrop"
                    aria-label="关闭历史对话遮罩"
                    onClick={() => setSidebarDrawerOpen(false)}
                  />
                  <div
                    className="sidebar-drawer"
                    role="dialog"
                    aria-modal="true"
                    aria-label="历史对话"
                  >
                    <button
                      type="button"
                      className="sidebar-drawer-close"
                      aria-label="关闭历史对话"
                      onClick={() => setSidebarDrawerOpen(false)}
                    >
                      ×
                    </button>
                    {sidebarNode}
                  </div>
                </div>
              ) : null}
            </div>
          )}
        </div>
      </WorkspaceShell>

      <AccountSettingsModal
        open={settingsOpen}
        session={session}
        onClose={() => setSettingsOpen(false)}
        onSignOut={handleSignOut}
      />
    </ErrorBoundary>
  );
}

export default App;
