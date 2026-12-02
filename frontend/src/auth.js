import axios from 'axios';
import { apiUrl } from './config';
import { isSafeInternalUrl } from './routing';

const TOKEN_KEY = 'knowflow.access_token';
const USER_KEY = 'knowflow.user';

// The session is mirrored in localStorage so a refresh keeps the user signed in.
// The trade-off (XSS can read the token) is documented in docs/important_decisions.md.
let session = null;
let hydrated = false;
const listeners = new Set();

function readStorage(key) {
  try {
    return window.localStorage.getItem(key);
  } catch (error) {
    // Storage can be unavailable (private mode, disabled cookies). The tab keeps
    // working with the in-memory session and simply forgets it after a reload.
    return null;
  }
}

function writeStorage(key, value) {
  try {
    if (value === null) {
      window.localStorage.removeItem(key);
    } else {
      window.localStorage.setItem(key, value);
    }
  } catch (error) {
    // See readStorage: a failed write must not break sign-in.
  }
}

function parseUser(raw) {
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw);
    if (parsed && typeof parsed.email === 'string' && typeof parsed.id === 'string') {
      return parsed;
    }
    return null;
  } catch (error) {
    return null;
  }
}

function notify(reason) {
  listeners.forEach((listener) => {
    listener(session, reason);
  });
}

export function subscribeSession(listener) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function loadSession() {
  if (!hydrated) {
    hydrated = true;
    const token = readStorage(TOKEN_KEY);
    const user = parseUser(readStorage(USER_KEY));
    session = token && user ? { accessToken: token, user } : null;
  }
  return session;
}

export function saveSession(tokenResponse) {
  session = {
    accessToken: tokenResponse.access_token,
    user: tokenResponse.user,
  };
  hydrated = true;
  writeStorage(TOKEN_KEY, session.accessToken);
  writeStorage(USER_KEY, JSON.stringify(session.user));
  notify('authenticated');
  return session;
}

/** Replace the cached user after /me or a preference update, keeping the token. */
export function updateSessionUser(user) {
  const current = loadSession();
  if (!current || !user) return current;
  session = { ...current, user };
  writeStorage(USER_KEY, JSON.stringify(session.user));
  notify('user-updated');
  return session;
}

export function clearSession(reason = 'signed-out') {
  session = null;
  hydrated = true;
  writeStorage(TOKEN_KEY, null);
  writeStorage(USER_KEY, null);
  notify(reason);
}

export function getAccessToken() {
  const current = loadSession();
  return current ? current.accessToken : null;
}

export function buildAuthHeader(token) {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export const api = axios.create();

api.interceptors.request.use((config) => {
  const token = getAccessToken();
  if (token) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    // A 401 while holding a token means the token expired or was revoked; a 401
    // on /api/auth/login happens with no token, so it stays a credential error.
    if (error.response && error.response.status === 401 && getAccessToken()) {
      clearSession('expired');
    }
    return Promise.reject(error);
  }
);

export async function login(email, password) {
  const response = await api.post(apiUrl('/api/auth/login'), { email, password });
  return saveSession(response.data);
}

export async function register(email, password) {
  const response = await api.post(apiUrl('/api/auth/register'), { email, password });
  return saveSession(response.data);
}

/** Refresh the local user (including token_version state and preferences). */
export async function fetchCurrentUser() {
  if (!getAccessToken()) return null;
  const response = await api.get(apiUrl('/api/auth/me'));
  updateSessionUser(response.data);
  return response.data;
}

export async function updatePreferences(preferredLlmProvider) {
  const response = await api.patch(apiUrl('/api/auth/preferences'), {
    preferred_llm_provider: preferredLlmProvider || null,
  });
  updateSessionUser(response.data);
  return response.data;
}

/**
 * Rotate the password and overwrite the local session with the fresh token.
 *
 * The backend invalidates every older token via token_version; keeping the new
 * TokenResponse means the current operator does not have to sign in again.
 */
export async function changePassword(currentPassword, newPassword) {
  const response = await api.post(apiUrl('/api/auth/password'), {
    current_password: currentPassword,
    new_password: newPassword,
  });
  return saveSession(response.data);
}

export function signOut() {
  clearSession('signed-out');
}

// Return-to-URL：只保存在内存里，刷新页面即失效；不写入 localStorage。
let intendedUrl = null;
let intendedEmail = null;

export function rememberIntendedUrl(url) {
  if (isSafeInternalUrl(url)) intendedUrl = url;
}

/**
 * Consume the pending URL for the account that just signed in.
 *
 * 首次登录或同一邮箱返回暂存路径；换成另一个邮箱则落回首页，避免把上一个
 * 账号的深链错误地交给新账号。
 */
export function consumeIntendedUrl(email) {
  const normalizedEmail =
    typeof email === 'string' ? email.trim().toLowerCase() : '';
  const sameAccount = intendedEmail === null || intendedEmail === normalizedEmail;
  const target = intendedUrl;
  intendedUrl = null;
  intendedEmail = normalizedEmail || null;
  return sameAccount && target ? target : '/';
}

export function resetIntendedUrl() {
  intendedUrl = null;
  intendedEmail = null;
}

function serverDetail(error) {
  const detail = error && error.response ? error.response.data : null;
  if (detail && typeof detail.detail === 'string') return detail.detail;
  return '';
}

/**
 * Copy for a failed login or registration.
 *
 * A 401 here means "wrong credentials", not "your session expired", so the few
 * auth-specific cases override the generic mapping; everything else (network
 * errors, timeouts, 5xx) is identical and comes from `apiErrorMessage`.
 */
const AUTH_MESSAGES = {
  401: '邮箱或密码不正确。',
  409: '该邮箱已注册，请直接登录。',
  422: '请检查邮箱格式，密码至少需要 12 个字符。',
  429: '尝试次数过多，请一分钟后再试。',
  503: '服务端未配置登录服务，请联系管理员。',
};

export function apiErrorMessage(error, options = {}) {
  const timeoutMessage = options.timeoutMessage || '请求超时，请稍后重试。';

  if (error && error.code === 'ECONNABORTED') {
    return timeoutMessage;
  }

  const status = error && error.response ? error.response.status : null;
  switch (status) {
    case 401:
      return '登录状态已过期，请重新登录。';
    case 403:
      return '你没有访问该资源的权限。';
    case 404:
      return serverDetail(error) || '请求的资源不存在。';
    case 409:
      return serverDetail(error) || '当前状态不允许该操作。';
    case 413:
      return '文件超过服务端大小限制。';
    case 415:
      return serverDetail(error) || '暂不支持该文件类型。';
    case 422:
      return serverDetail(error) || '请求内容无效，已被拒绝。';
    case 429:
      return '请求过于频繁，请一分钟后再试。';
    case 503:
      return serverDetail(error) || '服务暂时不可用，请稍后重试。';
    default:
      if (error && error.response) {
        return serverDetail(error) || `服务端错误：${status}`;
      }
      if (error && error.request) {
        return '无法连接到服务端，请确认后端已启动且 API 地址配置正确。';
      }
      return (error && error.message) || '发生未知错误。';
  }
}

export function authErrorMessage(error) {
  const status = error && error.response ? error.response.status : null;
  if (status === 422) {
    // The validator names the offending field; prefer that wording.
    return serverDetail(error) || AUTH_MESSAGES[422];
  }
  return AUTH_MESSAGES[status] || apiErrorMessage(error);
}
