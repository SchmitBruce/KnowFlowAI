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

    expect(screen.getByRole('heading', { name: 'Document Chatbot' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /upload a document/i })).toBeInTheDocument();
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

    expect(screen.getByRole('status')).toHaveTextContent('Loading conversation…');
    expect(screen.queryByRole('button', { name: /upload a document/i })).toBeNull();
    expect(screen.queryByRole('heading', { name: 'Document Chatbot' })).toBeNull();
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
    expect(screen.getByText('p. 2')).toBeInTheDocument();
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
            error: 'The answer could not be generated.',
            question: 'What is the retention period?',
          },
        ]}
        onRetry={onRetry}
        onUploadClick={jest.fn()}
        endRef={endRef}
      />
    );

    expect(screen.getByRole('alert')).toHaveTextContent('The answer could not be generated.');
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(onRetry).toHaveBeenCalledWith('What is the retention period?');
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

    expect(screen.getByText('Generation stopped. The partial answer was saved.')).toBeInTheDocument();
  });
});
