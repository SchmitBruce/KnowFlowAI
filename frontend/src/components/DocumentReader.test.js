import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import DocumentReader, { clearReaderPreviewCache } from './DocumentReader';
import { getDocumentPreview } from '../data';

jest.mock('./PdfPageCanvas', () => {
  const React = require('react');

  function MockPdfPageCanvas({ documentId, pageNumber, zoom, highlightSnippet }) {
    return React.createElement(
      'div',
      {
        'data-testid': 'pdf-page-canvas',
        'data-document-id': documentId,
        'data-page-number': pageNumber,
        'data-zoom': zoom,
        'data-highlight-snippet': highlightSnippet || '',
      },
      `${documentId} · 第 ${pageNumber} 页 · ${zoom}x`
    );
  }

  return { __esModule: true, default: MockPdfPageCanvas };
});

jest.mock('../data', () => ({
  getDocumentPreview: jest.fn(),
}));

const DOCX_DOC = {
  id: 'doc-1',
  filename: '课程讲义.docx',
  file_type: 'docx',
  status: 'ready',
  category: '课程讲义',
  page_count: 3,
  error_message: null,
  updated_at: '2026-12-01T00:00:00Z',
};

const PDF_DOC = {
  id: 'doc-pdf',
  filename: '白皮书.pdf',
  file_type: 'pdf',
  status: 'ready',
  category: null,
  page_count: 5,
  error_message: null,
  updated_at: '2026-12-01T00:00:00Z',
};

const PAGED_PREVIEW = {
  document_id: 'doc-1',
  filename: '课程讲义.docx',
  file_type: 'docx',
  page_count: 3,
  has_page_numbers: true,
  truncated: false,
  pages: [
    { page_number: 1, text: '第一页：本章介绍适用范围。' },
    {
      page_number: 2,
      text: '第二页：本节给出评估结果。\n| 指标 | 数值 |\n| 召回率 | 0.82 |\n关键结论：向量检索需要显式 cosine。',
    },
    { page_number: 3, text: '第三页：附录与参考文献。' },
  ],
};

const STREAMED_PREVIEW = {
  document_id: 'doc-1',
  filename: '课程讲义.docx',
  file_type: 'docx',
  page_count: 1,
  has_page_numbers: false,
  truncated: false,
  pages: [{ page_number: null, text: '一整篇没有分页符的正文。\n第二段仍然在同一页。' }],
};

beforeEach(() => {
  clearReaderPreviewCache();
  jest.clearAllMocks();
  getDocumentPreview.mockResolvedValue(PAGED_PREVIEW);
});

afterEach(() => {
  jest.restoreAllMocks();
});

describe('DocumentReader 统一顶栏', () => {
  test('展示标题与分类胶囊，支持翻页、缩放档位切换和收起回调', async () => {
    const onClose = jest.fn();
    render(<DocumentReader document={DOCX_DOC} onClose={onClose} />);

    await screen.findByText('第一页：本章介绍适用范围。');
    expect(screen.getByText('课程讲义.docx')).toBeInTheDocument();
    expect(screen.getByText('课程讲义')).toBeInTheDocument();
    expect(screen.getByText('Word')).toBeInTheDocument();
    expect(screen.getByText('1 / 3')).toBeInTheDocument();
    expect(getDocumentPreview).toHaveBeenCalledWith('doc-1', { mode: 'reader' });

    fireEvent.click(screen.getByLabelText('下一页'));
    expect(screen.getByText('2 / 3')).toBeInTheDocument();
    expect(screen.getByText('关键结论：向量检索需要显式 cosine。')).toBeInTheDocument();
    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(screen.getByText('召回率')).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText('上一页'));
    expect(screen.getByText('1 / 3')).toBeInTheDocument();

    const zoomButton = screen.getByRole('button', { name: '150%' });
    expect(zoomButton).toHaveAttribute('aria-pressed', 'false');
    fireEvent.click(zoomButton);
    expect(zoomButton).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: '100%' })).toHaveAttribute('aria-pressed', 'false');

    fireEvent.click(screen.getByRole('button', { name: '收起' }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  test('PDF 文档通过懒加载占位组件展示页码、缩放与引用摘录', async () => {
    render(
      <DocumentReader
        document={PDF_DOC}
        citationTarget={{
          documentId: 'doc-pdf',
          page: 2,
          snippet: 'PDF 中的引用摘录',
          citationIndex: 1,
          seq: 10,
        }}
      />
    );

    const canvas = await screen.findByTestId('pdf-page-canvas');
    expect(canvas).toHaveAttribute('data-document-id', 'doc-pdf');
    expect(canvas).toHaveAttribute('data-page-number', '2');
    expect(canvas).toHaveAttribute('data-zoom', '1');
    expect(canvas).toHaveAttribute('data-highlight-snippet', 'PDF 中的引用摘录');
    expect(screen.getByText('2 / 5')).toBeInTheDocument();
    expect(getDocumentPreview).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: '200%' }));
    await waitFor(() => expect(canvas).toHaveAttribute('data-zoom', '2'));
  });

  test('无显式分页符的流式 DOCX 显示「全文流式」并置灰翻页', async () => {
    getDocumentPreview.mockResolvedValue(STREAMED_PREVIEW);

    render(<DocumentReader document={DOCX_DOC} />);

    await screen.findByText(/一整篇没有分页符的正文/);
    expect(screen.getByText('全文流式')).toBeInTheDocument();
    expect(screen.getByLabelText('上一页')).toBeDisabled();
    expect(screen.getByLabelText('下一页')).toBeDisabled();
  });
});

describe('DocumentReader 非就绪文档托盘', () => {
  test('processing 状态展示索引托盘且不请求预览', () => {
    render(<DocumentReader document={{ ...DOCX_DOC, status: 'processing' }} />);

    expect(screen.getByText('索引中')).toBeInTheDocument();
    expect(screen.getByText('文档正在后台索引')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '100%' })).toBeDisabled();
    expect(getDocumentPreview).not.toHaveBeenCalled();
  });

  test('failed 状态展示本地化错误信息并支持原地重新索引', () => {
    const onReindex = jest.fn();
    render(
      <DocumentReader
        document={{
          ...DOCX_DOC,
          status: 'failed',
          error_message: 'Indexing failed. Check the server log for details.',
        }}
        onReindex={onReindex}
      />
    );

    expect(screen.getByText('索引失败')).toBeInTheDocument();
    expect(screen.getByText('文档索引失败')).toBeInTheDocument();
    expect(screen.getByText('索引失败，请查看服务端日志了解详情。')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '重新索引' }));
    expect(onReindex).toHaveBeenCalledTimes(1);
    expect(onReindex).toHaveBeenCalledWith(
      expect.objectContaining({ id: 'doc-1', status: 'failed' })
    );
    expect(getDocumentPreview).not.toHaveBeenCalled();
  });
});

describe('DocumentReader 两级引用定位', () => {
  test('跳转到引用页，顶部展示可关闭摘录条并渲染纯 React <mark> 高亮', async () => {
    const { container } = render(
      <DocumentReader
        document={DOCX_DOC}
        citationTarget={{
          documentId: 'doc-1',
          page: 2,
          snippet: '关键结论：向量检索需要显式 cosine。',
          citationIndex: 2,
          seq: 2000,
        }}
      />
    );

    await screen.findByText('2 / 3');
    expect(screen.getByText('当前定位引用 [2]')).toBeInTheDocument();

    const mark = container.querySelector('mark.reader-text-highlight');
    expect(mark).not.toBeNull();
    expect(mark.textContent).toBe('关键结论：向量检索需要显式 cosine。');

    fireEvent.click(screen.getByLabelText('关闭引用对照'));
    expect(screen.queryByText('当前定位引用 [2]')).not.toBeInTheDocument();
    // 关闭对照条只影响顶部提示，不撤掉正文里的高亮。
    expect(container.querySelector('mark.reader-text-highlight')).not.toBeNull();
  });

  test('更旧的引用序号不会把阅读器拉回前一页', async () => {
    const citationTarget = {
      documentId: 'doc-1',
      page: 2,
      snippet: '关键结论：向量检索需要显式 cosine。',
      citationIndex: 2,
      seq: 2000,
    };
    const { rerender } = render(
      <DocumentReader document={DOCX_DOC} citationTarget={citationTarget} />
    );

    await screen.findByText('2 / 3');

    rerender(
      <DocumentReader
        document={DOCX_DOC}
        citationTarget={{ ...citationTarget, page: 1, seq: 1000 }}
      />
    );
    expect(screen.getByText('2 / 3')).toBeInTheDocument();
  });

  test('已删源文档在原位展示历史摘录快照且不参与正文高亮', async () => {
    const { container } = render(
      <DocumentReader
        document={DOCX_DOC}
        citationTarget={{
          documentId: 'deleted-doc',
          page: 1,
          snippet: '历史检索片段内容',
          citationIndex: 3,
          seq: 4000,
          missingSource: true,
        }}
      />
    );

    await screen.findByText('1 / 3');
    expect(screen.getByText('当前定位引用 [3]')).toBeInTheDocument();
    expect(screen.getByText('历史检索片段内容')).toBeInTheDocument();
    expect(
      screen.getByText('源文档已不在知识库中，当前展示历史检索片段')
    ).toBeInTheDocument();
    expect(container.querySelector('mark.reader-text-highlight')).toBeNull();
  });
});

describe('DocumentReader 划词浮层', () => {
  function mockBrowserSelection(anchor, text) {
    const range = {
      commonAncestorContainer: anchor,
      getBoundingClientRect: () => ({
        top: 120,
        bottom: 140,
        left: 30,
        right: 130,
        width: 100,
        height: 20,
      }),
    };
    return jest.spyOn(window, 'getSelection').mockReturnValue({
      rangeCount: 1,
      isCollapsed: false,
      toString: () => text,
      getRangeAt: () => range,
    });
  }

  test('选中正文后展示浮层并回调 selectionActions 槽位', async () => {
    const onSelect = jest.fn();
    const { container } = render(
      <DocumentReader
        document={DOCX_DOC}
        selectionActions={[{ label: '解释这段', onSelect }]}
      />
    );

    await screen.findByText('第一页：本章介绍适用范围。');
    const content = container.querySelector('.reader-content');
    mockBrowserSelection(content, '选区文本');

    fireEvent.mouseUp(content);

    const toolbar = await screen.findByRole('toolbar', { name: '划词操作' });
    expect(toolbar).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '解释这段' }));

    expect(onSelect).toHaveBeenCalledWith({
      text: '选区文本',
      page: 1,
      document: DOCX_DOC,
    });
    expect(screen.queryByRole('toolbar', { name: '划词操作' })).not.toBeInTheDocument();
  });

  test('按 Escape 收起划词浮层', async () => {
    const { container } = render(
      <DocumentReader
        document={DOCX_DOC}
        selectionActions={[{ label: '总结', onSelect: jest.fn() }]}
      />
    );

    await screen.findByText('第一页：本章介绍适用范围。');
    const content = container.querySelector('.reader-content');
    mockBrowserSelection(content, '选区文本');

    fireEvent.mouseUp(content);
    await screen.findByRole('button', { name: '总结' });

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.queryByRole('button', { name: '总结' })).not.toBeInTheDocument();
  });
});
