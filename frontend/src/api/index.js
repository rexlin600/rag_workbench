/**
 * API 统一导出
 */
import { parseAPI } from './parse';
import { loadAPI } from './load';
import { chunkAPI } from './chunk';
import { embedAPI } from './embed';
import { vectorAPI } from './vector';
import { searchAPI } from './search';

export { configAPI } from './config';
export { parseAPI } from './parse';
export { loadAPI } from './load';
export { chunkAPI } from './chunk';
export { embedAPI } from './embed';
export { vectorAPI } from './vector';
export { searchAPI } from './search';

// 为了向后兼容，保留 functionAPI
export const functionAPI = {
  ...parseAPI,
  ...loadAPI,
  ...chunkAPI,
  ...embedAPI,
  ...vectorAPI,
  ...searchAPI,
};

