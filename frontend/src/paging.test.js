import { listConversations, listDocuments } from './data';
import {
  CONVERSATION_PAGE_SIZE,
  DOCUMENT_PAGE_SIZE,
  MAX_LOADED_PAGES,
  loadConversationPages,
  loadDocumentPages,
} from './paging';

jest.mock('./data', () => ({
  listDocuments: jest.fn(),
  listConversations: jest.fn(),
}));

function document(id) {
  return { id, filename: `${id}.pdf`, status: 'ready' };
}

beforeEach(() => {
  jest.clearAllMocks();
});

describe('document paging', () => {
  it('refetches every loaded page so a refresh cannot shrink the list', async () => {
    listDocuments.mockImplementation(async ({ page }) => ({
      documents: [document(`p${page}-a`), document(`p${page}-b`)],
      total: 5,
    }));

    const result = await loadDocumentPages(3);

    expect(listDocuments.mock.calls).toEqual([
      [{ page: 1, pageSize: DOCUMENT_PAGE_SIZE }],
      [{ page: 2, pageSize: DOCUMENT_PAGE_SIZE }],
      [{ page: 3, pageSize: DOCUMENT_PAGE_SIZE }],
    ]);
    expect(result.documents.map((item) => item.id)).toEqual([
      'p1-a',
      'p1-b',
      'p2-a',
      'p2-b',
      'p3-a',
      'p3-b',
    ]);
    expect(result.total).toBe(5);
  });

  it('drops a row that shifted into two pages between requests', async () => {
    listDocuments
      .mockResolvedValueOnce({ documents: [document('new')], total: 2 })
      .mockResolvedValueOnce({ documents: [document('new'), document('old')], total: 2 });

    const result = await loadDocumentPages(2);

    expect(result.documents.map((item) => item.id)).toEqual(['new', 'old']);
  });

  it('never requests more than the loaded-page cap', async () => {
    listDocuments.mockResolvedValue({ documents: [], total: 0 });

    await loadDocumentPages(MAX_LOADED_PAGES + 5);

    expect(listDocuments).toHaveBeenCalledTimes(MAX_LOADED_PAGES);
  });

  it('falls back to a single page for a nonsensical count', async () => {
    listDocuments.mockResolvedValue({ documents: [document('only')], total: 1 });

    const result = await loadDocumentPages(0);

    expect(listDocuments).toHaveBeenCalledTimes(1);
    expect(result.documents).toHaveLength(1);
  });
});

describe('conversation paging', () => {
  it('pages by offset so the sidebar can grow past one page', async () => {
    listConversations.mockImplementation(async ({ offset }) => ({
      conversations: [{ id: `c${offset}`, title: `Thread ${offset}` }],
      total: 3,
    }));

    const result = await loadConversationPages(2);

    expect(listConversations.mock.calls).toEqual([
      [{ limit: CONVERSATION_PAGE_SIZE, offset: 0 }],
      [{ limit: CONVERSATION_PAGE_SIZE, offset: CONVERSATION_PAGE_SIZE }],
    ]);
    expect(result.conversations.map((item) => item.id)).toEqual([
      `c0`,
      `c${CONVERSATION_PAGE_SIZE}`,
    ]);
    expect(result.total).toBe(3);
  });
});
