/**
 * 文档加载 API
 */
import api from './client';

export const loadAPI = {
  loadDocument: (file, loaderId, splitterId, splitterParams = {}) => {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('loader_id', loaderId);
    formData.append('splitter_id', splitterId);
    formData.append('splitter_params', JSON.stringify(splitterParams));
    
    return api.post('/api/load/document', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
      timeout: 300000, // 5分钟超时
    });
  },
  getLoadedFiles: (page = 1, pageSize = 20) => 
    api.get('/api/load/files', { params: { page, page_size: pageSize } }),
  getLoadedFile: (fileName) => 
    api.get(`/api/load/file/${fileName}`),
  deleteLoadedFile: (fileName) => 
    api.delete(`/api/load/file/${fileName}`),
};

