/// <reference types="vite/client" />

declare module '*.vue' {
  import type { DefineComponent } from 'vue'
  const component: DefineComponent<{}, {}, any>
  export default component
}

// Add module declarations for @ paths
declare module '@/composables/*' {
  export function useToast(): any
}

declare module '@/components/ui/*' {
  import type { DefineComponent } from 'vue'
  const component: DefineComponent<{}, {}, any>
  export default component
}

declare module '@/services/*' {
  export const createApi: any
  export const updateApi: any
  export const deleteApi: any
  export const getApi: any
}

declare module '@/types/*' {
  export interface ApiError {
    response?: {
      data?: {
        detail?: string
        message?: string
      }
      status?: number
    }
    message?: string
    code?: number
  }
}