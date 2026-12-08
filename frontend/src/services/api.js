import axios from 'axios';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/+$/, '');

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 45000,
  headers: {
    'Content-Type': 'application/json',
  },
});

export function extractApiError(error) {
  if (error?.response?.data?.detail) {
    return typeof error.response.data.detail === 'string'
      ? error.response.data.detail
      : JSON.stringify(error.response.data.detail);
  }
  if (error?.response?.data?.error) {
    return error.response.data.error;
  }
  if (error?.message) {
    return error.message;
  }
  return 'An unexpected network or server error occurred.';
}

export const driveApi = {
  getStatus: () => apiClient.get('/api/drive/status').then((r) => r.data),
  connect: () => apiClient.post('/api/drive/connect').then((r) => r.data),
  disconnect: () => apiClient.post('/api/drive/disconnect').then((r) => r.data),
  sync: (force = false) =>
    apiClient.post('/api/drive/sync', { force }, { timeout: 300000 }).then((r) => r.data),
};

export const chatApi = {
  sendMessage: (query, sessionId = 'default', includeRetrievalTrace = true) =>
    apiClient
      .post('/api/chat', {
        query,
        session_id: sessionId,
        include_retrieval_trace: includeRetrievalTrace,
      })
      .then((r) => r.data),
  getHistory: (sessionId = 'default') =>
    apiClient.get('/api/chat/history', { params: { session_id: sessionId } }).then((r) => r.data),
  clearHistory: (sessionId = 'default') =>
    apiClient.delete('/api/chat/history', { params: { session_id: sessionId } }).then((r) => r.data),
};

export const documentsApi = {
  list: (params) => apiClient.get('/api/documents', { params }).then((r) => r.data),
  getById: (recordId) => apiClient.get(`/api/documents/${encodeURIComponent(recordId)}`).then((r) => r.data),
  search: (params) => apiClient.get('/api/documents/search', { params }).then((r) => r.data),
};

export const analyticsApi = {
  getSummary: () => apiClient.get('/api/analytics/summary').then((r) => r.data),
  getMonthly: () => apiClient.get('/api/analytics/monthly').then((r) => r.data),
  getDaily: (params) => apiClient.get('/api/analytics/daily', { params }).then((r) => r.data),
  getWeekday: () => apiClient.get('/api/analytics/weekday').then((r) => r.data),
  getCategory: () => apiClient.get('/api/analytics/category').then((r) => r.data),
};

export const systemApi = {
  getHealth: () => apiClient.get('/api/health').then((r) => r.data),
  getStatus: () => apiClient.get('/api/system/status').then((r) => r.data),
};
