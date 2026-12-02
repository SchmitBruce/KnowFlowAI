import React from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import App from './App';
import { api } from './auth';
import {
  getChatModels,
  getDocumentStats,
  listConversations,
  listDocuments,
  uploadDocument,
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

const PROCESSING = {
  id: 'doc-1',
  filename: 'policy.pdf',
  status: 'processing',
  file_size_bytes: 1024,
  page_count: 0,
  chunk_count: 0,
  error_message: null,
};

const READY = { ...PROCESSING, status: 'ready', page_count: 3, chunk_count: 9 };

const FAILED = {
  ...PROCESSING,
  status: 'failed',
  error_message: 'PDF 文件解析失败，请确认文件未损坏。',
};

const SIGNED_IN_USER = { id: 'user-1', email: 'ada@example.com', role: 'member' };

function signIn() {
  window.localStorage.setItem('knowflow.access_token', 'token-123');
  window.localStorage.setItem('knowflow.user', JSON.stringify(SIGNED_IN_USER));
}

async function renderAndUpload() {
  const view = render(<App />);
  await screen.findByText('暂无文档。');
  const input = view.container.querySelector('input[type="file"]');
  await act(async () => {
    fireEvent.change(input, {
      target: { files: [new File(['%PDF-1.7'], 'policy.pdf', { type: 'application/pdf' })] },
    });
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  return view;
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
  listConversations.mockResolvedValue({ conversations: [], total: 0 });
  getChatModels.mockResolvedValue({
    default_provider: 'deepseek',
    offline_mode: false,
    models: [
      { provider: 'deepseek', model_name: 'deepseek-chat', label: 'DeepSeek', available: true },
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
  uploadDocument.mockResolvedValue({
    document_id: 'doc-1',
    filename: 'policy.pdf',
    status: 'processing',
  });
});

afterEach(() => {
  window.localStorage.clear();
  jest.restoreAllMocks();
});

describe('asynchronous indexing after an upload', () => {
  it(
    'polls until the document is ready and blocks the composer meanwhile',
    async () => {
      signIn();
      listDocuments
        .mockResolvedValueOnce({ documents: [], total: 0, page: 1, page_size: 20 })
        .mockResolvedValueOnce({ documents: [PROCESSING], total: 1, page: 1, page_size: 20 })
        .mockResolvedValue({ documents: [READY], total: 1, page: 1, page_size: 20 });

      await renderAndUpload();

      expect(await screen.findByText('索引中')).toBeInTheDocument();
      expect(screen.getByRole('textbox', { name: '消息' })).toBeDisabled();

      await waitFor(() => expect(screen.getByText('已就绪')).toBeInTheDocument(), {
        timeout: 5000,
      });
      expect(screen.getByRole('textbox', { name: '消息' })).not.toBeDisabled();
    },
    10000
  );

  it(
    'surfaces a failed index on the document row',
    async () => {
      signIn();
      listDocuments
        .mockResolvedValueOnce({ documents: [], total: 0, page: 1, page_size: 20 })
        .mockResolvedValueOnce({ documents: [PROCESSING], total: 1, page: 1, page_size: 20 })
        .mockResolvedValue({ documents: [FAILED], total: 1, page: 1, page_size: 20 });

      await renderAndUpload();

      // The first poll is one interval away, so wait longer than findByText's
      // 1s default before asserting on the settled row.
      await waitFor(() => expect(screen.getByText('失败')).toBeInTheDocument(), {
        timeout: 5000,
      });
      expect(
        screen.getByText('PDF 文件解析失败，请确认文件未损坏。')
      ).toBeInTheDocument();
      expect(screen.getByRole('textbox', { name: '消息' })).not.toBeDisabled();
    },
    10000
  );
});
