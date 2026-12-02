import React, { useEffect, useRef, useState } from 'react';
import { STATUS_LABELS } from './labels';

const SEARCH_DEBOUNCE_MS = 250;

/**
 * Split conversations into local-calendar day buckets.
 *
 * `now` is injectable so the boundary logic can be tested without faking
 * timers. Missing or unparsable `updated_at` falls into the "earlier" bucket.
 */
export function groupConversationsByDay(conversations, now = new Date()) {
  const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const yesterdayStart = new Date(
    now.getFullYear(),
    now.getMonth(),
    now.getDate() - 1
  ).getTime();
  const groups = [
    { key: 'today', label: '今天', items: [] },
    { key: 'yesterday', label: '昨天', items: [] },
    { key: 'earlier', label: '更早', items: [] },
  ];

  conversations.forEach((conversation) => {
    const time = conversation.updated_at ? new Date(conversation.updated_at).getTime() : NaN;
    if (Number.isFinite(time) && time >= todayStart) {
      groups[0].items.push(conversation);
    } else if (Number.isFinite(time) && time >= yesterdayStart) {
      groups[1].items.push(conversation);
    } else {
      groups[2].items.push(conversation);
    }
  });

  return groups;
}

function NavSection({ view, onNavigate, busy }) {
  const items = [
    { key: 'chat', label: '对话问答' },
    { key: 'knowledge', label: '知识库' },
    { key: 'quiz', label: '智能出题' },
  ];
  return (
    <nav className="sidebar-nav" aria-label="页面导航">
      {items.map((item) => (
        <button
          key={item.key}
          type="button"
          className={`nav-link${view === item.key ? ' is-active' : ''}`}
          aria-current={view === item.key ? 'page' : undefined}
          disabled={busy && view !== item.key}
          onClick={() => onNavigate(item.key)}
        >
          {item.label}
        </button>
      ))}
    </nav>
  );
}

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
          aria-label={`重新索引 ${document.filename}`}
          title="重新索引"
          disabled={busy}
          onClick={() => onReindex(document.id)}
        >
          ↻
        </button>
        <button
          type="button"
          className="icon-button danger"
          aria-label={`删除 ${document.filename}`}
          title="删除"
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
          aria-label={`重命名 ${conversation.title}`}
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
          <button type="button" className="icon-button" aria-label="保存标题" onClick={onCommitRename}>
            ✓
          </button>
          <button type="button" className="icon-button" aria-label="取消重命名" onClick={onCancelRename}>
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
        <span className="row-text">
          <span className="row-title" title={conversation.title}>
            {conversation.title}
          </span>
          {conversation.matched_snippet ? (
            <span className="row-snippet" title={conversation.matched_snippet}>
              {conversation.matched_snippet}
            </span>
          ) : null}
        </span>
        {conversation.message_count > 0 ? (
          <span className="row-meta">{conversation.message_count}</span>
        ) : null}
      </button>
      <span className="row-actions">
        <button
          type="button"
          className="icon-button"
          aria-label={`重命名 ${conversation.title}`}
          title="重命名"
          onClick={() => onStartRename(conversation)}
        >
          ✎
        </button>
        <button
          type="button"
          className="icon-button danger"
          aria-label={`删除 ${conversation.title}`}
          title="删除"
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
      {loading ? '加载中…' : label}
    </button>
  );
}

function Sidebar({
  session,
  view,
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
  searchQuery = '',
  onSearchChange,
  onNavigate,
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
  embedded = false,
}) {
  const [renamingId, setRenamingId] = useState(null);
  const [draft, setDraft] = useState('');
  const [searchDraft, setSearchDraft] = useState(searchQuery);
  const searchTimer = useRef(null);

  useEffect(() => {
    // Keep the field in sync when the parent clears or seeds the query.
    setSearchDraft(searchQuery);
  }, [searchQuery]);

  useEffect(
    () => () => {
      if (searchTimer.current) clearTimeout(searchTimer.current);
    },
    []
  );

  const handleSearchChange = (event) => {
    const next = event.target.value;
    setSearchDraft(next);
    if (searchTimer.current) clearTimeout(searchTimer.current);
    searchTimer.current = setTimeout(() => onSearchChange(next), SEARCH_DEBOUNCE_MS);
  };

  const conversationGroups = groupConversationsByDay(conversations);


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
    <aside className={`sidebar${embedded ? ' is-embedded' : ''}`}>
      <div className="sidebar-header">
        {embedded ? null : (
          <>
            <div className="brand">
              <span className="brand-name">知识问答助手</span>
            </div>
            <NavSection view={view} onNavigate={onNavigate} busy={busy} />
          </>
        )}
        <button type="button" className="new-chat-btn" onClick={onNewChat} disabled={busy}>
          <span aria-hidden="true">+</span> 新建对话
        </button>
      </div>

      <div className="sidebar-scroll">
        <section className="sidebar-section" aria-labelledby="documents-heading">
          <h2 id="documents-heading" className="sidebar-heading">
            文档
          </h2>
          <input
            type="file"
            ref={fileInputRef}
            accept=".pdf,.docx,.pptx"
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
            {uploading ? '上传中…' : '上传 PDF / Word / PPT'}
          </button>
          {documents.length === 0 ? (
            <p className="sidebar-empty">暂无文档。</p>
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
                  label="加载更多文档"
                  loading={loadingMore === 'documents'}
                  onClick={onLoadMoreDocuments}
                />
              ) : null}
            </>
          )}
        </section>

        <section className="sidebar-section" aria-labelledby="conversations-heading">
          <h2 id="conversations-heading" className="sidebar-heading">
            会话
          </h2>
          {onSearchChange ? (
            <input
              type="search"
              className="sidebar-search"
              value={searchDraft}
              placeholder="搜索会话…"
              aria-label="搜索会话"
              onChange={handleSearchChange}
            />
          ) : null}
          {conversations.length === 0 ? (
            <p className="sidebar-empty">暂无会话。</p>
          ) : (
            <>
              {conversationGroups.map((group) =>
                group.items.length === 0 ? null : (
                  <div className="conversation-group" key={group.key}>
                    <h3 className="conversation-group-heading">{group.label}</h3>
                    <ul className="sidebar-list">
                      {group.items.map((conversation) => (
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
                  </div>
                )
              )}
              {hasMoreConversations ? (
                <LoadMoreButton
                  label="加载更多会话"
                  loading={loadingMore === 'conversations'}
                  onClick={onLoadMoreConversations}
                />
              ) : null}
            </>
          )}
        </section>
      </div>

      {embedded ? null : (
        <div className="sidebar-footer">
          <span className="user-email" title={session.user.email}>
            {session.user.email}
          </span>
          <button type="button" className="sign-out-btn" onClick={onSignOut}>
            退出登录
          </button>
        </div>
      )}
    </aside>
  );
}

export default Sidebar;
