<template>
  <div class="flex gap-6 h-full">
    <!-- 左侧功能区 (26%) -->
    <div class="w-[26%] bg-gradient-to-br from-gray-50 to-gray-100 rounded-xl shadow-lg border border-gray-200 p-4 space-y-3 overflow-y-auto">
      <div class="flex items-center gap-3 pb-3 border-b border-gray-200 mb-3">
        <div class="p-2 bg-indigo-100 rounded-lg">
          <svg
            class="h-6 w-6 text-indigo-600"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10"
            />
          </svg>
        </div>
        <h2 class="text-2xl font-bold bg-gradient-to-r from-gray-900 to-gray-700 bg-clip-text text-transparent">
          集合管理
        </h2>
      </div>

      <!-- 向量数据库选择 -->
      <div class="bg-white rounded-xl border-2 border-gray-200 shadow-md p-4 space-y-3 mb-3">
        <label class="block text-sm font-semibold text-gray-800 flex items-center gap-2">
          <svg
            class="h-4 w-4 text-blue-600"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4m0 5c0 2.21-3.582 4-8 4s-8-1.79-8-4"
            />
          </svg>
          选择向量数据库
        </label>

        <!-- 部署类型选择 -->
        <div class="relative">
          <label class="block text-xs font-medium text-gray-600 mb-1.5">部署类型</label>
          <select
            v-model="deploymentType"
            class="w-full px-4 py-2.5 pr-10 border-2 border-gray-200 rounded-lg bg-white text-sm font-medium text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 appearance-none cursor-pointer transition-all hover:border-gray-300 shadow-sm"
            @change="handleDeploymentTypeChange"
            :disabled="loadingVectorDbs"
          >
            <option :value="null">请选择部署类型</option>
            <option value="local">本地数据库</option>
            <option value="cloud">云端数据库</option>
          </select>
          <div class="absolute inset-y-0 right-0 flex items-center pr-3 pointer-events-none mt-6">
            <svg class="h-5 w-5 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
            </svg>
          </div>
        </div>

        <!-- 数据库选择 -->
        <div class="relative">
          <label class="block text-xs font-medium text-gray-600 mb-1.5">数据库实例</label>
          <select
            v-model="selectedVectorDb"
            class="w-full px-4 py-2.5 pr-10 border-2 border-gray-200 rounded-lg bg-white text-sm font-medium text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 appearance-none cursor-pointer transition-all hover:border-gray-300 shadow-sm disabled:bg-gray-50 disabled:text-gray-400 disabled:cursor-not-allowed"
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
          <div class="absolute inset-y-0 right-0 flex items-center pr-3 pointer-events-none mt-6">
            <svg v-if="loadingVectorDbs" class="animate-spin h-5 w-5 text-gray-400" fill="none" viewBox="0 0 24 24">
              <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
              <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
            </svg>
            <svg v-else class="h-5 w-5 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
            </svg>
          </div>
        </div>
      </div>

      <!-- 新增集合按钮 -->
      <div v-if="selectedVectorDb" class="bg-white rounded-xl border-2 border-gray-200 shadow-md p-4">
        <button
          class="w-full px-6 py-3 bg-gradient-to-r from-indigo-600 to-indigo-700 text-white rounded-lg font-semibold shadow-lg hover:from-indigo-700 hover:to-indigo-800 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 transition-all duration-200 transform hover:scale-[1.02] active:scale-[0.98]"
          @click="showCreateModal = true"
        >
          <span class="flex items-center justify-center gap-2">
            <svg class="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4" />
            </svg>
            新增集合
          </span>
        </button>
      </div>
    </div>

    <!-- 右侧数据预览区 (74%) -->
    <div class="flex-1 bg-white rounded-lg shadow p-6 overflow-y-auto relative">
      <div v-if="!selectedVectorDb" class="text-center text-gray-500 py-12">
        <p>请选择向量数据库后查看集合列表</p>
      </div>

      <div v-else class="space-y-6">
        <!-- 顶部统计信息 -->
        <div class="flex items-center justify-between">
          <div>
            <h3 class="text-xl font-bold text-gray-900">集合列表</h3>
            <p class="text-sm text-gray-500 mt-1">
              {{ selectedVectorDb.provider_display_name }} - {{ selectedVectorDb.vector_db_display_name }}
            </p>
          </div>
          <button
            class="flex items-center gap-2 px-4 py-2 text-sm font-medium text-indigo-700 bg-indigo-50 hover:bg-indigo-100 rounded-lg transition-all duration-200 border border-indigo-200 hover:border-indigo-300 shadow-sm hover:shadow disabled:opacity-50 disabled:cursor-not-allowed"
            @click="fetchCollections"
            :disabled="loadingCollections"
            title="刷新列表"
          >
            <svg :class="{'animate-spin': loadingCollections}" class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
            </svg>
            <span>{{ loadingCollections ? '刷新中...' : '刷新' }}</span>
          </button>
        </div>

        <!-- 集合列表 -->
        <div v-if="loadingCollections && collections.length === 0" class="flex justify-center py-12">
          <svg class="animate-spin h-8 w-8 text-indigo-600" fill="none" viewBox="0 0 24 24">
            <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
            <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
          </svg>
        </div>

        <div v-else-if="collections.length === 0" class="text-center py-12 text-gray-500 bg-gray-50 rounded-xl border-2 border-dashed border-gray-200">
          <p>暂无集合数据</p>
        </div>

        <!-- 表格形式的集合列表 -->
        <div v-else class="border border-gray-200 rounded-xl overflow-hidden">
          <div class="overflow-x-auto">
            <table class="min-w-full divide-y divide-gray-200">
              <thead class="bg-gray-50">
                <tr>
                  <th scope="col" class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">
                    集合名称
                  </th>
                  <th scope="col" class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">
                    描述
                  </th>
                  <th scope="col" class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">
                    向量维度
                  </th>
                  <th scope="col" class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">
                    度量方式
                  </th>
                  <th scope="col" class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">
                    数据类型
                  </th>
                  <th scope="col" class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">
                    向量数量
                  </th>
                  <th scope="col" class="px-4 py-3 text-left text-xs font-semibold text-gray-700 uppercase tracking-wider">
                    运行状态
                  </th>
                  <th scope="col" class="px-4 py-3 text-right text-xs font-semibold text-gray-700 uppercase tracking-wider">
                    操作
                  </th>
                </tr>
              </thead>
              <tbody class="bg-white divide-y divide-gray-200">
                <tr
                  v-for="col in collections"
                  :key="col.name"
                  class="hover:bg-gray-50 transition-colors"
                >
                  <td class="px-4 py-4 whitespace-nowrap">
                    <div class="flex items-center gap-2">
                      <div class="p-1.5 bg-blue-50 rounded-lg">
                        <svg class="w-4 h-4 text-blue-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4m0 5c0 2.21-3.582 4-8 4s-8-1.79-8-4" />
                        </svg>
                      </div>
                      <span class="text-sm font-medium text-gray-900">{{ col.name }}</span>
                    </div>
                  </td>
                  <td class="px-4 py-4">
                    <span class="text-sm text-gray-600 truncate max-w-xs block" :title="col.description || ''">
                      {{ col.description || '-' }}
                    </span>
                  </td>
                  <td class="px-4 py-4 whitespace-nowrap">
                    <span class="inline-flex items-center px-2.5 py-1 rounded-md text-xs font-semibold font-mono bg-blue-50 text-blue-700 border border-blue-200">
                      {{ col.dimension }}
                    </span>
                  </td>
                  <td class="px-4 py-4 whitespace-nowrap">
                    <span class="inline-flex items-center px-2.5 py-1 rounded-md text-xs font-semibold font-mono uppercase bg-purple-50 text-purple-700 border border-purple-200">
                      {{ col.metric_type || '-' }}
                    </span>
                  </td>
                  <td class="px-4 py-4 whitespace-nowrap">
                    <span class="inline-flex items-center px-2.5 py-1 rounded-md text-xs font-semibold font-mono uppercase bg-green-50 text-green-700 border border-green-200">
                      {{ col.vector_type || 'FLOAT' }}
                    </span>
                  </td>
                  <td class="px-4 py-4 whitespace-nowrap">
                    <span class="inline-flex items-center px-2.5 py-1 rounded-md text-xs font-semibold font-mono bg-orange-50 text-orange-700 border border-orange-200">
                      {{ col.count !== null ? col.count.toLocaleString() : '-' }}
                    </span>
                  </td>
                  <td class="px-4 py-4 whitespace-nowrap">
                    <span :class="getStatusClass(col.status)" class="text-xs font-medium px-2.5 py-1 rounded-full inline-block">
                      {{ col.status || '-' }}
                    </span>
                  </td>
                  <td class="px-4 py-4 whitespace-nowrap text-right">
                    <div class="flex justify-end gap-2">
                      <button
                        class="p-1.5 text-gray-400 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition-all"
                        @click="handleViewDetail(col.name)"
                        title="查看详情"
                      >
                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
                        </svg>
                      </button>
                      <button
                        v-if="col.fields_schema && Object.keys(col.fields_schema).length > 0"
                        class="p-1.5 text-gray-400 hover:text-indigo-600 hover:bg-indigo-50 rounded-lg transition-all"
                        @click="handleViewSchema(col.fields_schema)"
                        title="查看 Schema"
                      >
                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4" />
                        </svg>
                      </button>
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <!-- 分页控制 -->
        <div v-if="collectionsPagination.total > 0" class="flex items-center justify-between pt-4 px-2">
          <div class="text-sm text-gray-600">
            显示第 <span class="font-semibold text-gray-900">{{ (collectionsPagination.page - 1) * collectionsPagination.page_size + 1 }}</span>
            至 <span class="font-semibold text-gray-900">{{ Math.min(collectionsPagination.page * collectionsPagination.page_size, collectionsPagination.total) }}</span>
            条，共 <span class="font-semibold text-gray-900">{{ collectionsPagination.total }}</span> 条
          </div>
          <div class="flex items-center gap-2">
            <button
              class="px-4 py-2 text-sm font-medium border border-gray-300 rounded-lg hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:bg-white transition-colors"
              :disabled="collectionsPagination.page === 1"
              @click="handlePageChange(collectionsPagination.page - 1)"
            >
              上一页
            </button>
            <span class="text-sm text-gray-600 px-2">
              第 <span class="font-semibold text-indigo-600">{{ collectionsPagination.page }}</span> / {{ collectionsPagination.total_pages }} 页
            </span>
            <button
              class="px-4 py-2 text-sm font-medium border border-gray-300 rounded-lg hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:bg-white transition-colors"
              :disabled="collectionsPagination.page === collectionsPagination.total_pages"
              @click="handlePageChange(collectionsPagination.page + 1)"
            >
              下一页
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- 新增集合弹窗 -->
    <div v-if="showCreateModal" class="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center z-50 p-4">
      <div class="bg-white rounded-2xl shadow-2xl w-full max-w-lg overflow-hidden transform transition-all duration-300 scale-100">
        <div class="px-6 py-4 border-b border-gray-100 flex items-center justify-between bg-gray-50/50">
          <h3 class="text-xl font-bold text-gray-900 flex items-center gap-2">
            <div class="p-1.5 bg-indigo-100 rounded-lg">
              <svg class="w-5 h-5 text-indigo-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4" />
              </svg>
            </div>
            新增集合
          </h3>
          <button @click="showCreateModal = false" class="text-gray-400 hover:text-gray-600 transition-colors">
            <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
        <div class="p-6 space-y-4">
          <div>
            <label class="block text-sm font-semibold text-gray-700 mb-1.5">集合名称</label>
            <input 
              v-model="createFormData.name" 
              type="text" 
              class="w-full px-4 py-2.5 bg-gray-50 border rounded-xl focus:ring-2 transition-all outline-none"
              :class="[
                nameError && createFormData.name 
                  ? 'border-red-300 focus:ring-red-200 focus:border-red-400' 
                  : 'border-gray-200 focus:ring-indigo-500 focus:border-indigo-500'
              ]"
              placeholder="输入集合名称" 
            />
            <p 
              class="mt-1.5 text-[11px] flex items-start gap-1 transition-colors"
              :class="nameError && createFormData.name ? 'text-red-500' : 'text-gray-500'"
            >
              <svg class="w-3 h-3 mt-0.5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              {{ (nameError && createFormData.name) ? nameError : '规则：3-32位字符，由大小写字母、数字和符号（_、-）组成' }}
            </p>
          </div>
          <div class="grid grid-cols-3 gap-4">
            <div>
              <label class="block text-sm font-semibold text-gray-700 mb-1.5">向量维度</label>
              <select 
                v-if="dimensionOptions.length > 0"
                v-model.number="createFormData.dimension" 
                class="w-full px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 transition-all outline-none appearance-none cursor-pointer"
              >
                <option v-for="opt in dimensionOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
              </select>
              <input 
                v-else
                v-model.number="createFormData.dimension" 
                type="number" 
                class="w-full px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 transition-all outline-none" 
                placeholder="维度" 
              />
            </div>
            <div>
              <label class="block text-sm font-semibold text-gray-700 mb-1.5">索引模式</label>
              <select 
                v-if="indexTypeOptions.length > 0"
                v-model="createFormData.index_type" 
                class="w-full px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 transition-all outline-none appearance-none cursor-pointer text-xs"
              >
                <option v-for="opt in indexTypeOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
              </select>
              <input 
                v-else
                v-model="createFormData.index_type" 
                type="text" 
                class="w-full px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 transition-all outline-none" 
                placeholder="索引类型" 
              />
            </div>
            <div>
              <label class="block text-sm font-semibold text-gray-700 mb-1.5">数据类型</label>
              <select v-model="createFormData.vector_type" class="w-full px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 transition-all outline-none appearance-none cursor-pointer">
                <option value="FLOAT">FLOAT</option>
                <option value="INT8">INT8</option>
              </select>
            </div>
          </div>
          <div>
            <label class="block text-sm font-semibold text-gray-700 mb-1.5">度量类型</label>
            <select v-model="createFormData.metric_type" class="w-full px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 transition-all outline-none appearance-none cursor-pointer text-sm">
              <option value="Cosine">Cosine (余弦距离) - 常用于语义搜索</option>
              <option value="DotProduct">DotProduct (点积/内积) - 常用于推荐场景</option>
              <option value="Euclidean">Euclidean (欧氏距离) - 常用于图像、多模态搜索</option>
            </select>
          </div>
          <div>
            <div class="flex items-center justify-between mb-1.5">
              <label class="block text-sm font-semibold text-gray-700">定义 Schema (可选)</label>
              <button @click="addSchemaField" type="button" class="text-xs text-indigo-600 font-bold hover:text-indigo-800 flex items-center gap-1">
                <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4" />
                </svg>
                添加字段
              </button>
            </div>
            <div class="space-y-2 max-h-40 overflow-y-auto pr-1">
              <div v-for="(field, index) in createFormData.schema_fields" :key="index" class="flex gap-2 items-center">
                <input v-model="field.name" type="text" class="flex-1 px-3 py-1.5 bg-gray-50 border border-gray-200 rounded-lg text-sm outline-none focus:border-indigo-500" placeholder="字段名称" />
                <select v-model="field.type" class="w-32 px-2 py-1.5 bg-gray-50 border border-gray-200 rounded-lg text-sm outline-none cursor-pointer">
                  <option value="INT">INT</option>
                  <option value="LONG">LONG</option>
                  <option value="FLOAT">FLOAT</option>
                  <option value="STRING">STRING</option>
                  <option value="BOOL">BOOL</option>
                  <option value="ARRAY_INT">ARRAY_INT</option>
                  <option value="ARRAY_LONG">ARRAY_LONG</option>
                  <option value="ARRAY_FLOAT">ARRAY_FLOAT</option>
                  <option value="ARRAY_STRING">ARRAY_STRING</option>
                </select>
                <button @click="removeSchemaField(index)" class="p-1.5 text-gray-400 hover:text-red-500 transition-colors">
                  <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              </div>
              <div v-if="createFormData.schema_fields.length === 0" class="text-center py-2 text-xs text-gray-400 bg-gray-50 rounded-lg border border-dashed border-gray-200">
                暂无自定义字段
              </div>
            </div>
          </div>
          <div>
            <label class="block text-sm font-semibold text-gray-700 mb-1.5">描述 (可选)</label>
            <textarea v-model="createFormData.description" rows="3" class="w-full px-4 py-2.5 bg-gray-50 border border-gray-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 transition-all outline-none resize-none" placeholder="输入集合描述..."></textarea>
          </div>
        </div>
        <div class="px-6 py-4 bg-gray-50 border-t border-gray-100 flex items-center justify-end gap-3">
          <button @click="showCreateModal = false" class="px-5 py-2 text-gray-600 font-semibold hover:text-gray-800 transition-colors">取消</button>
          <button @click="handleCreateCollection" :disabled="creating" class="px-6 py-2 bg-indigo-600 text-white font-bold rounded-xl shadow-lg hover:bg-indigo-700 disabled:opacity-50 disabled:scale-100 transition-all active:scale-95 flex items-center gap-2">
            <svg v-if="creating" class="animate-spin h-4 w-4" fill="none" viewBox="0 0 24 24">
              <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
              <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
            </svg>
            确认创建
          </button>
        </div>
      </div>
    </div>

    <!-- 查看 Schema 弹窗 -->
    <div v-if="showSchemaModal" class="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center z-50 p-4">
      <div class="bg-white rounded-2xl shadow-2xl w-full max-w-md overflow-hidden transform transition-all duration-300 scale-100">
        <div class="px-6 py-4 border-b border-gray-100 flex items-center justify-between bg-gray-50/50">
          <h3 class="text-xl font-bold text-gray-900 flex items-center gap-2">
            <div class="p-1.5 bg-blue-100 rounded-lg">
              <svg class="w-5 h-5 text-blue-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4" />
              </svg>
            </div>
            Schema 详情
          </h3>
          <button @click="showSchemaModal = false" class="text-gray-400 hover:text-gray-600 transition-colors">
            <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
        <div class="p-6">
          <div class="bg-gray-50 rounded-xl border border-gray-200 overflow-hidden">
            <table class="min-w-full divide-y divide-gray-200">
              <thead class="bg-gray-100">
                <tr>
                  <th scope="col" class="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">字段名称</th>
                  <th scope="col" class="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">数据类型</th>
                </tr>
              </thead>
              <tbody class="bg-white divide-y divide-gray-200">
                <tr v-for="(type, name) in currentSchema" :key="name">
                  <td class="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900">{{ name }}</td>
                  <td class="px-6 py-4 whitespace-nowrap text-sm text-gray-500 font-mono">{{ type }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
        <div class="px-6 py-4 bg-gray-50 border-t border-gray-100 flex justify-end">
          <button @click="showSchemaModal = false" class="px-5 py-2 bg-gray-200 text-gray-700 font-semibold rounded-lg hover:bg-gray-300 transition-colors">关闭</button>
        </div>
      </div>
    </div>

    <!-- 集合详情弹窗 -->
    <div
      v-if="showDetailModal && collectionDetail"
      class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50"
      @click.self="closeDetailModal"
    >
      <div class="bg-white rounded-lg shadow-xl max-w-4xl w-full mx-4 max-h-[90vh] flex flex-col" @click.stop>
        <!-- 弹窗头部 -->
        <div class="flex items-center justify-between p-4 border-b border-gray-200">
          <div>
            <h3 class="text-lg font-semibold text-gray-900">集合详情</h3>
            <p class="text-sm text-gray-500 mt-1">集合名称: {{ collectionDetail.name }}</p>
          </div>
          <button class="p-1 text-gray-400 hover:text-gray-600 transition-colors" @click="closeDetailModal">
            <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        <!-- 弹窗内容 -->
        <div class="flex-1 overflow-y-auto p-6 bg-gray-50/50">
          <!-- 顶部概览卡片 -->
          <div class="bg-white rounded-xl shadow-sm border border-gray-200 p-6 mb-6">
            <div class="flex justify-between items-start mb-6">
              <div>
                <h4 class="text-xl font-bold text-gray-900 flex items-center gap-3">
                  {{ collectionDetail.name }}
                  <span :class="getStatusClass(collectionDetail.status)" class="px-2.5 py-0.5 rounded-full text-xs font-medium border border-opacity-20">
                    {{ collectionDetail.status || 'Unknown' }}
                  </span>
                </h4>
                <p class="text-gray-500 text-sm mt-1" v-if="collectionDetail.description">{{ collectionDetail.description }}</p>
                <p class="text-gray-400 text-sm italic mt-1" v-else>暂无描述信息</p>
              </div>
            </div>

            <!-- 核心指标统计 -->
            <div class="grid grid-cols-4 gap-4">
              <div class="bg-blue-50/50 rounded-lg p-4 border border-blue-100 flex flex-col items-center justify-center">
                <span class="text-xs font-medium text-blue-600 mb-1">向量数量</span>
                <span class="text-2xl font-bold text-gray-900 font-mono tracking-tight">{{ collectionDetail.count !== null ? collectionDetail.count.toLocaleString() : '-' }}</span>
              </div>
              <div class="bg-purple-50/50 rounded-lg p-4 border border-purple-100 flex flex-col items-center justify-center">
                <span class="text-xs font-medium text-purple-600 mb-1">向量维度</span>
                <span class="text-2xl font-bold text-gray-900 font-mono tracking-tight">{{ collectionDetail.dimension }}</span>
              </div>
              <div class="bg-indigo-50/50 rounded-lg p-4 border border-indigo-100 flex flex-col items-center justify-center">
                <span class="text-xs font-medium text-indigo-600 mb-1">度量方式</span>
                <span class="text-lg font-bold text-gray-900 font-mono uppercase">{{ collectionDetail.metric_type || '-' }}</span>
              </div>
              <div class="bg-emerald-50/50 rounded-lg p-4 border border-emerald-100 flex flex-col items-center justify-center">
                <span class="text-xs font-medium text-emerald-600 mb-1">数据类型</span>
                <span class="text-lg font-bold text-gray-900 font-mono uppercase">{{ collectionDetail.vector_type || 'FLOAT' }}</span>
              </div>
            </div>
          </div>

          <div class="grid grid-cols-3 gap-6">
            <!-- Schema 定义 (左侧 2/3) -->
            <div class="col-span-2 flex flex-col gap-6">
              <div class="bg-white rounded-xl shadow-sm border border-gray-200 flex flex-col h-full">
                <div class="p-4 border-b border-gray-100 flex items-center justify-between bg-gray-50/30 rounded-t-xl">
                  <h4 class="text-sm font-bold text-gray-900 flex items-center gap-2">
                    <svg class="w-4 h-4 text-gray-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10" />
                    </svg>
                    Schema 结构定义
                  </h4>
                  <span class="text-xs text-gray-500 bg-gray-100 px-2 py-0.5 rounded" v-if="collectionDetail.fields_schema">
                    {{ Object.keys(collectionDetail.fields_schema).length }} 字段
                  </span>
                </div>
                
                <div class="p-0 overflow-hidden rounded-b-xl flex-1">
                  <table v-if="collectionDetail.fields_schema && Object.keys(collectionDetail.fields_schema).length > 0" class="min-w-full divide-y divide-gray-100">
                    <thead class="bg-gray-50 text-gray-500">
                      <tr>
                        <th scope="col" class="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider w-1/3">字段名称</th>
                        <th scope="col" class="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider">数据类型</th>
                      </tr>
                    </thead>
                    <tbody class="bg-white divide-y divide-gray-100">
                      <tr v-for="(type, name) in collectionDetail.fields_schema" :key="name" class="hover:bg-blue-50/30 transition-colors">
                        <td class="px-6 py-3 whitespace-nowrap text-sm font-medium text-gray-900">{{ name }}</td>
                        <td class="px-6 py-3 whitespace-nowrap text-sm text-gray-500 font-mono bg-gray-50/50">{{ type }}</td>
                      </tr>
                    </tbody>
                  </table>
                  <div v-else class="flex flex-col items-center justify-center py-12 px-4 text-center">
                    <div class="p-3 bg-gray-50 rounded-full mb-3">
                      <svg class="w-6 h-6 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 12h16M4 18h16" />
                      </svg>
                    </div>
                    <p class="text-gray-500 text-sm">该集合未定义明确的 Schema (可能是动态模式)</p>
                  </div>
                </div>
              </div>
            </div>

            <!-- 右侧信息 (1/3) -->
            <div class="col-span-1 flex flex-col gap-6">
              <!-- 其他元数据 -->
              <div class="bg-white rounded-xl shadow-sm border border-gray-200">
                <div class="p-4 border-b border-gray-100 bg-gray-50/30 rounded-t-xl">
                  <h4 class="text-sm font-bold text-gray-900 flex items-center gap-2">
                    <svg class="w-4 h-4 text-gray-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                    </svg>
                    元数据信息
                  </h4>
                </div>
                <div class="p-4 space-y-4">
                  <div>
                    <p class="text-xs text-gray-500 mb-1">创建时间</p>
                    <div class="flex items-center gap-2">
                      <svg class="w-4 h-4 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z" />
                      </svg>
                      <span class="text-sm text-gray-900">{{ collectionDetail.created_at || '未知' }}</span>
                    </div>
                  </div>
                </div>
              </div>

              <!-- 参数配置 -->
              <div class="bg-white rounded-xl shadow-sm border border-gray-200 flex-1 flex flex-col">
                <div class="p-4 border-b border-gray-100 bg-gray-50/30 rounded-t-xl">
                  <h4 class="text-sm font-bold text-gray-900 flex items-center gap-2">
                    <svg class="w-4 h-4 text-gray-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                    </svg>
                    额外配置参数
                  </h4>
                </div>
                <div class="p-4 flex-1">
                  <div v-if="collectionDetail.parameters && Object.keys(collectionDetail.parameters).length > 0" class="bg-gray-50 rounded-lg p-3 border border-gray-200 overflow-x-auto h-full max-h-64">
                    <pre class="text-xs font-mono text-gray-600 whitespace-pre">{{ JSON.stringify(collectionDetail.parameters, null, 2) }}</pre>
                  </div>
                  <div v-else class="h-full flex flex-col items-center justify-center text-gray-400 py-8">
                     <span class="text-xs italic">无额外参数配置</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- 弹窗底部 -->
        <div class="flex items-center justify-end gap-3 p-4 border-t border-gray-200">
          <button
            class="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors"
            @click="closeDetailModal"
          >
            关闭
          </button>
        </div>
      </div>
    </div>

  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted, computed } from 'vue'
import { getVectorDatabases, type VectorDatabase } from '@/api/vectorDatabaseApi'
import { createCollection } from '@/api/collectionFuncApi'
import { listCollections, getCollection, type CollectionInfo } from '@/api/collectionApi'
import { useToast } from '@/composables/useToast'

const toast = useToast()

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

// 集合列表相关
const collections = ref<CollectionInfo[]>([])
const loadingCollections = ref(false)
const collectionsPagination = reactive({
  page: 1,
  page_size: 10,
  total: 0,
  total_pages: 0
})

// 详情查看相关
const showDetailModal = ref(false)
const collectionDetail = ref<CollectionInfo | null>(null)
const loadingDetail = ref(false)

// Schema 查看相关
const showSchemaModal = ref(false)
const currentSchema = ref<Record<string, string>>({})

const handleViewSchema = (schema: Record<string, string> | undefined) => {
  if (schema) {
    currentSchema.value = schema
    showSchemaModal.value = true
  }
}

// 查看详情
const handleViewDetail = async (name: string) => {
  if (!selectedVectorDb.value) return

  loadingDetail.value = true
  try {
    const res = await getCollection(
      selectedVectorDb.value.provider,
      selectedVectorDb.value.vector_db_name,
      name
    )
    if (res.success) {
      collectionDetail.value = res.data
      showDetailModal.value = true
    } else {
      toast.error(res.message || '获取集合详情失败')
    }
  } catch (error: any) {
    toast.error('获取集合详情失败: ' + (error.response?.data?.detail || error.message))
  } finally {
    loadingDetail.value = false
  }
}

// 关闭详情弹窗
const closeDetailModal = () => {
  showDetailModal.value = false
  collectionDetail.value = null
}

// 新增集合相关
const showCreateModal = ref(false)
const creating = ref(false)
const createFormData = reactive({
  name: '',
  dimension: 768,
  index_type: 'FLAT',
  vector_type: 'FLOAT',
  metric_type: 'Cosine',
  description: '',
  schema_fields: [] as Array<{name: string, type: string}>
})

// 集合名称校验
const nameError = computed(() => {
  const name = createFormData.name
  if (!name) return ''
  if (name.length < 3 || name.length > 32) return '长度需在 3-32 位之间'
  if (!/^[a-zA-Z0-9_-]+$/.test(name)) return '包含非法字符（仅限字母、数字、_、-）'
  return ''
})

// 下拉选项
const dimensionOptions = ref<Array<{label: string, value: number}>>([])
const indexTypeOptions = ref<Array<{label: string, value: string}>>([])

// 新增 Schema 字段
const addSchemaField = () => {
  createFormData.schema_fields.push({ name: '', type: 'string' })
}

// 移除 Schema 字段
const removeSchemaField = (index: number) => {
  createFormData.schema_fields.splice(index, 1)
}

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
  // 重置选择的数据库
  selectedVectorDb.value = null
  collections.value = []
  collectionsPagination.page = 1
  collectionsPagination.total = 0
  collectionsPagination.total_pages = 0
}

// 切换数据库
const handleVectorDbChange = () => {
  collectionsPagination.page = 1
  if (selectedVectorDb.value) {
    fetchCollections()
    // 解析 parameters
    if (selectedVectorDb.value.parameters) {
      const params = selectedVectorDb.value.parameters as any[]
      
      // 查找 dimension
      const dimParam = params.find(p => p.name === 'dimension' || p.name === 'dim')
      if (dimParam) {
        // 设置选项
        if (dimParam.options && Array.isArray(dimParam.options)) {
          dimensionOptions.value = dimParam.options.map((opt: any) => {
             if (typeof opt === 'object' && opt !== null) {
               return { label: String(opt.label || opt.value), value: Number(opt.value) }
             }
             return { label: String(opt), value: Number(opt) }
          })
        } else {
          dimensionOptions.value = []
        }
        
        // 设置默认值
        if (dimParam.default !== undefined && dimParam.default !== null) {
          createFormData.dimension = Number(dimParam.default)
        } else if (dimParam.value !== undefined && dimParam.value !== null) {
           createFormData.dimension = Number(dimParam.value)
        } else if (dimensionOptions.value.length > 0) {
           createFormData.dimension = dimensionOptions.value[0].value
        }
      } else {
         dimensionOptions.value = []
      }

      // 查找 index_type
      const indexParam = params.find(p => p.name === 'index_type')
      if (indexParam) {
        // 设置选项
        if (indexParam.options && Array.isArray(indexParam.options)) {
           indexTypeOptions.value = indexParam.options.map((opt: any) => {
             if (typeof opt === 'object' && opt !== null) {
               return { label: String(opt.label || opt.value), value: String(opt.value) }
             }
             return { label: String(opt), value: String(opt) }
           })
        } else {
           indexTypeOptions.value = []
        }
        
        // 设置默认值
        if (indexParam.default !== undefined && indexParam.default !== null) {
          createFormData.index_type = String(indexParam.default)
        } else if (indexParam.value !== undefined && indexParam.value !== null) {
           createFormData.index_type = String(indexParam.value)
        } else if (indexTypeOptions.value.length > 0) {
           createFormData.index_type = indexTypeOptions.value[0].value
        }
      } else {
        indexTypeOptions.value = []
      }

      // 查找 metric_type
      const metricParam = params.find(p => p.name === 'metric_type' || p.name === 'metric')
      if (metricParam && (metricParam.default || metricParam.value)) {
        createFormData.metric_type = metricParam.default || metricParam.value
      }
    }
  } else {
    collections.value = []
    collectionsPagination.total = 0
    collectionsPagination.total_pages = 0
    dimensionOptions.value = []
    indexTypeOptions.value = []
  }
}

// 获取集合列表
const fetchCollections = async () => {
  if (!selectedVectorDb.value) return

  loadingCollections.value = true
  try {
    const res = await listCollections(
      selectedVectorDb.value.provider,
      selectedVectorDb.value.vector_db_name,
      collectionsPagination.page,
      collectionsPagination.page_size
    )
    if (res.success) {
      collections.value = res.data.items
      Object.assign(collectionsPagination, res.data.pagination)
    }
  } catch (error: any) {
    const errorMsg = error.response?.data?.detail || error.message
    // 如果错误信息包含换行符，保留换行显示
    toast.error(errorMsg)
    // 清空列表数据，避免显示旧数据
    collections.value = []
    collectionsPagination.total = 0
    collectionsPagination.total_pages = 0
  } finally {
    loadingCollections.value = false
  }
}

// 分页切换
const handlePageChange = (newPage: number) => {
  collectionsPagination.page = newPage
  fetchCollections()
}

// 创建集合
const handleCreateCollection = async () => {
  if (!selectedVectorDb.value) return
  
  const name = createFormData.name.trim()
  if (!name) {
    toast.warning('请输入集合名称')
    return
  }

  // 校验集合名称规则
  // 1. 长度 3-32
  if (name.length < 3 || name.length > 32) {
    toast.warning('集合名称长度必须在 3-32 个字符之间')
    return
  }
  // 2. 字母、数字、下划线、中划线
  const nameRegex = /^[a-zA-Z0-9_-]+$/
  if (!nameRegex.test(name)) {
    toast.warning('集合名称仅支持字母、数字、下划线(_)和中划线(-)')
    return
  }

  if (!createFormData.dimension || createFormData.dimension <= 0) {
    toast.warning('请输入有效的向量维度')
    return
  }

  creating.value = true
  try {
    const { index_type, ...restData } = createFormData
    const res = await createCollection(
      selectedVectorDb.value.provider,
      selectedVectorDb.value.vector_db_name,
      { 
        ...restData,
        name: name, // 使用 trim 后的名称
        parameters: {
          index_type: index_type
        }
      }
    )
    if (res.success) {
      toast.success('集合创建成功')
      showCreateModal.value = false
      // 重置表单
      createFormData.name = ''
      createFormData.description = ''
      createFormData.schema_fields = []
      // 刷新列表
      fetchCollections()
    }
  } catch (error: any) {
    toast.error('创建集合失败: ' + (error.response?.data?.detail || error.message))
  } finally {
    creating.value = false
  }
}

// 状态样式
const getStatusClass = (status: string | null) => {
  if (!status) return 'bg-gray-100 text-gray-600'
  const s = status.toLowerCase()
  if (s === 'loaded' || s === 'running' || s === 'online') return 'bg-green-100 text-green-700'
  if (s === 'loading' || s === 'creating') return 'bg-yellow-100 text-yellow-700'
  if (s === 'error' || s === 'offline') return 'bg-red-100 text-red-700'
  return 'bg-blue-100 text-blue-700'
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
