/**
 * API 统一导出
 */
import { chunkAPI } from './chunk';
import { embedAPI } from './embed';
import { loadAPI } from './load';
import { parseAPI } from './parse';
import { searchAPI } from './search';
import { vectorAPI } from './vector';

export { chunkAPI } from './chunk';
export { configAPI } from './config';
export { embedAPI } from './embed';
export { loadAPI } from './load';
export { manageAPI } from './manage';
export { parseAPI } from './parse';
export { searchAPI } from './search';
export { vectorAPI } from './vector';

// 为了向后兼容，保留 functionAPI
export const functionAPI = {
  ...parseAPI,
  ...loadAPI,
  ...chunkAPI,
  ...embedAPI,
  ...vectorAPI,
  ...searchAPI,
};

