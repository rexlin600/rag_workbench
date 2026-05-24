<template>
  <div class="flex flex-col h-full">
    <PageHead title="集合资源管理" subtitle="向量数据库中已创建的所有集合">
      <template #meta>
        <div class="flex items-center gap-2">
          <button
            @click="loadCollections"
            :disabled="loading || !selectedVectorDb"
            class="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-white bg-gray-900 rounded-lg hover:bg-gray-800 transition-colors disabled:opacity-50 disabled:pointer-events-none"
          >
            <svg v-if="loading" class="animate-spin h-4 w-4" fill="none" viewBox="0 0 24 24">
              <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
              <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
            </svg>
            <svg v-else class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
            </svg>
            刷新
          </button>
          <button
            @click="showCreateModal = true"
            :disabled="!selectedVectorDb"
            class="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-white bg-gray-900 rounded-lg hover:bg-gray-800 transition-colors disabled:opacity-50 disabled:pointer-events-none"
          >
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4" /></svg>
            新建集合
          </button>
        </div>
      </template>
    </PageHead>

    <!-- 主内容区域 -->
    <div class="flex-1 overflow-y-auto p-4">
    <div class="bg-white rounded-lg shadow p-4">
      <div class="flex justify-between items-center mb-4">
        <div>
          <h2 class="text-xl font-bold text-gray-900">集合列表</h2>
          <p class="text-gray-600 text-sm mt-0.5">管理向量数据库中的集合资源</p>
        </div>
        <button
          @click="showCreateModal = true"
          :disabled="!selectedVectorDb"
          class="inline-flex items-center gap-2 px-4 py-2.5 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:bg-gray-300 disabled:cursor-not-allowed transition-colors"
        >
          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4" />
          </svg>
          新增集合
        </button>
      </div>

      <!-- 向量数据库选择 - 横向布局 -->
      <div class="bg-gradient-to-r from-gray-50 to-blue-50/30 rounded-lg border border-gray-200 p-4 mb-4">
        <div class="flex items-end gap-4">
          <!-- 部署类型选择 -->
          <div class="w-48">
            <label class="block text-xs font-semibold text-indigo-700 mb-1.5 flex items-center gap-1.5">
              <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 7h.01M7 3h5c.512 0 1.024.195 1.414.586l7 7a2 2 0 010 2.828l-7 7a2 2 0 01-2.828 0l-7-7A1.994 1.994 0 013 12V7a4 4 0 014-4z" />
              </svg>
              部署类型
            </label>
            <div class="relative">
              <select
                v-model="deploymentType"
                class="w-full px-4 py-2.5 pr-10 border-2 rounded-lg text-sm font-medium transition-all duration-200 focus:outline-none focus:ring-2 focus:ring-offset-1 appearance-none cursor-pointer"
                :class="deploymentType
                  ? 'border-indigo-300 bg-indigo-50/50 text-indigo-900 focus:ring-indigo-500 focus:border-indigo-500'
                  : 'border-gray-300 bg-white text-gray-600 focus:ring-indigo-400 focus:border-indigo-400'"
                @change="handleDeploymentTypeChange"
                :disabled="loadingVectorDbs"
              >
                <option :value="null">请选择部署类型</option>
                <option value="local">🏠 本地数据库</option>
                <option value="cloud">☁️ 云端数据库</option>
              </select>
              <div class="absolute inset-y-0 right-0 flex items-center pr-3 pointer-events-none">
                <svg class="w-4 h-4 transition-colors" :class="deploymentType ? 'text-indigo-600' : 'text-gray-400'" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
                </svg>
              </div>
            </div>
          </div>

          <!-- 数据库选择 -->
          <div class="w-80">
            <label class="block text-xs font-semibold text-blue-700 mb-1.5 flex items-center gap-1.5">
              <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4m0 5c0 2.21-3.582 4-8 4s-8-1.79-8-4" />
              </svg>
              数据库实例
            </label>
            <div class="relative">
              <select
                v-model="selectedVectorDb"
                class="w-full px-4 py-2.5 pr-10 border-2 rounded-lg text-sm font-medium transition-all duration-200 focus:outline-none focus:ring-2 focus:ring-offset-1 disabled:cursor-not-allowed appearance-none cursor-pointer"
                :class="selectedVectorDb
                  ? 'border-blue-300 bg-blue-50/50 text-blue-900 focus:ring-blue-500 focus:border-blue-500'
                  : 'border-gray-300 bg-white text-gray-600 focus:ring-blue-400 focus:border-blue-400 disabled:bg-gray-100 disabled:text-gray-400'"
                @change="handleVectorDbChange"
                :disabled="loadingVectorDbs || !deploymentType"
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
              <div class="absolute inset-y-0 right-0 flex items-center pr-3 pointer-events-none">
                <svg class="w-4 h-4 transition-colors" :class="[
                  selectedVectorDb ? 'text-blue-600' : 'text-gray-400',
                  (loadingVectorDbs || !deploymentType) && 'opacity-50'
                ]" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
                </svg>
              </div>
            </div>
          </div>

          <!-- 刷新按钮 -->
          <button
            @click="loadCollections"
            :disabled="loading || !selectedVectorDb"
            class="inline-flex items-center justify-center rounded-md bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 gap-2 whitespace-nowrap"
          >
            <svg
              v-if="loading"
              class="animate-spin h-4 w-4"
              fill="none"
              viewBox="0 0 24 24"
            >
              <circle
                class="opacity-25"
                cx="12"
                cy="12"
                r="10"
                stroke="currentColor"
                stroke-width="4"
              ></circle>
              <path
                class="opacity-75"
                fill="currentColor"
                d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
              ></path>
            </svg>
            <svg
              v-else
              class="h-4 w-4"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"
              />
            </svg>
            刷新列表
          </button>
        </div>
      </div>

      <!-- 集合列表表格 - 始终显示表头 -->
      <div class="rounded-md border border-gray-200 overflow-hidden">
        <div class="overflow-x-auto">
          <table class="w-full border-collapse">
            <thead>
              <tr class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80">
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">集合名称</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">向量维度</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">度量方式</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">索引模式</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">数据类型</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">向量数量</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">运行状态</th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">操作</th>
              </tr>
            </thead>
            <tbody class="[&_tr:last-child]:border-0">
              <tr v-if="!selectedVectorDb" class="border-b border-gray-200 transition-colors">
                <td colspan="8" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  请选择向量数据库
                </td>
              </tr>
              <tr v-else-if="loading" class="border-b border-gray-200 transition-colors">
                <td colspan="8" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  <div class="flex items-center justify-center gap-2">
                    <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
                    <span>加载中...</span>
                  </div>
                </td>
              </tr>
              <tr v-else-if="collections.length === 0" class="border-b border-gray-200 transition-colors">
                <td colspan="8" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  暂无数据
                </td>
              </tr>
              <tr
                v-else
                v-for="col in collections"
                :key="col.name"
                class="border-b border-gray-200 transition-colors hover:bg-gray-50/50"
              >
                <td class="h-12 px-4 align-middle text-sm font-medium text-gray-900">
                  {{ col.name }}
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-blue-100 text-blue-800">
                    {{ col.dimension }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-purple-100 text-purple-800">
                    {{ col.metric_type || '-' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-amber-100 text-amber-800">
                    {{ col.index_type || '-' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-green-100 text-green-800">
                    {{ col.vector_type || 'FLOAT' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-500">
                  {{ col.count !== null ? col.count.toLocaleString() : '-' }}
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span :class="getStatusClass(col.status)" class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium">
                    {{ col.status || '-' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-left text-sm">
                  <div class="flex items-center gap-2">
                    <button
                      @click="openDetail(col.name)"
                      :disabled="loadingDetail"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-blue-600 hover:text-blue-900 hover:underline h-9 px-3"
                    >
                      详情
                    </button>
                    <button
                      @click="confirmDelete(col)"
                      :disabled="deletingIds.includes(col.name)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-red-600 hover:text-red-900 hover:underline h-9 px-3"
                    >
                      <svg
                        v-if="deletingIds.includes(col.name)"
                        class="animate-spin h-4 w-4 mr-1"
                        fill="none"
                        viewBox="0 0 24 24"
                      >
                        <circle
                          class="opacity-25"
                          cx="12"
                          cy="12"
                          r="10"
                          stroke="currentColor"
                          stroke-width="4"
                        ></circle>
                        <path
                          class="opacity-75"
                          fill="currentColor"
                          d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
                        ></path>
                      </svg>
                      删除
                    </button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- 分页 -->
      <div
        v-if="pagination && pagination.total_pages > 0"
        class="mt-4 flex items-center justify-between border-t border-gray-200 pt-4"
      >
        <div class="text-sm text-gray-700">
          显示第 {{ (pagination.page - 1) * pagination.page_size + 1 }} 到
          {{ Math.min(pagination.page * pagination.page_size, pagination.total) }}
          条，共 {{ pagination.total }} 条
        </div>
        <div class="flex items-center gap-2">
          <button
            @click="changePage(pagination.page - 1)"
            :disabled="pagination.page <= 1 || loading"
            class="inline-flex items-center justify-center rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium transition-colors hover:bg-gray-50 hover:text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-8"
          >
            上一页
          </button>
          <span class="text-sm text-gray-700 px-2">
            第 {{ pagination.page }} / {{ pagination.total_pages }} 页
          </span>
          <button
            @click="changePage(pagination.page + 1)"
            :disabled="pagination.page >= pagination.total_pages || loading"
            class="inline-flex items-center justify-center rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium transition-colors hover:bg-gray-50 hover:text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-8"
          >
            下一页
          </button>
        </div>
      </div>
    </div>

    <!-- 详情弹窗 -->
    <div
      v-if="showDetailModal && collectionDetail"
      class="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4"
    >
      <div class="bg-white rounded-xl shadow-2xl max-w-4xl w-full max-h-[90vh] flex flex-col overflow-hidden" @click.stop>
        <!-- 弹窗头部 -->
        <div class="bg-gradient-to-r from-slate-700 to-slate-800 px-6 py-5 text-white">
          <div class="flex items-start justify-between">
            <div class="flex-1">
              <div class="flex items-center gap-3 mb-2">
                <svg class="w-6 h-6 text-slate-300" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10" />
                </svg>
                <div>
                  <h3 class="text-xl font-semibold">集合详情</h3>
                </div>
              </div>
              <div class="flex items-center gap-3">
                <h4 class="text-2xl font-bold">{{ collectionDetail.name }}</h4>
                <span :class="getStatusBadgeClass(collectionDetail.status)" class="px-3 py-1 rounded-full text-sm font-medium">
                  {{ collectionDetail.status || 'Unknown' }}
                </span>
              </div>
              <p class="text-slate-300 text-sm mt-1" v-if="collectionDetail.description">{{ collectionDetail.description }}</p>
            </div>
            <button class="p-1.5 hover:bg-white/10 rounded-lg transition-colors" @click="closeDetailModal">
              <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>
        </div>

        <!-- 弹窗内容 -->
        <div class="flex-1 overflow-y-auto bg-gray-50">
          <div class="p-6 space-y-5">
            <!-- 核心指标统计 -->
            <div class="grid grid-cols-5 gap-3">
              <!-- 向量数量 -->
              <div class="bg-white rounded-lg p-4 border border-gray-200 hover:shadow-sm hover:border-blue-300 transition-all">
                <div class="flex items-center gap-2 mb-2">
                  <div class="p-1.5 bg-blue-100 rounded-md">
                    <svg class="w-4 h-4 text-blue-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 12l3-3 3 3 4-4M8 21l4-4 4 4M3 4h18M4 4h16v12a1 1 0 01-1 1H5a1 1 0 01-1-1V4z" />
                    </svg>
                  </div>
                  <span class="text-xs font-medium text-gray-500 uppercase">向量数量</span>
                </div>
                <p class="text-xl font-semibold text-gray-900">{{ collectionDetail.count !== null ? collectionDetail.count.toLocaleString() : '-' }}</p>
              </div>

              <!-- 向量维度 -->
              <div class="bg-white rounded-lg p-4 border border-gray-200 hover:shadow-sm hover:border-purple-300 transition-all">
                <div class="flex items-center gap-2 mb-2">
                  <div class="p-1.5 bg-purple-100 rounded-md">
                    <svg class="w-4 h-4 text-purple-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 5a1 1 0 011-1h14a1 1 0 011 1v2a1 1 0 01-1 1H5a1 1 0 01-1-1V5zM4 13a1 1 0 011-1h6a1 1 0 011 1v6a1 1 0 01-1 1H5a1 1 0 01-1-1v-6zM16 13a1 1 0 011-1h2a1 1 0 011 1v6a1 1 0 01-1 1h-2a1 1 0 01-1-1v-6z" />
                    </svg>
                  </div>
                  <span class="text-xs font-medium text-gray-500 uppercase">向量维度</span>
                </div>
                <p class="text-xl font-semibold text-gray-900">{{ collectionDetail.dimension }}</p>
              </div>

              <!-- 度量方式 -->
              <div class="bg-white rounded-lg p-4 border border-gray-200 hover:shadow-sm hover:border-indigo-300 transition-all">
                <div class="flex items-center gap-2 mb-2">
                  <div class="p-1.5 bg-indigo-100 rounded-md">
                    <svg class="w-4 h-4 text-indigo-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
                    </svg>
                  </div>
                  <span class="text-xs font-medium text-gray-500 uppercase">度量方式</span>
                </div>
                <p class="text-lg font-semibold text-gray-900 uppercase">{{ collectionDetail.metric_type || '-' }}</p>
              </div>

              <!-- 索引模式 -->
              <div class="bg-white rounded-lg p-4 border border-gray-200 hover:shadow-sm hover:border-amber-300 transition-all">
                <div class="flex items-center gap-2 mb-2">
                  <div class="p-1.5 bg-amber-100 rounded-md">
                    <svg class="w-4 h-4 text-amber-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4m0 5c0 2.21-3.582 4-8 4s-8-1.79-8-4" />
                    </svg>
                  </div>
                  <span class="text-xs font-medium text-gray-500 uppercase">索引模式</span>
                </div>
                <p class="text-lg font-semibold text-gray-900 uppercase">{{ collectionDetail.index_type || '-' }}</p>
              </div>

              <!-- 数据类型 -->
              <div class="bg-white rounded-lg p-4 border border-gray-200 hover:shadow-sm hover:border-emerald-300 transition-all">
                <div class="flex items-center gap-2 mb-2">
                  <div class="p-1.5 bg-emerald-100 rounded-md">
                    <svg class="w-4 h-4 text-emerald-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4" />
                    </svg>
                  </div>
                  <span class="text-xs font-medium text-gray-500 uppercase">数据类型</span>
                </div>
                <p class="text-lg font-semibold text-gray-900 uppercase">{{ collectionDetail.vector_type || 'FLOAT' }}</p>
              </div>
            </div>

            <!-- 配置参数 -->
            <div v-if="collectionDetail.parameters && Object.keys(collectionDetail.parameters).length > 0" class="bg-white rounded-xl border border-gray-200 overflow-hidden">
              <div class="bg-gray-50 px-5 py-3 border-b border-gray-200">
                <h5 class="text-sm font-semibold text-gray-900 flex items-center gap-2">
                  <svg class="w-4 h-4 text-gray-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                  </svg>
                  配置参数
                  <span class="text-xs font-normal text-gray-500">({{ Object.keys(displayParameters).length }})</span>
                </h5>
              </div>

              <div class="p-5">
                <div class="grid grid-cols-2 gap-3">
                  <div
                    v-for="(value, key) in displayParameters"
                    :key="key"
                    class="flex items-center justify-between p-3 bg-gray-50 rounded-lg border border-gray-100"
                  >
                    <span class="text-sm font-medium text-gray-600">{{ getParameterLabel(key) }}</span>
                    <span :class="getValueColorClass(key, value)" class="text-sm font-mono font-medium px-2.5 py-1 rounded border">
                      {{ formatParameterValue(value) }}
                    </span>
                  </div>
                </div>
              </div>
            </div>

            <!-- 字段 Schema -->
            <div v-if="collectionDetail.fields_schema && Object.keys(collectionDetail.fields_schema).length > 0" class="bg-white rounded-xl border border-gray-200 overflow-hidden">
              <div class="bg-gray-50 px-5 py-3 border-b border-gray-200">
                <h5 class="text-sm font-semibold text-gray-900 flex items-center gap-2">
                  <svg class="w-4 h-4 text-gray-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4m0 5c0 2.21-3.582 4-8 4s-8-1.79-8-4" />
                  </svg>
                  字段 Schema
                  <span class="text-xs font-normal text-gray-500">({{ Object.keys(collectionDetail.fields_schema).length }})</span>
                </h5>
              </div>

              <div class="p-5">
                <div class="space-y-2">
                  <div
                    v-for="(type, fieldName) in collectionDetail.fields_schema"
                    :key="fieldName"
                    class="flex items-center justify-between p-3 bg-gray-50 rounded-lg border border-gray-100"
                  >
                    <span class="text-sm font-medium text-gray-700">{{ fieldName }}</span>
                    <span :class="getFieldTypeColorClass(type)" class="text-xs font-mono font-medium px-2.5 py-1 rounded border uppercase">
                      {{ type }}
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- 弹窗底部 -->
        <div class="flex items-center justify-end px-6 py-4 bg-white border-t border-gray-200">
          <button
            class="px-5 py-2 bg-slate-700 text-white rounded-lg hover:bg-slate-800 transition-colors font-medium"
            @click="closeDetailModal"
          >
            关闭
          </button>
        </div>
      </div>
    </div>

    <!-- 删除确认弹窗 -->
    <DeleteConfirmDialog
      v-model:visible="showDeleteDialog"
      :title="deleteTarget?.name || ''"
      message="确定要删除该集合吗？此操作不可恢复，集合中的所有数据将被永久删除。"
      :loading="deletingIds.includes(deleteTarget?.name || '')"
      @confirm="handleDeleteConfirm"
      @cancel="deleteTarget = null"
    />

    <!-- 创建集合向导弹窗 -->
    <CreateCollectionWizard
      v-if="showCreateModal && selectedVectorDb"
      :vectorDb="selectedVectorDb"
      @close="showCreateModal = false"
      @created="handleCollectionCreated"
    />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { useRouter } from 'vue-router'
import { getVectorDatabases, type VectorDatabase } from '@/services/configuration/vectorDatabaseApi'
import { listCollections, getCollection, deleteCollection, type CollectionInfo } from '@/services/resource/collectionApi'
import { useToast } from '@/composables/useToast'
import DeleteConfirmDialog from '@/components/ui/DeleteConfirmDialog.vue'
import PageHead from '@/components/ui/PageHead.vue'
import CreateCollectionWizard from '@/components/pipeline/CreateCollectionWizard.vue'

const toast = useToast()
const router = useRouter()

// 向量数据库列表
const vectorDbs = ref<VectorDatabase[]>([])
const selectedVectorDb = ref<VectorDatabase | null>(null)
const loadingVectorDbs = ref(false)

// 部署类型选择
const deploymentType = ref<'local' | 'cloud' | null>(null)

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

// 列表状态
const collections = ref<CollectionInfo[]>([])
const loading = ref(false)
const loadingDetail = ref(false)
const deletingIds = ref<string[]>([])
const showDeleteDialog = ref(false)
const deleteTarget = ref<CollectionInfo | null>(null)
const currentPage = ref(1)
const pageSize = ref(10)
const pagination = ref({
  page: 1,
  page_size: 10,
  total: 0,
  total_pages: 0,
})

// 详情弹窗状态
const showDetailModal = ref(false)
const collectionDetail = ref<CollectionInfo | null>(null)

// 创建集合弹窗状态
const showCreateModal = ref(false)

// 集合创建成功回调
const handleCollectionCreated = () => {
  showCreateModal.value = false
  loadCollections()
}

// 获取提供商颜色类
const getStatusClass = (status: string | null): string => {
  if (!status) return 'bg-gray-100 text-gray-600'
  const s = status.toLowerCase()
  if (s === 'loaded' || s === 'running' || s === 'online') return 'bg-green-100 text-green-700'
  if (s === 'loading' || s === 'creating') return 'bg-yellow-100 text-yellow-700'
  if (s === 'error' || s === 'offline') return 'bg-red-100 text-red-700'
  return 'bg-blue-100 text-blue-700'
}

// 加载向量数据库
const loadVectorDbs = async () => {
  loadingVectorDbs.value = true
  try {
    const res = await getVectorDatabases(1, 100)
    if (res.success) {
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
  collections.value = []
  pagination.value = {
    page: 1,
    page_size: 10,
    total: 0,
    total_pages: 0,
  }
}

// 切换数据库
const handleVectorDbChange = () => {
  currentPage.value = 1
  if (selectedVectorDb.value) {
    loadCollections()
  } else {
    collections.value = []
    pagination.value = {
      page: 1,
      page_size: 10,
      total: 0,
      total_pages: 0,
    }
  }
}

// 加载列表
const loadCollections = async () => {
  if (!selectedVectorDb.value) return

  loading.value = true
  try {
    const res = await listCollections(
      selectedVectorDb.value.provider,
      selectedVectorDb.value.vector_db_name,
      currentPage.value,
      pageSize.value
    )
    if (res.success && res.data) {
      collections.value = res.data.items
      pagination.value = res.data.pagination
    } else {
      toast.error(res.message || '加载集合列表失败')
    }
  } catch (error: any) {
    toast.error(error.response?.data?.detail || '加载集合列表失败')
    collections.value = []
    pagination.value = {
      page: 1,
      page_size: 10,
      total: 0,
      total_pages: 0,
    }
  } finally {
    loading.value = false
  }
}

const changePage = (page: number) => {
  currentPage.value = page
  loadCollections()
}

// 查看详情
const openDetail = async (name: string) => {
  if (!selectedVectorDb.value) return

  loadingDetail.value = true
  try {
    const res = await getCollection(
      selectedVectorDb.value.provider,
      selectedVectorDb.value.vector_db_name,
      name
    )
    if (res.success && res.data) {
      collectionDetail.value = res.data
      showDetailModal.value = true
    } else {
      toast.error(res.message || '获取集合详情失败')
    }
  } catch (error: any) {
    toast.error(error.response?.data?.detail || '获取集合详情失败')
  } finally {
    loadingDetail.value = false
  }
}

// 关闭详情
const closeDetailModal = () => {
  showDetailModal.value = false
  collectionDetail.value = null
}

// 确认删除
const confirmDelete = (col: CollectionInfo) => {
  deleteTarget.value = col
  showDeleteDialog.value = true
}

// 删除确认回调
const handleDeleteConfirm = async () => {
  if (!deleteTarget.value || !selectedVectorDb.value) return
  await handleDelete(deleteTarget.value.name)
}

// 删除集合
const handleDelete = async (name: string) => {
  if (!selectedVectorDb.value) return

  deletingIds.value.push(name)
  try {
    const res = await deleteCollection(
      selectedVectorDb.value.provider,
      selectedVectorDb.value.vector_db_name,
      name
    )
    if (res.success) {
      toast.success('删除成功')
      loadCollections()
      showDeleteDialog.value = false
      deleteTarget.value = null
    } else {
      toast.error(res.message || '删除失败')
    }
  } catch (error: any) {
    toast.error(error.response?.data?.detail || '删除集合失败')
  } finally {
    deletingIds.value = deletingIds.value.filter((id) => id !== name)
  }
}

// 参数标签映射
const getParameterLabel = (key: string): string => {
  const labels: Record<string, string> = {
    consistency_level: '一致性级别',
    num_shards: '分片数量',
    enable_dynamic_field: '动态字段',
    auto_id: '自动ID',
    num_partitions: '分区数量',
    collection_id: '集合ID',
    aliases: '别名',
    num_fields: '字段数量',
    dimension: '向量维度',
    metric_type: '度量类型',
    index_type: '索引类型',
    dtype: '数据类型',
    quantize_type: '量化类型',
    timeout: '超时时间',
    'collection.ttl.seconds': 'TTL(秒)',
    'mmap.enabled': '内存映射',
  }
  return labels[key] || key
}

// 格式化参数值
const formatParameterValue = (value: any): string => {
  if (value === null || value === undefined) return '-'
  if (typeof value === 'boolean') return value ? '启用' : '禁用'
  if (Array.isArray(value)) return value.length > 0 ? value.join(', ') : '无'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

// 过滤需要展示的参数
const displayParameters = computed(() => {
  if (!collectionDetail.value?.parameters) return {}

  const params = collectionDetail.value.parameters
  const excludeKeys = ['dimension', 'metric_type', 'index_type', 'dtype', 'vector_type']

  // 过滤掉已经在顶部展示的参数
  const filtered: Record<string, any> = {}
  for (const [key, value] of Object.entries(params)) {
    if (!excludeKeys.includes(key)) {
      filtered[key] = value
    }
  }

  return filtered
})

// 状态徽章样式
const getStatusBadgeClass = (status: string | null): string => {
  if (!status) return 'bg-white/20 text-white'
  const s = status.toLowerCase()
  if (s === 'loaded' || s === 'running' || s === 'online') return 'bg-green-400/30 text-green-100 border-green-400/50'
  if (s === 'loading' || s === 'creating') return 'bg-yellow-400/30 text-yellow-100 border-yellow-400/50'
  if (s === 'error' || s === 'offline') return 'bg-red-400/30 text-red-100 border-red-400/50'
  return 'bg-blue-400/30 text-blue-100 border-blue-400/50'
}

// 参数图标（未使用，保留以备将来使用）
// const getParameterIcon = (key: string) => {
//   const icons: Record<string, string> = {
//     consistency_level: '<svg style="width: 16px; height: 16px; color: white;" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" /></svg>',
//     num_shards: '<svg style="width: 16px; height: 16px; color: white;" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10" /></svg>',
//     enable_dynamic_field: '<svg style="width: 16px; height: 16px; color: white;" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z" /></svg>',
//     auto_id: '<svg style="width: 16px; height: 16px; color: white;" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 20l4-16m2 16l4-16M6 9h14M4 15h14" /></svg>',
//     num_partitions: '<svg style="width: 16px; height: 16px; color: white;" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2V6zM14 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2V6zM4 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2v-2zM14 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2v-2z" /></svg>',
//     collection_id: '<svg style="width: 16px; height: 16px; color: white;" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 20l4-16m2 16l4-16M6 9h14M4 15h14" /></svg>',
//     aliases: '<svg style="width: 16px; height: 16px; color: white;" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13.828 10.172a4 4 0 00-5.656 0l-4 4a4 4 0 105.656 5.656l1.102-1.101m-.758-4.899a4 4 0 005.656 0l4-4a4 4 0 00-5.656-5.656l-1.1 1.1" /></svg>',
//     num_fields: '<svg style="width: 16px; height: 16px; color: white;" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 12h16M4 18h7" /></svg>',
//   }
//   return icons[key] || icons.num_fields
// }
//
// // 参数图标背景
// const getParameterIconBg = (key: string): string => {
//   const bgs: Record<string, string> = {
//     consistency_level: 'bg-gradient-to-br from-blue-500 to-blue-600',
//     num_shards: 'bg-gradient-to-br from-purple-500 to-purple-600',
//     enable_dynamic_field: 'bg-gradient-to-br from-amber-500 to-amber-600',
//     auto_id: 'bg-gradient-to-br from-emerald-500 to-emerald-600',
//     num_partitions: 'bg-gradient-to-br from-indigo-500 to-indigo-600',
//     collection_id: 'bg-gradient-to-br from-pink-500 to-pink-600',
//     aliases: 'bg-gradient-to-br from-cyan-500 to-cyan-600',
//     num_fields: 'bg-gradient-to-br from-gray-500 to-gray-600',
//   }
//   return bgs[key] || 'bg-gradient-to-br from-gray-500 to-gray-600'
// }

// 值颜色样式
const getValueColorClass = (key: string, value: any): string => {
  // 布尔值使用不同颜色
  if (typeof value === 'boolean') {
    return value ? 'text-green-600 border-green-200 bg-green-50' : 'text-gray-600 border-gray-200 bg-gray-50'
  }

  // 特定参数的颜色
  const colors: Record<string, string> = {
    consistency_level: 'text-blue-600 border-blue-200 bg-blue-50',
    num_shards: 'text-purple-600 border-purple-200 bg-purple-50',
    enable_dynamic_field: 'text-amber-600 border-amber-200 bg-amber-50',
    auto_id: 'text-emerald-600 border-emerald-200 bg-emerald-50',
    num_partitions: 'text-indigo-600 border-indigo-200 bg-indigo-50',
  }

  return colors[key] || 'text-gray-600 border-gray-200 bg-gray-50'
}

// 字段类型颜色样式
const getFieldTypeColorClass = (type: string): string => {
  const colors: Record<string, string> = {
    INT64: 'text-purple-600 border-purple-300 bg-purple-50',
    INT32: 'text-indigo-600 border-indigo-300 bg-indigo-50',
    INT16: 'text-blue-600 border-blue-300 bg-blue-50',
    INT8: 'text-cyan-600 border-cyan-300 bg-cyan-50',
    FLOAT: 'text-emerald-600 border-emerald-300 bg-emerald-50',
    DOUBLE: 'text-teal-600 border-teal-300 bg-teal-50',
    VARCHAR: 'text-amber-600 border-amber-300 bg-amber-50',
    BOOL: 'text-pink-600 border-pink-300 bg-pink-50',
    ARRAY: 'text-rose-600 border-rose-300 bg-rose-50',
    FLOAT_VECTOR: 'text-blue-600 border-blue-300 bg-blue-50',
    INT8_VECTOR: 'text-indigo-600 border-indigo-300 bg-indigo-50',
    SPARSE_FLOAT_VECTOR: 'text-purple-600 border-purple-300 bg-purple-50',
  }
  return colors[type] || 'text-gray-600 border-gray-300 bg-gray-50'
}

// 初始化
onMounted(() => {
  loadVectorDbs()
})
</script>
