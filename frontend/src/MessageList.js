import React from 'react';
import Markdown from './Markdown';

function AssistantAvatar() {
  return (
    <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
      <path d="M9 2a1 1 0 000 2h2a1 1 0 100-2H9z" fillRule="evenodd" />
      <path
        fillRule="evenodd"
        d="M4 5a2 2 0 012-2 3 3 0 003 3h2a3 3 0 003-3 2 2 0 012 2v11a2 2 0 01-2 2H6a2 2 0 01-2-2V5zm9.707 5.707a1 1 0 00-1.414-1.414L9 12.586l-1.293-1.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z"
        clipRule="evenodd"
      />
    </svg>
  );
}

function UserAvatar() {
  return (
    <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
      <path d="M10 10a3 3 0 100-6 3 3 0 000 6zm0 2c-2.67 0-8 1.34-8 4v2h16v-2c0-2.66-5.33-4-8-4z" />
    </svg>
  );
}

function SourceChips({ sources }) {
  if (!sources || sources.length === 0) return null;
  return (
    <div className="message-sources">
      {sources.map((source, index) => (
        <details
          className="source-chip"
          key={`${source.document_id || 'legacy'}-${source.chunk_index ?? 'x'}-${index}`}
        >
          <summary>
            <span className="source-index">[{index + 1}]</span>
            <span className="source-name">{source.document_name || 'Unknown document'}</span>
            {typeof source.page === 'number' ? (
              <span className="source-page">p. {source.page}</span>
            ) : null}
          </summary>
          {source.text_snippet ? <p className="source-snippet">{source.text_snippet}</p> : null}
        </details>
      ))}
    </div>
  );
}

function Welcome({ onUploadClick }) {
  return (
    <div className="welcome-screen">
      <div className="welcome-content">
        <h1>Document Chatbot</h1>
        <p>Upload a document and ask questions about it</p>
        <div className="suggestions">
          <button type="button" className="suggestion-card" onClick={onUploadClick}>
            <span aria-hidden="true">📄</span>
            <span>Upload a document</span>
          </button>
        </div>
      </div>
    </div>
  );
}

/**
 * Shown while a conversation is being fetched.
 *
 * Without it, opening a thread from the sidebar or a deep link rendered the
 * upload prompt first, because the message list is empty until the request
 * resolves (KF-018).
 */
function LoadingConversation() {
  return (
    <div className="welcome-screen">
      <div className="welcome-content" role="status">
        <h1>Loading conversation…</h1>
        <div className="typing-indicator" aria-label="Loading the conversation">
          <span />
          <span />
          <span />
        </div>
      </div>
    </div>
  );
}

function MessageList({ messages, onRetry, onUploadClick, endRef, loading }) {
  if (messages.length === 0) {
    return loading ? <LoadingConversation /> : <Welcome onUploadClick={onUploadClick} />;
  }

  return (
    <div className="messages-container">
      {messages.map((message) => (
        <div key={message.key} className={`message-wrapper ${message.role}`}>
          <div className="message-avatar">
            {message.role === 'user' ? <UserAvatar /> : <AssistantAvatar />}
          </div>
          <div className="message-bubble">
            {message.role === 'user' ? (
              <div className="message-text">{message.content}</div>
            ) : (
              <>
                {message.content ? (
                  <div aria-live={message.status === 'streaming' ? 'polite' : undefined}>
                    <Markdown>{message.content}</Markdown>
                  </div>
                ) : message.status === 'streaming' ? (
                  <div className="typing-indicator" aria-label="Generating an answer">
                    <span />
                    <span />
                    <span />
                  </div>
                ) : null}

                {message.status === 'streaming' && message.content ? (
                  <span className="stream-cursor" aria-hidden="true" />
                ) : null}

                {message.status === 'cancelled' ? (
                  <p className="message-note">
                    {message.content
                      ? 'Generation stopped. The partial answer was saved.'
                      : 'Generation stopped before any text arrived.'}
                  </p>
                ) : null}

                {message.status === 'error' ? (
                  <div className="message-error" role="alert">
                    <span>{message.error || 'The answer could not be completed.'}</span>
                    {message.question ? (
                      <button
                        type="button"
                        className="inline-button"
                        onClick={() => onRetry(message.question)}
                      >
                        Retry
                      </button>
                    ) : null}
                  </div>
                ) : null}

                <SourceChips sources={message.sources} />
              </>
            )}
          </div>
        </div>
      ))}
      <div ref={endRef} />
    </div>
  );
}

export default MessageList;
