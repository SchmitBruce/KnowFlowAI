import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import KnowledgeView from './KnowledgeView';
import {
  deleteDocument,
  downloadDocumentFile,
  getDocumentPreview,
  getDocumentStats,
  listDocuments,
  reindexDocument,
  renameDocumentCategory,
  updateDocumentMetadata,
  uploadDocument,
} from './data';

jest.mock('./data', () => ({
  listDocuments: jest.fn(),
  getDocumentStats: jest.fn(),
  getDocumentPreview: jest.fn(),
  uploadDocument: jest.fn(),
  deleteDocument: jest.fn(),
  reindexDocument: jest.fn(),
  updateDocumentMetadata: jest.fn(),
  renameDocumentCategory: jest.fn(),
  downloadDocumentFile: jest.fn(),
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
  summarized: 1,
  categories: [
    { name: '课程讲义', count: 1 },
    { name: '技术文档', count: 1 },
  ],
  tags: [
    { name: '重点', count: 1 },
    { name: '复习', count: 1 },
  ],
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
    category: '课程讲义',
    tags: ['重点'],
    has_summary: true,
    summary_excerpt: '第一章总则介绍了适用范围。',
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
    category: null,
    tags: [],
    has_summary: false,
    summary_excerpt: null,
    created_at: '2026-11-25T10:00:00Z',
  },
];

async function renderView() {
  render(<KnowledgeView />);
  await screen.findByText('policy.pdf');
}

beforeEach(() => {
  jest.clearAllMocks();
  window.history.replaceState({}, '', '/');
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
    expect(screen.getByText('已总结文档')).toBeInTheDocument();
    expect(screen.getByText('总页数')).toBeInTheDocument();
    expect(screen.getByText('policy.pdf')).toBeInTheDocument();
    expect(screen.getByText('deck.pptx')).toBeInTheDocument();
    expect(screen.getByText('已总结')).toBeInTheDocument();
    expect(screen.getByText('第一章总则介绍了适用范围。')).toBeInTheDocument();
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

  it('combines category and multi-tag filters and syncs them to the URL', async () => {
    await renderView();

    await userEvent.selectOptions(screen.getByLabelText('按分类筛选'), '课程讲义');
    await userEvent.click(screen.getByRole('button', { name: /重点/ }));
    await userEvent.click(screen.getByRole('button', { name: /复习/ }));

    await waitFor(() =>
      expect(listDocuments).toHaveBeenLastCalledWith(
        expect.objectContaining({ category: '课程讲义', tags: ['重点', '复习'], page: 1 })
      )
    );

    await waitFor(() => {
      const params = new URLSearchParams(window.location.search);
      expect(window.location.pathname).toBe('/knowledge');
      expect(params.get('category')).toBe('课程讲义');
      expect(params.getAll('tags')).toEqual(['重点', '复习']);
    });
  });

  it('edits a document category and comma-separated tags', async () => {
    updateDocumentMetadata.mockResolvedValue({});
    await renderView();

    await userEvent.click(
      screen.getAllByRole('button', { name: '编辑分类/标签' })[0]
    );

    const categoryInput = screen.getByLabelText('分类');
    const tagsInput = screen.getByLabelText('标签');
    await userEvent.clear(categoryInput);
    await userEvent.type(categoryInput, '技术文档');
    await userEvent.clear(tagsInput);
    await userEvent.type(tagsInput, '重点, 复习');

    await userEvent.click(screen.getByRole('button', { name: '保存' }));

    await waitFor(() =>
      expect(updateDocumentMetadata).toHaveBeenCalledWith('doc-1', {
        category: '技术文档',
        tags: ['重点', '复习'],
      })
    );
    await waitFor(() => expect(getDocumentStats).toHaveBeenCalledTimes(2));
  });

  it('renames a category across documents in bulk', async () => {
    renameDocumentCategory.mockResolvedValue({ updated_count: 2 });
    await renderView();

    await userEvent.click(screen.getByRole('button', { name: '批量改名分类' }));
    await userEvent.selectOptions(screen.getByLabelText('选择要改名的分类'), '课程讲义');
    await userEvent.type(screen.getByLabelText('新分类名'), '课堂讲义');
    await userEvent.click(screen.getByRole('button', { name: '确认改名' }));

    await waitFor(() =>
      expect(renameDocumentCategory).toHaveBeenCalledWith('课程讲义', '课堂讲义')
    );
  });

  it('downloads the original file from the row action', async () => {
    downloadDocumentFile.mockResolvedValue(undefined);
    await renderView();

    await userEvent.click(screen.getAllByRole('button', { name: '下载原文件' })[0]);

    await waitFor(() => expect(downloadDocumentFile).toHaveBeenCalledWith('doc-1', 'policy.pdf'));
  });

  it('shows the filtered empty state and clears filters', async () => {
    await renderView();

    listDocuments.mockResolvedValue({ documents: [], total: 0, page: 1, page_size: 10 });
    await userEvent.type(screen.getByLabelText('搜索文档'), 'zzz');

    expect(await screen.findByText('未找到匹配当前筛选条件的文档')).toBeInTheDocument();
    await waitFor(() => {
      expect(new URLSearchParams(window.location.search).get('q')).toBe('zzz');
    });

    await userEvent.click(screen.getByRole('button', { name: '清空筛选条件' }));

    await waitFor(() => expect(screen.getByLabelText('搜索文档')).toHaveValue(''));
    await waitFor(() =>
      expect(listDocuments).toHaveBeenLastCalledWith(
        expect.objectContaining({ query: '', category: '', tags: [], page: 1 })
      )
    );
    await waitFor(() =>
      expect(screen.queryByText('未找到匹配当前筛选条件的文档')).not.toBeInTheDocument()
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

    await userEvent.click(screen.getAllByRole('button', { name: '重建索引' })[0]);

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

describe('downloadDocumentFile', () => {
  it('streams through the authenticated file endpoint and revokes the object URL', async () => {
    const realData = jest.requireActual('./data');
    const clickSpy = jest
      .spyOn(HTMLElement.prototype, 'click')
      .mockImplementation(() => {});
    const originalCreate = URL.createObjectURL;
    const originalRevoke = URL.revokeObjectURL;
    const createObjectURL = jest.fn(() => 'blob:mock');
    const revokeObjectURL = jest.fn();
    URL.createObjectURL = createObjectURL;
    URL.revokeObjectURL = revokeObjectURL;
    const originalFetch = global.fetch;
    global.fetch = jest.fn().mockResolvedValue({
      status: 200,
      ok: true,
      blob: () => Promise.resolve(new Blob(['payload'])),
    });

    try {
      await realData.downloadDocumentFile('doc-1', 'policy.pdf');

      expect(global.fetch).toHaveBeenCalledWith(
        expect.stringContaining('/api/documents/doc-1/file?download=1'),
        expect.objectContaining({ headers: expect.any(Object) })
      );
      expect(createObjectURL).toHaveBeenCalledTimes(1);
      expect(clickSpy).toHaveBeenCalledTimes(1);
      expect(revokeObjectURL).toHaveBeenCalledWith('blob:mock');
    } finally {
      clickSpy.mockRestore();
      URL.createObjectURL = originalCreate;
      URL.revokeObjectURL = originalRevoke;
      global.fetch = originalFetch;
    }
  });

  it('throws the server detail when the download fails', async () => {
    const realData = jest.requireActual('./data');
    const originalFetch = global.fetch;
    global.fetch = jest.fn().mockResolvedValue({
      status: 409,
      ok: false,
      json: () => Promise.resolve({ detail: '原文件已丢失。' }),
    });

    try {
      await expect(realData.downloadDocumentFile('doc-1', 'policy.pdf')).rejects.toThrow(
        '原文件已丢失。'
      );
    } finally {
      global.fetch = originalFetch;
    }
  });
});
