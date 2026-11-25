import React, { useEffect, useRef } from 'react';

function Composer({ value, onChange, onSend, onCancel, streaming, disabled, placeholder }) {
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
        <textarea
          ref={textareaRef}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={placeholder || 'Message Document Chatbot...'}
          aria-label="Message"
          rows="1"
          disabled={disabled}
        />
        {streaming ? (
          <button
            type="button"
            className="send-button stop-button"
            onClick={onCancel}
            aria-label="Stop generating"
            title="Stop generating"
          >
            <span aria-hidden="true">■</span>
          </button>
        ) : (
          <button
            type="button"
            className="send-button"
            onClick={onSend}
            disabled={!value.trim() || disabled}
            aria-label="Send message"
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
      <p className="input-footer">Document Chatbot can make mistakes. Check important info.</p>
    </div>
  );
}

export default Composer;
