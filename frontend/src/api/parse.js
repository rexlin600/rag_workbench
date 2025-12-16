/**
 * 文档解析 API
 */
import api from './client';

export const parseAPI = {
  uploadFile: (file) => {
    const formData = new FormData();
    formData.append('file', file);
    return api.post('/api/parse/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
  },
  parseDocument: (data) => api.post('/api/parse/document', data),
};

