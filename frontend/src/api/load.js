/**
 * 文档加载 API
 */
import api from './client';

export const loadAPI = {
  // 使用新的功能接口
  loadDocument: (file, loaderId, splitterId, splitterParams = {}, loaderParams = {}) => {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('loader_id', loaderId);
    formData.append('splitter_id', splitterId);
    formData.append('splitter_params', JSON.stringify(splitterParams));
    formData.append('loader_params', JSON.stringify(loaderParams));
    
    return api.post('/api/function/load/document', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
      timeout: 300000, // 5分钟超时
    });
  },
  // 根据文件类型获取加载器列表
  getFileTypeLoaders: (fileType, includeDisabled = false) =>
    api.get('/api/function/load/loaders', { 
      params: { 
        file_type: fileType, 
        include_disabled: includeDisabled 
      } 
    }),
  getLoadedFiles: (page = 1, pageSize = 20) => 
    api.get('/api/load/files', { params: { page, page_size: pageSize } }),
  getLoadedFile: (fileName) => 
    api.get(`/api/load/file/${fileName}`),
  deleteLoadedFile: (fileName) => 
    api.delete(`/api/load/file/${fileName}`),
};

