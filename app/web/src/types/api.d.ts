/**
 * API response types
 */

export interface ApiResponse<T = any> {
  response: T
  message: string
  code?: number
}

export interface PaginationResponse<T = any> {
  page: number
  page_size: number
  total: number
  total_pages: number
  items: T[]
}

// API Error types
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

// Toast types
export interface ToastMessage {
  id: string
  type: 'success' | 'error' | 'warning' | 'info'
  title?: string
  description?: string
  duration?: number
}

// Element utility types for DOM operations
declare interface HTMLElementWithMinValue extends HTMLElement {
  min: string | number
  max: string | number
  value: string | number
}

declare interface HTMLElementWithStyle extends HTMLElement {
  style: CSSStyleDeclaration
}