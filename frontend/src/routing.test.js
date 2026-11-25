import {
  buildChatUrl,
  conversationIdFromPath,
  currentLocation,
  documentIdFromSearch,
  pushLocation,
  readLocation,
  replaceLocation,
} from './routing';

beforeEach(() => {
  window.history.replaceState({}, '', '/');
});

describe('conversationIdFromPath', () => {
  it('reads the id after /chat/', () => {
    expect(conversationIdFromPath('/chat/abc-123')).toBe('abc-123');
  });

  it('tolerates a trailing slash', () => {
    expect(conversationIdFromPath('/chat/abc-123/')).toBe('abc-123');
  });

  it('returns null when the path names no conversation', () => {
    expect(conversationIdFromPath('/')).toBeNull();
    expect(conversationIdFromPath('/chat/')).toBeNull();
    expect(conversationIdFromPath('/chat')).toBeNull();
    expect(conversationIdFromPath('/somewhere/else')).toBeNull();
    expect(conversationIdFromPath(undefined)).toBeNull();
  });

  it('decodes an id that had to be escaped', () => {
    expect(conversationIdFromPath('/chat/a%2Fb')).toBe('a/b');
  });
});

describe('documentIdFromSearch', () => {
  it('reads the doc parameter only', () => {
    expect(documentIdFromSearch('?doc=doc-1')).toBe('doc-1');
    expect(documentIdFromSearch('?doc=doc-1&other=2')).toBe('doc-1');
  });

  it('returns null for empty or missing parameters', () => {
    expect(documentIdFromSearch('')).toBeNull();
    expect(documentIdFromSearch('?doc=')).toBeNull();
    expect(documentIdFromSearch('?other=1')).toBeNull();
    expect(documentIdFromSearch(undefined)).toBeNull();
  });
});

describe('buildChatUrl', () => {
  it('builds the four shapes the app needs', () => {
    expect(buildChatUrl()).toBe('/');
    expect(buildChatUrl({ documentId: 'doc-1' })).toBe('/?doc=doc-1');
    expect(buildChatUrl({ conversationId: 'conv-1' })).toBe('/chat/conv-1');
    expect(buildChatUrl({ conversationId: 'conv-1', documentId: 'doc-1' })).toBe(
      '/chat/conv-1?doc=doc-1'
    );
  });
});

describe('history helpers', () => {
  it('pushLocation adds an entry and replaceLocation does not', () => {
    const before = window.history.length;

    pushLocation('/chat/conv-1');
    expect(readLocation()).toEqual({ conversationId: 'conv-1', documentId: null });
    expect(window.history.length).toBe(before + 1);

    replaceLocation('/chat/conv-2?doc=doc-3');
    expect(readLocation()).toEqual({ conversationId: 'conv-2', documentId: 'doc-3' });
    expect(window.history.length).toBe(before + 1);
  });

  it('ignores a navigation to the current location', () => {
    pushLocation('/chat/conv-1');
    const before = window.history.length;

    pushLocation('/chat/conv-1');

    expect(window.history.length).toBe(before);
    expect(currentLocation()).toBe('/chat/conv-1');
  });
});
