import React, { useState } from 'react';
import { HOME_PATH, KNOWLEDGE_PATH, CHAT_ROOT_PATH, SUMMARY_PATH, QUIZ_PATH } from '../routing';

// 五大模块的线性图标；内联 SVG 避免为几个图标引入新依赖。
const MODULES = [
  { view: 'home', label: '首页', path: HOME_PATH, icon: 'home' },
  { view: 'knowledge', label: '知识库', path: KNOWLEDGE_PATH, icon: 'knowledge' },
  { view: 'chat', label: 'AI 对话', path: CHAT_ROOT_PATH, icon: 'chat' },
  { view: 'summary', label: '文档总结', path: SUMMARY_PATH, icon: 'summary' },
  { view: 'quiz', label: '学习测验', path: QUIZ_PATH, icon: 'quiz' },
];

function ModuleIcon({ name }) {
  const paths = {
    home: <path d="M3.5 10.5 12 3.5l8.5 7M5.5 9.5v9h5v-5h3v5h5v-9" />,
    knowledge: (
      <>
        <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15.5H6.5A2.5 2.5 0 0 0 4 21z" />
        <path d="M4 5.5v15M8 7h8M8 10.5h6" />
      </>
    ),
    chat: (
      <>
        <path d="M4 5.5h16v10H9l-5 4z" />
        <path d="M8 9.5h8M8 12h5" />
      </>
    ),
    summary: (
      <>
        <path d="M6 3h8l4 4v14H6z" />
        <path d="M14 3v4h4M9 11h6M9 14.5h6M9 18h4" />
      </>
    ),
    quiz: (
      <>
        <path d="M5 4.5h14v16H5z" />
        <path d="M9 9l2 2 4-4M9 15.5h6" />
      </>
    ),
  };
  return (
    <svg
      className="rail-icon"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {paths[name]}
    </svg>
  );
}

function WorkspaceShell({ view, session, onNavigate, onOpenSettings, children }) {
  const [collapsed, setCollapsed] = useState(false);
  const email = session && session.user ? session.user.email || '' : '';
  const initial = email.trim().charAt(0).toUpperCase() || '·';

  return (
    <div className="workspace-root">
      <div className={`workspace-shell${collapsed ? ' is-collapsed' : ''}`}>
        <aside className="workspace-rail">
          <div className="rail-head">
            <span className="rail-brand" title="KnowFlow AI">
              <span className="rail-brand-text">KnowFlow</span>
              <span className="rail-brand-mark" aria-hidden="true">
                KF
              </span>
            </span>
            <button
              type="button"
              className="rail-collapse"
              aria-label={collapsed ? '展开侧栏' : '收起侧栏'}
              title={collapsed ? '展开侧栏' : '收起侧栏'}
              onClick={() => setCollapsed((current) => !current)}
            >
              {collapsed ? '»' : '«'}
            </button>
          </div>

          <nav className="rail-nav" aria-label="模块导航">
            {MODULES.map((item) => {
              const active = view === item.view;
              return (
                <button
                  key={item.view}
                  type="button"
                  className={`rail-link${active ? ' is-active' : ''}`}
                  aria-current={active ? 'page' : undefined}
                  title={collapsed ? item.label : undefined}
                  onClick={() => onNavigate(item.view)}
                >
                  <ModuleIcon name={item.icon} />
                  <span className="rail-label">{item.label}</span>
                </button>
              );
            })}
          </nav>

          <div className="rail-foot">
            <button
              type="button"
              className="rail-account"
              aria-label="个人中心与设置"
              title="个人中心与设置"
              onClick={onOpenSettings}
            >
              <span className="rail-avatar" aria-hidden="true">
                {initial}
              </span>
              <span className="rail-account-text">
                <span className="rail-email">{email}</span>
                <span className="rail-settings">设置</span>
              </span>
            </button>
          </div>
        </aside>

        <main className="workspace-sheet">{children}</main>
      </div>
    </div>
  );
}

export default WorkspaceShell;
