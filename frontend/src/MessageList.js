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

function SourceChips({ sources, onCitationClick }) {
  if (!sources || sources.length === 0) return null;
  return (
    <div className="message-sources">
      {sources.map((source, index) => {
        const key = `${source.document_id || 'legacy'}-${source.chunk_index ?? 'x'}-${index}`;
        const summary = (
          <>
            <span className="source-index">[{index + 1}]</span>
            <span className="source-name">{source.document_name || '未知文档'}</span>
            {typeof source.page === 'number' ? (
              <span className="source-page">第 {source.page} 页</span>
            ) : null}
          </>
        );

        if (onCitationClick) {
          return (
            <button
              type="button"
              className="source-chip source-chip-action"
              key={key}
              onClick={() => onCitationClick(source, index + 1)}
            >
              {summary}
            </button>
          );
        }

        return (
          <details className="source-chip" key={key}>
            <summary>{summary}</summary>
            {source.text_snippet ? <p className="source-snippet">{source.text_snippet}</p> : null}
          </details>
        );
      })}
    </div>
  );
}

function Welcome({ onUploadClick }) {
  return (
    <div className="welcome-screen">
      <div className="welcome-content">
        <h1>文档知识问答</h1>
        <p>上传文档后，就可以针对它的内容提问</p>
        <div className="suggestions">
          <button type="button" className="suggestion-card" onClick={onUploadClick}>
            <span aria-hidden="true">📄</span>
            <span>上传一份文档</span>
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
        <h1>正在加载会话…</h1>
        <div className="typing-indicator" aria-label="正在加载会话">
          <span />
          <span />
          <span />
        </div>
      </div>
    </div>
  );
}

function MessageList({ messages, onRetry, onUploadClick, onCitationClick, endRef, loading }) {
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
                    <Markdown sources={message.sources} onCitationClick={onCitationClick}>
                      {message.content}
                    </Markdown>
                  </div>
                ) : message.status === 'streaming' ? (
                  <div className="typing-indicator" aria-label="正在生成回答">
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
                      ? '已停止生成，部分回答已保存。'
                      : '尚未生成任何内容就停止了。'}
                  </p>
                ) : null}

                {message.status === 'error' ? (
                  <div className="message-error" role="alert">
                    <span>{message.error || '回答未能完成。'}</span>
                    {message.question ? (
                      <button
                        type="button"
                        className="inline-button"
                        onClick={() => onRetry(message.question)}
                      >
                        重试
                      </button>
                    ) : null}
                  </div>
                ) : null}

                {message.provider_model ? (
                  <span className="provider-badge" title={`由 ${message.provider_model} 生成`}>
                    {message.provider_model}
                  </span>
                ) : null}

                <SourceChips sources={message.sources} onCitationClick={onCitationClick} />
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
