/**
 * 文档分片 API
 */
import api from './client';

export const chunkAPI = {
  chunkDocument: (data) => api.post('/api/chunk/document', data),
  getChunkFiles: (page = 1, pageSize = 20) => 
    api.get('/api/chunk/files', { params: { page, page_size: pageSize } }),
};

