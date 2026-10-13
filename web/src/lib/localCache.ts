/**
 * localCache — 决策 #14：稳定公共数据的 localStorage SWR 层。
 *
 * 带 TTL 的 localStorage 封装：JSON 序列化，损坏/越界/超期一律按 miss 容错处理。
 * 存储键统一前缀 `rwb:cache:`，避免与其他 localStorage 使用方冲突。
 */

const PREFIX = 'rwb:cache:'

interface CacheEnvelope<T> {
  /** 写入时间戳（ms） */
  ts: number
  /** TTL 时长（ms）；0 表示不过期 */
  ttl: number
  value: T
}

function isStorageAvailable(): boolean {
  try {
    if (typeof window === 'undefined' || !window.localStorage) return false
    const probe = `${PREFIX}__probe__`
    window.localStorage.setItem(probe, '1')
    window.localStorage.removeItem(probe)
    return true
  } catch {
    return false
  }
}

/** 读取缓存：未命中/超期/JSON 损坏返回 undefined（并顺手清掉坏值）。 */
export function cacheGet<T = unknown>(key: string): T | undefined {
  if (!isStorageAvailable()) return undefined
  try {
    const raw = window.localStorage.getItem(PREFIX + key)
    if (!raw) return undefined
    let env: CacheEnvelope<T>
    try {
      env = JSON.parse(raw) as CacheEnvelope<T>
    } catch {
      window.localStorage.removeItem(PREFIX + key)
      return undefined
    }
    if (typeof env?.ts !== 'number' || !('value' in env)) {
      window.localStorage.removeItem(PREFIX + key)
      return undefined
    }
    if (env.ttl > 0 && Date.now() - env.ts > env.ttl) {
      window.localStorage.removeItem(PREFIX + key)
      return undefined
    }
    return env.value
  } catch {
    // 读取/删除时 QuotaExceeded 等异常一律按 miss 处理
    return undefined
  }
}

/** 写入缓存：value 支持 undefined 语义时由调用方保证；写失败静默降级。 */
export function cacheSet<T>(key: string, value: T, ttlMs = 0): void {
  if (!isStorageAvailable()) return
  try {
    const env: CacheEnvelope<T> = { ts: Date.now(), ttl: ttlMs, value }
    window.localStorage.setItem(PREFIX + key, JSON.stringify(env))
  } catch {
    // 序列化失败或配额已满：静默降级（缓存是纯加速层，不阻塞主流程）
  }
}

/** 清除单键或全部本应用缓存（key 省略时清空 rwb:cache:* 前缀）。 */
export function cacheClear(key?: string): void {
  if (!isStorageAvailable()) return
  try {
    if (key) {
      window.localStorage.removeItem(PREFIX + key)
      return
    }
    const doomed: string[] = []
    for (let i = 0; i < window.localStorage.length; i += 1) {
      const k = window.localStorage.key(i)
      if (k?.startsWith(PREFIX)) doomed.push(k)
    }
    for (const k of doomed) window.localStorage.removeItem(k)
  } catch {
    /* 容错 */
  }
}
