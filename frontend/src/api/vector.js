/**
 * 向量存储 API
 */
import api from './client';

export const vectorAPI = {
  storeVectors: (data) => api.post('/api/vector/store', data),
  getVectorCollections: (page = 1, pageSize = 20) => 
    api.get('/api/vector/collections', { params: { page, page_size: pageSize } }),
};

