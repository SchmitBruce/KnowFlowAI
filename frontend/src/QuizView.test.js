import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import QuizView from './QuizView';
import { generateQuiz, listDocuments } from './data';

jest.mock('./data', () => ({
  listDocuments: jest.fn(),
  generateQuiz: jest.fn(),
}));

const DOCUMENTS = [
  {
    id: 'doc-1',
    filename: 'handbook.docx',
    file_type: 'docx',
    status: 'ready',
    page_count: 2,
    chunk_count: 4,
  },
  {
    id: 'doc-2',
    filename: 'deck.pptx',
    file_type: 'pptx',
    status: 'processing',
    page_count: 0,
    chunk_count: 0,
  },
];

const QUESTIONS = [
  {
    question: '数据留存期是多少年？',
    options: ['七年', '三年', '十年', '三十天'],
    answer_index: 0,
    explanation: '文档写明留存期为七年。',
    source_document: 'handbook.docx',
    source_page: 2,
  },
  {
    question: '审计日志写入哪个系统？',
    options: ['审计平台', '网盘', '邮件', '本地磁盘'],
    answer_index: 1,
    explanation: '统一写入审计平台。',
    source_document: 'handbook.docx',
    source_page: 3,
  },
];

async function renderView() {
  render(<QuizView />);
  await screen.findByRole('heading', { name: '智能出题' });
}

beforeEach(() => {
  jest.clearAllMocks();
  window.localStorage.setItem('knowflow.access_token', 'token-123');
  window.localStorage.setItem(
    'knowflow.user',
    JSON.stringify({ id: 'user-1', email: 'ada@example.com', role: 'member' })
  );
  listDocuments.mockResolvedValue({ documents: DOCUMENTS, total: 2, page: 1, page_size: 50 });
});

afterEach(() => {
  window.localStorage.clear();
});

describe('QuizView', () => {
  it('generates a quiz, grades the answers and shows the score', async () => {
    generateQuiz.mockResolvedValue({
      questions: QUESTIONS,
      source_documents: ['handbook.docx'],
      generated_by: 'llm',
      message: '',
    });
    await renderView();

    await userEvent.click(screen.getByRole('button', { name: '开始出题' }));

    expect(await screen.findByText('数据留存期是多少年？')).toBeInTheDocument();
    expect(screen.getByText('第 1 / 2 题')).toBeInTheDocument();

    // 第一题答对
    await userEvent.click(screen.getByRole('button', { name: '选项 A：七年' }));
    expect(screen.getByText('回答正确！')).toBeInTheDocument();
    expect(screen.getByText(/文档写明留存期为七年/)).toBeInTheDocument();
    expect(screen.getByText(/来源：handbook\.docx 第 2 页/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: '下一题' }));

    // 第二题答错：锁定后正确项与错选项同时标色
    expect(screen.getByText('审计日志写入哪个系统？')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: '选项 A：审计平台' }));
    expect(screen.getByText('回答错误。')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '选项 B：网盘' })).toBeDisabled();

    await userEvent.click(screen.getByRole('button', { name: '查看结果' }));

    expect(screen.getByText('测验完成')).toBeInTheDocument();
    expect(screen.getByText(/答对/)).toHaveTextContent('答对 1 / 2 题（50%）');

    await userEvent.click(screen.getByRole('button', { name: '重新出题' }));
    expect(screen.getByRole('button', { name: '开始出题' })).toBeInTheDocument();
  });

  it('offers to redo the same quiz', async () => {
    generateQuiz.mockResolvedValue({
      questions: QUESTIONS,
      source_documents: ['handbook.docx'],
      generated_by: 'llm',
      message: '',
    });
    await renderView();

    await userEvent.click(screen.getByRole('button', { name: '开始出题' }));
    await screen.findByText('数据留存期是多少年？');
    await userEvent.click(screen.getByRole('button', { name: '选项 A：七年' }));
    await userEvent.click(screen.getByRole('button', { name: '下一题' }));
    await userEvent.click(screen.getByRole('button', { name: '选项 B：网盘' }));
    await userEvent.click(screen.getByRole('button', { name: '查看结果' }));

    await userEvent.click(screen.getByRole('button', { name: '再做一遍' }));

    expect(await screen.findByText('第 1 / 2 题')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '选项 A：七年' })).toBeEnabled();
  });

  it('surfaces the backend reason when nothing can be generated', async () => {
    generateQuiz.mockRejectedValue({
      response: { status: 409, data: { detail: '知识库中还没有可用于出题的文档内容，请先上传并完成索引。' } },
    });
    await renderView();

    await userEvent.click(screen.getByRole('button', { name: '开始出题' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('请先上传并完成索引');
    expect(generateQuiz).toHaveBeenCalledWith({
      documentId: null,
      count: 5,
      difficulty: 'medium',
    });
  });

  it('only offers ready documents as the quiz scope', async () => {
    await renderView();

    const scope = await screen.findByLabelText('出题范围');
    const options = Array.from(scope.options).map((option) => option.textContent);
    expect(options).toEqual(['全部知识库', 'handbook.docx']);
    await waitFor(() => expect(listDocuments).toHaveBeenCalled());
  });
});
