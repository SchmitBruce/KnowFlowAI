import React from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import MessageList from './MessageList';

const endRef = { current: null };

function assistant(overrides = {}) {
  return {
    key: 'assistant-1',
    role: 'assistant',
    content: '',
    sources: [],
    status: 'done',
    ...overrides,
  };
}

describe('MessageList', () => {
  it('shows the welcome screen while the thread is empty', () => {
    render(<MessageList messages={[]} onRetry={jest.fn()} onUploadClick={jest.fn()} endRef={endRef} />);

    expect(screen.getByRole('heading', { name: '文档知识问答' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /上传一份文档/ })).toBeInTheDocument();
  });

  it('does not offer the upload prompt while a conversation is loading', () => {
    // Regression: opening a thread showed "Upload a document and ask questions
    // about it" until the fetch resolved.
    render(
      <MessageList
        messages={[]}
        onRetry={jest.fn()}
        onUploadClick={jest.fn()}
        endRef={endRef}
        loading
      />
    );

    expect(screen.getByRole('status')).toHaveTextContent('正在加载会话…');
    expect(screen.queryByRole('button', { name: /上传一份文档/ })).toBeNull();
    expect(screen.queryByRole('heading', { name: '文档知识问答' })).toBeNull();
  });

  it('renders assistant markdown without injecting raw HTML', () => {
    render(
      <MessageList
        messages={[
          assistant({
            content: '**Bold answer** with `code`\n\n<img src=x onerror="alert(1)">',
          }),
        ]}
        onRetry={jest.fn()}
        onUploadClick={jest.fn()}
        endRef={endRef}
      />
    );

    expect(screen.getByText('Bold answer').tagName).toBe('STRONG');
    expect(screen.getByText('code').tagName).toBe('CODE');
    expect(document.querySelector('img')).toBeNull();
  });

  it('shows citation chips with document name, page and snippet', () => {
    render(
      <MessageList
        messages={[
          assistant({
            content: 'Retention is seven years [1].',
            sources: [
              {
                document_id: 'doc-1',
                document_name: 'policy.pdf',
                page: 2,
                chunk_index: 3,
                text_snippet: 'Records are retained for seven years.',
              },
            ],
          }),
        ]}
        onRetry={jest.fn()}
        onUploadClick={jest.fn()}
        endRef={endRef}
      />
    );

    expect(screen.getByText('[1]')).toBeInTheDocument();
    expect(screen.getByText('policy.pdf')).toBeInTheDocument();
    expect(screen.getByText('第 2 页')).toBeInTheDocument();
    expect(screen.getByText('Records are retained for seven years.')).toBeInTheDocument();
  });

  it('offers a retry when generation failed', async () => {
    const onRetry = jest.fn();
    render(
      <MessageList
        messages={[
          {
            key: 'assistant-1',
            role: 'assistant',
            content: '',
            sources: [],
            status: 'error',
            error: '回答生成失败。',
            question: 'What is the retention period?',
          },
        ]}
        onRetry={onRetry}
        onUploadClick={jest.fn()}
        endRef={endRef}
      />
    );

    expect(screen.getByRole('alert')).toHaveTextContent('回答生成失败。');
    await userEvent.click(screen.getByRole('button', { name: '重试' }));
    expect(onRetry).toHaveBeenCalledWith('What is the retention period?');
  });

  it('turns inline [n] markers and source chips into citation actions', async () => {
    const onCitationClick = jest.fn();
    const source = {
      document_id: 'doc-1',
      document_name: 'policy.pdf',
      page: 2,
      chunk_index: 3,
      text_snippet: 'Records are retained for seven years.',
    };

    render(
      <MessageList
        messages={[
          assistant({
            content: 'Retention is seven years [1].',
            sources: [source],
          }),
        ]}
        onRetry={jest.fn()}
        onUploadClick={jest.fn()}
        onCitationClick={onCitationClick}
        endRef={endRef}
      />
    );

    // [1] in the prose becomes an inline citation button.
    await userEvent.click(screen.getByRole('button', { name: '1' }));
    expect(onCitationClick).toHaveBeenCalledWith(source, 1);

    // The source chip below the answer opens the same target.
    await userEvent.click(screen.getByRole('button', { name: /\[1\]/ }));
    expect(onCitationClick).toHaveBeenCalledTimes(2);
  });

  it('marks a cancelled answer as partially saved', () => {
    render(
      <MessageList
        messages={[assistant({ content: 'Half an answer', status: 'cancelled' })]}
        onRetry={jest.fn()}
        onUploadClick={jest.fn()}
        endRef={endRef}
      />
    );

    expect(screen.getByText('已停止生成，部分回答已保存。')).toBeInTheDocument();
  });
});
