import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import KnowledgeView from './KnowledgeView';
import {
  deleteDocument,
  getDocumentPreview,
  getDocumentStats,
  listDocuments,
  reindexDocument,
  uploadDocument,
} from './data';

jest.mock('./data', () => ({
  listDocuments: jest.fn(),
  getDocumentStats: jest.fn(),
  getDocumentPreview: jest.fn(),
  uploadDocument: jest.fn(),
  deleteDocument: jest.fn(),
  reindexDocument: jest.fn(),
}));

const STATS = {
  total: 2,
  ready: 1,
  processing: 1,
  failed: 0,
  total_size_bytes: 2048,
  total_pages: 7,
  total_chunks: 12,
  by_type: { pdf: 1, pptx: 1 },
};

const ROWS = [
  {
    id: 'doc-1',
    filename: 'policy.pdf',
    file_type: 'pdf',
    status: 'ready',
    file_size_bytes: 1024,
    page_count: 3,
    chunk_count: 6,
    error_message: null,
    created_at: '2026-11-25T09:30:00Z',
  },
  {
    id: 'doc-2',
    filename: 'deck.pptx',
    file_type: 'pptx',
    status: 'processing',
    file_size_bytes: 1024,
    page_count: 0,
    chunk_count: 0,
    error_message: null,
    created_at: '2026-11-25T10:00:00Z',
  },
];

async function renderView() {
  render(<KnowledgeView />);
  await screen.findByText('policy.pdf');
}

beforeEach(() => {
  jest.clearAllMocks();
  window.confirm = jest.fn(() => true);
  listDocuments.mockResolvedValue({
    documents: ROWS,
    total: 2,
    page: 1,
    page_size: 10,
  });
  getDocumentStats.mockResolvedValue(STATS);
});

describe('KnowledgeView', () => {
  it('renders the stats cards and the document table', async () => {
    await renderView();

    expect(screen.getByText('文档总数')).toBeInTheDocument();
    expect(screen.getByText('总页数')).toBeInTheDocument();
    expect(screen.getByText('policy.pdf')).toBeInTheDocument();
    expect(screen.getByText('deck.pptx')).toBeInTheDocument();
    expect(screen.getAllByText('已就绪').length).toBeGreaterThan(0);
    expect(screen.getAllByText('索引中').length).toBeGreaterThan(0);
    expect(screen.getByText('共 2 篇文档 · 第 1/1 页')).toBeInTheDocument();
  });

  it('searches by filename through the API', async () => {
    await renderView();

    await userEvent.type(screen.getByLabelText('搜索文档'), 'policy');

    await waitFor(() =>
      expect(listDocuments).toHaveBeenLastCalledWith(
        expect.objectContaining({ query: 'policy', page: 1 })
      )
    );
  });

  it('filters by file type', async () => {
    await renderView();

    await userEvent.selectOptions(screen.getByLabelText('按类型筛选'), 'pptx');

    await waitFor(() =>
      expect(listDocuments).toHaveBeenLastCalledWith(
        expect.objectContaining({ fileType: 'pptx' })
      )
    );
  });

  it('opens the preview dialog with the extracted text', async () => {
    getDocumentPreview.mockResolvedValue({
      document_id: 'doc-1',
      filename: 'policy.pdf',
      page_count: 3,
      truncated: false,
      pages: [{ page_number: 1, text: '第一章 总则' }],
    });
    await renderView();

    await userEvent.click(screen.getAllByRole('button', { name: '预览' })[0]);

    expect(await screen.findByRole('dialog', { name: '文档预览：policy.pdf' })).toBeInTheDocument();
    expect(screen.getByText('第一章 总则')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: '关闭预览' }));
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('deletes a document after confirmation and refreshes', async () => {
    deleteDocument.mockResolvedValue(undefined);
    await renderView();

    await userEvent.click(screen.getAllByRole('button', { name: '删除' })[0]);

    expect(window.confirm).toHaveBeenCalledWith('确定删除“policy.pdf”？此操作无法撤销。');
    await waitFor(() => expect(deleteDocument).toHaveBeenCalledWith('doc-1'));
    await waitFor(() => expect(getDocumentStats).toHaveBeenCalledTimes(2));
  });

  it('reindexes a document from its row action', async () => {
    reindexDocument.mockResolvedValue(undefined);
    await renderView();

    await userEvent.click(screen.getAllByRole('button', { name: '重新索引' })[0]);

    await waitFor(() => expect(reindexDocument).toHaveBeenCalledWith('doc-1'));
  });

  it('rejects files that are not PDF, Word or PPT', async () => {
    const { container } = render(<KnowledgeView />);
    await screen.findByText('policy.pdf');
    const input = container.querySelector('#knowledge-file-upload');
    fireEvent.change(input, {
      target: { files: [new File(['x'], 'notes.txt', { type: 'text/plain' })] },
    });

    expect(await screen.findByRole('alert')).toHaveTextContent('请上传 PDF、Word 或 PPT 文件');
    expect(uploadDocument).not.toHaveBeenCalled();
  });
});
