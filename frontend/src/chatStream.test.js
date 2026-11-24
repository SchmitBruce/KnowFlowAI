import { clearSession, getAccessToken } from './auth';
import { StreamHttpError, extractFrames, parseFrame, streamAnswer } from './chatStream';

jest.mock('./auth', () => ({
  getAccessToken: jest.fn(),
  clearSession: jest.fn(),
}));

const encoder = new TextEncoder();

function readerFrom(chunks) {
  let index = 0;
  return {
    read: async () => {
      if (index >= chunks.length) return { done: true, value: undefined };
      const value = encoder.encode(chunks[index]);
      index += 1;
      return { done: false, value };
    },
  };
}

function streamResponse(chunks) {
  return {
    ok: true,
    status: 200,
    body: { getReader: () => readerFrom(chunks) },
  };
}

beforeEach(() => {
  jest.clearAllMocks();
  getAccessToken.mockReturnValue('token-123');
});

describe('parseFrame', () => {
  it('reads the event name and JSON payload', () => {
    const frame = parseFrame('event: token\ndata: {"text":"hello"}');

    expect(frame).toEqual({ event: 'token', data: { text: 'hello' } });
  });

  it('joins multi-line data before parsing', () => {
    const frame = parseFrame('event: close\ndata: {"token_count":\ndata: 2}');

    expect(frame).toEqual({ event: 'close', data: { token_count: 2 } });
  });

  it('flags malformed JSON instead of throwing', () => {
    expect(parseFrame('event: token\ndata: {oops')).toEqual({ event: 'invalid', data: null });
  });

  it('ignores comment-only frames', () => {
    expect(parseFrame(': keep-alive')).toBeNull();
  });
});

describe('extractFrames', () => {
  it('keeps a partial frame in the buffer', () => {
    const partial = extractFrames('event: token\ndata: {"text":"a"}');

    expect(partial.frames).toEqual([]);
    expect(partial.rest).toContain('event: token');
  });

  it('emits complete frames and leaves the remainder', () => {
    const parsed = extractFrames(
      'event: token\ndata: {"text":"a"}\n\nevent: token\ndata: {"text":"b"}\n\nevent: so'
    );

    expect(parsed.frames.map((frame) => frame.data.text)).toEqual(['a', 'b']);
    expect(parsed.rest).toBe('event: so');
  });

  it('normalizes CRLF separators', () => {
    const parsed = extractFrames('event: start\r\ndata: {}\r\n\r\n');

    expect(parsed.frames).toEqual([{ event: 'start', data: {} }]);
    expect(parsed.rest).toBe('');
  });
});

describe('streamAnswer', () => {
  it('sends the bearer token and dispatches frames split across chunks', async () => {
    global.fetch = jest.fn().mockResolvedValue(
      streamResponse([
        'event: start\ndata: {"conversation_id":"conv-1"}\n\nevent: token\nda',
        'ta: {"text":"Hel"}\n\nevent: token\ndata: {"text":"lo"}\n\n',
        'event: close\ndata: {"finish_reason":"complete","message_id":"m-1"}\n\n',
      ])
    );
    const events = [];

    await streamAnswer({
      message: 'hi',
      conversationId: null,
      documentId: 'doc-1',
      onEvent: (event, data) => events.push([event, data]),
    });

    expect(global.fetch).toHaveBeenCalledWith(
      '/api/chat/stream',
      expect.objectContaining({
        method: 'POST',
        headers: expect.objectContaining({ Authorization: 'Bearer token-123' }),
        body: JSON.stringify({ message: 'hi', conversation_id: null, document_id: 'doc-1' }),
      })
    );
    expect(events).toEqual([
      ['start', { conversation_id: 'conv-1' }],
      ['token', { text: 'Hel' }],
      ['token', { text: 'lo' }],
      ['close', { finish_reason: 'complete', message_id: 'm-1' }],
    ]);
  });

  it('flushes a trailing frame without a final blank line', async () => {
    global.fetch = jest
      .fn()
      .mockResolvedValue(streamResponse(['event: token\ndata: {"text":"tail"}']));
    const events = [];

    await streamAnswer({ message: 'hi', onEvent: (event, data) => events.push([event, data]) });

    expect(events).toEqual([['token', { text: 'tail' }]]);
  });

  it('clears the session when the stream endpoint returns 401', async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: false,
      status: 401,
      json: async () => ({ detail: 'Not authenticated.' }),
    });

    await expect(streamAnswer({ message: 'hi', onEvent: jest.fn() })).rejects.toBeInstanceOf(
      StreamHttpError
    );
    expect(clearSession).toHaveBeenCalledWith('expired');
  });

  it('surfaces the server detail for other failures', async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: false,
      status: 409,
      json: async () => ({ detail: 'A conversation cannot be switched to a different document.' }),
    });

    await expect(streamAnswer({ message: 'hi', onEvent: jest.fn() })).rejects.toMatchObject({
      response: { status: 409 },
    });
    expect(clearSession).not.toHaveBeenCalled();
  });
});
