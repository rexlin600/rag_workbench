/// <reference types="vite/client" />

declare module '*.vue' {
  import type { DefineComponent } from 'vue'
  const component: DefineComponent<Record<string, unknown>, Record<string, unknown>, any>
  export default component
}

interface ImportMetaEnv {
  /** 由 vite.config.ts 从后端 .env 的 PORT 派生后注入 */
  readonly VITE_API_URL?: string
  /** 由 vite.config.ts 从后端 .env 的 FRONTEND_PORT 派生后注入 */
  readonly VITE_DEV_PORT?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
