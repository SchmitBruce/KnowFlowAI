import React from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import App from './App';
import { api } from './auth';
import { getConversation, getDocumentStats, listConversations, listDocuments } from './data';

jest.mock('./chatStream', () => ({ streamAnswer: jest.fn() }));
jest.mock('./data', () => ({
  listDocuments: jest.fn(),
  listConversations: jest.fn(),
  getConversation: jest.fn(),
  uploadDocument: jest.fn(),
  deleteDocument: jest.fn(),
  reindexDocument: jest.fn(),
  renameConversation: jest.fn(),
  deleteConversation: jest.fn(),
  getDocumentStats: jest.fn(),
  getDocumentPreview: jest.fn(),
  generateQuiz: jest.fn(),
}));

const DOCUMENT = {
  id: 'doc-1',
  filename: 'policy.pdf',
  status: 'ready',
  file_size_bytes: 1024,
  page_count: 1,
  chunk_count: 2,
  error_message: null,
};

const CONVERSATION = {
  id: 'conv-1',
  document_id: 'doc-1',
  document_name: 'policy.pdf',
  title: 'Retention',
  message_count: 2,
  created_at: '2026-11-24T00:00:00Z',
  updated_at: '2026-11-24T00:00:00Z',
};

const SIGNED_IN_USER = { id: 'user-1', email: 'ada@example.com', role: 'member' };

function signIn() {
  window.localStorage.setItem('knowflow.access_token', 'token-123');
  window.localStorage.setItem('knowflow.user', JSON.stringify(SIGNED_IN_USER));
}

function useUrl(path) {
  window.history.replaceState({}, '', path);
}

async function renderApp() {
  await act(async () => {
    render(<App />);
  });
}

beforeEach(() => {
  jest.clearAllMocks();
  jest.spyOn(api, 'get').mockImplementation((url) =>
    String(url).includes('/api/auth/me')
      ? Promise.resolve({ data: SIGNED_IN_USER })
      : Promise.reject(new Error(`Unexpected api.get: ${url}`))
  );
  window.localStorage.clear();
  window.history.replaceState({}, '', '/chat');
  listDocuments.mockResolvedValue({ documents: [DOCUMENT], total: 1, page: 1, page_size: 20 });
  listConversations.mockResolvedValue({ conversations: [CONVERSATION], total: 1 });
  getDocumentStats.mockResolvedValue({
    total: 1,
    ready: 1,
    processing: 0,
    failed: 0,
    total_size_bytes: 1024,
    total_pages: 1,
    total_chunks: 2,
    by_type: { pdf: 1 },
  });
  getConversation.mockResolvedValue({
    ...CONVERSATION,
    messages: [
      { id: 'm-1', role: 'user', content: 'How long is retention?', sources: [] },
      { id: 'm-2', role: 'assistant', content: 'Seven years.', sources: [] },
    ],
  });
});

afterEach(() => {
  window.localStorage.clear();
  window.history.replaceState({}, '', '/');
  jest.restoreAllMocks();
});

describe('App URL routing', () => {
  it('opens the conversation named by the URL after a reload', async () => {
    signIn();
    useUrl('/chat/conv-1?doc=doc-1');

    await renderApp();

    expect(await screen.findByText('Seven years.')).toBeInTheDocument();
    expect(getConversation).toHaveBeenCalledWith('conv-1');
    expect(screen.getByText('Retention').closest('button')).toHaveAttribute(
      'aria-current',
      'true'
    );
  });

  it('shows a loading message, not the upload prompt, while the deep link resolves', async () => {
    signIn();
    useUrl('/chat/conv-1?doc=doc-1');
    let resolveConversation;
    getConversation.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveConversation = resolve;
        })
    );

    await renderApp();

    expect(await screen.findByText('正在加载会话…')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /上传一份文档/ })).toBeNull();

    await act(async () => {
      resolveConversation({
        ...CONVERSATION,
        messages: [{ id: 'm-1', role: 'user', content: 'How long is retention?', sources: [] }],
      });
    });

    expect(await screen.findByText('How long is retention?')).toBeInTheDocument();
    expect(screen.queryByText('正在加载会话…')).toBeNull();
  });

  it('drops a conversation id the server no longer has', async () => {
    signIn();
    useUrl('/chat/deleted?doc=doc-1');
    getConversation.mockRejectedValue({ response: { status: 404 } });

    await renderApp();

    expect(await screen.findByRole('alert')).toHaveTextContent('已不存在');
    await waitFor(() => expect(window.location.pathname).toBe('/chat'));
    expect(window.location.search).toBe('?doc=doc-1');
  });

  it('writes the opened conversation into the address bar', async () => {
    signIn();
    await renderApp();

    await act(async () => {
      fireEvent.click(await screen.findByText('Retention'));
    });

    await waitFor(() => expect(window.location.pathname).toBe('/chat/conv-1'));
    expect(window.location.search).toBe('?doc=doc-1');
    expect(await screen.findByText('Seven years.')).toBeInTheDocument();
  });

  it('returns to the empty chat route on New Chat but keeps the document', async () => {
    signIn();
    useUrl('/chat/conv-1?doc=doc-1');
    await renderApp();
    await screen.findByText('Seven years.');

    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /新建对话/ }));
    });

    await waitFor(() => expect(window.location.pathname).toBe('/chat'));
    expect(window.location.search).toBe('?doc=doc-1');
    await waitFor(() => expect(screen.queryByText('Seven years.')).not.toBeInTheDocument());
  });

  it('reopens the previous thread when the user navigates back', async () => {
    signIn();
    useUrl('/chat/conv-1?doc=doc-1');
    await renderApp();
    await screen.findByText('Seven years.');

    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /新建对话/ }));
    });
    await waitFor(() => expect(window.location.pathname).toBe('/chat'));

    await act(async () => {
      window.history.back();
      // jsdom dispatches popstate asynchronously.
      await new Promise((resolve) => setTimeout(resolve, 0));
    });

    await waitFor(() => expect(window.location.pathname).toBe('/chat/conv-1'));
    expect(await screen.findByText('Seven years.')).toBeInTheDocument();
  });

  it('renders the workspace home at / instead of the chat surface', async () => {
    signIn();
    useUrl('/');

    await renderApp();

    expect(
      await screen.findByRole('heading', { name: '向你的知识库提问，从这里开始' })
    ).toBeInTheDocument();
    expect(screen.queryByRole('textbox', { name: '消息' })).toBeNull();
  });

  it('returns an unknown path to the workspace home with a notice', async () => {
    signIn();
    useUrl('/missing-page');

    await renderApp();

    expect(await screen.findByText('未找到对应页面，已返回工作空间首页')).toBeInTheDocument();
    await waitFor(() => expect(window.location.pathname).toBe('/'));
  });
});

describe('App top-level views', () => {
  it('opens the knowledge base page from the sidebar navigation', async () => {
    signIn();
    await renderApp();

    await act(async () => {
      fireEvent.click(await screen.findByRole('button', { name: '知识库' }));
    });

    expect(await screen.findByRole('heading', { name: '知识库' })).toBeInTheDocument();
    expect(window.location.pathname).toBe('/knowledge');
    expect(screen.getByRole('button', { name: '上传文档' })).toBeInTheDocument();
  });

  it('opens the quiz page and restores it from the URL', async () => {
    signIn();
    useUrl('/quiz');

    await renderApp();

    expect(await screen.findByRole('heading', { name: '智能出题' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '开始出题' })).toBeInTheDocument();
  });

  it('opens the document summary placeholder for /summary', async () => {
    signIn();
    useUrl('/summary?doc=doc-1');

    await renderApp();

    expect(
      await screen.findByRole('heading', { name: '全文总结与核心洞察' })
    ).toBeInTheDocument();
  });
});
