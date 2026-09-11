<template>
  <div class="flex flex-col h-full">
    <PageHead
      title="集合管理"
      subtitle="查看和管理向量数据库中的集合"
    />

    <!-- 主内容区域 -->
    <div class="flex gap-4 flex-1 min-h-0 px-6 pb-6">
    <!-- 左侧功能区 -->
    <div class="w-80 bg-white border border-gray-200 rounded-lg p-4 flex flex-col gap-4 overflow-y-auto">
      <h2 class="text-lg font-bold text-gray-900 pb-2 border-b border-gray-200">
        集合管理
      </h2>

      <!-- 向量数据库选择 -->
      <div class="space-y-3">
        <h3 class="text-sm font-semibold text-gray-700">向量数据库</h3>

        <div class="grid grid-cols-2 gap-2">
          <button
            v-for="type in deploymentTypes"
            :key="type.value"
            @click="setDeploymentType(type.value)"
            :class="[
              'px-3 py-2 text-sm font-medium rounded-md border transition-colors',
              deploymentType === type.value
                ? 'bg-indigo-600 text-white border-indigo-600'
                : 'bg-white text-gray-700 border-gray-300 hover:bg-gray-50'
            ]"
          >
            {{ type.label }}
          </button>
        </div>

        <div class="space-y-2">
          <label class="text-xs text-gray-600">数据库实例</label>
          <select
            v-model="selectedVectorDb"
            class="w-full px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 disabled:bg-gray-100 disabled:text-gray-400"
            @change="handleVectorDbChange"
            :disabled="!deploymentType || loadingVectorDbs"
          >
            <option :value="null">{{ deploymentType ? '请选择数据库' : '请先选择部署类型' }}</option>
            <option
              v-for="db in filteredVectorDbs"
              :key="db.id"
              :value="db"
            >
              {{ db.provider_display_name }} - {{ db.vector_db_display_name }}
            </option>
          </select>
        </div>

        <!-- 新增集合按钮 -->
        <button
          class="w-full py-2.5 bg-indigo-600 text-white rounded-md text-sm font-medium hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-1 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          @click="showCreateModal = true"
          :disabled="!selectedVectorDb"
        >
          新增集合
        </button>
      </div>

      <!-- 使用 CreateCollectionWizard 组件 -->
      <CreateCollectionWizard
        v-if="showCreateModal && selectedVectorDb"
        :vectorDb="selectedVectorDb"
        @close="showCreateModal = false"
        @created="handleCollectionCreated"
      />
    </div>

    <div class="flex-1 min-h-0 bg-white rounded-lg border border-gray-200 p-4 overflow-hidden">
      <CollectionList ref="listRef" />
    </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { getVectorDatabases, type VectorDatabase } from '@/services/ai-config/vectorDatabaseApi'
import { useToast } from '@/composables/useToast'
import CreateCollectionWizard from '@/components/pipeline/CreateCollectionWizard.vue'
import CollectionList from '@/components/pipeline/lists/CollectionList.vue'
import PageHead from '@/components/ui/PageHead.vue'

const toast = useToast()
const listRef = ref<{ refresh: () => void } | null>(null)

// 部署类型选项
const deploymentTypes = [
  { value: 'local' as const, label: '本地数据库' },
  { value: 'cloud' as const, label: '云端数据库' }
]

// 向量数据库列表
const vectorDbs = ref<VectorDatabase[]>([])
const selectedVectorDb = ref<VectorDatabase | null>(null)
const loadingVectorDbs = ref(false)

// 部署类型选择
const deploymentType = ref<'local' | 'cloud' | null>(null)

// 设置部署类型
const setDeploymentType = (type: 'local' | 'cloud') => {
  if (deploymentType.value === type) {
    deploymentType.value = null
  } else {
    deploymentType.value = type
  }
  handleDeploymentTypeChange()
}

// 根据部署类型过滤数据库
const filteredVectorDbs = computed(() => {
  if (!deploymentType.value) return []
  return vectorDbs.value.filter(db => {
    if (deploymentType.value === 'local') {
      return db.is_local === true
    } else {
      return db.is_local === false
    }
  })
})

// 新增集合弹窗
const showCreateModal = ref(false)

// 加载向量数据库
const loadVectorDbs = async () => {
  loadingVectorDbs.value = true
  try {
    const res = await getVectorDatabases(1, 100)
    if (res.success) {
      // 过滤掉未启用的
      vectorDbs.value = res.data.items.filter(db => db.enable)
    }
  } catch (error: any) {
    toast.error('获取向量数据库失败: ' + (error.response?.data?.detail || error.message))
  } finally {
    loadingVectorDbs.value = false
  }
}

// 切换部署类型
const handleDeploymentTypeChange = () => {
  selectedVectorDb.value = null
}

const handleVectorDbChange = () => {
  listRef.value?.refresh()
}

const handleCollectionCreated = () => {
  showCreateModal.value = false
  listRef.value?.refresh()
}

onMounted(() => {
  loadVectorDbs()
})
</script>

<style scoped>
/* 滚动条美化 */
.overflow-y-auto::-webkit-scrollbar {
  width: 6px;
}
.overflow-y-auto::-webkit-scrollbar-track {
  background: transparent;
}
.overflow-y-auto::-webkit-scrollbar-thumb {
  background: #e2e8f0;
  border-radius: 10px;
}
.overflow-y-auto::-webkit-scrollbar-thumb:hover {
  background: #cbd5e1;
}
</style>
