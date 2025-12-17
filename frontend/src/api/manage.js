/**
 * 配置管理 API（数据库操作）
 */
import api from './client';

export const manageAPI = {
  // 加载器列表查询（按文件类型分组）
  getLoadersByFileType: (includeDisabled = false) =>
    api.get('/api/manage/load-config/loaders', { 
      params: { 
        include_disabled: includeDisabled 
      } 
    }),
  
  // 启用/禁用加载器
  toggleLoader: (loaderCode, enable) =>
    api.post(`/api/manage/load-config/loaders/${loaderCode}/toggle`, { enable }),
  
  // 策略列表查询（按分类分组）
  getStrategiesByCategory: (includeDisabled = false) =>
    api.get('/api/manage/chunk-config/strategies', { 
      params: { 
        include_disabled: includeDisabled 
      } 
    }),
  
  // 启用/禁用策略
  toggleStrategy: (strategyCode, enable) =>
    api.post(`/api/manage/chunk-config/strategies/${strategyCode}/toggle`, { enable }),
};
