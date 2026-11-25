import React, { useState } from 'react';

const STATUS_LABELS = {
  ready: 'Ready',
  processing: 'Indexing',
  failed: 'Failed',
};

function DocumentRow({
  document,
  active,
  busy,
  onSelect,
  onDelete,
  onReindex,
}) {
  return (
    <li className={`sidebar-row${active ? ' is-active' : ''}`}>
      <button
        type="button"
        className="row-main"
        onClick={() => onSelect(document.id)}
        aria-current={active ? 'true' : undefined}
      >
        <span className={`status-dot status-${document.status}`} aria-hidden="true" />
        <span className="row-text">
          <span className="row-title" title={document.filename}>
            {document.filename}
          </span>
          {document.status === 'failed' && document.error_message ? (
            <span className="row-subtitle" title={document.error_message}>
              {document.error_message}
            </span>
          ) : null}
        </span>
        <span className="row-meta" title={document.error_message || undefined}>
          {STATUS_LABELS[document.status] || document.status}
        </span>
      </button>
      <span className="row-actions">
        <button
          type="button"
          className="icon-button"
          aria-label={`Reindex ${document.filename}`}
          title="Reindex"
          disabled={busy}
          onClick={() => onReindex(document.id)}
        >
          ↻
        </button>
        <button
          type="button"
          className="icon-button danger"
          aria-label={`Delete ${document.filename}`}
          title="Delete"
          disabled={busy}
          onClick={() => onDelete(document)}
        >
          ×
        </button>
      </span>
    </li>
  );
}

function ConversationRow({
  conversation,
  active,
  renaming,
  draft,
  onDraftChange,
  onStartRename,
  onCommitRename,
  onCancelRename,
  onSelect,
  onDelete,
}) {
  if (renaming) {
    return (
      <li className="sidebar-row is-renaming">
        <input
          className="rename-input"
          value={draft}
          aria-label={`Rename ${conversation.title}`}
          onChange={(event) => onDraftChange(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter') {
              event.preventDefault();
              onCommitRename();
            } else if (event.key === 'Escape') {
              event.preventDefault();
              onCancelRename();
            }
          }}
          autoFocus
        />
        <span className="row-actions">
          <button type="button" className="icon-button" aria-label="Save title" onClick={onCommitRename}>
            ✓
          </button>
          <button type="button" className="icon-button" aria-label="Cancel rename" onClick={onCancelRename}>
            ×
          </button>
        </span>
      </li>
    );
  }

  return (
    <li className={`sidebar-row${active ? ' is-active' : ''}`}>
      <button
        type="button"
        className="row-main"
        onClick={() => onSelect(conversation.id)}
        aria-current={active ? 'true' : undefined}
      >
        <span className="row-title" title={conversation.title}>
          {conversation.title}
        </span>
        {conversation.message_count > 0 ? (
          <span className="row-meta">{conversation.message_count}</span>
        ) : null}
      </button>
      <span className="row-actions">
        <button
          type="button"
          className="icon-button"
          aria-label={`Rename ${conversation.title}`}
          title="Rename"
          onClick={() => onStartRename(conversation)}
        >
          ✎
        </button>
        <button
          type="button"
          className="icon-button danger"
          aria-label={`Delete ${conversation.title}`}
          title="Delete"
          onClick={() => onDelete(conversation)}
        >
          ×
        </button>
      </span>
    </li>
  );
}

function LoadMoreButton({ label, loading, onClick }) {
  return (
    <button type="button" className="load-more-btn" onClick={onClick} disabled={loading}>
      {loading ? 'Loading…' : label}
    </button>
  );
}

function Sidebar({
  session,
  documents,
  conversations,
  activeDocumentId,
  activeConversationId,
  uploading,
  busyDocumentId,
  busy,
  hasMoreDocuments,
  hasMoreConversations,
  loadingMore,
  onNewChat,
  onUpload,
  onSelectDocument,
  onDeleteDocument,
  onReindexDocument,
  onLoadMoreDocuments,
  onSelectConversation,
  onRenameConversation,
  onDeleteConversation,
  onLoadMoreConversations,
  onSignOut,
  fileInputRef,
}) {
  const [renamingId, setRenamingId] = useState(null);
  const [draft, setDraft] = useState('');

  const startRename = (conversation) => {
    setRenamingId(conversation.id);
    setDraft(conversation.title);
  };

  const commitRename = () => {
    if (!renamingId) return;
    const title = draft.trim();
    if (!title) return;
    onRenameConversation(renamingId, title);
    setRenamingId(null);
    setDraft('');
  };

  return (
    <aside className="sidebar">
      <div className="sidebar-header">
        <button type="button" className="new-chat-btn" onClick={onNewChat} disabled={busy}>
          <span aria-hidden="true">+</span> New Chat
        </button>
      </div>

      <div className="sidebar-scroll">
        <section className="sidebar-section" aria-labelledby="documents-heading">
          <h2 id="documents-heading" className="sidebar-heading">
            Documents
          </h2>
          <input
            type="file"
            ref={fileInputRef}
            accept=".pdf,.docx"
            className="visually-hidden"
            id="file-upload"
            onChange={(event) => {
              const file = event.target.files && event.target.files[0];
              onUpload(file);
              event.target.value = '';
            }}
          />
          <button
            type="button"
            className="upload-btn-sidebar"
            onClick={() => fileInputRef.current && fileInputRef.current.click()}
            disabled={uploading || busy}
          >
            {uploading ? 'Uploading…' : 'Upload PDF or DOCX'}
          </button>
          {documents.length === 0 ? (
            <p className="sidebar-empty">No documents yet.</p>
          ) : (
            <>
              <ul className="sidebar-list">
                {documents.map((document) => (
                  <DocumentRow
                    key={document.id}
                    document={document}
                    active={document.id === activeDocumentId}
                    busy={busyDocumentId === document.id || busy}
                    onSelect={onSelectDocument}
                    onDelete={onDeleteDocument}
                    onReindex={onReindexDocument}
                  />
                ))}
              </ul>
              {hasMoreDocuments ? (
                <LoadMoreButton
                  label="Load more documents"
                  loading={loadingMore === 'documents'}
                  onClick={onLoadMoreDocuments}
                />
              ) : null}
            </>
          )}
        </section>

        <section className="sidebar-section" aria-labelledby="conversations-heading">
          <h2 id="conversations-heading" className="sidebar-heading">
            Conversations
          </h2>
          {conversations.length === 0 ? (
            <p className="sidebar-empty">No conversations yet.</p>
          ) : (
            <>
              <ul className="sidebar-list">
                {conversations.map((conversation) => (
                  <ConversationRow
                    key={conversation.id}
                    conversation={conversation}
                    active={conversation.id === activeConversationId}
                    renaming={conversation.id === renamingId}
                    draft={draft}
                    onDraftChange={setDraft}
                    onStartRename={startRename}
                    onCommitRename={commitRename}
                    onCancelRename={() => {
                      setRenamingId(null);
                      setDraft('');
                    }}
                    onSelect={onSelectConversation}
                    onDelete={onDeleteConversation}
                  />
                ))}
              </ul>
              {hasMoreConversations ? (
                <LoadMoreButton
                  label="Load more conversations"
                  loading={loadingMore === 'conversations'}
                  onClick={onLoadMoreConversations}
                />
              ) : null}
            </>
          )}
        </section>
      </div>

      <div className="sidebar-footer">
        <span className="user-email" title={session.user.email}>
          {session.user.email}
        </span>
        <button type="button" className="sign-out-btn" onClick={onSignOut}>
          Sign out
        </button>
      </div>
    </aside>
  );
}

export default Sidebar;
