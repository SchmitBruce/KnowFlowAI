// 全站原生 History 路由表（不引入 react-router-dom）。
// URL 是当前工作空间位置的唯一真源：刷新、书签和分享链接都从这里恢复视图。

export const HOME_PATH = '/';
export const KNOWLEDGE_PATH = '/knowledge';
export const CHAT_PATH = '/chat/';
export const CHAT_ROOT_PATH = '/chat';
export const SUMMARY_PATH = '/summary';
export const QUIZ_PATH = '/quiz';
export const QUIZ_ATTEMPTS_PATH = '/quiz/attempts/';

function safeDecode(value) {
  try {
    return decodeURIComponent(value);
  } catch (error) {
    return value;
  }
}

// 统一去掉查询串与尾部斜杠，避免 `/knowledge/` 和 `/knowledge` 被当成两个视图。
function normalizePathname(pathname) {
  if (typeof pathname !== 'string' || !pathname) return HOME_PATH;
  const withoutQuery = pathname.split(/[?#]/)[0];
  if (!withoutQuery) return HOME_PATH;
  if (withoutQuery === HOME_PATH) return HOME_PATH;
  return withoutQuery.replace(/\/+$/, '') || HOME_PATH;
}

export function viewFromPath(pathname) {
  const path = normalizePathname(pathname);
  if (path === HOME_PATH) return 'home';
  if (path === KNOWLEDGE_PATH) return 'knowledge';
  if (path === CHAT_ROOT_PATH || path.startsWith(`${CHAT_ROOT_PATH}/`)) return 'chat';
  if (path === SUMMARY_PATH) return 'summary';
  if (path === QUIZ_PATH || path.startsWith(`${QUIZ_PATH}/`)) return 'quiz';
  return 'unknown';
}

export function conversationIdFromPath(pathname) {
  if (typeof pathname !== 'string' || !pathname.startsWith(CHAT_PATH)) return null;
  const rest = pathname.slice(CHAT_PATH.length).split('/')[0];
  return rest ? safeDecode(rest) : null;
}

export function attemptIdFromPath(pathname) {
  const path = normalizePathname(pathname);
  const prefix = normalizePathname(QUIZ_ATTEMPTS_PATH);
  if (!path.startsWith(`${prefix}/`)) return null;
  const rest = path.slice(prefix.length + 1).split('/')[0];
  return rest ? safeDecode(rest) : null;
}

export function documentIdFromSearch(search) {
  if (typeof search !== 'string' || !search) return null;
  const value = new URLSearchParams(search).get('doc');
  return value || null;
}

function buildQuery(params) {
  const query = Object.entries(params)
    .filter(([, value]) => value !== undefined && value !== null && value !== '')
    .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`)
    .join('&');
  return query ? `?${query}` : '';
}

export function parseRoute(location = window.location) {
  const pathname =
    location && typeof location.pathname === 'string' ? location.pathname : HOME_PATH;
  const search = location && typeof location.search === 'string' ? location.search : '';
  const params = new URLSearchParams(search);
  const view = viewFromPath(pathname);
  return {
    view,
    conversationId: conversationIdFromPath(pathname),
    documentId: documentIdFromSearch(search),
    attemptId: attemptIdFromPath(pathname),
    filter: params.get('filter') || null,
    known: view !== 'unknown',
  };
}

export function buildChatUrl({ conversationId, documentId } = {}) {
  const path = conversationId
    ? `${CHAT_PATH}${encodeURIComponent(conversationId)}`
    : CHAT_ROOT_PATH;
  return `${path}${buildQuery({ doc: documentId })}`;
}

export function buildViewUrl(
  view,
  { documentId, conversationId, attemptId, filter } = {}
) {
  switch (view) {
    case 'home':
      return HOME_PATH;
    case 'knowledge':
      return KNOWLEDGE_PATH;
    case 'chat':
      return buildChatUrl({ conversationId, documentId });
    case 'summary':
      return `${SUMMARY_PATH}${buildQuery({ doc: documentId })}`;
    case 'quiz':
      if (attemptId) {
        return `${QUIZ_ATTEMPTS_PATH}${encodeURIComponent(attemptId)}${buildQuery({
          doc: documentId,
          filter,
        })}`;
      }
      return `${QUIZ_PATH}${buildQuery({ doc: documentId, filter })}`;
    default:
      return HOME_PATH;
  }
}

/**
 * 只允许以单个 `/` 开头的站内路径。
 *
 * 用于 Return-to-URL 与 History 写入：`//evil.com` 会被浏览器当成协议相对外链，
 * 反斜杠也可能被规范化成斜杠，所以两者都必须拒绝。
 */
export function isSafeInternalUrl(url) {
  if (typeof url !== 'string' || !url) return false;
  if (!url.startsWith('/') || url.startsWith('//')) return false;
  if (url.includes('\\')) return false;
  try {
    const parsed = new URL(url, 'https://knowflow.local');
    return parsed.origin === 'https://knowflow.local';
  } catch (error) {
    return false;
  }
}

export function currentLocation() {
  const { pathname, search } = window.location;
  return `${pathname}${search}`;
}

export function pushLocation(url) {
  if (!isSafeInternalUrl(url)) return;
  if (currentLocation() === url) return;
  window.history.pushState({}, '', url);
}

export function replaceLocation(url) {
  if (!isSafeInternalUrl(url)) return;
  if (currentLocation() === url) return;
  window.history.replaceState({}, '', url);
}

/** Read the conversation/document pair the current URL points at. */
export function readLocation(location = window.location) {
  return {
    conversationId: conversationIdFromPath(location.pathname),
    documentId: documentIdFromSearch(location.search),
  };
}
