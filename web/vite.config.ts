import vue from '@vitejs/plugin-vue'
import fs from 'node:fs'
import path from 'node:path'
import { createLogger, defineConfig, type Logger, type LogOptions } from 'vite'

const DEFAULT_FRONTEND_PORT = 9999
const DEFAULT_API_HOST = '127.0.0.1'
/** 后端 .env 缺失或未设 PORT 时的兜底，正常运行时以 src/rag_workbench/.env 的 PORT 为准 */
const DEFAULT_API_PORT = '8080'

/**
 * 后端 .env 是端口与地址的唯一事实源，前端不再维护自己的 .env。
 * vite.config.ts 从这里读取两个键并派生前端所需的一切：
 *   PORT          → API 地址（dev 代理 target + axios baseURL）
 *   FRONTEND_PORT → Vite dev server 端口
 */
const BACKEND_ENV_FILE = path.resolve(__dirname, '../src/rag_workbench/.env')

/** 极简 .env 读取：KEY=VALUE，忽略注释与空行，剥离成对引号 */
function readEnvFile(file: string): Record<string, string> {
  const out: Record<string, string> = {}
  if (!fs.existsSync(file)) return out
  for (const raw of fs.readFileSync(file, 'utf8').split(/\r?\n/)) {
    const line = raw.trim()
    if (!line || line.startsWith('#')) continue
    const eq = line.indexOf('=')
    if (eq <= 0) continue
    const key = line.slice(0, eq).trim()
    let value = line.slice(eq + 1).trim()
    if (
      (value.startsWith('"') && value.endsWith('"')) ||
      (value.startsWith("'") && value.endsWith("'"))
    ) {
      value = value.slice(1, -1)
    }
    out[key] = value
  }
  return out
}

const ANSI = {
  reset: '\x1b[0m',
  dim: '\x1b[2m',
  debug: '\x1b[36m',
  info: '\x1b[32m',
  warn: '\x1b[33m',
  error: '\x1b[31m',
} as const

const LEVEL_LABEL: Record<'debug' | 'info' | 'warn' | 'error', string> = {
  debug: 'DEBUG',
  info: 'INFO',
  warn: 'WARN',
  error: 'ERROR',
}

function formatTimestamp(date = new Date()): string {
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}

function formatStandardLine(level: keyof typeof LEVEL_LABEL, message: string): string {
  const color = ANSI[level]
  const label = LEVEL_LABEL[level].padEnd(5)
  return `${ANSI.dim}${formatTimestamp()}${ANSI.reset} | ${color}${label}${ANSI.reset} | -        | vite     | ${message}`
}

function createStandardLogger(): Logger {
  const base = createLogger()
  const seen = new Set<string>()

  const write = (level: 'info' | 'warn' | 'error', msg: string, options?: LogOptions) => {
    if (options?.clear) {
      base.clearScreen(level)
    }
    const line = formatStandardLine(level, msg)
    if (level === 'error') {
      console.error(line)
    } else if (level === 'warn') {
      console.warn(line)
    } else {
      console.log(line)
    }
  }

  return {
    ...base,
    info: (msg, options) => write('info', msg, options),
    warn: (msg, options) => {
      base.hasWarned = true
      write('warn', msg, options)
    },
    error: (msg, options) => write('error', msg, options),
    warnOnce(msg, options) {
      if (seen.has(msg)) return
      seen.add(msg)
      base.hasWarned = true
      write('warn', msg, options)
    },
  }
}

// https://vitejs.dev/config/
export default defineConfig(() => {
  const backendEnv = readEnvFile(BACKEND_ENV_FILE)

  // 覆盖优先级：进程环境变量（VITE_* 专用名，不与后端变量冲突） > 后端 .env > 内置默认值
  const frontendPort = Number.parseInt(
    process.env.VITE_DEV_PORT || backendEnv.FRONTEND_PORT || String(DEFAULT_FRONTEND_PORT),
    10,
  )
  const apiHost = process.env.VITE_API_HOST || DEFAULT_API_HOST
  const apiPort = backendEnv.PORT || DEFAULT_API_PORT
  const apiTarget = process.env.VITE_API_URL || `http://${apiHost}:${apiPort}`

  // 写入 Vite 的 VITE_ 环境（config.env 在用户配置函数之后解析，故 dev/build 均可读到）
  process.env.VITE_API_URL = apiTarget
  process.env.VITE_DEV_PORT = String(frontendPort)

  console.log(formatStandardLine('info', `后端配置: ${BACKEND_ENV_FILE}`))
  console.log(formatStandardLine('info', `API 地址: ${apiTarget}`))

  return {
    customLogger: createStandardLogger(),
    plugins: [vue()],
    resolve: {
      alias: {
        '@': path.resolve(__dirname, './src'),
      },
    },
    build: {
      chunkSizeWarningLimit: 1000,
      rollupOptions: {
        onwarn(warning, warn) {
          // Circular chunk warning between md-editor-v3 and codemirror is benign (load-order hint)
          if (warning.code === 'CIRCULAR_CHUNK') return
          warn(warning)
        },
        output: {
          manualChunks: {
            'vue-vendor': ['vue', 'vue-router', 'pinia', '@vueuse/core'],
            'codemirror': ['codemirror', '@codemirror/view', '@codemirror/state', '@codemirror/language', '@codemirror/lang-json', '@codemirror/autocomplete', '@codemirror/commands', '@codemirror/search', '@codemirror/lint', '@codemirror/theme-one-dark'],
            'ui-vendor': ['radix-vue', 'lucide-vue-next'],
            'md-editor': ['md-editor-v3'],
          },
        },
      },
    },
    server: {
      host: '127.0.0.1', // 只监听 IPv4，避免 IPv6 权限问题
      port: frontendPort,
      strictPort: true,
      proxy: {
        '/api': {
          target: apiTarget,
          changeOrigin: true,
        },
      },
    },
  }
})
