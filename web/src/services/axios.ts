/**
 * Axios 客户端配置
 */
import axios, { type AxiosRequestConfig } from 'axios'

// 由 vite.config.ts 从后端 .env 的 PORT 派生 VITE_API_URL；兜底 8080 仅在后端 .env 不可用时生效
export const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8080'

// 创建原始 axios 实例
const rawApi = axios.create({
  baseURL: API_BASE_URL,
  timeout: 300000, // 5分钟超时
})

// 响应拦截器 - 直接返回 data
rawApi.interceptors.response.use(
  (response) => response.data,
  (error) => Promise.reject(error),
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
