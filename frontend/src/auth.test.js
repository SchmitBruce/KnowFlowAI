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
