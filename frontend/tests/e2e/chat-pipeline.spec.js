// End-to-end smoke test for the P3 frontend flow (P3-06).
//
// The browser runs the real bundle: real `fetch` + `ReadableStream`, real
// DOMPurify sanitising, real focus and layout. The backend is stubbed at the
// HTTP boundary so the test is deterministic and runs without an API key.
const { test, expect } = require('@playwright/test');

const EMAIL = 'e2e@example.com';
const PASSWORD = 'correct horse battery staple';
const DOCUMENT = {
  id: 'doc-1',
  filename: 'handbook.pdf',
  status: 'ready',
  file_size_bytes: 2048,
  page_count: 2,
  chunk_count: 4,
};

function sseFrame(event, data) {
  return `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;
}

function sseBody(frames) {
  return frames.map(([event, data]) => sseFrame(event, data)).join('');
}

/**
 * Stub every `/api/**` call the app makes.
 *
 * `streamFrames` lets each test choose the answer it wants to receive, and
 * `streamStatus` lets it fail the stream instead; the rest of the surface
 * returns just enough shape for the UI to render. `indexReads` keeps the
 * document at `processing` for that many list reads, which is how the async
 * indexing path (ADR-005) is exercised.
 */
async function stubApi(page, { streamFrames, streamStatus = 200, indexReads = 0 }) {
  const state = {
    uploaded: false,
    documentReads: 0,
    conversations: [],
    conversation: null,
    streamRequests: [],
  };

  await page.route('**/api/**', async (route) => {
    const request = route.request();
    const { pathname } = new URL(request.url());
    const method = request.method();
    const json = (body, status = 200) =>
      route.fulfill({
        status,
        contentType: 'application/json',
        body: JSON.stringify(body),
      });

    if (pathname === '/api/auth/register' || pathname === '/api/auth/login') {
      return json({
        access_token: 'e2e-token',
        token_type: 'bearer',
        expires_in: 3600,
        user: {
          id: 'user-1',
          email: EMAIL,
          role: 'member',
          created_at: '2026-11-24T00:00:00Z',
        },
      });
    }

    if (pathname === '/api/documents' && method === 'GET') {
      // Indexing is asynchronous (ADR-005): the first reads after an upload can
      // still see the document processing, which is what the poll loop watches.
      const reads = state.uploaded ? (state.documentReads += 1) : 0;
      const status = state.uploaded && reads <= indexReads ? 'processing' : DOCUMENT.status;
      const document = { ...DOCUMENT, status };
      return json({
        documents: state.uploaded ? [document] : [],
        total: state.uploaded ? 1 : 0,
        page: 1,
        page_size: 20,
      });
    }

    if (pathname === '/api/documents/upload' && method === 'POST') {
      state.uploaded = true;
      return json(
        {
          message: 'Document accepted for indexing',
          document_id: DOCUMENT.id,
          filename: DOCUMENT.filename,
          status: 'processing',
        },
        202
      );
    }

    if (pathname === '/api/chat/' && method === 'GET') {
      return json({ conversations: state.conversations, total: state.conversations.length });
    }

    if (pathname === '/api/chat/stream' && method === 'POST') {
      const body = JSON.parse(request.postData() || '{}');
      state.streamRequests.push({
        body,
        authorization: request.headers().authorization,
      });
      if (streamStatus !== 200) {
        return json({ detail: 'Token has expired' }, streamStatus);
      }
      const tokens = (streamFrames || [])
        .filter(([event]) => event === 'token')
        .map(([, data]) => data.text)
        .join('');
      const sources = (streamFrames || []).find(([event]) => event === 'sources');
      state.conversation = {
        id: 'conv-1',
        document_id: DOCUMENT.id,
        document_name: DOCUMENT.filename,
        title: 'Leave policy',
        messages: [
          { id: 'msg-1', role: 'user', content: body.message, sources: [] },
          {
            id: 'msg-2',
            role: 'assistant',
            content: tokens,
            sources: sources ? sources[1].sources : [],
          },
        ],
      };
      state.conversations = [
        {
          id: 'conv-1',
          document_id: DOCUMENT.id,
          document_name: DOCUMENT.filename,
          title: 'Leave policy',
          message_count: 2,
          created_at: '2026-11-24T00:00:00Z',
          updated_at: '2026-11-24T00:00:00Z',
        },
      ];
      return route.fulfill({
        status: 200,
        headers: {
          'content-type': 'text/event-stream',
          'cache-control': 'no-cache',
        },
        body: sseBody(streamFrames),
      });
    }

    if (pathname.startsWith('/api/chat/') && method === 'GET') {
      return json(
        state.conversation || {
          id: 'conv-1',
          document_id: DOCUMENT.id,
          document_name: DOCUMENT.filename,
          title: 'Leave policy',
          messages: [],
        }
      );
    }

    return json({ detail: `unhandled ${method} ${pathname}` }, 404);
  });

  return state;
}

async function signUp(page) {
  await page.getByRole('button', { name: 'Create one' }).click();
  await page.getByLabel('Email').fill(EMAIL);
  await page.getByLabel('Password', { exact: true }).fill(PASSWORD);
  await page.getByLabel('Confirm password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page.getByRole('heading', { name: 'Documents' })).toBeVisible();
}

async function uploadAndAsk(page, question) {
  await page.setInputFiles('#file-upload', {
    name: DOCUMENT.filename,
    mimeType: 'application/pdf',
    buffer: Buffer.from('%PDF-1.4\n%%EOF\n'),
  });
  await expect(page.locator('.row-title', { hasText: DOCUMENT.filename })).toBeVisible();

  // `getByLabel('Message')` also matches the "Send message" button, so the role
  // is pinned here.
  await page.getByRole('textbox', { name: 'Message' }).fill(question);
  await page.getByRole('button', { name: 'Send message' }).click();
}

test.beforeEach(async ({ page }) => {
  // A clean browser per test: no token, no leftover session. sessionStorage
  // survives a reload, so the reload test keeps its signed-in session.
  await page.addInitScript(() => {
    if (window.sessionStorage.getItem('e2e-cleared')) return;
    window.localStorage.clear();
    window.sessionStorage.setItem('e2e-cleared', '1');
  });
});

test('register, upload, stream a Markdown answer and show citations', async ({ page }) => {
  const state = await stubApi(page, {
    streamFrames: [
      ['start', { conversation_id: 'conv-1' }],
      [
        'sources',
        {
          sources: [
            {
              document_id: DOCUMENT.id,
              document_name: DOCUMENT.filename,
              page: 2,
              chunk_index: 7,
              text_snippet: 'Employees accrue 20 days of annual leave per year.',
            },
          ],
        },
      ],
      ['token', { text: 'The handbook allows ' }],
      ['token', { text: '**20 days** of annual leave.' }],
      ['token', { text: ' See [1].' }],
      ['close', { conversation_id: 'conv-1', message_id: 'msg-2', finish_reason: 'complete', token_count: 3 }],
    ],
  });

  await page.goto('/');
  await signUp(page);

  // The sidebar reflects an empty account before the upload.
  await expect(page.getByText('No documents yet.')).toBeVisible();

  await uploadAndAsk(page, 'How much annual leave do I get?');

  // Markdown is rendered as markup, not as literal asterisks.
  const answer = page.locator('.message-wrapper.assistant .message-bubble').last();
  await expect(answer.locator('strong')).toHaveText('20 days');
  await expect(answer).not.toContainText('**');

  // The citation chip is a real disclosure widget with page and snippet.
  const chip = answer.locator('.source-chip').first();
  await expect(chip.locator('summary')).toContainText('handbook.pdf');
  await expect(chip.locator('summary')).toContainText('p. 2');
  await chip.locator('summary').click();
  await expect(chip).toContainText('20 days of annual leave');

  // Streaming finished: the cursor and the stop button are gone.
  await expect(answer.locator('.stream-cursor')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Send message' })).toBeVisible();

  // The request carried the bearer token and the selected document id.
  expect(state.streamRequests).toHaveLength(1);
  expect(state.streamRequests[0].authorization).toBe('Bearer e2e-token');
  expect(state.streamRequests[0].body).toMatchObject({
    message: 'How much annual leave do I get?',
    document_id: DOCUMENT.id,
    conversation_id: null,
  });
});

test('a failed stream surfaces an alert with a retry affordance', async ({ page }) => {
  await stubApi(page, {
    streamFrames: [
      ['start', { conversation_id: 'conv-1' }],
      ['error', { code: 'generation_failed', message: 'The answer could not be generated.' }],
      ['close', { conversation_id: 'conv-1', finish_reason: 'error', token_count: 0 }],
    ],
  });

  await page.goto('/');
  await signUp(page);
  await uploadAndAsk(page, 'Summarise the leave policy.');

  const alert = page.locator('.message-wrapper.assistant .message-error');
  await expect(alert).toBeVisible();
  await expect(alert).toHaveAttribute('role', 'alert');
  await expect(alert.getByRole('button', { name: 'Retry' })).toBeEnabled();
});

test('an expired token during streaming returns the user to the sign-in screen', async ({ page }) => {
  await stubApi(page, { streamFrames: [], streamStatus: 401 });

  await page.goto('/');
  await signUp(page);
  await uploadAndAsk(page, 'Anything at all?');

  await expect(page.getByRole('button', { name: 'Sign in' })).toBeVisible();
  await expect(page.getByRole('status')).toContainText('Your session expired');
});

test('an upload stays disabled until background indexing finishes', async ({ page }) => {
  await stubApi(page, { streamFrames: [], indexReads: 1 });

  await page.goto('/');
  await signUp(page);
  await page.setInputFiles('#file-upload', {
    name: DOCUMENT.filename,
    mimeType: 'application/pdf',
    buffer: Buffer.from('%PDF-1.4\n%%EOF\n'),
  });

  const row = page.locator('.sidebar-row', { hasText: DOCUMENT.filename });
  await expect(row.locator('.row-meta')).toHaveText('Indexing');
  await expect(page.getByRole('textbox', { name: 'Message' })).toBeDisabled();
  await expect(page.getByRole('textbox', { name: 'Message' })).toHaveAttribute(
    'placeholder',
    'Indexing this document…'
  );

  // The poll loop flips the row, and the composer comes back with it.
  await expect(row.locator('.row-meta')).toHaveText('Ready', { timeout: 15_000 });
  await expect(page.getByRole('textbox', { name: 'Message' })).toBeEnabled();
});

test('a conversation URL reopens the same thread after a reload', async ({ page }) => {
  await stubApi(page, {
    streamFrames: [
      ['start', { conversation_id: 'conv-1' }],
      ['token', { text: 'Employees get **20 days**.' }],
      ['close', { conversation_id: 'conv-1', message_id: 'msg-2', finish_reason: 'complete', token_count: 1 }],
    ],
  });

  await page.goto('/');
  await signUp(page);
  await uploadAndAsk(page, 'How much annual leave do I get?');

  const answer = page.locator('.message-wrapper.assistant').last();
  await expect(answer).toContainText('20 days');
  await expect(page).toHaveURL(/\/chat\/conv-1\?doc=doc-1$/);

  // The dev server (and nginx) must serve index.html for the deep link.
  await page.reload();

  await expect(page.locator('.message-wrapper.assistant').last()).toContainText('20 days');
  await expect(page).toHaveURL(/\/chat\/conv-1\?doc=doc-1$/);
  // Both the document and the conversation row are "current"; scope the check
  // to the conversations section.
  await expect(
    page.locator(
      'section[aria-labelledby="conversations-heading"] .sidebar-row.is-active .row-title'
    )
  ).toHaveText('Leave policy');
});
