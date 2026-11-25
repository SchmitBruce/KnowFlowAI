import { api } from './auth';
import { apiUrl } from './config';

export async function listDocuments({ page = 1, pageSize = 50, query = '', fileType = '' } = {}) {
  const response = await api.get(apiUrl('/api/documents'), {
    params: {
      page,
      page_size: pageSize,
      ...(query ? { q: query } : {}),
      ...(fileType ? { file_type: fileType } : {}),
    },
  });
  return response.data;
}

export async function getDocumentStats() {
  const response = await api.get(apiUrl('/api/documents/stats'));
  return response.data;
}

export async function getDocumentPreview(documentId) {
  const response = await api.get(apiUrl(`/api/documents/${documentId}/preview`));
  return response.data;
}

export async function generateQuiz({ documentId = null, count = 5, difficulty = 'medium' } = {}) {
  const response = await api.post(apiUrl('/api/quiz/generate'), {
    document_id: documentId,
    count,
    difficulty,
  });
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

export async function listConversations({ limit = 50, offset = 0 } = {}) {
  const response = await api.get(apiUrl('/api/chat/'), {
    params: { limit, offset },
  });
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
