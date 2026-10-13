/// <reference types="vite/client" />

declare module '*.vue' {
  import type { DefineComponent } from 'vue'
  const component: DefineComponent<Record<string, never>, Record<string, never>, any>
  export default component
}

// Path module declarations
declare module '@/composables/*' {
  export function useToast(): any
  export function useDebounce(): any
  export function useThrottle(): any
}

declare module '@/components/ui/*' {
  import type { DefineComponent } from 'vue'
  const component: DefineComponent<Record<string, never>, Record<string, never>, any>
  export default component
}

declare module '@/components/editors/*' {
  import type { DefineComponent } from 'vue'
  const component: DefineComponent<Record<string, never>, Record<string, never>, any>
  export default component
}

declare module '@/services/*' {
  export function createApi(): any
  export function updateApi(): any
  export function deleteApi(): any
  export function getApi(): any
  export function enableApi(): any
  export function disableApi(): any
  export function loadApi(): any
  export function embedApi(): any
  export function retrieveApi(): any
  export type PaginationResponse = any
  export type ApiResponse = any
}

declare module '@/utils/*' {
  export function formatColor(): any
  export function formatNumber(): any
  export function formatDate(): any
  export function debounce(): any
  export function throttle(): any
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
  export interface HTMLElementWithMinValue extends HTMLElement {
    min: string | number
    max: string | number
    value: string | number
  }
  export interface HTMLElementWithStyle extends HTMLElement {
    style: CSSStyleDeclaration
  }
}
