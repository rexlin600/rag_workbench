/**
 * 文档嵌入 API
 */
import api from './client';

export const embedAPI = {
  generateEmbedding: (data) => api.post('/api/embed/generate', data),
  getEmbeddingFiles: (page = 1, pageSize = 20) => 
    api.get('/api/embed/files', { params: { page, page_size: pageSize } }),
};

