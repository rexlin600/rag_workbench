/**
 * 统一 localStorage 访问层
 *
 * 所有业务 key 使用 `ragwb:` 前缀，避免与第三方脚本或未来子域名冲突。
 * auth token (`access_token`) 由认证中间件管理，不走此层。
 */

import { createLogger } from '@/utils/logger'

const logger = createLogger('appStorage')

const APP_PREFIX = 'ragwb:'

function prefixed(k: string): string {
  return APP_PREFIX + k
}

export const appStorage = {
  getItem(k: string): string | null {
    return localStorage.getItem(prefixed(k))
  },
  setItem(k: string, v: string): void {
    try {
      localStorage.setItem(prefixed(k), v)
    } catch (e) {
      logger.warn('[appStorage] setItem failed (quota exceeded?):', prefixed(k), e)
    }
  },
  removeItem(k: string): void {
    localStorage.removeItem(prefixed(k))
  },
}

export const STORAGE_KEYS = {
  SELECTED_SESSION:  'selected_session_id',
  LAST_QUESTION:     'last_question',
  PENDING_QUESTION:  'pending_question',
  ACTIVE_TASKS:      'active_tasks',
  KB_HEADER_CACHE:   'kb_header_cache',
} as const
