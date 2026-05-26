/**
 * Axios 客户端配置
 */
import axios, { type AxiosRequestConfig } from 'axios'

export const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8080'

function redirectToLogin() {
  const pathname = window.location.pathname
  if (pathname === '/login' || pathname === '/register') {
    window.location.href = '/login'
    return
  }
  const currentPath = `${pathname}${window.location.search}`
  window.location.href = `/login?redirect=${encodeURIComponent(currentPath)}`
}

// 创建原始 axios 实例
const rawApi = axios.create({
  baseURL: API_BASE_URL,
  timeout: 300000, // 5分钟超时
})

// 请求拦截器 - 自动附加 Token
rawApi.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token')
  if (token) {
    config.headers = config.headers || {}
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// 响应拦截器 - 直接返回 data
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
      const path = window.location.pathname
      if (path !== '/login' && path !== '/register') {
        redirectToLogin()
      }
    }
    return Promise.reject(error)
  }
)

// 创建类型安全的 API 客户端
// 响应拦截器已经解包了 AxiosResponse，所以直接返回数据类型
const api = rawApi as Omit<typeof rawApi, 'get' | 'post' | 'put' | 'patch' | 'delete'> & {
  get<T = any>(url: string, config?: AxiosRequestConfig): Promise<T>
  post<T = any>(url: string, data?: any, config?: AxiosRequestConfig): Promise<T>
  put<T = any>(url: string, data?: any, config?: AxiosRequestConfig): Promise<T>
  patch<T = any>(url: string, data?: any, config?: AxiosRequestConfig): Promise<T>
  delete<T = any>(url: string, config?: AxiosRequestConfig): Promise<T>
}

export default api
