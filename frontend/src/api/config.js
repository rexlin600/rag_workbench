/**
 * 配置管理 API
 */
import api from './client';

export const configAPI = {
  // 查询接口
  getDocumentTypes: (includeDisabled = false) => 
    api.get('/api/config/document-types', { params: { include_disabled: includeDisabled } }),
  getParsingTools: (fileType, includeDisabled = false) => 
    api.get('/api/config/parsing-tools', { params: { file_type: fileType, include_disabled: includeDisabled } }),
  getChunkingStrategies: (includeDisabled = false) => 
    api.get('/api/config/chunking-strategies', { params: { include_disabled: includeDisabled } }),
  getEmbeddingModels: (provider, includeDisabled = false) => 
    api.get('/api/config/embedding-models', { params: { provider, include_disabled: includeDisabled } }),
  getRerankModels: (provider, includeDisabled = false) => 
    api.get('/api/config/rerank-models', { params: { provider, include_disabled: includeDisabled } }),
  getVectorDatabases: (includeDisabled = false) => 
    api.get('/api/config/vector-databases', { params: { include_disabled: includeDisabled } }),
  getLoadingConfig: (includeDisabled = false) => 
    api.get('/api/config/loading-config', { params: { include_disabled: includeDisabled } }),
  getFileTypeLoaders: (fileType, includeDisabled = false) => 
    api.get('/api/config/file-type-loaders', { params: { file_type: fileType, include_disabled: includeDisabled } }),
  getFileTypeSplitters: (fileType, loaderId, includeDisabled = false) => 
    api.get('/api/config/file-type-splitters', { params: { file_type: fileType, loader_id: loaderId, include_disabled: includeDisabled } }),
  
  // 启用/禁用接口
  enableDocumentType: (data) => api.post('/api/config/document-types/enable', data),
  disableDocumentType: (data) => api.post('/api/config/document-types/disable', data),
  enableParsingTool: (data) => api.post('/api/config/parsing-tools/enable', data),
  disableParsingTool: (data) => api.post('/api/config/parsing-tools/disable', data),
  enableChunkingStrategy: (data) => api.post('/api/config/chunking-strategies/enable', data),
  disableChunkingStrategy: (data) => api.post('/api/config/chunking-strategies/disable', data),
  enableEmbeddingModel: (data) => api.post('/api/config/embedding-models/enable', data),
  disableEmbeddingModel: (data) => api.post('/api/config/embedding-models/disable', data),
  enableRerankModel: (data) => api.post('/api/config/rerank-models/enable', data),
  disableRerankModel: (data) => api.post('/api/config/rerank-models/disable', data),
  enableVectorDatabase: (data) => api.post('/api/config/vector-databases/enable', data),
  disableVectorDatabase: (data) => api.post('/api/config/vector-databases/disable', data),
  enableLoader: (data) => api.post('/api/config/loading-config/loaders/enable', data),
  disableLoader: (data) => api.post('/api/config/loading-config/loaders/disable', data),
  updateLoaderParams: (data) => api.post('/api/config/loading-config/loaders/params', data),
  updateSplitterParams: (data) => api.post('/api/config/loading-config/splitters/params', data),
  updateLoaderChunkingParams: (data) => api.post('/api/config/loading-config/loaders/chunking-params', data), // 已废弃，保留兼容性
  enableInitialChunkingStrategy: (data) => api.post('/api/config/loading-config/initial-chunking-strategies/enable', data),
  disableInitialChunkingStrategy: (data) => api.post('/api/config/loading-config/initial-chunking-strategies/disable', data),
};

