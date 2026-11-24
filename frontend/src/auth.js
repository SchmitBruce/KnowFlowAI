import axios from 'axios';
import { apiUrl } from './config';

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

export function signOut() {
  clearSession('signed-out');
}

function serverDetail(error) {
  const detail = error && error.response ? error.response.data : null;
  if (detail && typeof detail.detail === 'string') return detail.detail;
  return '';
}

export function authErrorMessage(error) {
  if (error && error.code === 'ECONNABORTED') {
    return 'The request timed out. Please try again.';
  }

  const status = error && error.response ? error.response.status : null;
  switch (status) {
    case 401:
      return 'Incorrect email or password.';
    case 409:
      return 'That email is already registered. Sign in instead.';
    case 422:
      return serverDetail(error) || 'Check the email format and use a password of at least 12 characters.';
    case 429:
      return 'Too many attempts. Wait a minute before trying again.';
    case 503:
      return 'Authentication is not configured on the server. Contact the administrator.';
    default:
      if (error && error.response) {
        return serverDetail(error) || `Server error: ${status}`;
      }
      if (error && error.request) {
        return 'Cannot connect to the API. Check that the backend is running and that the API address is configured.';
      }
      return (error && error.message) || 'Unexpected error.';
  }
}

export function apiErrorMessage(error, options = {}) {
  const timeoutMessage = options.timeoutMessage || 'The request timed out. Please try again.';

  if (error && error.code === 'ECONNABORTED') {
    return timeoutMessage;
  }

  const status = error && error.response ? error.response.status : null;
  switch (status) {
    case 401:
      return 'Your session expired. Sign in again.';
    case 403:
      return 'You do not have access to this resource.';
    case 404:
      return serverDetail(error) || 'The resource was not found.';
    case 409:
      return serverDetail(error) || 'That action conflicts with the current state.';
    case 413:
      return 'The file is too large for the server limit.';
    case 415:
      return serverDetail(error) || 'That file type is not supported.';
    case 422:
      return serverDetail(error) || 'The request was rejected as invalid.';
    case 429:
      return 'Too many requests. Wait a minute before trying again.';
    case 503:
      return serverDetail(error) || 'The service is temporarily unavailable.';
    default:
      if (error && error.response) {
        return serverDetail(error) || `Server error: ${status}`;
      }
      if (error && error.request) {
        return 'Cannot connect to the API. Check that the backend is running and that the API address is configured.';
      }
      return (error && error.message) || 'Unexpected error.';
  }
}
