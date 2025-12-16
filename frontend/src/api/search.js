/**
 * 相似度检索 API
 */
import api from './client';

export const searchAPI = {
  searchVectors: (data) => api.post('/api/retrieval/search', data),
};

