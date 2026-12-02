import { buildAuthHeader, clearSession, getAccessToken } from './auth';
import { extractFrames, StreamHttpError } from './chatStream';
import { apiUrl } from './config';

function call(callback, payload) {
  if (typeof callback === 'function') callback(payload);
}

async function readErrorDetail(response) {
  try {
    const body = await response.json();
    if (body && typeof body.detail === 'string') return body.detail;
  } catch {
    // A non-JSON error body is still reported through the HTTP status.
  }
  return '';
}

/**
 * Stream a document summary as the T5 SSE frames.
 *
 * The endpoint is Bearer-protected and takes a JSON body, so `EventSource`
 * cannot be used. Frames reuse the ADR-003 wire layout: ``event: <name>`` plus
 * one-line JSON ``data:``. The callbacks receive plain values because the
 * summary frame shapes differ from chat (``summary_token`` carries text,
 * ``insights`` carries an array).
 */
export async function streamDocumentSummary({
  documentId,
  provider,
  signal,
  onStart,
  onToken,
  onInsights,
  onError,
  onClose,
}) {
  const token = getAccessToken();
  const headers = {
    'Content-Type': 'application/json',
    Accept: 'text/event-stream',
    ...buildAuthHeader(token),
  };
  const payload = provider ? { provider } : {};

  const response = await fetch(apiUrl(`/api/documents/${documentId}/summary/stream`), {
    method: 'POST',
    headers,
    body: JSON.stringify(payload),
    signal,
  });

  if (!response.ok) {
    const detail = await readErrorDetail(response);
    if (response.status === 401) clearSession('expired');
    throw new StreamHttpError(response.status, detail);
  }

  if (!response.body) {
    throw new Error('当前浏览器无法读取流式响应。');
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  const dispatch = (frames) => {
    frames.forEach((frame) => {
      const data = frame.data;
      if (frame.event === 'start') {
        call(onStart, data || {});
      } else if (frame.event === 'summary_token') {
        if (data && typeof data.text === 'string' && data.text) call(onToken, data.text);
      } else if (frame.event === 'insights') {
        call(onInsights, data && Array.isArray(data.items) ? data.items : []);
      } else if (frame.event === 'error') {
        call(
          onError,
          data || { code: 'generation_failed', message: '总结生成失败，请稍后重试。' }
        );
      } else if (frame.event === 'close') {
        call(onClose, data || {});
      }
    });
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
