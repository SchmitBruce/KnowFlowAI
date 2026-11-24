import React, { useEffect, useRef, useState } from 'react';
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

const ALLOWED_EXTENSIONS = ['.pdf', '.docx'];

function App() {
  const [session, setSession] = useState(loadSession);
  const [authNotice, setAuthNotice] = useState('');
  const [documents, setDocuments] = useState([]);
  const [conversations, setConversations] = useState([]);
  const [activeDocumentId, setActiveDocumentId] = useState(null);
  const [activeConversationId, setActiveConversationId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [streaming, setStreaming] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [busyDocumentId, setBusyDocumentId] = useState(null);
  const [loadingConversation, setLoadingConversation] = useState(false);
  const [error, setError] = useState(null);

  const abortRef = useRef(null);
  const endRef = useRef(null);
  const uploadInputRef = useRef(null);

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
          listDocuments(),
          listConversations(),
        ]);
        if (cancelled) return;
        setDocuments(documentPage.documents || []);
        setConversations(conversationPage.conversations || []);
      } catch (loadError) {
        if (!cancelled && getAccessToken()) {
          setError({ message: apiErrorMessage(loadError) });
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [session]);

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

  const refreshDocuments = async () => {
    const page = await listDocuments();
    setDocuments(page.documents || []);
  };

  const refreshConversations = async () => {
    const page = await listConversations();
    setConversations(page.conversations || []);
  };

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
    try {
      await reindexDocument(documentId);
      await refreshDocuments();
    } catch (reindexError) {
      if (getAccessToken()) setError({ message: apiErrorMessage(reindexError) });
    } finally {
      setBusyDocumentId(null);
    }
  };

  const selectConversation = async (conversationId) => {
    if (streaming || loadingConversation) return;
    setLoadingConversation(true);
    setError(null);
    try {
      const conversation = await getConversation(conversationId);
      setActiveConversationId(conversation.id);
      setActiveDocumentId(conversation.document_id || null);
      setMessages(
        (conversation.messages || []).map((message) => ({
          key: message.id,
          role: message.role,
          content: message.content,
          sources: message.sources || [],
          status: 'done',
        }))
      );
    } catch (loadError) {
      if (getAccessToken()) setError({ message: apiErrorMessage(loadError) });
    } finally {
      setLoadingConversation(false);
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

  if (!session) {
    return <AuthPanel notice={authNotice} onAuthenticated={() => setAuthNotice('')} />;
  }

  const busy = streaming || loadingConversation;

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
        fileInputRef={uploadInputRef}
        onNewChat={startNewChat}
        onUpload={handleUpload}
        onSelectDocument={selectDocument}
        onDeleteDocument={handleDeleteDocument}
        onReindexDocument={handleReindexDocument}
        onSelectConversation={selectConversation}
        onRenameConversation={handleRenameConversation}
        onDeleteConversation={handleDeleteConversation}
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
          disabled={loadingConversation}
        />
      </div>
    </div>
  );
}

export default App;
