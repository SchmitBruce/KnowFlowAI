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
});

afterEach(() => {
  window.localStorage.clear();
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

  it('shows the workspace and the signed-in account when a session exists', () => {
    window.localStorage.setItem('knowflow.access_token', 'token-123');
    window.localStorage.setItem(
      'knowflow.user',
      JSON.stringify({ id: 'user-1', email: 'ada@example.com', role: 'member' })
    );

    const markup = renderApp();

    expect(markup).toContain('ada@example.com');
    expect(markup).toContain('上传 PDF / Word / PPT');
    expect(markup).toContain('新建对话');
    expect(markup).toContain('文档');
    expect(markup).toContain('会话');
    expect(markup).toContain('退出登录');
    expect(markup).not.toContain('auth-email');
  });
});
