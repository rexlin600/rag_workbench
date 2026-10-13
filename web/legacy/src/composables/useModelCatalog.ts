/**
 * 模型目录组合式函数：按模型类型加载厂商目录，提供级联选择所需的查询能力。
 *
 * 用法（页面内）：
 *   const { providers, providerOptions, providerOf, modelsOf, findModel } = useModelCatalog('chat')
 */

import { computed, onMounted, ref } from 'vue'
import {
  getModelProviders,
  type CatalogModel,
  type CatalogProvider,
  type ModelType,
} from '@/services/ai-config/modelCatalogApi'

function globToRegExp(pattern: string): RegExp {
  const body = pattern
    .trim()
    .toLowerCase()
    .split('*')
    .map((s) => s.replace(/[.+?^${}()|[\]\\]/g, '\\$&'))
    .join('.*')
  return new RegExp(`^${body}$`)
}

export function useModelCatalog(modelType: ModelType) {
  const providers = ref<CatalogProvider[]>([])
  const ready = ref(false)

  onMounted(async () => {
    try {
      providers.value = await getModelProviders(modelType)
    } catch {
      // 目录接口失败不阻塞表单：退化为手动填写
    } finally {
      ready.value = true
    }
  })

  const providerMap = computed<Record<string, CatalogProvider>>(() => {
    const map: Record<string, CatalogProvider> = {}
    for (const p of providers.value) map[p.value.toLowerCase()] = p
    return map
  })

  /** 下拉选项：中文名优先 */
  const providerOptions = computed(() =>
    providers.value.map((p) => ({
      value: p.value,
      label: p.labels?.['zh-CN'] || p.label,
    })),
  )

  function providerOf(id?: string | null): CatalogProvider | undefined {
    if (!id) return undefined
    return providerMap.value[id.trim().toLowerCase()]
  }

  function modelsOf(providerId?: string | null): CatalogModel[] {
    // 含通配家族条目（pattern_only）：仅参与 findModel 匹配
    return providerOf(providerId)?.models ?? []
  }

  /** 下拉可选模型：排除通配家族条目 */
  function listedModels(providerId?: string | null): CatalogModel[] {
    return modelsOf(providerId).filter((m) => !m.pattern_only)
  }

  /** 模型名称匹配：精确 id → 别名 → 通配 match（最长字面前缀优先，与后端规则一致） */
  function findModel(providerId: string | null | undefined, name: string): CatalogModel | undefined {
    const needle = (name || '').trim().toLowerCase()
    if (!needle) return undefined
    const list = modelsOf(providerId)
    for (const m of list) if (m.id.toLowerCase() === needle) return m
    for (const m of list) {
      for (const alias of m.aliases ?? []) {
        if (alias.toLowerCase() === needle) return m
      }
    }
    let best: CatalogModel | undefined
    let bestScore = -1
    for (const m of list) {
      if (!m.match || !globToRegExp(m.match).test(needle)) continue
      const score = m.match.split('*', 1)[0].replace(/[*]+$/, '').length
      if (score > bestScore) {
        best = m
        bestScore = score
      }
    }
    return best
  }

  /** 按模型类型取默认 Base URL */
  function defaultBaseUrl(providerId: string | null | undefined): string {
    return providerOf(providerId)?.default_urls?.[modelType] || ''
  }

  return { providers, ready, providerOptions, providerOf, modelsOf, listedModels, findModel, defaultBaseUrl }
}
