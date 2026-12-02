import React from 'react';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import HomeView from './HomeView';
import { getWorkspaceOverview, startQuizAttempt } from './data';

jest.mock('./data', () => ({
  getWorkspaceOverview: jest.fn(),
  startQuizAttempt: jest.fn(),
}));

const BASE_OVERVIEW = {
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
};

function overview(patch = {}) {
  return {
    ...BASE_OVERVIEW,
    ...patch,
    metrics: { ...BASE_OVERVIEW.metrics, ...(patch.metrics || {}) },
    health: { ...BASE_OVERVIEW.health, ...(patch.health || {}) },
    recent_documents: patch.recent_documents || [],
    review_attempts: patch.review_attempts || [],
  };
}

function buildHandlers() {
  return {
    onLaunchChat: jest.fn(),
    onNavigate: jest.fn(),
    onOpenChat: jest.fn(),
    onOpenSummary: jest.fn(),
    onOpenQuiz: jest.fn(),
  };
}

function renderHome(handlers = buildHandlers()) {
  render(<HomeView {...handlers} />);
  return handlers;
}

beforeEach(() => {
  jest.clearAllMocks();
});

afterEach(() => {
  jest.useRealTimers();
});

describe('HomeView 冷启动', () => {
  it('renders the upload guidance and an empty health ring for an empty workspace', async () => {
    getWorkspaceOverview.mockResolvedValue(overview());
    renderHome();

    expect(
      await screen.findByText('知识库尚无文档，上传 PDF / DOCX / PPTX 开启问答、总结与自测。')
    ).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '上传第一份文档' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '前往上传文档' })).toBeInTheDocument();

    const input = screen.getByLabelText('提问内容');
    expect(input.readOnly).toBe(true);
    expect(input).toHaveValue('上传并等待至少 1 份文档解析就绪后，即可向知识库提问');

    expect(await screen.findByTestId('health-value')).toHaveTextContent('—');
    expect(screen.getByText(/还没有完成过测验/)).toBeInTheDocument();
  });

  it('shows skeleton blocks while the first overview is still loading', () => {
    getWorkspaceOverview.mockReturnValue(new Promise(() => {}));
    renderHome();

    expect(screen.getAllByLabelText('正在加载').length).toBeGreaterThan(0);
  });
});

describe('HomeView 指标与健康度', () => {
  it('renders the four real metrics and the SVG health ring', async () => {
    getWorkspaceOverview.mockResolvedValue(
      overview({
        metrics: {
          document_total: 6,
          document_ready: 4,
          conversation_total: 3,
          summarized_total: 2,
          completed_quiz_count: 5,
          completed_attempt_count: 8,
        },
        health: { total: 6, ready: 4, processing: 1, failed: 1, health_percent: 67 },
      })
    );
    renderHome();

    expect(await screen.findByTestId('metric-document-total')).toHaveTextContent('6');
    expect(screen.getByTestId('metric-conversation-total')).toHaveTextContent('3');
    expect(screen.getByTestId('metric-summarized-total')).toHaveTextContent('2');
    expect(screen.getByTestId('metric-completed-quiz-count')).toHaveTextContent('5');
    expect(screen.getByText('其中 4 份已就绪')).toBeInTheDocument();
    expect(screen.getByText('累计作答 8 次')).toBeInTheDocument();

    expect(screen.getByRole('img', { name: '知识健康度' })).toBeInTheDocument();
    expect(screen.getByTestId('health-value')).toHaveTextContent('67%');
    expect(screen.getByRole('button', { name: '去处理 1 份异常文档' })).toBeInTheDocument();
  });
});

describe('HomeView 最近文档', () => {
  it('gates actions by ready / processing / failed state', async () => {
    const user = userEvent.setup();
    getWorkspaceOverview.mockResolvedValue(
      overview({
        metrics: { document_total: 3, document_ready: 1 },
        health: { total: 3, ready: 1, processing: 1, failed: 1, health_percent: 33 },
        recent_documents: [
          {
            id: 'doc-ready',
            filename: 'ready.pdf',
            file_type: 'pdf',
            status: 'ready',
            category: '课程讲义',
            has_summary: true,
            updated_at: '2026-11-20T12:00:00Z',
          },
          {
            id: 'doc-processing',
            filename: 'processing.docx',
            file_type: 'docx',
            status: 'processing',
            category: null,
            has_summary: false,
            updated_at: '2026-11-19T12:00:00Z',
          },
          {
            id: 'doc-failed',
            filename: 'failed.pptx',
            file_type: 'pptx',
            status: 'failed',
            category: '技术文档',
            has_summary: false,
            updated_at: '2026-11-18T12:00:00Z',
          },
        ],
      })
    );
    const handlers = renderHome();

    expect(await screen.findByText('ready.pdf')).toBeInTheDocument();

    const readyRow = screen.getByTestId('recent-document-doc-ready');
    expect(within(readyRow).getByText('PDF')).toBeInTheDocument();
    expect(within(readyRow).getByText('课程讲义')).toBeInTheDocument();
    expect(within(readyRow).getByText('已就绪')).toBeInTheDocument();
    expect(within(readyRow).getByText('已总结')).toBeInTheDocument();
    expect(within(readyRow).getByText('11-20')).toBeInTheDocument();

    await user.click(within(readyRow).getByRole('button', { name: '对话' }));
    await user.click(within(readyRow).getByRole('button', { name: '总结' }));
    await user.click(within(readyRow).getByRole('button', { name: '测验' }));
    expect(handlers.onOpenChat).toHaveBeenCalledWith('doc-ready');
    expect(handlers.onOpenSummary).toHaveBeenCalledWith('doc-ready');
    expect(handlers.onOpenQuiz).toHaveBeenCalledWith('doc-ready');

    const processingRow = screen.getByTestId('recent-document-doc-processing');
    expect(within(processingRow).queryByRole('button', { name: '对话' })).toBeNull();
    expect(within(processingRow).queryByRole('button', { name: '总结' })).toBeNull();
    expect(within(processingRow).queryByRole('button', { name: '测验' })).toBeNull();
    expect(within(processingRow).getByText('解析索引中…')).toBeInTheDocument();

    const failedRow = screen.getByTestId('recent-document-doc-failed');
    expect(within(failedRow).queryByRole('button', { name: '对话' })).toBeNull();
    await user.click(within(failedRow).getByRole('button', { name: '前往处理' }));
    expect(handlers.onNavigate).toHaveBeenCalledWith('knowledge', {
      url: '/knowledge?status=failed',
    });
  });
});

describe('HomeView 错题巩固', () => {
  it('jumps to the mistake filter and retakes through startQuizAttempt', async () => {
    const user = userEvent.setup();
    startQuizAttempt.mockResolvedValue({ id: 'attempt-2' });
    getWorkspaceOverview.mockResolvedValue(
      overview({
        metrics: { document_total: 1, document_ready: 1, completed_quiz_count: 1 },
        health: { total: 1, ready: 1, processing: 0, failed: 0, health_percent: 100 },
        review_attempts: [
          {
            attempt_id: 'attempt-1',
            quiz_id: 'quiz-1',
            quiz_title: '期中测验',
            score_percent: 72,
            mistake_count: 3,
            completed_at: '2026-11-20T08:00:00Z',
          },
        ],
      })
    );
    const handlers = renderHome();

    expect(await screen.findByText('期中测验')).toBeInTheDocument();
    expect(screen.getByText('72 分')).toBeInTheDocument();
    expect(screen.getByText('待巩固 3 题（错题 + 半对）')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /期中测验/ }));
    expect(handlers.onNavigate).toHaveBeenCalledWith('quiz', {
      attemptId: 'attempt-1',
      filter: 'mistakes',
    });

    await user.click(screen.getByRole('button', { name: '重测' }));
    expect(startQuizAttempt).toHaveBeenCalledWith('quiz-1');
    await waitFor(() =>
      expect(handlers.onNavigate).toHaveBeenCalledWith('quiz', { attemptId: 'attempt-2' })
    );
  });

  it('distinguishes never-tested from all-full-score empty states', async () => {
    getWorkspaceOverview.mockResolvedValue(overview());
    const { unmount } = render(<HomeView {...buildHandlers()} />);

    expect(await screen.findByText(/还没有完成过测验/)).toBeInTheDocument();
    unmount();

    getWorkspaceOverview.mockResolvedValue(
      overview({
        metrics: { document_total: 1, document_ready: 1, completed_quiz_count: 2 },
        health: { total: 1, ready: 1, processing: 0, failed: 0, health_percent: 100 },
      })
    );
    render(<HomeView {...buildHandlers()} />);

    expect(await screen.findByText(/已完成测验均已满分/)).toBeInTheDocument();
  });
});

describe('HomeView 提问与轮询', () => {
  it('launches an unscoped chat when the knowledge base has a ready document', async () => {
    const user = userEvent.setup();
    getWorkspaceOverview.mockResolvedValue(
      overview({
        metrics: { document_total: 1, document_ready: 1 },
        health: { total: 1, ready: 1, processing: 0, failed: 0, health_percent: 100 },
      })
    );
    const handlers = renderHome();

    const input = await screen.findByLabelText('提问内容');
    expect(input.readOnly).toBe(false);
    await user.type(input, '这份材料的核心结论是什么？');
    await user.click(screen.getByRole('button', { name: '向知识库提问' }));

    expect(handlers.onLaunchChat).toHaveBeenCalledWith({
      message: '这份材料的核心结论是什么？',
      documentId: null,
      provider: null,
    });
    expect(input).toHaveValue('');
  });

  it('polls while processing and stops once processing reaches zero', async () => {
    jest.useFakeTimers();
    getWorkspaceOverview
      .mockResolvedValueOnce(
        overview({
          metrics: { document_total: 2, document_ready: 1 },
          health: { total: 2, ready: 1, processing: 1, failed: 0, health_percent: 50 },
        })
      )
      .mockResolvedValueOnce(
        overview({
          metrics: { document_total: 2, document_ready: 2 },
          health: { total: 2, ready: 2, processing: 0, failed: 0, health_percent: 100 },
        })
      );

    renderHome();
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(getWorkspaceOverview).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId('health-value')).toHaveTextContent('50%');

    await act(async () => {
      jest.advanceTimersByTime(2000);
      await Promise.resolve();
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(getWorkspaceOverview).toHaveBeenCalledTimes(2);
    expect(screen.getByTestId('health-value')).toHaveTextContent('100%');

    await act(async () => {
      jest.advanceTimersByTime(4000);
      await Promise.resolve();
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(getWorkspaceOverview).toHaveBeenCalledTimes(2);
  });
});
