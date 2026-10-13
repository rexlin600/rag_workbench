import fs from 'node:fs'
import path from 'node:path'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

const DEFAULT_FRONTEND_PORT = 9999
const DEFAULT_API_HOST = '127.0.0.1'
/** 后端 .env 缺失或未设 PORT 时的兜底，正常运行时以 backend/.env 的 PORT 为准 */
const DEFAULT_API_PORT = '8080'

/**
 * 后端 .env 是端口与地址的唯一事实源，前端不再维护自己的 .env：
 *   PORT          → API 地址（dev 代理 target）
 *   FRONTEND_PORT → Vite dev server 端口
 */
const BACKEND_ENV_FILE = path.resolve(__dirname, '../backend/.env')

/** 极简 .env 读取：KEY=VALUE，忽略注释与空行，剥离成对引号 */
function readEnvFile(file: string): Record<string, string> {
  const out: Record<string, string> = {}
  if (!fs.existsSync(file)) return out
  for (const raw of fs.readFileSync(file, 'utf-8').split(/\r?\n/)) {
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

export default defineConfig(() => {
  const backendEnv = readEnvFile(BACKEND_ENV_FILE)
  const frontendPort = Number.parseInt(
    process.env.VITE_DEV_PORT || backendEnv.FRONTEND_PORT || String(DEFAULT_FRONTEND_PORT),
    10,
  )
  const apiHost = process.env.VITE_API_HOST || DEFAULT_API_HOST
  const apiPort = backendEnv.PORT || DEFAULT_API_PORT
  const apiTarget = process.env.VITE_API_URL || `http://${apiHost}:${apiPort}`

  process.env.VITE_API_URL = apiTarget
  process.env.VITE_DEV_PORT = String(frontendPort)

  return {
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: { '@': path.resolve(__dirname, 'src') },
    },
    server: {
      port: frontendPort,
      proxy: {
        '/api': { target: apiTarget, changeOrigin: true },
      },
    },
    build: {
      sourcemap: false,
      chunkSizeWarningLimit: 1024,
      rollupOptions: {
        output: {
          manualChunks: {
            'vendor-react': ['react', 'react-dom', 'react-router'],
            'vendor-query': ['@tanstack/react-query', 'axios'],
            'vendor-graph': ['@antv/g6'],
            'vendor-charts': ['echarts'],
            'vendor-editor': ['@uiw/react-codemirror', '@codemirror/lang-json'],
          },
        },
      },
    },
    test: {
      environment: 'jsdom',
      globals: true,
      setupFiles: ['./src/test/setup.ts'],
      include: ['src/**/*.test.{ts,tsx}'],
    },
  }
})
