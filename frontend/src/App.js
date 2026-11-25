import React, { useCallback, useEffect, useRef, useState } from 'react';
import './App.css';
import AuthPanel from './AuthPanel';
import Composer from './Composer';
import MessageList from './MessageList';
import Sidebar from './Sidebar';
import { apiErrorMessage, getAccessToken, loadSession, signOut, subscribeSession } from './auth';
import { streamAnswer } from './chatStream';
import {
  deleteConversation,
  deleteDocument,
  getConversation,
  listConversations,
  listDocuments,
  reindexDocument,
  renameConversation,
  uploadDocument,
} from './data';
import { buildChatUrl, pushLocation, readLocation, replaceLocation } from './routing';

const ALLOWED_EXTENSIONS = ['.pdf', '.docx'];
const DOCUMENT_PAGE_SIZE = 20;
const CONVERSATION_PAGE_SIZE = 30;
// Indexing is asynchronous (ADR-005). Poll only while a document is processing,
// and give up after ~3 minutes so a stuck row cannot hammer the API forever.
const INDEX_POLL_INTERVAL_MS = 1500;
const INDEX_POLL_MAX_ATTEMPTS = 120;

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
  const [session, setSession] = useState(loadSession);
  const [authNotice, setAuthNotice] = useState('');
  const [documents, setDocuments] = useState([]);
  const [documentTotal, setDocumentTotal] = useState(0);
  const [conversations, setConversations] = useState([]);
  const [conversationTotal, setConversationTotal] = useState(0);
  // The URL is the source of truth for the open thread, so a refresh, a
  // bookmark or a shared link restores the same conversation (KF-018).
  const [activeDocumentId, setActiveDocumentId] = useState(
    () => readLocation().documentId
  );
  const [activeConversationId, setActiveConversationId] = useState(
    () => readLocation().conversationId
  );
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
  const documentsRef = useRef(documents);
  const conversationsRef = useRef(conversations);
  // Read once: after the first load the URL follows state, not the other way.
  const restoreTargetRef = useRef(readLocation());

  useEffect(() => {
    documentsRef.current = documents;
  }, [documents]);

  useEffect(() => {
    conversationsRef.current = conversations;
  }, [conversations]);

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
        setActiveConversationId(null);
        setActiveDocumentId(null);
        setError(null);
        replaceLocation('/');
        setAuthNotice(reason === 'expired' ? 'Your session expired. Sign in again.' : '');
      }),
    []
  );

  useEffect(() => {
    if (!session) return undefined;
    let cancelled = false;

    (async () => {
      try {
        const [documentPage, conversationPage] = await Promise.all([
          listDocuments({ pageSize: DOCUMENT_PAGE_SIZE }),
          listConversations({ limit: CONVERSATION_PAGE_SIZE }),
        ]);
        if (cancelled) return;
        applyDocuments(documentPage);
        applyConversations(conversationPage);

        const target = restoreTargetRef.current;
        restoreTargetRef.current = null;
        if (!target.conversationId) return;
        try {
          const conversation = await getConversation(target.conversationId);
          if (!cancelled) applyConversation(conversation);
        } catch (openError) {
          if (cancelled) return;
          if (openError && openError.response && openError.response.status === 404) {
            setActiveConversationId(null);
            setMessages([]);
            setError({ message: 'That conversation is no longer available.' });
            replaceLocation(buildChatUrl({ documentId: target.documentId }));
          } else if (getAccessToken()) {
            setError({ message: apiErrorMessage(openError) });
          }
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
  }, [session, applyDocuments, applyConversations, applyConversation]);

  // Keep the address bar in step with the open thread. `replaceState` keeps the
  // history readable: only explicit navigation (opening a conversation or New
  // Chat) adds an entry.
  useEffect(() => {
    if (!session) return;
    replaceLocation(
      buildChatUrl({ conversationId: activeConversationId, documentId: activeDocumentId })
    );
  }, [session, activeConversationId, activeDocumentId]);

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

  const documentPageSize = useCallback(
    () => Math.min(100, Math.max(DOCUMENT_PAGE_SIZE, documentsRef.current.length)),
    []
  );

  const refreshDocuments = useCallback(async () => {
    applyDocuments(await listDocuments({ pageSize: documentPageSize() }));
  }, [applyDocuments, documentPageSize]);

  const refreshConversations = useCallback(async () => {
    applyConversations(
      await listConversations({
        limit: Math.max(CONVERSATION_PAGE_SIZE, conversationsRef.current.length),
      })
    );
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
          } else if (event === 'error') {
            patchMessage(assistantKey, {
              status: 'error',
              error: data.message || 'The answer could not be generated.',
            });
          } else if (event === 'close') {
            const complete = data.finish_reason === 'complete';
            patchMessage(assistantKey, {
              status: complete ? 'done' : 'error',
              error: complete ? undefined : 'The answer could not be completed.',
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
          setError({ message: 'That conversation is no longer available.' });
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
    if (!session) return undefined;
    const handlePopState = () => {
      const { conversationId, documentId } = readLocation();
      setActiveDocumentId(documentId);
      if (!conversationId) {
        setActiveConversationId(null);
        setMessages([]);
        return;
      }
      if (conversationId !== activeConversationId) openConversation(conversationId);
    };
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, [session, activeConversationId, openConversation]);

  const handleUpload = async (file) => {
    if (!file) return;
    const extension = `.${file.name.split('.').pop().toLowerCase()}`;
    if (!ALLOWED_EXTENSIONS.includes(extension)) {
      setError({ message: 'Please upload a PDF or DOCX file.' });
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
            timeoutMessage: 'Upload timeout - file might be too large. Please try a smaller file.',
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
    if (!session || !processingIds || indexPollAttempts >= INDEX_POLL_MAX_ATTEMPTS) {
      return undefined;
    }
    let cancelled = false;
    const timer = setTimeout(async () => {
      try {
        const page = await listDocuments({ pageSize: documentPageSize() });
        if (!cancelled) applyDocuments(page);
      } catch (pollError) {
        // A failed poll leaves the row as it is; the reindex button remains.
      }
      if (!cancelled) setIndexPollAttempts((attempts) => attempts + 1);
    }, INDEX_POLL_INTERVAL_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [session, processingIds, indexPollAttempts, applyDocuments, documentPageSize]);

  const handleDeleteDocument = async (document) => {
    if (!window.confirm(`Delete "${document.filename}"? This cannot be undone.`)) return;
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
    if (!window.confirm(`Delete "${conversation.title}"? This cannot be undone.`)) return;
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
    setLoadingMore('documents');
    try {
      const page = await listDocuments({
        page: Math.floor(documentsRef.current.length / DOCUMENT_PAGE_SIZE) + 1,
        pageSize: DOCUMENT_PAGE_SIZE,
      });
      setDocuments((previous) => {
        const seen = new Set(previous.map((document) => document.id));
        return [...previous, ...(page.documents || []).filter((item) => !seen.has(item.id))];
      });
      setDocumentTotal(page.total || 0);
    } catch (loadError) {
      if (getAccessToken()) setError({ message: apiErrorMessage(loadError) });
    } finally {
      setLoadingMore(null);
    }
  };

  const loadMoreConversations = async () => {
    setLoadingMore('conversations');
    try {
      const page = await listConversations({
        limit: CONVERSATION_PAGE_SIZE,
        offset: conversationsRef.current.length,
      });
      setConversations((previous) => {
        const seen = new Set(previous.map((conversation) => conversation.id));
        return [
          ...previous,
          ...(page.conversations || []).filter((item) => !seen.has(item.id)),
        ];
      });
      setConversationTotal(page.total || 0);
    } catch (loadError) {
      if (getAccessToken()) setError({ message: apiErrorMessage(loadError) });
    } finally {
      setLoadingMore(null);
    }
  };

  if (!session) {
    return <AuthPanel notice={authNotice} onAuthenticated={() => setAuthNotice('')} />;
  }

  const busy = streaming || loadingConversation;
  const activeDocument = documents.find((document) => document.id === activeDocumentId);
  const activeDocumentIndexing = Boolean(
    activeDocument && activeDocument.status === 'processing'
  );

  return (
    <div className="app">
      <Sidebar
        session={session}
        documents={documents}
        conversations={conversations}
        activeDocumentId={activeDocumentId}
        activeConversationId={activeConversationId}
        uploading={uploading}
        busyDocumentId={busyDocumentId}
        busy={busy}
        hasMoreDocuments={documents.length < documentTotal}
        hasMoreConversations={conversations.length < conversationTotal}
        loadingMore={loadingMore}
        fileInputRef={uploadInputRef}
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
        onSignOut={signOut}
      />

      <div className="main-container">
        {error ? (
          <div className="banner banner-error" role="alert">
            <span>{error.message}</span>
            <button
              type="button"
              className="icon-button"
              aria-label="Dismiss error"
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
              ? 'Indexing this document…'
              : 'Message Document Chatbot...'
          }
        />
      </div>
    </div>
  );
}

export default App;
