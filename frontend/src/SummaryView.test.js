import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import SummaryView, {
  buildSummaryFilename,
  buildSummaryMarkdown,
} from './SummaryView';
import {
  deleteDocumentSummary,
  getChatModels,
  listDocuments,
  saveDocumentSummary,
} from './data';
import { streamDocumentSummary } from './summaryStream';

jest.mock('./components/DocumentReader', () => {
  const React = require('react');
  return {
    __esModule: true,
    default: ({ document, selectionActions = [], citationTarget }) =>
      React.createElement(
        'div',
        { 'data-testid': 'mock-reader' },
        React.createElement(
          'span',
          { 'data-testid': 'reader-doc' },
          document ? document.filename : ''
        ),
        ...selectionActions.map((action) =>
          React.createElement(
            'button',
            {
              key: action.id,
              type: 'button',
              onClick: () => action.onSelect({ text: '划词内容', page: 2 }),
            },
            action.label
          )
        ),
        citationTarget
          ? React.createElement(
              'span',
              { 'data-testid': 'jump-page' },
              String(citationTarget.page)
            )
          : null
      ),
  };
});

jest.mock('./summaryStream', () => ({ streamDocumentSummary: jest.fn() }));

jest.mock('./data', () => ({
  listDocuments: jest.fn(),
  getChatModels: jest.fn(),
  saveDocumentSummary: jest.fn(),
  deleteDocumentSummary: jest.fn(),
}));

const FIRST_DOCUMENT = {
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
  has_summary: false,
  summary_excerpt: null,
  full_summary: null,
  key_insights: [],
  summary_updated_at: null,
  created_at: '2026-11-25T09:30:00Z',
  updated_at: '2026-11-25T09:30:00Z',
};

const SAVED_DOCUMENT = {
  ...FIRST_DOCUMENT,
  id: 'doc-2',
  filename: 'notes.docx',
  file_type: 'docx',
  has_summary: true,
  summary_excerpt: '旧总结',
  full_summary: '## 旧总结\n\n已保存内容',
  key_insights: [{ text: '旧洞察', page: 1 }],
  summary_updated_at: '2026-11-26T09:00:00Z',
};

let clickedDownload = null;

function mockStream({ offline = false, complete = true } = {}) {
  streamDocumentSummary.mockImplementation(
    async ({ onStart, onToken, onInsights, onClose }) => {
      onStart({
        document_id: 'doc-1',
        coverage: {
          included_chunks: complete ? 3 : 40,
          total_chunks: 40,
          complete,
          total_pages: 3,
        },
        offline_fallback: offline,
        provider_model: offline ? 'offline' : 'deepseek/deepseek-chat',
      });
      onToken('## 全文总结\n');
      onToken('生成内容');
      onInsights([
        { text: '洞察一', page: 2 },
        { text: '洞察二', page: null },
      ]);
      onClose({ document_id: 'doc-1', finish_reason: 'complete' });
    }
  );
}

async function renderView({ initialDocumentId = 'doc-1', ...props } = {}) {
  const onDocumentsChanged = jest.fn();
  const onDirtyChange = jest.fn();
  const onDocumentChange = jest.fn();
  const onNavigate = jest.fn();
  render(
    <SummaryView
      initialDocumentId={initialDocumentId}
      preferredProvider={null}
      onDocumentsChanged={onDocumentsChanged}
      onDirtyChange={onDirtyChange}
      onDocumentChange={onDocumentChange}
      onNavigate={onNavigate}
      {...props}
    />
  );
  await waitFor(() =>
    expect(screen.getByTestId('reader-doc')).toHaveTextContent(
      initialDocumentId === 'doc-2' ? 'notes.docx' : 'policy.pdf'
    )
  );
  return { onDocumentsChanged, onDirtyChange, onDocumentChange, onNavigate };
}

beforeEach(() => {
  jest.clearAllMocks();
  clickedDownload = null;
  window.confirm = jest.fn(() => true);
  window.URL.createObjectURL = jest.fn(() => 'blob:mock');
  window.URL.revokeObjectURL = jest.fn();
  jest
    .spyOn(HTMLAnchorElement.prototype, 'click')
    .mockImplementation(function captureDownload() {
      clickedDownload = this.download;
    });

  listDocuments.mockResolvedValue({
    documents: [FIRST_DOCUMENT, SAVED_DOCUMENT],
    total: 2,
    page: 1,
    page_size: 100,
  });
  getChatModels.mockResolvedValue({
    default_provider: 'deepseek',
    offline_mode: false,
    models: [
      { provider: 'deepseek', model_name: 'deepseek-chat', label: 'DeepSeek', available: true },
      { provider: 'gemini', model_name: 'gemini-1.5-pro', label: 'Gemini', available: false },
    ],
  });
  saveDocumentSummary.mockResolvedValue({
    ...FIRST_DOCUMENT,
    has_summary: true,
    full_summary: '## 全文总结\n生成内容',
    key_insights: [
      { text: '洞察一', page: 2 },
      { text: '洞察二', page: null },
    ],
  });
  deleteDocumentSummary.mockResolvedValue({
    ...SAVED_DOCUMENT,
    has_summary: false,
    full_summary: null,
    key_insights: [],
    summary_updated_at: null,
  });
});

afterEach(() => {
  jest.restoreAllMocks();
  delete window.URL.createObjectURL;
  delete window.URL.revokeObjectURL;
  window.localStorage.clear();
});

describe('SummaryView', () => {
  it('生成流式草稿并在编辑后保存', async () => {
    mockStream();
    const { onDirtyChange, onDocumentsChanged } = await renderView();

    fireEvent.click(screen.getByRole('button', { name: '生成全文总结与核心洞察' }));

    expect(await screen.findByText('生成内容')).toBeInTheDocument();
    expect(screen.getByDisplayValue('洞察一')).toBeInTheDocument();
    expect(screen.getByDisplayValue('洞察二')).toBeInTheDocument();
    await waitFor(() => expect(onDirtyChange).toHaveBeenLastCalledWith(true));
    expect(streamDocumentSummary).toHaveBeenCalledWith(
      expect.objectContaining({ documentId: 'doc-1', provider: 'deepseek' })
    );

    fireEvent.click(screen.getByRole('button', { name: '保存总结' }));

    await waitFor(() => expect(saveDocumentSummary).toHaveBeenCalledTimes(1));
    expect(saveDocumentSummary).toHaveBeenCalledWith('doc-1', {
      fullSummary: '## 全文总结\n生成内容',
      keyInsights: [
        { text: '洞察一', page: 2 },
        { text: '洞察二', page: null },
      ],
    });
    expect(await screen.findByText('总结已保存。')).toBeInTheDocument();
    await waitFor(() => expect(onDirtyChange).toHaveBeenLastCalledWith(false));
    expect(onDocumentsChanged).toHaveBeenCalled();
  });

  it('展示离线兜底横幅与抽样覆盖提示', async () => {
    getChatModels.mockResolvedValue({
      default_provider: null,
      offline_mode: true,
      models: [],
    });
    mockStream({ offline: true, complete: false });
    await renderView();

    fireEvent.click(screen.getByRole('button', { name: '生成全文总结与核心洞察' }));

    expect(await screen.findByText(/当前使用离线检索模式/)).toBeInTheDocument();
    expect(screen.getByText(/覆盖 40\/40 个内容分块/)).toBeInTheDocument();
    expect(screen.getAllByText('离线检索模式').length).toBeGreaterThan(0);
  });

  it('仅在确认后清空已保存总结', async () => {
    const { onDocumentsChanged } = await renderView({ initialDocumentId: 'doc-2' });

    expect(await screen.findByText('已保存')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '清空总结' }));

    expect(window.confirm).toHaveBeenCalled();
    await waitFor(() => expect(deleteDocumentSummary).toHaveBeenCalledWith('doc-2'));
    expect(await screen.findByText('总结已清空。')).toBeInTheDocument();
    expect(await screen.findByText('尚未为该文档生成总结')).toBeInTheDocument();
    expect(onDocumentsChanged).toHaveBeenCalled();
  });

  it('把选中段落添加为核心洞察并跳转页码', async () => {
    await renderView();

    fireEvent.click(screen.getByRole('button', { name: '添加为核心洞察' }));

    expect(await screen.findByDisplayValue('划词内容')).toBeInTheDocument();
    expect(screen.getByText('第 2 页')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '跳转到第 2 页' }));

    expect(await screen.findByTestId('jump-page')).toHaveTextContent('2');
  });

  it('草稿未保存时拦截切换文档并在离开页面前警告', async () => {
    mockStream();
    const { onDocumentChange, onDirtyChange } = await renderView();

    fireEvent.click(screen.getByRole('button', { name: '生成全文总结与核心洞察' }));
    await screen.findByText('生成内容');
    await waitFor(() => expect(onDirtyChange).toHaveBeenLastCalledWith(true));

    const unload = new Event('beforeunload', { cancelable: true });
    window.dispatchEvent(unload);
    expect(unload.defaultPrevented).toBe(true);

    window.confirm.mockReturnValueOnce(false);
    fireEvent.change(screen.getByLabelText('选择总结文档'), { target: { value: 'doc-2' } });

    expect(window.confirm).toHaveBeenCalled();
    expect(screen.getByTestId('reader-doc')).toHaveTextContent('policy.pdf');
    expect(onDocumentChange).not.toHaveBeenCalled();

    window.confirm.mockReturnValueOnce(true);
    fireEvent.change(screen.getByLabelText('选择总结文档'), { target: { value: 'doc-2' } });

    await waitFor(() =>
      expect(screen.getByTestId('reader-doc')).toHaveTextContent('notes.docx')
    );
    expect(onDocumentChange).toHaveBeenCalledWith('doc-2');
    expect(await screen.findByText('已保存内容')).toBeInTheDocument();
  });

  it('覆盖未保存草稿重新生成前请求确认', async () => {
    mockStream();
    await renderView();

    fireEvent.click(screen.getByRole('button', { name: '生成全文总结与核心洞察' }));
    await screen.findByText('生成内容');

    window.confirm.mockReturnValueOnce(false);
    fireEvent.click(screen.getByRole('button', { name: '重新生成' }));
    expect(window.confirm).toHaveBeenCalled();
    expect(streamDocumentSummary).toHaveBeenCalledTimes(1);

    window.confirm.mockReturnValueOnce(true);
    fireEvent.click(screen.getByRole('button', { name: '重新生成' }));
    await waitFor(() => expect(streamDocumentSummary).toHaveBeenCalledTimes(2));
  });

  it('停止生成但保留已流出的草稿', async () => {
    streamDocumentSummary.mockImplementation(
      ({ signal, onStart, onToken }) =>
        new Promise((resolve, reject) => {
          onStart({
            document_id: 'doc-1',
            coverage: { included_chunks: 1, total_chunks: 1, complete: true },
            offline_fallback: false,
          });
          onToken('已流出的草稿');
          const abort = () => {
            const abortError = new Error('aborted');
            abortError.name = 'AbortError';
            reject(abortError);
          };
          if (signal.aborted) abort();
          else signal.addEventListener('abort', abort);
        })
    );
    await renderView();

    fireEvent.click(screen.getByRole('button', { name: '生成全文总结与核心洞察' }));
    expect(await screen.findByText('已流出的草稿')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '停止生成' }));
    await waitFor(() => expect(screen.queryByText('正在生成…')).not.toBeInTheDocument());
    expect(screen.getByText('已流出的草稿')).toBeInTheDocument();
  });

  it('按原文件名导出未保存草稿为 Markdown', async () => {
    mockStream();
    await renderView();

    fireEvent.click(screen.getByRole('button', { name: '生成全文总结与核心洞察' }));
    await screen.findByText('生成内容');
    fireEvent.click(screen.getByRole('button', { name: '导出 Markdown' }));

    expect(window.URL.createObjectURL).toHaveBeenCalledTimes(1);
    const blob = window.URL.createObjectURL.mock.calls[0][0];
    expect(blob).toBeInstanceOf(Blob);
    expect(blob.type).toBe('text/markdown;charset=utf-8');
    expect(clickedDownload).toBe('policy-总结.md');
    expect(window.URL.revokeObjectURL).toHaveBeenCalledWith('blob:mock');
  });

  it('生成包含分类、标签与状态的固定 Markdown 文档', () => {
    const markdown = buildSummaryMarkdown({
      filename: '政策文件.pdf',
      category: '课程讲义',
      tags: ['重点', '复习'],
      status: '未保存草稿',
      fullSummary: '总结正文',
      insights: [{ text: '核心洞察', page: 3 }],
    });

    expect(markdown).toContain('# 政策文件 文档总结');
    expect(markdown).toContain('- 分类：课程讲义');
    expect(markdown).toContain('- 标签：重点、复习');
    expect(markdown).toContain('- 状态：未保存草稿');
    expect(markdown).toContain('## 全文总结');
    expect(markdown).toContain('## 核心洞察');
    expect(markdown).toContain('1. 核心洞察（第 3 页）');
    expect(buildSummaryFilename('policy.v2.pdf')).toBe('policy.v2-总结.md');
  });
});
