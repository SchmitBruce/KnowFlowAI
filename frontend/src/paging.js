// The API caps a page at 100 rows, so the sidebar never asks for "everything":
// it asks for N pages of a fixed size and tracks how many it has loaded.
//
// Refreshing used to request one page sized to the number of rows already on
// screen. Once that number passed the cap, the extra rows silently disappeared
// from the sidebar on the next upload or delete, so paging goes through here.

import { listConversations, listDocuments } from './data';

export const DOCUMENT_PAGE_SIZE = 20;
export const CONVERSATION_PAGE_SIZE = 30;
// Upper bound on the pages the sidebar holds at once, which is also the most
// requests a single refresh can cost.
export const MAX_LOADED_PAGES = 10;

function dedupeById(items) {
  const seen = new Set();
  const unique = [];
  for (const item of items) {
    if (seen.has(item.id)) continue;
    seen.add(item.id);
    unique.push(item);
  }
  return unique;
}

function clampPageCount(pageCount) {
  const requested = Math.floor(Number(pageCount) || 1);
  return Math.min(Math.max(1, requested), MAX_LOADED_PAGES);
}

/**
 * Fetch the first `pageCount` document pages as one list.
 *
 * Pages are refetched instead of appended by offset because the server orders
 * newest first: a document created between two requests shifts a row from one
 * page into the next and would be listed twice. `dedupeById` absorbs the shift.
 */
export async function loadDocumentPages(pageCount) {
  const count = clampPageCount(pageCount);
  const pages = await Promise.all(
    Array.from({ length: count }, (_, index) =>
      listDocuments({ page: index + 1, pageSize: DOCUMENT_PAGE_SIZE })
    )
  );
  return {
    documents: dedupeById(pages.flatMap((page) => page.documents || [])),
    total: pages[0] ? pages[0].total || 0 : 0,
  };
}

/** Fetch the first `pageCount` conversation pages as one list. */
export async function loadConversationPages(pageCount, { query = '' } = {}) {
  const count = clampPageCount(pageCount);
  const pages = await Promise.all(
    Array.from({ length: count }, (_, index) => {
      const params = {
        limit: CONVERSATION_PAGE_SIZE,
        offset: index * CONVERSATION_PAGE_SIZE,
      };
      if (query) params.query = query;
      return listConversations(params);
    })
  );
  return {
    conversations: dedupeById(pages.flatMap((page) => page.conversations || [])),
    total: pages[0] ? pages[0].total || 0 : 0,
  };
}
