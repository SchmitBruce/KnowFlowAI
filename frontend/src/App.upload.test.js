import React from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import App from './App';
import { listConversations, listDocuments, uploadDocument } from './data';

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
  error_message: 'The PDF file could not be parsed.',
};

function signIn() {
  window.localStorage.setItem('knowflow.access_token', 'token-123');
  window.localStorage.setItem(
    'knowflow.user',
    JSON.stringify({ id: 'user-1', email: 'ada@example.com', role: 'member' })
  );
}

async function renderAndUpload() {
  const view = render(<App />);
  await screen.findByText('No documents yet.');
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
  window.localStorage.clear();
  window.history.replaceState({}, '', '/');
  listConversations.mockResolvedValue({ conversations: [], total: 0 });
  uploadDocument.mockResolvedValue({
    document_id: 'doc-1',
    filename: 'policy.pdf',
    status: 'processing',
  });
});

afterEach(() => {
  window.localStorage.clear();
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

      expect(await screen.findByText('Indexing')).toBeInTheDocument();
      expect(screen.getByRole('textbox', { name: 'Message' })).toBeDisabled();

      await waitFor(() => expect(screen.getByText('Ready')).toBeInTheDocument(), {
        timeout: 5000,
      });
      expect(screen.getByRole('textbox', { name: 'Message' })).not.toBeDisabled();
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
      await waitFor(() => expect(screen.getByText('Failed')).toBeInTheDocument(), {
        timeout: 5000,
      });
      expect(
        screen.getByText('The PDF file could not be parsed.')
      ).toBeInTheDocument();
      expect(screen.getByRole('textbox', { name: 'Message' })).not.toBeDisabled();
    },
    10000
  );
});
