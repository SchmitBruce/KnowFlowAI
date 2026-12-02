import React, { useCallback, useEffect, useRef, useState } from 'react';
import './App.css';
import AuthPanel from './AuthPanel';
import Composer from './Composer';
import KnowledgeView from './KnowledgeView';
import MessageList from './MessageList';
import QuizView from './QuizView';
import Sidebar from './Sidebar';
import AccountSettingsModal from './components/AccountSettingsModal';
import WorkspaceShell from './components/WorkspaceShell';
import { ErrorBoundary } from './components/WorkspaceStates';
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

// T1 只落地壳体与路由；首页枢纽（T7）和文档总结（T5）先用干净的过渡面板占位。
function HomePlaceholder({ onNavigate }) {
  return (
    <div className="page-container module-page">
      <section className="module-placeholder" aria-labelledby="home-preview-heading">
        <p className="placeholder-kicker">工作空间首页</p>
        <h1 id="home-preview-heading">向你的知识库提问，从这里开始</h1>
        <p>
          首页枢纽将汇总文档健康度、最近文档与错题巩固（T7）。现在可以先进入知识库
          上传文档，或直接开始 AI 对话。
        </p>
        <div className="placeholder-actions">
          <button type="button" className="primary-button" onClick={() => onNavigate('knowledge')}>
            前往知识库
          </button>
          <button type="button" className="ghost-button" onClick={() => onNavigate('chat')}>
            开始 AI 对话
          </button>
        </div>
      </section>
    </div>
  );
}

function SummaryPlaceholder({ onNavigate }) {
  return (
    <div className="page-container module-page">
      <section className="module-placeholder" aria-labelledby="summary-preview-heading">
        <p className="placeholder-kicker">文档总结</p>
        <h1 id="summary-preview-heading">全文总结与核心洞察</h1>
        <p>
          文档总结工作台（T5）将提供分段流式生成、核心洞察编辑与 Markdown 导出。
          当前请先在知识库准备一份已就绪的文档。
        </p>
        <div className="placeholder-actions">
          <button type="button" className="primary-button" onClick={() => onNavigate('knowledge')}>
            前往知识库
          </button>
        </div>
      </section>
    </div>
  );
}

function toMessage(message) {
  return {
    key: message.id,
    role: message.role,
    content: message.content,
    sources: message.sources || [],
    status: 'done',
  };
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

  const abortRef = useRef(null);
  const endRef = useRef(null);
  const uploadInputRef = useRef(null);
  // Read once: after the first load the URL follows state, not the other way.
  const restoreTargetRef = useRef(readLocation());
  // Mirror of the page counters, read by in-flight refreshes to detect that the
  // sidebar grew while they were waiting on the API.
  const documentPagesRef = useRef(1);
  const conversationPagesRef = useRef(1);

  useEffect(() => {
    documentPagesRef.current = documentPages;
  }, [documentPages]);

  useEffect(() => {
    conversationPagesRef.current = conversationPages;
  }, [conversationPages]);

  const applyDocuments = useCallback((page) => {
    setDocuments(page.documents || []);
    setDocumentTotal(page.total || 0);
  }, []);

  const applyConversations = useCallback((page) => {
    setConversations(page.conversations || []);
    setConversationTotal(page.total || 0);
  }, []);

  const applyConversation = useCallback((conversation) => {
    setActiveConversationId(conversation.id);
    setActiveDocumentId(conversation.document_id || null);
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
        setError(null);
        setSettingsOpen(false);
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
    const page = await loadConversationPages(requestedPages);
    if (requestedPages === conversationPagesRef.current) applyConversations(page);
  }, [applyConversations]);

  const send = async (rawText) => {
    const question = rawText.trim();
    if (!question || streaming) return;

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
        conversationId: activeConversationId,
        documentId: activeDocumentId,
        signal: controller.signal,
        onEvent: (event, data) => {
          if (!data) return;
          if (event === 'start') {
            setActiveConversationId(data.conversation_id);
          } else if (event === 'sources') {
            patchMessage(assistantKey, { sources: data.sources || [] });
          } else if (event === 'token') {
            appendToken(assistantKey, data.text || '');
          } else           if (event === 'error') {
            patchMessage(assistantKey, {
              status: 'error',
              error: data.message || '回答生成失败。',
            });
          } else if (event === 'close') {
            const complete = data.finish_reason === 'complete';
            patchMessage(assistantKey, {
              status: complete ? 'done' : 'error',
              error: complete ? undefined : '回答未能完成。',
              messageId: data.message_id,
            });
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
    setView('chat');
    pushLocation(buildChatUrl({ documentId: activeDocumentId }));
  };

  const selectDocument = (documentId) => {
    if (streaming) return;
    // A conversation cannot switch documents (409), so picking a document
    // starts a fresh thread instead of reusing the previous one (KF-011).
    setActiveDocumentId(documentId);
    setActiveConversationId(null);
    setMessages([]);
    setError(null);
    setView('chat');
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
    (nextView) => {
      if (nextView === view) return;
      setView(nextView);
      setError(null);
      setRouteNotice('');
      pushLocation(
        buildViewUrl(nextView, {
          documentId: activeDocumentId,
          conversationId: activeConversationId,
        })
      );
    },
    [view, activeDocumentId, activeConversationId]
  );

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
      applyConversations(await loadConversationPages(nextPages));
      setConversationPages(nextPages);
    } catch (loadError) {
      if (getAccessToken()) setError({ message: apiErrorMessage(loadError) });
    } finally {
      setLoadingMore(null);
    }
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
            <QuizView />
          ) : view === 'home' ? (
            <HomePlaceholder onNavigate={navigate} />
          ) : view === 'summary' ? (
            <SummaryPlaceholder onNavigate={navigate} />
          ) : (
            <div className="chat-view">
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
                hasMoreDocuments={
                  documents.length < documentTotal && documentPages < MAX_LOADED_PAGES
                }
                hasMoreConversations={
                  conversations.length < conversationTotal &&
                  conversationPages < MAX_LOADED_PAGES
                }
                loadingMore={loadingMore}
                fileInputRef={uploadInputRef}
                onNavigate={navigate}
                onNewChat={startNewChat}
                onUpload={handleUpload}
                onSelectDocument={selectDocument}
                onDeleteDocument={handleDeleteDocument}
                onReindexDocument={handleReindexDocument}
                onLoadMoreDocuments={loadMoreDocuments}
                onSelectConversation={(conversationId) =>
                  openConversation(conversationId, { push: true })
                }
                onRenameConversation={handleRenameConversation}
                onDeleteConversation={handleDeleteConversation}
                onLoadMoreConversations={loadMoreConversations}
                onSignOut={handleSignOut}
              />

              <div className="main-container">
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
                  onUploadClick={() =>
                    uploadInputRef.current && uploadInputRef.current.click()
                  }
                  loading={loadingConversation}
                  endRef={endRef}
                />

                <Composer
                  value={input}
                  onChange={setInput}
                  onSend={() => send(input)}
                  onCancel={cancel}
                  streaming={streaming}
                  disabled={loadingConversation || activeDocumentIndexing}
                  placeholder={
                    activeDocumentIndexing
                      ? '正在索引该文档，请稍候…'
                      : '输入消息，询问文档内容…'
                  }
                />
              </div>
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
