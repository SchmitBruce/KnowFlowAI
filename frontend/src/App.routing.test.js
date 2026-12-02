import React from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import App from './App';
import { api } from './auth';
import {
  getActiveQuizAttempt,
  getChatModels,
  getConversation,
  getDocumentStats,
  getQuizStats,
  listConversations,
  listDocuments,
  listQuizzes,
} from './data';

jest.mock('./chatStream', () => ({ streamAnswer: jest.fn() }));
// Keep react-pdf out of jsdom: the reader is exercised by DocumentReader.test.js.
jest.mock('./components/DocumentReader', () => {
  const React = require('react');
  return {
    __esModule: true,
    default: ({ onClose }) =>
      React.createElement(
        'div',
        { 'data-testid': 'mock-reader' },
        onClose
          ? React.createElement('button', { type: 'button', onClick: onClose }, '收起')
          : null
      ),
  };
});
jest.mock('./components/PdfPageCanvas', () => {
  const React = require('react');
  return {
    __esModule: true,
    default: () => React.createElement('div', { 'data-testid': 'pdf-page-canvas' }),
  };
});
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
  getChatModels: jest.fn(),
  listQuizzes: jest.fn(),
  getQuizStats: jest.fn(),
  getActiveQuizAttempt: jest.fn(),
  getQuizAttempt: jest.fn(),
  patchQuizAttempt: jest.fn(),
  submitQuizAttempt: jest.fn(),
  abandonQuizAttempt: jest.fn(),
  startQuizAttempt: jest.fn(),
  deleteQuiz: jest.fn(),
  getWorkspaceOverview: jest.fn().mockResolvedValue({
    metrics: {
      document_total: 0,
      document_ready: 0,
      conversation_total: 0,
      summarized_total: 0,
      completed_quiz_count: 0,
      completed_attempt_count: 0,
    },
    health: { total: 0, ready: 0, processing: 0, failed: 0, health_percent: null },
    recent_documents: [],
    review_attempts: [],
  }),
}));

const DOCUMENT = {
  id: 'doc-1',
  filename: 'policy.pdf',
  file_type: 'pdf',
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
  jest.spyOn(api, 'get').mockImplementation((url) => {
    const target = String(url);
    if (target.includes('/api/auth/me')) return Promise.resolve({ data: SIGNED_IN_USER });
    if (target.includes('/api/chat/models')) {
      return Promise.resolve({
        data: {
          default_provider: 'deepseek',
          offline_mode: false,
          models: [
            {
              provider: 'deepseek',
              model_name: 'deepseek-chat',
              label: 'DeepSeek',
              available: true,
            },
          ],
        },
      });
    }
    return Promise.reject(new Error(`Unexpected api.get: ${url}`));
  });
  window.localStorage.clear();
  window.history.replaceState({}, '', '/chat');
  listDocuments.mockResolvedValue({ documents: [DOCUMENT], total: 1, page: 1, page_size: 20 });
  listConversations.mockResolvedValue({ conversations: [CONVERSATION], total: 1 });
  getChatModels.mockResolvedValue({
    default_provider: 'deepseek',
    offline_mode: false,
    models: [
      { provider: 'deepseek', model_name: 'deepseek-chat', label: 'DeepSeek', available: true },
      { provider: 'gemini', model_name: 'gemini-1.5-pro', label: 'Gemini', available: false },
      { provider: 'openai', model_name: 'gpt-4o-mini', label: 'OpenAI', available: false },
    ],
  });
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
  listQuizzes.mockResolvedValue({ quizzes: [], total: 0 });
  getQuizStats.mockResolvedValue({
    total_quizzes: 0,
    completed_quizzes: 0,
    completion_rate: 0,
    average_best_score: null,
    total_duration_seconds: 0,
    difficulty_distribution: { easy: 0, medium: 0, hard: 0 },
  });
  getActiveQuizAttempt.mockResolvedValue(null);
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

    // A stored conversation opens the 55:45 reader by default, so the
    // conversation list lives behind the 历史对话 drawer.
    fireEvent.click(screen.getByRole('button', { name: '历史对话' }));
    expect(screen.getByRole('dialog', { name: '历史对话' })).toBeInTheDocument();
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
      await screen.findByRole('heading', { name: '工作空间首页' })
    ).toBeInTheDocument();
    expect(await screen.findByText('向你的知识库提问')).toBeInTheDocument();
    expect(screen.queryByRole('textbox', { name: '消息' })).toBeNull();
  });

  it('returns an unknown path to the workspace home with a notice', async () => {
    signIn();
    useUrl('/missing-page');

    await renderApp();

    expect(await screen.findByText('未找到对应页面，已返回工作空间首页')).toBeInTheDocument();
    await waitFor(() => expect(window.location.pathname).toBe('/'));
  });

  it('reopens the reader from a citation without changing the thread document', async () => {
    signIn();
    useUrl('/chat/conv-1?doc=doc-1');
    getConversation.mockResolvedValue({
      ...CONVERSATION,
      messages: [
        {
          id: 'm-2',
          role: 'assistant',
          content: 'Retention is seven years [1].',
          sources: [
            {
              document_id: 'doc-1',
              document_name: 'policy.pdf',
              page: 2,
              chunk_index: 3,
              text_snippet: 'Records are retained for seven years.',
            },
          ],
        },
      ],
    });

    await renderApp();

    expect(await screen.findByTestId('mock-reader')).toBeInTheDocument();

    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: '收起' }));
    });
    expect(screen.queryByTestId('mock-reader')).not.toBeInTheDocument();

    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /\[1\]/ }));
    });

    expect(await screen.findByTestId('mock-reader')).toBeInTheDocument();
    expect(window.location.search).toBe('?doc=doc-1');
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

    expect(await screen.findByRole('heading', { name: '学习测验' })).toBeInTheDocument();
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
