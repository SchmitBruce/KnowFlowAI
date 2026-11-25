// The open conversation lives in the URL, so a refresh, a bookmark and a shared
// link all land on the same thread. Nothing else is persisted: the server is the
// source of truth for what a conversation contains.

export const CHAT_PATH = '/chat/';

function safeDecode(value) {
  try {
    return decodeURIComponent(value);
  } catch (error) {
    return value;
  }
}

export function conversationIdFromPath(pathname) {
  if (typeof pathname !== 'string' || !pathname.startsWith(CHAT_PATH)) return null;
  const rest = pathname.slice(CHAT_PATH.length).split('/')[0];
  return rest ? safeDecode(rest) : null;
}

export function documentIdFromSearch(search) {
  if (typeof search !== 'string' || !search) return null;
  const value = new URLSearchParams(search).get('doc');
  return value || null;
}

export function buildChatUrl({ conversationId, documentId } = {}) {
  const path = conversationId ? `${CHAT_PATH}${encodeURIComponent(conversationId)}` : '/';
  const query = documentId ? `?doc=${encodeURIComponent(documentId)}` : '';
  return `${path}${query}`;
}

export function currentLocation() {
  const { pathname, search } = window.location;
  return `${pathname}${search}`;
}

export function pushLocation(url) {
  if (currentLocation() === url) return;
  window.history.pushState({}, '', url);
}

export function replaceLocation(url) {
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
