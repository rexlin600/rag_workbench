/**
 * API 调用 Composables
 */
import { ref } from 'vue'

export function useApi<T = any>(apiFunction: (...args: any[]) => Promise<T>) {
  const loading = ref(false)
  const error = ref<Error | null>(null)
  const data = ref<T | null>(null)

  const execute = async (...args: any[]) => {
    loading.value = true
    error.value = null
    try {
      const result = await apiFunction(...args)
      data.value = result
      return result
    } catch (err) {
      error.value = err as Error
      throw err
    } finally {
      loading.value = false
    }
  }

  return { loading, error, data, execute }
}
