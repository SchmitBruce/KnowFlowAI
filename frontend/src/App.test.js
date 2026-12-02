import React from 'react';

// The app decides between the auth screen and the workspace during render, so a
// static render is enough to prove the two branches are wired together.
// App and the renderer are re-required together so both share one React copy.
function renderApp() {
  jest.resetModules();
  // eslint-disable-next-line global-require
  const ReactDOMServer = require('react-dom/server');
  // eslint-disable-next-line global-require
  const App = require('./App').default;
  return ReactDOMServer.renderToStaticMarkup(<App />);
}

beforeEach(() => {
  window.localStorage.clear();
  window.history.replaceState({}, '', '/');
});

afterEach(() => {
  window.localStorage.clear();
  window.history.replaceState({}, '', '/');
  jest.resetModules();
});

describe('App authentication gate', () => {
  it('shows the sign-in form when there is no stored session', () => {
    const markup = renderApp();

    expect(markup).toContain('登录');
    expect(markup).toContain('auth-email');
    expect(markup).toContain('auth-password');
    expect(markup).not.toContain('上传 PDF / Word / PPT');
  });

  it('shows the workspace home and the signed-in account when a session exists', () => {
    window.localStorage.setItem('knowflow.access_token', 'token-123');
    window.localStorage.setItem(
      'knowflow.user',
      JSON.stringify({ id: 'user-1', email: 'ada@example.com', role: 'member' })
    );

    const markup = renderApp();

    expect(markup).toContain('工作空间首页');
    expect(markup).toContain('首页');
    expect(markup).toContain('知识库');
    expect(markup).toContain('AI 对话');
    expect(markup).toContain('文档总结');
    expect(markup).toContain('学习测验');
    expect(markup).toContain('ada@example.com');
    expect(markup).toContain('个人中心与设置');
    expect(markup).not.toContain('上传 PDF / Word / PPT');
    expect(markup).not.toContain('auth-email');
  });
});
