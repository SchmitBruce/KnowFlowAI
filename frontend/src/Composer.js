import React, { useEffect, useRef } from 'react';

const QUOTE_EXCERPT_LIMIT = 80;

function PendingQuoteCard({ quote, onClear }) {
  const text = typeof quote.text === 'string' ? quote.text.trim() : '';
  const excerpt =
    text.length > QUOTE_EXCERPT_LIMIT ? `${text.slice(0, QUOTE_EXCERPT_LIMIT)}…` : text;

  return (
    <div className="quote-card" role="note" aria-label="待发送引用">
      <div className="quote-card-head">
        <span className="quote-card-source" title={quote.filename || undefined}>
          摘自《{quote.filename || '未知文档'}》
          {typeof quote.page === 'number' ? ` · 第 ${quote.page} 页` : ''}
        </span>
        <button
          type="button"
          className="quote-card-remove"
          aria-label="移除引用"
          title="移除引用"
          onClick={onClear}
        >
          ×
        </button>
      </div>
      {excerpt ? <p className="quote-card-text">{excerpt}</p> : null}
    </div>
  );
}

function Composer({
  value,
  onChange,
  onSend,
  onCancel,
  streaming,
  disabled,
  placeholder,
  pendingQuote,
  onClearQuote,
}) {
  const textareaRef = useRef(null);

  useEffect(() => {
    const element = textareaRef.current;
    if (!element) return;
    element.style.height = 'auto';
    element.style.height = `${element.scrollHeight}px`;
  }, [value]);

  const handleKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      onSend();
    }
  };

  return (
    <div className="input-wrapper">
      <div className="input-box">
        <div className="input-main">
          {pendingQuote ? <PendingQuoteCard quote={pendingQuote} onClear={onClearQuote} /> : null}
          <textarea
            ref={textareaRef}
            value={value}
            onChange={(event) => onChange(event.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={placeholder || '输入消息…'}
            aria-label="消息"
            rows="1"
            disabled={disabled}
          />
        </div>
        {streaming ? (
          <button
            type="button"
            className="send-button stop-button"
            onClick={onCancel}
            aria-label="停止生成"
            title="停止生成"
          >
            <span aria-hidden="true">■</span>
          </button>
        ) : (
          <button
            type="button"
            className="send-button"
            onClick={onSend}
            disabled={(!value.trim() && !pendingQuote) || disabled}
            aria-label="发送消息"
          >
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path
                d="M.5 1.163A1 1 0 011.97.28l12.868 6.837a1 1 0 010 1.766L1.969 15.72A1 1 0 01.5 14.836V10.33a1 1 0 01.816-.983L8.5 8 1.316 6.653A1 1 0 01.5 5.67V1.163z"
                fill="currentColor"
              />
            </svg>
          </button>
        )}
      </div>
      <p className="input-footer">AI 回答可能出错，请核对重要信息。</p>
    </div>
  );
}

export default Composer;
