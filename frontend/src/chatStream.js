import { clearSession, getAccessToken } from './auth';
import { apiUrl } from './config';

/**
 * Minimal server-sent-events parser for the ADR-003 frames.
 *
 * `EventSource` cannot send an Authorization header or a JSON body, so the app
 * posts with `fetch` and parses the stream itself. Keeping the parser pure makes
 * the chunk-boundary behaviour testable without a network.
 */
export function parseFrame(raw) {
  let event = 'message';
  const dataLines = [];

  raw.split('\n').forEach((line) => {
    if (line.startsWith('event:')) {
      event = line.slice(6).trim();
    } else if (line.startsWith('data:')) {
      dataLines.push(line.slice(5).replace(/^ /, ''));
    }
  });

  if (dataLines.length === 0) return null;

  const payload = dataLines.join('\n');
  try {
    return { event, data: JSON.parse(payload) };
  } catch (error) {
    return { event: 'invalid', data: null };
  }
}

export function extractFrames(buffer) {
  const frames = [];
  let rest = buffer.replace(/\r\n/g, '\n');
  let boundary = rest.indexOf('\n\n');

  while (boundary !== -1) {
    const frame = parseFrame(rest.slice(0, boundary));
    if (frame) frames.push(frame);
    rest = rest.slice(boundary + 2);
    boundary = rest.indexOf('\n\n');
  }

  return { frames, rest };
}

async function readErrorDetail(response) {
  try {
    const payload = await response.json();
    if (payload && typeof payload.detail === 'string') return payload.detail;
  } catch (error) {
    // A non-JSON error body is reported through the status code instead.
  }
  return '';
}

export class StreamHttpError extends Error {
  constructor(status, detail) {
    super(detail || `Server error: ${status}`);
    this.name = 'StreamHttpError';
    this.response = { status, data: { detail } };
  }
}

export async function streamAnswer({
  message,
  conversationId,
  documentId,
  provider,
  signal,
  onEvent,
}) {
  const headers = { 'Content-Type': 'application/json' };
  const token = getAccessToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  const payload = {
    message,
    conversation_id: conversationId || null,
    document_id: documentId || null,
  };
  if (provider) payload.provider = provider;

  const response = await fetch(apiUrl('/api/chat/stream'), {
    method: 'POST',
    headers,
    body: JSON.stringify(payload),
    signal,
  });

  if (!response.ok) {
    const detail = await readErrorDetail(response);
    if (response.status === 401 && token) {
      // The Axios interceptor only sees Axios calls; streaming needs its own.
      clearSession('expired');
    }
    throw new StreamHttpError(response.status, detail);
  }

  if (!response.body) {
    throw new Error('This browser cannot read a streaming response.');
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  const dispatch = (frames) => {
    frames.forEach((frame) => onEvent(frame.event, frame.data));
  };

  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parsed = extractFrames(buffer);
    buffer = parsed.rest;
    dispatch(parsed.frames);
  }

  buffer += decoder.decode();
  if (buffer.trim()) {
    dispatch(extractFrames(`${buffer}\n\n`).frames);
  }
}
