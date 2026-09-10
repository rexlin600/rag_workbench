import vue from '@vitejs/plugin-vue'
import path from 'node:path'
import { createLogger, defineConfig, loadEnv, type Logger, type LogOptions } from 'vite'

const DEFAULT_FRONTEND_PORT = 9999
const DEFAULT_API_URL = 'http://127.0.0.1:8080'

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
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'VITE_')
  const frontendPort = Number.parseInt(env.VITE_DEV_PORT || String(DEFAULT_FRONTEND_PORT), 10)
  const apiTarget = env.VITE_API_URL || DEFAULT_API_URL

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
