/**
 * 浏览器控制台标准日志。
 * 格式：YYYY-MM-DD HH:MM:SS | LEVEL | module | message
 * 级别着色：DEBUG 青 / INFO 绿 / WARN 黄 / ERROR 红
 */

export type LogLevel = 'DEBUG' | 'INFO' | 'WARN' | 'ERROR'

const LEVEL_STYLE: Record<LogLevel, string> = {
  DEBUG: 'color: #22d3ee; font-weight: 700',
  INFO: 'color: #16a34a; font-weight: 700',
  WARN: 'color: #ca8a04; font-weight: 700',
  ERROR: 'color: #dc2626; font-weight: 700',
}

const TIMESTAMP_STYLE = 'color: #9ca3af'
const RESET_STYLE = ''

function pad2(value: number): string {
  return String(value).padStart(2, '0')
}

export function formatLogTimestamp(date: Date = new Date()): string {
  return [
    `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`,
    `${pad2(date.getHours())}:${pad2(date.getMinutes())}:${pad2(date.getSeconds())}`,
  ].join(' ')
}

function emit(level: LogLevel, moduleName: string, args: unknown[]): void {
  const timestamp = formatLogTimestamp()
  const paddedLevel = level.padEnd(5)
  const prefix = `%c${timestamp}%c | %c${paddedLevel}%c | ${moduleName}`
  const consoleFn =
    level === 'ERROR' ? console.error : level === 'WARN' ? console.warn : level === 'DEBUG' ? console.debug : console.info

  consoleFn(prefix, TIMESTAMP_STYLE, RESET_STYLE, LEVEL_STYLE[level], RESET_STYLE, ...args)
}

export interface AppLogger {
  debug: (...args: unknown[]) => void
  info: (...args: unknown[]) => void
  warn: (...args: unknown[]) => void
  error: (...args: unknown[]) => void
}

export function createLogger(moduleName: string): AppLogger {
  return {
    debug: (...args: unknown[]) => emit('DEBUG', moduleName, args),
    info: (...args: unknown[]) => emit('INFO', moduleName, args),
    warn: (...args: unknown[]) => emit('WARN', moduleName, args),
    error: (...args: unknown[]) => emit('ERROR', moduleName, args),
  }
}
