const TOKEN_KEY = 'knowflow.access_token';
const USER_KEY = 'knowflow.user';

function freshAuth() {
  jest.resetModules();
  // eslint-disable-next-line global-require
  return require('./auth');
}

function tokenResponse() {
  return {
    access_token: 'token-123',
    token_type: 'bearer',
    expires_in: 3600,
    user: {
      id: 'user-1',
      email: 'ada@example.com',
      role: 'member',
      created_at: '2026-11-24T00:00:00Z',
    },
  };
}

function httpError(status, data = {}) {
  const error = new Error(`Request failed with status code ${status}`);
  error.response = { status, data, headers: {}, config: {} };
  return error;
}

function readHeader(config, name) {
  if (config.headers && typeof config.headers.get === 'function') {
    return config.headers.get(name);
  }
  return config.headers ? config.headers[name] : undefined;
}

beforeEach(() => {
  window.localStorage.clear();
});

afterEach(() => {
  jest.resetModules();
  window.localStorage.clear();
});

describe('session storage', () => {
  it('starts signed out when storage is empty', () => {
    const auth = freshAuth();

    expect(auth.loadSession()).toBeNull();
    expect(auth.getAccessToken()).toBeNull();
  });

  it('persists the session so a reload keeps the user signed in', () => {
    const auth = freshAuth();
    auth.saveSession(tokenResponse());

    expect(window.localStorage.getItem(TOKEN_KEY)).toBe('token-123');
    expect(JSON.parse(window.localStorage.getItem(USER_KEY)).email).toBe('ada@example.com');

    // A reload creates a brand-new module instance that must read from storage.
    const reloaded = freshAuth();
    expect(reloaded.loadSession()).toMatchObject({
      accessToken: 'token-123',
      user: { email: 'ada@example.com' },
    });
  });

  it('ignores a token whose stored user payload is corrupted', () => {
    window.localStorage.setItem(TOKEN_KEY, 'token-123');
    window.localStorage.setItem(USER_KEY, '{not-json');

    expect(freshAuth().loadSession()).toBeNull();
  });

  it('clears both keys and notifies listeners on sign out', () => {
    const auth = freshAuth();
    const seen = [];
    const unsubscribe = auth.subscribeSession((session, reason) => {
      seen.push({ session, reason });
    });

    auth.saveSession(tokenResponse());
    auth.signOut();
    unsubscribe();
    auth.signOut();

    expect(seen.map((event) => event.reason)).toEqual(['authenticated', 'signed-out']);
    expect(seen[1].session).toBeNull();
    expect(window.localStorage.getItem(TOKEN_KEY)).toBeNull();
    expect(window.localStorage.getItem(USER_KEY)).toBeNull();
  });
});

describe('request authentication', () => {
  it('builds a bearer header only when a token exists', () => {
    const auth = freshAuth();

    expect(auth.buildAuthHeader(null)).toEqual({});
    expect(auth.buildAuthHeader('abc')).toEqual({ Authorization: 'Bearer abc' });
  });

  it('attaches the token to outgoing requests', async () => {
    const auth = freshAuth();
    auth.saveSession(tokenResponse());
    let captured = null;
    auth.api.defaults.adapter = async (config) => {
      captured = config;
      return { data: {}, status: 200, statusText: 'OK', headers: {}, config };
    };

    await auth.api.get('/api/documents');

    expect(readHeader(captured, 'Authorization')).toBe('Bearer token-123');
  });

  it('does not attach a header before sign in', async () => {
    const auth = freshAuth();
    let captured = null;
    auth.api.defaults.adapter = async (config) => {
      captured = config;
      return { data: {}, status: 200, statusText: 'OK', headers: {}, config };
    };

    await auth.api.get('/api/documents');

    expect(readHeader(captured, 'Authorization')).toBeUndefined();
  });

  it('drops an expired session when a request returns 401', async () => {
    const auth = freshAuth();
    auth.saveSession(tokenResponse());
    auth.api.defaults.adapter = async () => {
      throw httpError(401, { detail: 'Not authenticated.' });
    };

    await expect(auth.api.get('/api/documents')).rejects.toBeTruthy();

    expect(auth.getAccessToken()).toBeNull();
    expect(window.localStorage.getItem(TOKEN_KEY)).toBeNull();
  });

  it('keeps a 401 from the login endpoint as a credential error', async () => {
    const auth = freshAuth();
    const seen = [];
    auth.subscribeSession((session, reason) => seen.push(reason));
    auth.api.defaults.adapter = async () => {
      throw httpError(401, { detail: 'Invalid email or password.' });
    };

    await expect(auth.api.post('/api/auth/login', {})).rejects.toBeTruthy();

    expect(seen).toEqual([]);
    expect(auth.loadSession()).toBeNull();
  });
});

describe('account settings', () => {
  function okAdapter(data, capture) {
    return async (config) => {
      if (capture) capture(config);
      return { data, status: 200, statusText: 'OK', headers: {}, config };
    };
  }

  it('refreshes the cached user and storage', () => {
    const auth = freshAuth();
    auth.saveSession(tokenResponse());
    const seen = [];
    auth.subscribeSession((session, reason) => seen.push(reason));

    auth.updateSessionUser({
      ...tokenResponse().user,
      preferred_llm_provider: 'deepseek',
    });

    expect(auth.loadSession().user.preferred_llm_provider).toBe('deepseek');
    expect(auth.getAccessToken()).toBe('token-123');
    expect(JSON.parse(window.localStorage.getItem(USER_KEY)).preferred_llm_provider).toBe(
      'deepseek'
    );
    expect(seen).toContain('user-updated');
  });

  it('does nothing when no session is signed in', () => {
    const auth = freshAuth();

    expect(auth.updateSessionUser({ ...tokenResponse().user })).toBeNull();
    expect(window.localStorage.getItem(USER_KEY)).toBeNull();
  });

  it('fetches the current user from /api/auth/me', async () => {
    const auth = freshAuth();
    auth.saveSession(tokenResponse());
    let captured = null;
    auth.api.defaults.adapter = okAdapter(
      { ...tokenResponse().user, preferred_llm_provider: 'gemini' },
      (config) => {
        captured = config;
      }
    );

    const user = await auth.fetchCurrentUser();

    expect(captured.method).toBe('get');
    expect(captured.url).toBe('/api/auth/me');
    expect(readHeader(captured, 'Authorization')).toBe('Bearer token-123');
    expect(user.preferred_llm_provider).toBe('gemini');
    expect(auth.loadSession().user.preferred_llm_provider).toBe('gemini');
  });

  it('does not call /api/auth/me while signed out', async () => {
    const auth = freshAuth();
    let called = false;
    auth.api.defaults.adapter = okAdapter({}, () => {
      called = true;
    });

    expect(await auth.fetchCurrentUser()).toBeNull();
    expect(called).toBe(false);
  });

  it('persists the default model preference', async () => {
    const auth = freshAuth();
    auth.saveSession(tokenResponse());
    let captured = null;
    auth.api.defaults.adapter = okAdapter(
      { ...tokenResponse().user, preferred_llm_provider: 'openai' },
      (config) => {
        captured = config;
      }
    );

    const user = await auth.updatePreferences('openai');

    expect(captured.method).toBe('patch');
    expect(captured.url).toBe('/api/auth/preferences');
    expect(JSON.parse(captured.data)).toEqual({ preferred_llm_provider: 'openai' });
    expect(user.preferred_llm_provider).toBe('openai');
    expect(auth.loadSession().user.preferred_llm_provider).toBe('openai');
  });

  it('can clear the default model preference', async () => {
    const auth = freshAuth();
    auth.saveSession(tokenResponse());
    let captured = null;
    auth.api.defaults.adapter = okAdapter(
      { ...tokenResponse().user, preferred_llm_provider: null },
      (config) => {
        captured = config;
      }
    );

    await auth.updatePreferences(null);

    expect(JSON.parse(captured.data)).toEqual({ preferred_llm_provider: null });
    expect(auth.loadSession().user.preferred_llm_provider).toBeNull();
  });

  it('rotates the password and keeps the operator signed in', async () => {
    const auth = freshAuth();
    auth.saveSession(tokenResponse());
    let captured = null;
    auth.api.defaults.adapter = okAdapter(
      { ...tokenResponse(), access_token: 'token-456' },
      (config) => {
        captured = config;
      }
    );

    const session = await auth.changePassword('old-password-123', 'new-password-456');

    expect(captured.method).toBe('post');
    expect(captured.url).toBe('/api/auth/password');
    expect(JSON.parse(captured.data)).toEqual({
      current_password: 'old-password-123',
      new_password: 'new-password-456',
    });
    expect(session.accessToken).toBe('token-456');
    expect(auth.getAccessToken()).toBe('token-456');
    expect(window.localStorage.getItem(TOKEN_KEY)).toBe('token-456');
  });
});

describe('return-to-url', () => {
  it('returns the pending URL for the first sign-in and consumes it', () => {
    const auth = freshAuth();
    auth.rememberIntendedUrl('/quiz/attempts/att-1?filter=mistakes');

    expect(auth.consumeIntendedUrl('ada@example.com')).toBe(
      '/quiz/attempts/att-1?filter=mistakes'
    );
    expect(auth.consumeIntendedUrl('ada@example.com')).toBe('/');
  });

  it('returns the pending URL for the same account on a later sign-in', () => {
    const auth = freshAuth();
    auth.consumeIntendedUrl('ada@example.com');
    auth.rememberIntendedUrl('/knowledge?doc=doc-1');

    expect(auth.consumeIntendedUrl('ADA@example.com')).toBe('/knowledge?doc=doc-1');
  });

  it('falls back to the home path when another account signs in', () => {
    const auth = freshAuth();
    auth.consumeIntendedUrl('ada@example.com');
    auth.rememberIntendedUrl('/chat/conv-1');

    expect(auth.consumeIntendedUrl('bob@example.com')).toBe('/');
  });

  it('ignores an unsafe remembered URL', () => {
    const auth = freshAuth();
    auth.rememberIntendedUrl('/summary?doc=doc-1');
    auth.rememberIntendedUrl('https://evil.example/chat');
    auth.rememberIntendedUrl('//evil.example/chat');
    auth.rememberIntendedUrl('/\\evil.example/chat');

    expect(auth.consumeIntendedUrl('ada@example.com')).toBe('/summary?doc=doc-1');
  });

  it('starts from the home path when nothing was remembered', () => {
    const auth = freshAuth();

    expect(auth.consumeIntendedUrl('ada@example.com')).toBe('/');
  });

  it('resetIntendedUrl forgets both the URL and the last account', () => {
    const auth = freshAuth();
    auth.consumeIntendedUrl('ada@example.com');
    auth.rememberIntendedUrl('/chat/conv-1');
    auth.resetIntendedUrl();

    expect(auth.consumeIntendedUrl('ada@example.com')).toBe('/');
  });
});

describe('error messages', () => {
  it('explains sign-in failures by status', () => {
    const auth = freshAuth();

    expect(auth.authErrorMessage(httpError(401))).toBe('邮箱或密码不正确。');
    expect(auth.authErrorMessage(httpError(409))).toContain('已注册');
    expect(auth.authErrorMessage(httpError(429))).toContain('尝试次数过多');
    expect(auth.authErrorMessage(httpError(503))).toContain('未配置登录服务');
    expect(auth.authErrorMessage(httpError(422, { detail: '邮箱格式不正确。' }))).toBe(
      '邮箱格式不正确。'
    );
  });

  it('reports a network failure without a response', () => {
    const auth = freshAuth();
    const error = new Error('Network Error');
    error.request = {};

    expect(auth.authErrorMessage(error)).toContain('无法连接到服务端');
    expect(auth.apiErrorMessage(error)).toContain('无法连接到服务端');
  });

  it('separates an expired session from bad credentials', () => {
    const auth = freshAuth();

    expect(auth.apiErrorMessage(httpError(401))).toContain('登录状态已过期');
    expect(auth.apiErrorMessage(httpError(415, { detail: '暂不支持该文件类型。' }))).toBe(
      '暂不支持该文件类型。'
    );
    expect(
      auth.apiErrorMessage({ code: 'ECONNABORTED' }, { timeoutMessage: '上传超时。' })
    ).toBe('上传超时。');
  });
});
