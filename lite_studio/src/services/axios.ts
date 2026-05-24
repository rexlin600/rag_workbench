/**
 * Axios 客户端配置
 *
 * baseURL 通过 config.ts 的 getBaseURL() 动态读取，支持运行时注入。
 * 调用 configureStudio({ baseURL }) 之后再使用 api 实例即可生效。
 */
import axios, { type AxiosRequestConfig, type InternalAxiosRequestConfig } from 'axios'
import { getBaseURL } from '../config'

export function getApiBaseURL(): string {
  return getBaseURL()
}

function redirectToLogin() {
  const currentPath = `${window.location.pathname}${window.location.search}${window.location.hash}`
  const loginUrl =
    currentPath && currentPath !== '/login'
      ? `/login?redirect=${encodeURIComponent(currentPath)}`
      : '/login'
  window.location.href = loginUrl
}

// 创建原始 axios 实例 — baseURL 在每次请求时从 getBaseURL() 读取
const rawApi = axios.create({
  timeout: 300000, // 5分钟超时
})

// 请求拦截器 — 动态注入 baseURL 和 Token
rawApi.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  // 动态 baseURL：每次请求时重新读取，确保 configureStudio 调用后立即生效
  if (!config.baseURL) {
    config.baseURL = getBaseURL()
  }
  const token = localStorage.getItem('access_token')
  if (token) {
    config.headers = config.headers || {}
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// 响应拦截器 — 直接返回 data
rawApi.interceptors.response.use(
  (response) => {
    const newToken = response.headers?.['x-access-token']
    if (newToken) {
      localStorage.setItem('access_token', newToken)
    }
    return response.data
  },
  (error) => {
    if (error?.response?.status === 401) {
      localStorage.removeItem('access_token')
      localStorage.removeItem('user_info')
      if (typeof window !== 'undefined' && window.location.pathname !== '/login') {
        redirectToLogin()
      }
    }
    return Promise.reject(error)
  }
)

// 创建类型安全的 API 客户端
const api = rawApi as Omit<typeof rawApi, 'get' | 'post' | 'put' | 'patch' | 'delete'> & {
  get<T = any>(url: string, config?: AxiosRequestConfig): Promise<T>
  post<T = any>(url: string, data?: any, config?: AxiosRequestConfig): Promise<T>
  put<T = any>(url: string, data?: any, config?: AxiosRequestConfig): Promise<T>
  patch<T = any>(url: string, data?: any, config?: AxiosRequestConfig): Promise<T>
  delete<T = any>(url: string, config?: AxiosRequestConfig): Promise<T>
}

export default api
