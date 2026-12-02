import {
  CHAT_PATH,
  CHAT_ROOT_PATH,
  HOME_PATH,
  KNOWLEDGE_PATH,
  QUIZ_ATTEMPTS_PATH,
  QUIZ_PATH,
  SUMMARY_PATH,
  attemptIdFromPath,
  buildChatUrl,
  buildViewUrl,
  conversationIdFromPath,
  currentLocation,
  documentIdFromSearch,
  isSafeInternalUrl,
  parseRoute,
  pushLocation,
  readLocation,
  replaceLocation,
  viewFromPath,
} from './routing';

beforeEach(() => {
  window.history.replaceState({}, '', '/');
});

describe('viewFromPath', () => {
  it('maps each top-level view to its name', () => {
    expect(viewFromPath(HOME_PATH)).toBe('home');
    expect(viewFromPath(KNOWLEDGE_PATH)).toBe('knowledge');
    expect(viewFromPath(SUMMARY_PATH)).toBe('summary');
  });

  it('accepts the chat root and any conversation under it', () => {
    expect(viewFromPath(CHAT_ROOT_PATH)).toBe('chat');
    expect(viewFromPath(CHAT_PATH)).toBe('chat');
    expect(viewFromPath('/chat/conv-1')).toBe('chat');
  });

  it('accepts the quiz root and any attempt under it', () => {
    expect(viewFromPath(QUIZ_PATH)).toBe('quiz');
    expect(viewFromPath(`${QUIZ_PATH}/`)).toBe('quiz');
    expect(viewFromPath(`${QUIZ_ATTEMPTS_PATH}att-1`)).toBe('quiz');
  });

  it('tolerates a trailing slash and ignores a query string', () => {
    expect(viewFromPath(`${KNOWLEDGE_PATH}/`)).toBe('knowledge');
    expect(viewFromPath(`${KNOWLEDGE_PATH}?q=policy`)).toBe('knowledge');
  });

  it('reports an unknown path instead of guessing a view', () => {
    expect(viewFromPath('/somewhere/else')).toBe('unknown');
    expect(viewFromPath('/knowledge-base')).toBe('unknown');
  });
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

describe('attemptIdFromPath', () => {
  it('reads the id after /quiz/attempts/', () => {
    expect(attemptIdFromPath('/quiz/attempts/att-1')).toBe('att-1');
    expect(attemptIdFromPath('/quiz/attempts/att-1/')).toBe('att-1');
  });

  it('returns null when the path is not an attempt', () => {
    expect(attemptIdFromPath('/quiz')).toBeNull();
    expect(attemptIdFromPath('/quiz/attempts')).toBeNull();
    expect(attemptIdFromPath('/quiz/attempts/')).toBeNull();
    expect(attemptIdFromPath('/chat/attempts/att-1')).toBeNull();
    expect(attemptIdFromPath(undefined)).toBeNull();
  });

  it('decodes an id that had to be escaped', () => {
    expect(attemptIdFromPath('/quiz/attempts/a%2Fb')).toBe('a/b');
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

describe('parseRoute', () => {
  it('describes the workspace home', () => {
    expect(parseRoute({ pathname: '/', search: '' })).toEqual({
      view: 'home',
      conversationId: null,
      documentId: null,
      attemptId: null,
      filter: null,
      known: true,
    });
  });

  it('reads the document and filters a knowledge URL', () => {
    expect(parseRoute({ pathname: '/knowledge', search: '?doc=doc-1&filter=mistakes' })).toEqual({
      view: 'knowledge',
      conversationId: null,
      documentId: 'doc-1',
      attemptId: null,
      filter: 'mistakes',
      known: true,
    });
  });

  it('reads a conversation and its document', () => {
    expect(parseRoute({ pathname: '/chat/conv-1', search: '?doc=doc-1' })).toMatchObject({
      view: 'chat',
      conversationId: 'conv-1',
      documentId: 'doc-1',
      known: true,
    });
  });

  it('reads a quiz attempt and its filter', () => {
    expect(
      parseRoute({ pathname: '/quiz/attempts/att-9', search: '?filter=mistakes' })
    ).toMatchObject({
      view: 'quiz',
      attemptId: 'att-9',
      filter: 'mistakes',
      known: true,
    });
  });

  it('marks an unknown path as unknown', () => {
    expect(parseRoute({ pathname: '/missing', search: '' })).toEqual({
      view: 'unknown',
      conversationId: null,
      documentId: null,
      attemptId: null,
      filter: null,
      known: false,
    });
  });

  it('defaults to the browser location', () => {
    window.history.replaceState({}, '', '/summary?doc=doc-2');

    expect(parseRoute()).toMatchObject({
      view: 'summary',
      documentId: 'doc-2',
      known: true,
    });
  });
});

describe('buildChatUrl', () => {
  it('builds the four shapes the app needs', () => {
    expect(buildChatUrl()).toBe('/chat');
    expect(buildChatUrl({ documentId: 'doc-1' })).toBe('/chat?doc=doc-1');
    expect(buildChatUrl({ conversationId: 'conv-1' })).toBe('/chat/conv-1');
    expect(buildChatUrl({ conversationId: 'conv-1', documentId: 'doc-1' })).toBe(
      '/chat/conv-1?doc=doc-1'
    );
  });

  it('escapes an id that contains a slash', () => {
    expect(buildChatUrl({ conversationId: 'a/b' })).toBe('/chat/a%2Fb');
  });
});

describe('buildViewUrl', () => {
  it('builds the top-level roots', () => {
    expect(buildViewUrl('home')).toBe('/');
    expect(buildViewUrl('knowledge')).toBe('/knowledge');
    expect(buildViewUrl('summary')).toBe('/summary');
    expect(buildViewUrl('quiz')).toBe('/quiz');
    expect(buildViewUrl('chat')).toBe('/chat');
  });

  it('keeps the selected document where the view supports it', () => {
    expect(buildViewUrl('summary', { documentId: 'doc-1' })).toBe('/summary?doc=doc-1');
    expect(buildViewUrl('quiz', { documentId: 'doc-1' })).toBe('/quiz?doc=doc-1');
    expect(buildViewUrl('chat', { documentId: 'doc-1' })).toBe('/chat?doc=doc-1');
    expect(buildViewUrl('chat', { conversationId: 'conv-1', documentId: 'doc-1' })).toBe(
      '/chat/conv-1?doc=doc-1'
    );
  });

  it('builds a quiz attempt with its filter', () => {
    expect(buildViewUrl('quiz', { attemptId: 'att-1' })).toBe('/quiz/attempts/att-1');
    expect(buildViewUrl('quiz', { attemptId: 'att-1', filter: 'mistakes' })).toBe(
      '/quiz/attempts/att-1?filter=mistakes'
    );
    expect(
      buildViewUrl('quiz', { attemptId: 'att-1', documentId: 'doc-1', filter: 'mistakes' })
    ).toBe('/quiz/attempts/att-1?doc=doc-1&filter=mistakes');
  });

  it('falls back to the home path for an unknown view', () => {
    expect(buildViewUrl('unknown')).toBe('/');
  });
});

describe('isSafeInternalUrl', () => {
  it('accepts paths that stay inside the app', () => {
    expect(isSafeInternalUrl('/')).toBe(true);
    expect(isSafeInternalUrl('/chat/conv-1?doc=doc-1')).toBe(true);
    expect(isSafeInternalUrl('/knowledge?q=policy&page=2')).toBe(true);
  });

  it('rejects external and protocol-relative URLs', () => {
    expect(isSafeInternalUrl('https://evil.example/chat')).toBe(false);
    expect(isSafeInternalUrl('//evil.example/chat')).toBe(false);
    expect(isSafeInternalUrl('/\\evil.example')).toBe(false);
    expect(isSafeInternalUrl(['javascript', 'alert(1)'].join(':'))).toBe(false);
  });

  it('rejects values that are not absolute internal paths', () => {
    expect(isSafeInternalUrl('chat/conv-1')).toBe(false);
    expect(isSafeInternalUrl('')).toBe(false);
    expect(isSafeInternalUrl(undefined)).toBe(false);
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

  it('refuses to navigate to an external URL', () => {
    pushLocation('//evil.example/chat');
    replaceLocation('https://evil.example/chat');

    expect(currentLocation()).toBe('/');
  });
});
