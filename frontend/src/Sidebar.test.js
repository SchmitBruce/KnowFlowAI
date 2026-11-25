import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import Sidebar from './Sidebar';

const session = { user: { id: 'u1', email: 'ada@example.com' } };

const documents = [
  {
    id: 'doc-1',
    filename: 'policy.pdf',
    status: 'ready',
    error_message: null,
  },
  {
    id: 'doc-2',
    filename: 'broken.docx',
    status: 'failed',
    error_message: 'No extractable text',
  },
];

const conversations = [
  { id: 'conv-1', title: 'Retention policy', message_count: 4 },
  { id: 'conv-2', title: 'Access review', message_count: 0 },
];

function setup(overrides = {}) {
  const props = {
    session,
    documents,
    conversations,
    activeDocumentId: null,
    activeConversationId: null,
    uploading: false,
    busyDocumentId: null,
    busy: false,
    fileInputRef: React.createRef(),
    onNewChat: jest.fn(),
    onUpload: jest.fn(),
    onSelectDocument: jest.fn(),
    onDeleteDocument: jest.fn(),
    onReindexDocument: jest.fn(),
    onLoadMoreDocuments: jest.fn(),
    onSelectConversation: jest.fn(),
    onRenameConversation: jest.fn(),
    onDeleteConversation: jest.fn(),
    onLoadMoreConversations: jest.fn(),
    onSignOut: jest.fn(),
    ...overrides,
  };
  const view = render(<Sidebar {...props} />);
  return { ...view, props };
}

describe('Sidebar documents', () => {
  it('lists documents with their indexing status and the signed-in account', () => {
    setup();

    expect(screen.getByText('policy.pdf')).toBeInTheDocument();
    expect(screen.getByText('已就绪')).toBeInTheDocument();
    expect(screen.getByText('失败')).toBeInTheDocument();
    expect(screen.getByText('ada@example.com')).toBeInTheDocument();
  });

  it('selects a document when its row is clicked', async () => {
    const { props } = setup();

    await userEvent.click(screen.getByText('policy.pdf'));

    expect(props.onSelectDocument).toHaveBeenCalledWith('doc-1');
  });

  it('deletes and reindexes through the row actions', async () => {
    const { props } = setup();

    await userEvent.click(screen.getByRole('button', { name: '删除 policy.pdf' }));
    await userEvent.click(screen.getByRole('button', { name: '重新索引 policy.pdf' }));

    expect(props.onDeleteDocument).toHaveBeenCalledWith(documents[0]);
    expect(props.onReindexDocument).toHaveBeenCalledWith('doc-1');
  });

  it('passes the chosen file to the upload handler', () => {
    const { props, container } = setup();
    const input = container.querySelector('input[type="file"]');
    const file = new File(['%PDF-1.7'], 'new.pdf', { type: 'application/pdf' });

    fireEvent.change(input, { target: { files: [file] } });

    expect(props.onUpload).toHaveBeenCalledWith(file);
  });
});

describe('Sidebar conversations', () => {
  it('selects a conversation and shows its message count', async () => {
    const { props } = setup();

    expect(screen.getByText('4')).toBeInTheDocument();
    await userEvent.click(screen.getByText('Retention policy'));

    expect(props.onSelectConversation).toHaveBeenCalledWith('conv-1');
  });

  it('renames a conversation with the keyboard', async () => {
    const { props } = setup();

    await userEvent.click(screen.getByRole('button', { name: '重命名 Retention policy' }));
    const input = screen.getByLabelText('重命名 Retention policy');
    await userEvent.clear(input);
    await userEvent.type(input, 'Retention review{Enter}');

    expect(props.onRenameConversation).toHaveBeenCalledWith('conv-1', 'Retention review');
    expect(
      screen.queryByRole('textbox', { name: '重命名 Retention policy' })
    ).not.toBeInTheDocument();
  });

  it('cancels a rename with Escape', async () => {
    const { props } = setup();

    await userEvent.click(screen.getByRole('button', { name: '重命名 Retention policy' }));
    await userEvent.type(screen.getByLabelText('重命名 Retention policy'), 'ignored{Escape}');

    expect(props.onRenameConversation).not.toHaveBeenCalled();
    expect(
      screen.queryByRole('textbox', { name: '重命名 Retention policy' })
    ).not.toBeInTheDocument();
  });

  it('does not save an empty title', async () => {
    const { props } = setup();

    await userEvent.click(screen.getByRole('button', { name: '重命名 Retention policy' }));
    const input = screen.getByLabelText('重命名 Retention policy');
    await userEvent.clear(input);
    await userEvent.type(input, '   {Enter}');

    expect(props.onRenameConversation).not.toHaveBeenCalled();
  });

  it('deletes a conversation from its row action', async () => {
    const { props } = setup();

    await userEvent.click(screen.getByRole('button', { name: '删除 Access review' }));

    expect(props.onDeleteConversation).toHaveBeenCalledWith(conversations[1]);
  });

  it('disables mutations while a stream is running', () => {
    setup({ busy: true });

    expect(screen.getByRole('button', { name: /新建对话/ })).toBeDisabled();
    expect(screen.getByRole('button', { name: '删除 policy.pdf' })).toBeDisabled();
  });
});

describe('Sidebar pagination', () => {
  it('hides the load-more buttons when everything is loaded', () => {
    setup();

    expect(
      screen.queryByRole('button', { name: '加载更多文档' })
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: '加载更多会话' })
    ).not.toBeInTheDocument();
  });

  it('asks for the next page of both lists', async () => {
    const { props } = setup({ hasMoreDocuments: true, hasMoreConversations: true });

    await userEvent.click(screen.getByRole('button', { name: '加载更多文档' }));
    await userEvent.click(screen.getByRole('button', { name: '加载更多会话' }));

    expect(props.onLoadMoreDocuments).toHaveBeenCalledTimes(1);
    expect(props.onLoadMoreConversations).toHaveBeenCalledTimes(1);
  });

  it('disables the button while its page is loading', () => {
    setup({ hasMoreDocuments: true, loadingMore: 'documents' });

    expect(screen.getByRole('button', { name: '加载中…' })).toBeDisabled();
  });

  it('shows why a document failed to index', () => {
    setup();

    expect(screen.getByText('No extractable text')).toBeInTheDocument();
  });
});
