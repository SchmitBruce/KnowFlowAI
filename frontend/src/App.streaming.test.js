import React from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import App from './App';
import { api } from './auth';
import { streamAnswer } from './chatStream';
import {
  getChatModels,
  getDocumentStats,
  listConversations,
  listDocuments,
} from './data';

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
  getChatModels: jest.fn(),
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

const SIGNED_IN_USER = { id: 'user-1', email: 'ada@example.com', role: 'member' };

function signIn() {
  window.localStorage.setItem('knowflow.access_token', 'token-123');
  window.localStorage.setItem('knowflow.user', JSON.stringify(SIGNED_IN_USER));
}

async function renderApp() {
  // The initial load resolves after render(); awaiting it inside act keeps the
  // sidebar updates accounted for.
  await act(async () => {
    render(<App />);
  });
  // The document name appears in the sidebar row and the topbar selector.
  await screen.findAllByText('policy.pdf');
}

async function sendQuestion(text) {
  const box = screen.getByRole('textbox', { name: '消息' });
  await userEvent.type(box, text);
  // fireEvent keeps the click inside this act scope; the handler is async and
  // its updates land after the event returns.
  await act(async () => {
    fireEvent.click(screen.getByRole('button', { name: '发送消息' }));
    await new Promise((resolve) => setTimeout(resolve, 0));
    await new Promise((resolve) => setTimeout(resolve, 0));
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
  listConversations.mockResolvedValue({ conversations: [], total: 0 });
  getChatModels.mockResolvedValue({
    default_provider: 'deepseek',
    offline_mode: false,
    models: [
      { provider: 'deepseek', model_name: 'deepseek-chat', label: 'DeepSeek', available: true },
      { provider: 'gemini', model_name: 'gemini-1.5-pro', label: 'Gemini', available: true },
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
});

afterEach(() => {
  window.localStorage.clear();
  jest.restoreAllMocks();
});

describe('App streaming flow', () => {
  it('renders streamed tokens and citations', async () => {
    signIn();
    streamAnswer.mockImplementation(async ({ onEvent }) => {
      onEvent('start', { conversation_id: 'conv-1' });
      onEvent('sources', {
        sources: [
          {
            document_id: 'doc-1',
            document_name: 'policy.pdf',
            page: 2,
            chunk_index: 3,
            text_snippet: 'Records are retained for seven years.',
          },
        ],
      });
      onEvent('token', { text: 'Retention is ' });
      onEvent('token', { text: 'seven years [1].' });
      onEvent('close', { finish_reason: 'complete', message_id: 'm-1' });
    });

    await renderApp();

    await sendQuestion('How long is retention?');

    expect(await screen.findByText(/Retention is seven years/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /\[1\]/ })).toBeInTheDocument();
    expect(streamAnswer).toHaveBeenCalledWith(
      expect.objectContaining({
        message: 'How long is retention?',
        conversationId: null,
        documentId: null,
      })
    );
  });

  it('shows a retry after a failed stream', async () => {
    signIn();
    streamAnswer.mockRejectedValue(new Error('Network Error'));

    await renderApp();

    await sendQuestion('Will this fail?');

    expect(await screen.findByRole('alert')).toHaveTextContent('Network Error');
    expect(screen.getByRole('button', { name: '重试' })).toBeInTheDocument();
  });

  it('marks a stopped answer as cancelled', async () => {
    signIn();
    streamAnswer.mockImplementation(
      ({ signal, onEvent }) =>
        new Promise((resolve, reject) => {
          onEvent('start', { conversation_id: 'conv-1' });
          onEvent('token', { text: 'Half an answer' });
          signal.addEventListener('abort', () => {
            const error = new Error('aborted');
            error.name = 'AbortError';
            reject(error);
          });
        })
    );

    await renderApp();

    await sendQuestion('Stop me');
    await screen.findByText('Half an answer');
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: '停止生成' }));
      await new Promise((resolve) => setTimeout(resolve, 0));
      await new Promise((resolve) => setTimeout(resolve, 0));
    });

    expect(
      await screen.findByText('已停止生成，部分回答已保存。')
    ).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.queryByRole('button', { name: '停止生成' })).not.toBeInTheDocument()
    );
  });

  it('forwards the manually selected provider and shows the answering model', async () => {
    signIn();
    streamAnswer.mockImplementation(async ({ onEvent }) => {
      onEvent('start', {
        conversation_id: 'conv-1',
        provider_model: 'gemini/gemini-1.5-pro',
      });
      onEvent('token', { text: 'Gemini answered.' });
      onEvent('close', {
        finish_reason: 'complete',
        message_id: 'm-1',
        provider_model: 'gemini/gemini-1.5-pro',
      });
    });

    await renderApp();

    const picker = await screen.findByRole('combobox', { name: '选择模型' });
    await userEvent.selectOptions(picker, 'gemini');

    await sendQuestion('Which model is this?');

    expect(streamAnswer).toHaveBeenCalledWith(
      expect.objectContaining({ provider: 'gemini' })
    );
    expect(await screen.findByText('gemini/gemini-1.5-pro')).toBeInTheDocument();
  });
});
