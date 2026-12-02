import { api, buildAuthHeader, clearSession, getAccessToken } from './auth';
import { apiUrl } from './config';

export async function listDocuments({
  page = 1,
  pageSize = 20,
  query = '',
  fileType = '',
  category = '',
  uncategorized = false,
  tags = [],
  status = '',
  hasSummary = null,
} = {}) {
  // URLSearchParams keeps the multi-value tags contract intact: every tag is
  // appended under the same key so the server receives an AND list.
  const params = new URLSearchParams();
  params.set('page', String(page));
  params.set('page_size', String(pageSize));
  if (query) params.set('q', query);
  if (fileType) params.set('file_type', fileType);
  if (uncategorized) {
    params.set('uncategorized', 'true');
  } else if (category) {
    params.set('category', category);
  }
  if (Array.isArray(tags)) {
    tags.filter(Boolean).forEach((tag) => params.append('tags', tag));
  }
  if (status) params.set('status', status);
  if (hasSummary === true) params.set('has_summary', 'true');
  else if (hasSummary === false) params.set('has_summary', 'false');
  const response = await api.get(apiUrl('/api/documents'), { params });
  return response.data;
}

export async function getDocumentStats() {
  const response = await api.get(apiUrl('/api/documents/stats'));
  return response.data;
}

export async function getWorkspaceOverview() {
  const response = await api.get(apiUrl('/api/workspace/overview'));
  return response.data;
}

export async function getDocumentPreview(documentId, { mode } = {}) {
  // Reader mode asks the backend for every page without the preview character
  // cap; the default call stays argument-free for the existing preview drawer.
  const config = mode ? { params: { mode } } : undefined;
  const response = await api.get(apiUrl(`/api/documents/${documentId}/preview`), config);
  return response.data;
}

function hasOwn(object, key) {
  return Object.prototype.hasOwnProperty.call(object, key);
}

/**
 * Normalize the quiz payload so both the T6 camelCase callers and the older
 * documentId/count/difficulty callers reach the same snake_case endpoint.
 */
function buildQuizPayload(payload = {}) {
  const body = {};
  const sourceType = payload.source_type ?? payload.sourceType;
  const documentId = payload.document_id ?? payload.documentId;
  const customText = payload.custom_text ?? payload.customText;
  const questionTypes = payload.question_types ?? payload.questionTypes;
  const hasTimeLimit =
    hasOwn(payload, 'time_limit_seconds') || hasOwn(payload, 'timeLimitSeconds');
  const timeLimit = hasOwn(payload, 'time_limit_seconds')
    ? payload.time_limit_seconds
    : payload.timeLimitSeconds;

  if (sourceType !== undefined) body.source_type = sourceType;
  if (documentId !== undefined) body.document_id = documentId || null;
  if (customText !== undefined) body.custom_text = customText;
  if (payload.count !== undefined) body.count = payload.count;
  if (payload.difficulty !== undefined) body.difficulty = payload.difficulty;
  if (questionTypes !== undefined) body.question_types = questionTypes;
  if (hasTimeLimit) body.time_limit_seconds = timeLimit ?? null;
  if (payload.provider !== undefined) body.provider = payload.provider;
  const abandonActive = payload.abandon_active ?? payload.abandonActive;
  if (abandonActive !== undefined) body.abandon_active = Boolean(abandonActive);
  return body;
}

export async function generateQuiz(payload = {}) {
  const response = await api.post(apiUrl('/api/quiz/generate'), buildQuizPayload(payload));
  return response.data;
}

export async function listQuizzes() {
  const response = await api.get(apiUrl('/api/quiz'));
  return response.data;
}

export async function deleteQuiz(quizId) {
  await api.delete(apiUrl(`/api/quiz/${quizId}`));
}

export async function getQuizStats() {
  const response = await api.get(apiUrl('/api/quiz/stats'));
  return response.data;
}

export async function startQuizAttempt(quizId, { abandonActive = false } = {}) {
  const response = await api.post(apiUrl(`/api/quiz/${quizId}/attempts`), {
    abandon_active: Boolean(abandonActive),
  });
  return response.data;
}

export async function getActiveQuizAttempt() {
  const response = await api.get(apiUrl('/api/quiz/attempts/active'));
  return response.data || null;
}

export async function getQuizAttempt(attemptId) {
  const response = await api.get(apiUrl(`/api/quiz/attempts/${attemptId}`));
  return response.data;
}

function buildAttemptPatch(payload = {}) {
  const body = {};
  if (payload.answers !== undefined) body.answers = payload.answers;
  const currentIndex = payload.current_index ?? payload.currentIndex;
  if (currentIndex !== undefined) body.current_index = currentIndex;
  const visitedIndices = payload.visited_indices ?? payload.visitedIndices;
  if (visitedIndices !== undefined) body.visited_indices = visitedIndices;
  const activeSeconds = payload.active_seconds ?? payload.activeSeconds;
  if (activeSeconds !== undefined) body.active_seconds = activeSeconds;
  return body;
}

export async function patchQuizAttempt(attemptId, payload = {}) {
  const response = await api.patch(
    apiUrl(`/api/quiz/attempts/${attemptId}`),
    buildAttemptPatch(payload)
  );
  return response.data;
}

export async function submitQuizAttempt(attemptId, payload = {}) {
  const body = { reason: payload.reason || 'manual' };
  if (payload.answers !== undefined) body.answers = payload.answers;
  const activeSeconds = payload.active_seconds ?? payload.activeSeconds;
  if (activeSeconds !== undefined) body.active_seconds = activeSeconds;
  const response = await api.post(apiUrl(`/api/quiz/attempts/${attemptId}/submit`), body);
  return response.data;
}

export async function abandonQuizAttempt(attemptId) {
  const response = await api.post(apiUrl(`/api/quiz/attempts/${attemptId}/abandon`));
  return response.data;
}

export async function uploadDocument(file) {
  const formData = new FormData();
  formData.append('file', file);
  const response = await api.post(apiUrl('/api/documents/upload'), formData, {
    timeout: 120000,
  });
  return response.data;
}

export async function deleteDocument(documentId) {
  await api.delete(apiUrl(`/api/documents/${documentId}`));
}

export async function reindexDocument(documentId) {
  const response = await api.post(apiUrl(`/api/documents/${documentId}/reindex`));
  return response.data;
}

export async function updateDocumentMetadata(documentId, { category, tags } = {}) {
  // Only send the fields the caller passed: an undefined category must not
  // clear a value the user did not touch (the backend keys off provided fields).
  const payload = {};
  if (category !== undefined) payload.category = category;
  if (tags !== undefined) payload.tags = tags;
  const response = await api.patch(apiUrl(`/api/documents/${documentId}`), payload);
  return response.data;
}

export async function saveDocumentSummary(documentId, { fullSummary, keyInsights } = {}) {
  // Saving overwrites the stored draft; generation itself never writes (T5).
  const response = await api.put(apiUrl(`/api/documents/${documentId}/summary`), {
    full_summary: fullSummary,
    key_insights: keyInsights,
  });
  return response.data;
}

export async function deleteDocumentSummary(documentId) {
  const response = await api.delete(apiUrl(`/api/documents/${documentId}/summary`));
  return response.data;
}

export async function renameDocumentCategory(oldName, newName) {
  const response = await api.post(apiUrl('/api/documents/categories/rename'), {
    old_name: oldName,
    new_name: newName,
  });
  return response.data;
}

/**
 * Download the stored original file through the authenticated file endpoint.
 *
 * A Blob round-trip (instead of a plain link) is required because the endpoint
 * is Bearer-protected: a raw <a href> would load without the Authorization
 * header and 401. The temporary object URL is revoked on every exit path.
 */
export async function downloadDocumentFile(documentId, filename) {
  const response = await fetch(apiUrl(`/api/documents/${documentId}/file?download=1`), {
    headers: buildAuthHeader(getAccessToken()),
  });
  if (response.status === 401) {
    clearSession('expired');
    throw new Error('登录状态已过期，请重新登录。');
  }
  if (!response.ok) {
    let detail = '';
    try {
      const body = await response.json();
      if (body && typeof body.detail === 'string') detail = body.detail;
    } catch {
      detail = '';
    }
    throw new Error(detail || `下载失败（${response.status}）。`);
  }
  const blob = await response.blob();
  const objectUrl = URL.createObjectURL(blob);
  try {
    const link = document.createElement('a');
    link.href = objectUrl;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
}

/**
 * List conversations one page at a time.
 *
 * The backend still pages by `limit`/`offset`; the sidebar contract is
 * page-based, so those two are derived here. Legacy callers that pass
 * `limit`/`offset` directly keep working.
 */
export async function listConversations({
  page = 1,
  pageSize = 20,
  query = '',
  limit,
  offset,
} = {}) {
  const size = Number.isFinite(pageSize) && pageSize > 0 ? Math.floor(pageSize) : 20;
  const safePage = Number.isFinite(page) && page > 0 ? Math.floor(page) : 1;
  const params = {
    limit: limit ?? size,
    offset: offset ?? (safePage - 1) * size,
  };
  if (query) params.q = query;
  const response = await api.get(apiUrl('/api/chat/'), { params });
  return response.data;
}

export async function getChatModels() {
  const response = await api.get(apiUrl('/api/chat/models'));
  return response.data;
}

export async function getConversation(conversationId) {
  const response = await api.get(apiUrl(`/api/chat/${conversationId}`));
  return response.data;
}

export async function renameConversation(conversationId, title) {
  const response = await api.patch(apiUrl(`/api/chat/${conversationId}`), { title });
  return response.data;
}

export async function deleteConversation(conversationId) {
  await api.delete(apiUrl(`/api/chat/${conversationId}`));
}
