import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import QuizView, { buildPracticeMarkdown, buildReviewMarkdown } from './QuizView';
import {
  generateQuiz,
  getActiveQuizAttempt,
  getChatModels,
  getQuizAttempt,
  getQuizStats,
  listQuizzes,
  patchQuizAttempt,
  submitQuizAttempt,
} from './data';

jest.mock('./components/DocumentReader', () => {
  const React = require('react');
  return {
    __esModule: true,
    default: ({ document, citationTarget, selectionActions }) =>
      React.createElement(
        'div',
        {
          'data-testid': 'mock-reader',
          'data-document-id': document ? document.id : '',
          'data-page': citationTarget ? String(citationTarget.page || '') : '',
          'data-selection-actions': String((selectionActions || []).length),
        },
        citationTarget ? `跳转到第 ${citationTarget.page} 页` : null
      ),
  };
});

jest.mock('./data', () => ({
  abandonQuizAttempt: jest.fn(),
  deleteQuiz: jest.fn(),
  generateQuiz: jest.fn(),
  getActiveQuizAttempt: jest.fn(),
  getChatModels: jest.fn(),
  getQuizAttempt: jest.fn(),
  getQuizStats: jest.fn(),
  listDocuments: jest.fn(),
  listQuizzes: jest.fn(),
  patchQuizAttempt: jest.fn(),
  startQuizAttempt: jest.fn(),
  submitQuizAttempt: jest.fn(),
  uploadDocument: jest.fn(),
}));

const DOCUMENTS = [
  {
    id: 'doc-1',
    filename: 'handbook.pdf',
    file_type: 'pdf',
    status: 'ready',
    page_count: 12,
  },
];

const STATS = {
  total_quizzes: 4,
  completed_quizzes: 2,
  completion_rate: 0.5,
  average_best_score: 82.5,
  total_duration_seconds: 3723,
  difficulty_distribution: { easy: 1, medium: 2, hard: 1 },
};

const CATALOG = {
  default_provider: 'deepseek',
  offline_mode: false,
  models: [
    { provider: 'deepseek', model_name: 'deepseek-chat', label: 'DeepSeek', available: true },
    { provider: 'gemini', model_name: 'gemini-1.5-pro', label: 'Gemini', available: false },
  ],
};

const QUIZ = {
  id: 'quiz-1',
  title: '手册测验',
  source_type: 'document',
  source_label: 'handbook.pdf',
  document_id: 'doc-1',
  difficulty: 'medium',
  question_types: ['single_choice', 'multiple_choice', 'true_false'],
  question_count: 3,
  time_limit_seconds: null,
  generated_by: 'llm',
  created_at: '2026-12-02T08:00:00Z',
  attempts: [
    {
      id: 'att-old',
      status: 'completed',
      submitted_reason: 'manual',
      started_at: '2026-12-02T08:00:00Z',
      completed_at: '2026-12-02T08:03:00Z',
      duration_seconds: 180,
      score_percent: 80,
      correct_count: 2,
      partial_count: 1,
      wrong_count: 0,
    },
  ],
};

const TAKING_QUESTIONS = [
  {
    question_type: 'single_choice',
    question: '数据留存期是多少年？',
    options: ['七年', '三年', '十年', '三十天'],
  },
  {
    question_type: 'multiple_choice',
    question: '哪些属于审计日志要求？',
    options: ['统一写入审计平台', '每天轮转', '保留操作人', '写入本地磁盘'],
  },
  {
    question_type: 'true_false',
    question: '审计日志需要保留。',
    options: ['正确', '错误'],
  },
];

const IN_PROGRESS = {
  id: 'att-1',
  quiz_id: QUIZ.id,
  quiz_title: QUIZ.title,
  source_type: 'document',
  source_label: QUIZ.source_label,
  document_id: 'doc-1',
  status: 'in_progress',
  submitted_reason: null,
  started_at: new Date(Date.now() - 5000).toISOString(),
  expires_at: null,
  completed_at: null,
  duration_seconds: 0,
  current_index: 0,
  visited_indices: [0],
  answers: [[], [], []],
  question_count: 3,
  time_limit_seconds: null,
  score_percent: null,
  correct_count: 0,
  partial_count: 0,
  wrong_count: 0,
  questions: TAKING_QUESTIONS,
  review_questions: null,
};

const COMPLETED = {
  ...IN_PROGRESS,
  id: 'att-2',
  status: 'completed',
  submitted_reason: 'manual',
  completed_at: '2026-12-02T09:00:00Z',
  duration_seconds: 95,
  score_percent: 50,
  correct_count: 1,
  partial_count: 1,
  wrong_count: 1,
  answers: [[0], [0], [1]],
  review_questions: [
    {
      question_type: 'single_choice',
      question: '数据留存期是多少年？',
      options: ['七年', '三年', '十年', '三十天'],
      answer_indices: [0],
      user_indices: [0],
      verdict: 'correct',
      earned_points: 1,
      explanation: '文档写明留存期为七年。',
      citation: {
        document_id: 'doc-1',
        document_name: 'handbook.pdf',
        page: 2,
        chunk_index: 1,
        text_snippet: '数据留存期为七年。',
      },
    },
    {
      question_type: 'multiple_choice',
      question: '哪些属于审计日志要求？',
      options: ['统一写入审计平台', '每天轮转', '保留操作人', '写入本地磁盘'],
      answer_indices: [0, 2],
      user_indices: [0],
      verdict: 'partial',
      earned_points: 0.5,
      explanation: '漏选了“保留操作人”，按半分计。',
      citation: {
        document_id: 'doc-1',
        document_name: 'handbook.pdf',
        page: 3,
        chunk_index: 2,
        text_snippet: '审计日志统一写入审计平台，并保留操作人。',
      },
    },
    {
      question_type: 'true_false',
      question: '审计日志需要保留。',
      options: ['正确', '错误'],
      answer_indices: [0],
      user_indices: [1],
      verdict: 'wrong',
      earned_points: 0,
      explanation: '原文明确日志必须保留。',
      citation: {
        document_id: null,
        document_name: '自定义文本',
        page: null,
        chunk_index: null,
        text_snippet: '日志需要保留三年。',
      },
    },
  ],
};

const EMPTY_STATS = {
  total_quizzes: 0,
  completed_quizzes: 0,
  completion_rate: 0,
  average_best_score: null,
  total_duration_seconds: 0,
  difficulty_distribution: { easy: 0, medium: 0, hard: 0 },
};

function renderQuiz(props = {}) {
  return render(<QuizView documents={DOCUMENTS} onNavigate={jest.fn()} {...props} />);
}

beforeEach(() => {
  jest.clearAllMocks();
  listQuizzes.mockResolvedValue({ quizzes: [], total: 0 });
  getQuizStats.mockResolvedValue(EMPTY_STATS);
  getActiveQuizAttempt.mockResolvedValue(null);
  getChatModels.mockResolvedValue(CATALOG);
  patchQuizAttempt.mockResolvedValue(IN_PROGRESS);
  jest.spyOn(window, 'confirm').mockReturnValue(true);
  Object.defineProperty(URL, 'createObjectURL', {
    configurable: true,
    value: jest.fn(() => 'blob:mock'),
  });
  Object.defineProperty(URL, 'revokeObjectURL', {
    configurable: true,
    value: jest.fn(),
  });
});

afterEach(() => {
  jest.restoreAllMocks();
});

function readBlob(blob) {
  return new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.readAsText(blob);
  });
}

describe('QuizView 学习主页', () => {
  it('渲染真实学习看板并从自定义文本出题', async () => {
    const onNavigate = jest.fn();
    listQuizzes.mockResolvedValue({ quizzes: [QUIZ], total: 1 });
    getQuizStats.mockResolvedValue(STATS);
    getQuizAttempt.mockResolvedValue(IN_PROGRESS);
    generateQuiz.mockResolvedValue({
      quiz: QUIZ,
      attempt: IN_PROGRESS,
      questions: TAKING_QUESTIONS,
      message: '',
    });

    renderQuiz({ onNavigate });

    expect(await screen.findByRole('heading', { name: '学习测验' })).toBeInTheDocument();
    expect(await screen.findByText('完成率')).toBeInTheDocument();
    expect(screen.getByText('50%')).toBeInTheDocument();
    expect(screen.getByText('82.5')).toBeInTheDocument();
    expect(screen.getByText('1 小时 2 分')).toBeInTheDocument();
    expect(screen.getByText('简单 1')).toBeInTheDocument();
    expect(screen.getByText('中等 2')).toBeInTheDocument();
    expect(screen.getByText('较难 1')).toBeInTheDocument();
    expect(screen.getByText('最高分')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: '自定义文本' }));
    const customText = '这是一段用于出题的自定义文本，包含足够多的字符来满足最少五十个字符的限制。'.repeat(
      2
    );
    await userEvent.type(screen.getByLabelText('自定义文本'), customText);
    await userEvent.click(screen.getByRole('button', { name: '开始出题' }));

    await waitFor(() =>
      expect(generateQuiz).toHaveBeenCalledWith(
        expect.objectContaining({
          source_type: 'custom_text',
          custom_text: customText,
          count: 5,
          difficulty: 'medium',
        })
      )
    );
    await waitFor(() => expect(onNavigate).toHaveBeenCalledWith(
      'quiz',
      expect.objectContaining({ attemptId: 'att-1' })
    ));

    expect(await screen.findByText('【单选题】')).toBeInTheDocument();
    expect(screen.getByText('数据留存期是多少年？')).toBeInTheDocument();
    expect(screen.getByText('已用时间')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: '选项 A：七年' }));
    await waitFor(() =>
      expect(patchQuizAttempt).toHaveBeenCalledWith(
        'att-1',
        expect.objectContaining({ answers: [[0], [], []] })
      )
    );

    await userEvent.click(screen.getByRole('button', { name: '下一题' }));
    expect(await screen.findByText('【多选题 · 漏选得半分】')).toBeInTheDocument();
    expect(screen.getByLabelText('第 2 题（当前）')).toBeInTheDocument();
    expect(screen.getByLabelText('第 3 题（未浏览）')).toBeInTheDocument();
  });

  it('无学习数据时显示占位破折号', async () => {
    renderQuiz();

    expect(await screen.findByRole('heading', { name: '学习测验' })).toBeInTheDocument();
    await waitFor(() => expect(getQuizStats).toHaveBeenCalled());
    expect(screen.getAllByText('—').length).toBeGreaterThanOrEqual(3);
    expect(screen.getByText('还没有历史测验')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '开始出题' })).toBeInTheDocument();
  });

  it('从恢复横幅继续进行中的作答', async () => {
    const onNavigate = jest.fn();
    getActiveQuizAttempt.mockResolvedValue(IN_PROGRESS);
    getQuizAttempt.mockResolvedValue(IN_PROGRESS);

    renderQuiz({ onNavigate });

    expect(await screen.findByText('你有一份进行中的作答')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: '继续作答' }));

    await waitFor(() =>
      expect(onNavigate).toHaveBeenCalledWith(
        'quiz',
        expect.objectContaining({ attemptId: 'att-1' })
      )
    );
    expect(await screen.findByText('【单选题】')).toBeInTheDocument();
  });

  it('单活跃作业务必确认后放弃并重试出题', async () => {
    listQuizzes.mockResolvedValue({ quizzes: [], total: 0 });
    getQuizStats.mockResolvedValue(EMPTY_STATS);
    getQuizAttempt.mockResolvedValue(IN_PROGRESS);
    generateQuiz
      .mockRejectedValueOnce({
        response: {
          status: 409,
          data: {
            detail: {
              message: '已有进行中的作答，请先完成或放弃当前作答。',
              active_attempt: { id: 'att-active', quiz_title: '旧题卷' },
            },
          },
        },
      })
      .mockResolvedValueOnce({
        quiz: QUIZ,
        attempt: IN_PROGRESS,
        questions: TAKING_QUESTIONS,
        message: '',
      });

    renderQuiz();

    expect(await screen.findByRole('heading', { name: '学习测验' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: '开始出题' }));

    await waitFor(() => expect(window.confirm).toHaveBeenCalled());
    await waitFor(() => expect(generateQuiz).toHaveBeenCalledTimes(2));
    expect(generateQuiz).toHaveBeenLastCalledWith(
      expect.objectContaining({ abandon_active: true })
    );
    expect(await screen.findByText('【单选题】')).toBeInTheDocument();
  });
});

describe('QuizView 闭卷作答', () => {
  it('按题型标注作答、节流同步草稿并交卷复盘', async () => {
    const onNavigate = jest.fn();
    getQuizAttempt.mockResolvedValue(IN_PROGRESS);
    submitQuizAttempt.mockResolvedValue(COMPLETED);

    renderQuiz({ attemptId: 'att-1', onNavigate });

    expect(await screen.findByText('【单选题】')).toBeInTheDocument();
    expect(screen.queryByTestId('mock-reader')).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: '选项 A：七年' }));
    await waitFor(() =>
      expect(patchQuizAttempt).toHaveBeenCalledWith(
        'att-1',
        expect.objectContaining({ answers: [[0], [], []] })
      )
    );

    await userEvent.click(screen.getByRole('button', { name: '下一题' }));
    await userEvent.click(screen.getByRole('button', { name: '选项 A：统一写入审计平台' }));
    await userEvent.click(screen.getByRole('button', { name: '选项 C：保留操作人' }));
    await userEvent.click(screen.getByRole('button', { name: '交卷' }));

    expect(window.confirm).toHaveBeenCalled();
    await waitFor(() => expect(submitQuizAttempt).toHaveBeenCalledWith(
      'att-1',
      expect.objectContaining({
        reason: 'manual',
        answers: [[0], [0, 2], []],
      })
    ));

    expect(await screen.findByText('交卷复盘')).toBeInTheDocument();
    expect(screen.getByText('总分')).toBeInTheDocument();
    expect(onNavigate).toHaveBeenLastCalledWith(
      'quiz',
      expect.objectContaining({ attemptId: 'att-2', replace: true })
    );
  });

  it('缺失作答记录时自愈回测验主页', async () => {
    const onNavigate = jest.fn();
    getQuizAttempt.mockRejectedValue({ response: { status: 404, data: { detail: '未找到该作答记录。' } } });

    renderQuiz({ attemptId: 'missing', onNavigate });

    expect(
      await screen.findByText('该测验作答记录不存在或已放弃，已返回测验主页')
    ).toBeInTheDocument();
    expect(onNavigate).toHaveBeenCalledWith('quiz', { replace: true });
  });
});

describe('QuizView 交卷复盘', () => {
  it('仅看错题并按需展开知识库引用阅读器', async () => {
    const onNavigate = jest.fn();
    getQuizAttempt.mockResolvedValue(COMPLETED);

    renderQuiz({ attemptId: 'att-2', onNavigate });

    expect(await screen.findByText('交卷复盘')).toBeInTheDocument();
    expect(screen.getByText('数据留存期是多少年？')).toBeInTheDocument();
    expect(screen.getByText('哪些属于审计日志要求？')).toBeInTheDocument();
    expect(screen.getByText('审计日志需要保留。')).toBeInTheDocument();
    expect(screen.getByText('日志需要保留三年。')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: '仅看错题（含半对）（2）' }));

    expect(screen.queryByText('数据留存期是多少年？')).not.toBeInTheDocument();
    expect(screen.getByText('哪些属于审计日志要求？')).toBeInTheDocument();
    expect(screen.getByText('审计日志需要保留。')).toBeInTheDocument();
    expect(onNavigate).toHaveBeenCalledWith('quiz', {
      attemptId: 'att-2',
      filter: 'mistakes',
      replace: true,
    });

    await userEvent.click(
      screen.getByRole('button', { name: /来源：《handbook.pdf》/ })
    );

    const reader = await screen.findByTestId('mock-reader');
    expect(reader).toHaveAttribute('data-document-id', 'doc-1');
    expect(reader).toHaveAttribute('data-page', '3');
    expect(reader).toHaveAttribute('data-selection-actions', '0');
  });

  it('导出含解析的 Markdown 复盘卷', async () => {
    let downloadedName = '';
    jest
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(function click() {
        downloadedName = this.download;
      });
    getQuizAttempt.mockResolvedValue(COMPLETED);

    renderQuiz({ attemptId: 'att-2' });

    expect(await screen.findByText('交卷复盘')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: '导出复盘解析' }));

    expect(downloadedName).toBe('handbook.pdf-复盘解析.md');
    expect(URL.createObjectURL).toHaveBeenCalled();
    const markdown = await readBlob(URL.createObjectURL.mock.calls[0][0]);
    expect(markdown).toContain('复盘解析');
    expect(markdown).toContain('解析：漏选了“保留操作人”，按半分计。');
    expect(markdown).toContain('正确答案：A、C');
  });
});

describe('QuizView 空白练习卷导出', () => {
  it('导出不含答案的空白练习卷', async () => {
    let downloadedName = '';
    jest
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(function click() {
        downloadedName = this.download;
      });
    listQuizzes.mockResolvedValue({ quizzes: [QUIZ], total: 1 });
    getQuizStats.mockResolvedValue(STATS);
    getQuizAttempt.mockResolvedValue({
      ...COMPLETED,
      status: 'completed',
      questions: TAKING_QUESTIONS,
    });

    renderQuiz();

    expect(await screen.findByRole('heading', { name: '学习测验' })).toBeInTheDocument();
    await userEvent.click(await screen.findByRole('button', { name: '导出练习卷' }));

    expect(downloadedName).toBe('handbook.pdf-练习卷.md');
    const markdown = await readBlob(URL.createObjectURL.mock.calls[0][0]);
    expect(markdown).toContain('数据留存期是多少年？');
    expect(markdown).toContain('- A. 七年');
    expect(markdown).not.toContain('正确答案：');
  });
});

describe('测验 Markdown 构建器', () => {
  it('空白练习卷不含答案、复盘卷保留解析', () => {
    const paper = buildPracticeMarkdown(QUIZ, TAKING_QUESTIONS);
    expect(paper).toContain('# 手册测验 练习卷');
    expect(paper).not.toContain('正确答案');
    const review = buildReviewMarkdown(COMPLETED);
    expect(review).toContain('你的答案：A');
    expect(review).toContain('正确答案：A、C');
    expect(review).toContain('来源：《handbook.pdf》第 2 页');
  });
});

describe('QuizView 题号导航', () => {
  it('标记当前、已答、已浏览与未浏览题目', async () => {
    getQuizAttempt.mockResolvedValue(IN_PROGRESS);

    renderQuiz({ attemptId: 'att-1' });

    expect(await screen.findByLabelText('第 1 题（当前）')).toBeInTheDocument();
    expect(screen.getByLabelText('第 2 题（未浏览）')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: '选项 A：七年' }));
    expect(screen.getByLabelText('第 1 题（当前）')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: '下一题' }));
    expect(screen.getByLabelText('第 1 题（已答）')).toBeInTheDocument();
    expect(screen.getByLabelText('第 2 题（当前）')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: '下一题' }));
    expect(screen.getByLabelText('第 2 题（已浏览）')).toBeInTheDocument();
    expect(screen.getByLabelText('第 3 题（当前）')).toBeInTheDocument();
  });
});
