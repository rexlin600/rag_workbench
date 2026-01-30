<template>
  <div class="space-y-4">
    <div class="bg-white rounded-lg shadow p-4">
      <div class="flex justify-between items-center mb-4">
        <div>
          <h2 class="text-xl font-bold text-gray-900">LLM模型管理</h2>
          <p class="text-gray-600 text-sm mt-0.5">管理大语言模型配置</p>
        </div>
        <button
          @click="openCreateDialog"
          class="inline-flex items-center justify-center rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-9 gap-2"
        >
          <Plus class="h-4 w-4" />
          新增模型
        </button>
      </div>

      <!-- 筛选条件 -->
      <div class="mb-4 flex items-center gap-3">
        <label class="text-sm font-medium text-gray-700">供应商筛选：</label>
        <select
          v-model="selectedProvider"
          @change="handleProviderChange"
          class="px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 w-60"
        >
          <option value="">全部供应商</option>
          <option v-for="item in availableProviders" :key="item.provider" :value="item.provider">
            {{ item.displayName }}
          </option>
        </select>
        <button
          v-if="selectedProvider"
          @click="clearFilter"
          class="inline-flex items-center gap-1 px-3 py-2 text-sm text-gray-600 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-colors"
        >
          <X class="h-4 w-4" />
          清除筛选
        </button>
      </div>

      <!-- 表格 -->
      <div class="rounded-md border border-gray-200 overflow-hidden">
        <div class="overflow-x-auto">
          <table class="w-full border-collapse">
            <thead>
              <tr class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80">
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  供应商
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  模型名称
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  描述信息
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  上下文窗口
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  模型类型
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  能力
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  状态
                </th>
                <th
                  class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm [&:has([role=checkbox])]:pr-0"
                >
                  操作
                </th>
              </tr>
            </thead>
            <tbody class="[&_tr:last-child]:border-0">
              <tr v-if="loading" class="border-b border-gray-200 transition-colors">
                <td colspan="8" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  <div class="flex items-center justify-center gap-2">
                    <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
                    <span>加载中...</span>
                  </div>
                </td>
              </tr>
              <tr v-else-if="llmConfigs.length === 0" class="border-b border-gray-200 transition-colors">
                <td colspan="8" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  暂无数据
                </td>
              </tr>
              <tr
                v-else
                v-for="item in llmConfigs"
                :key="item.id"
                class="border-b border-gray-200 transition-colors hover:bg-gray-50/50 data-[state=selected]:bg-gray-50"
              >
                <td class="h-12 px-4 align-middle text-sm">
                  <div>
                    <div
                      :class="getProviderColorClass(item.provider)"
                      class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                    >
                      {{ item.provider_display_name }}
                    </div>
                    <div class="text-xs text-gray-500 mt-0.5">{{ item.model_name }}</div>
                  </div>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span class="font-medium text-gray-900">{{ item.model_display_name }}</span>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-600">
                  <span class="line-clamp-2 max-w-xs" :title="item.description || '暂无描述'">
                    {{ item.description || '-' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span class="text-gray-700">
                    {{ formatContextWindow(item.context_window) }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="getModelTypeColorClass(item.model_type)"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                  >
                    {{ getModelTypeLabel(item.model_type) }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <div class="flex flex-wrap gap-1">
                    <span v-if="item.support_vision" class="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-purple-100 text-purple-800">
                      视觉
                    </span>
                    <span v-if="item.support_function" class="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-blue-100 text-blue-800">
                      函数
                    </span>
                    <span v-if="item.support_stream" class="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-green-100 text-green-800">
                      流式
                    </span>
                  </div>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="item.is_enabled ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-800'"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                  >
                    {{ item.is_enabled ? '启用' : '禁用' }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-left text-sm">
                  <div class="flex items-center gap-2">
                    <button
                      @click="openEditDialog(item)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-blue-600 hover:text-blue-900 hover:underline h-9 px-3"
                    >
                      编辑
                    </button>
                    <button
                      v-if="item.is_enabled"
                      @click="handleDisable(item)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-orange-600 hover:text-orange-900 hover:underline h-9 px-3"
                    >
                      禁用
                    </button>
                    <button
                      v-else
                      @click="handleEnable(item)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-green-600 hover:text-green-900 hover:underline h-9 px-3"
                    >
                      启用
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
            :disabled="pagination.page <= 1"
            class="inline-flex items-center justify-center rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium transition-colors hover:bg-gray-50 hover:text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-8"
          >
            上一页
          </button>
          <span class="text-sm text-gray-700 px-2">
            第 {{ pagination.page }} / {{ pagination.total_pages }} 页
          </span>
          <button
            @click="changePage(pagination.page + 1)"
            :disabled="pagination.page >= pagination.total_pages"
            class="inline-flex items-center justify-center rounded-md border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium transition-colors hover:bg-gray-50 hover:text-gray-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 h-8"
          >
            下一页
          </button>
        </div>
      </div>
    </div>

    <!-- 新增/编辑对话框 -->
    <div
      v-if="showDialog"
      class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4"
    >
      <div
        class="bg-white rounded-2xl shadow-xl w-full max-w-4xl mx-auto flex flex-col max-h-[95vh] overflow-hidden"
        @click.stop
      >
        <!-- 标题栏 -->
        <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white">
          <h3 class="text-xl font-semibold text-gray-900">
            {{ isEditMode ? '编辑LLM模型' : '新增LLM模型' }}
          </h3>
          <button
            @click="closeDialog"
            type="button"
            class="text-gray-400 hover:text-gray-600 transition-colors p-1 hover:bg-gray-100 rounded-lg"
          >
            <X class="w-5 h-5" />
          </button>
        </div>

        <!-- 表单内容区域 -->
        <div class="flex-1 overflow-y-auto px-6 py-6 bg-gradient-to-br from-gray-50/50 to-white">
          <form @submit.prevent="handleSubmit" class="space-y-6">
            <!-- 第一行：供应商、模型名称 -->
            <div class="grid grid-cols-2 gap-4">
              <!-- 供应商 -->
              <div>
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  供应商<span class="text-red-500 ml-1">*</span>
                </label>
                <input
                  v-model="formData.provider"
                  type="text"
                  :disabled="isEditMode"
                  required
                  class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 disabled:bg-gradient-to-r disabled:from-gray-50 disabled:to-gray-50/50 disabled:shadow-inner disabled:cursor-not-allowed"
                  placeholder="例如: OpenAI"
                />
                <p v-if="isEditMode" class="text-xs text-gray-500 mt-2 px-2 py-1 bg-blue-50 border border-blue-100 rounded-lg inline-block">
                  供应商创建后不可修改
                </p>
              </div>

              <!-- 模型名称 -->
              <div>
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  模型名称<span class="text-red-500 ml-1">*</span>
                </label>
                <input
                  v-model="formData.model_name"
                  type="text"
                  :disabled="isEditMode"
                  required
                  class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 disabled:bg-gradient-to-r disabled:from-gray-50 disabled:to-gray-50/50 disabled:shadow-inner disabled:cursor-not-allowed font-mono"
                  placeholder="例如: gpt-4o"
                />
                <p v-if="isEditMode" class="text-xs text-gray-500 mt-2 px-2 py-1 bg-blue-50 border border-blue-100 rounded-lg inline-block">
                  模型名称创建后不可修改
                </p>
              </div>
            </div>

            <!-- 第二行：供应商显示名称、模型显示名称 -->
            <div class="grid grid-cols-2 gap-4">
              <!-- 供应商显示名称 -->
              <div>
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  供应商显示名称<span class="text-red-500 ml-1">*</span>
                </label>
                <input
                  v-model="formData.provider_display_name"
                  type="text"
                  required
                  class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                  placeholder="例如: OpenAI"
                />
              </div>

              <!-- 模型显示名称 -->
              <div>
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  模型显示名称<span class="text-red-500 ml-1">*</span>
                </label>
                <input
                  v-model="formData.model_display_name"
                  type="text"
                  required
                  class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                  placeholder="例如: GPT-4o"
                />
              </div>
            </div>

            <!-- 第三行：模型类型、认证方式 -->
            <div class="grid grid-cols-2 gap-4">
              <!-- 模型类型 -->
              <div>
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  模型类型<span class="text-red-500 ml-1">*</span>
                </label>
                <select
                  v-model="formData.model_type"
                  required
                  class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                >
                  <option value="chat">对话模型 (Chat)</option>
                  <option value="completion">补全模型 (Completion)</option>
                  <option value="image">图像模型 (Image)</option>
                </select>
              </div>

              <!-- 认证方式 -->
              <div>
                <label class="block text-sm font-semibold text-gray-700 mb-2">
                  认证方式<span class="text-red-500 ml-1">*</span>
                </label>
                <select
                  v-model="formData.auth_type"
                  required
                  class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                >
                  <option value="bearer">Bearer Token</option>
                  <option value="api_key">API Key</option>
                  <option value="oauth">OAuth 2.0</option>
                </select>
              </div>
            </div>

            <!-- 描述 -->
            <div>
              <label class="block text-sm font-semibold text-gray-700 mb-2">
                描述
              </label>
              <textarea
                v-model="formData.description"
                rows="2"
                class="w-full px-4 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm resize-none bg-white shadow-sm transition-all hover:border-gray-400"
                placeholder="请输入LLM模型描述"
              ></textarea>
            </div>

            <!-- API配置 -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">API 配置</h4>
              <div class="grid grid-cols-1 gap-4">
                <!-- Base URL -->
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">
                    API 基础地址
                  </label>
                  <input
                    v-model="formData.base_url"
                    type="text"
                    class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 font-mono text-xs"
                    placeholder="例如: https://api.openai.com/v1"
                  />
                </div>

                <!-- API 版本、区域 -->
                <div class="grid grid-cols-2 gap-4">
                  <div>
                    <label class="block text-sm font-medium text-gray-700 mb-2">
                      API 版本
                    </label>
                    <input
                      v-model="formData.api_version"
                      type="text"
                      class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                      placeholder="例如: 2024-01-01-preview"
                    />
                  </div>
                  <div>
                    <label class="block text-sm font-medium text-gray-700 mb-2">
                      区域/机房
                    </label>
                    <input
                      v-model="formData.region"
                      type="text"
                      class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                      placeholder="例如: cn-beijing"
                    />
                  </div>
                </div>
              </div>
            </div>

            <!-- Token限制 -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">Token 限制</h4>
              <div class="grid grid-cols-3 gap-4">
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">
                    最大输入 Tokens
                  </label>
                  <input
                    v-model.number="formData.max_input_tokens"
                    type="number"
                    min="1"
                    class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                    placeholder="例如: 128000"
                  />
                </div>
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">
                    最大输出 Tokens
                  </label>
                  <input
                    v-model.number="formData.max_output_tokens"
                    type="number"
                    min="1"
                    class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                    placeholder="例如: 4096"
                  />
                </div>
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">
                    上下文窗口
                  </label>
                  <input
                    v-model.number="formData.context_window"
                    type="number"
                    min="1"
                    class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400"
                    placeholder="例如: 128000"
                  />
                </div>
              </div>
            </div>

            <!-- 能力配置 -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">能力配置</h4>
              <div class="flex flex-wrap gap-6">
                <label class="flex items-center gap-2 cursor-pointer">
                  <input
                    v-model="formData.support_vision"
                    type="checkbox"
                    class="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
                  />
                  <span class="text-sm text-gray-700">支持视觉能力</span>
                </label>
                <label class="flex items-center gap-2 cursor-pointer">
                  <input
                    v-model="formData.support_function"
                    type="checkbox"
                    class="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
                  />
                  <span class="text-sm text-gray-700">支持 Function Calling</span>
                </label>
                <label class="flex items-center gap-2 cursor-pointer">
                  <input
                    v-model="formData.support_stream"
                    type="checkbox"
                    class="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
                  />
                  <span class="text-sm text-gray-700">支持流式输出</span>
                </label>
              </div>
            </div>

            <!-- 启用状态（仅创建时显示） -->
            <div v-if="!isEditMode">
              <label class="flex items-center gap-2 cursor-pointer">
                <input
                  v-model="formData.is_enabled"
                  type="checkbox"
                  class="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
                />
                <span class="text-sm font-medium text-gray-700">启用此模型</span>
              </label>
            </div>
            <div v-else class="flex items-center">
              <p class="text-xs text-gray-500 px-2 py-1 bg-blue-50 border border-blue-100 rounded-lg">
                启用状态请通过列表中的启用/禁用按钮操作
              </p>
            </div>

            <!-- 参数配置（默认折叠） -->
            <div>
              <div class="flex items-center justify-between mb-2">
                <label class="block text-sm font-semibold text-gray-700">
                  模型参数配置<span class="text-red-500 ml-1">*</span>
                </label>
                <button
                  @click="parametersExpanded = !parametersExpanded"
                  type="button"
                  class="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-gray-600 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-all"
                >
                  <span>{{ parametersExpanded ? '折叠' : '展开' }}</span>
                  <ChevronDown
                    :class="[
                      'h-4 w-4 transition-transform duration-200',
                      parametersExpanded ? '' : '-rotate-90'
                    ]"
                  />
                </button>
              </div>
              <!-- 折叠状态预览 -->
              <div
                v-if="!parametersExpanded"
                @click="parametersExpanded = true"
                class="rounded-xl border-2 border-dashed border-gray-300 bg-gradient-to-br from-gray-50 to-gray-100/50 hover:border-blue-400 hover:from-blue-50 hover:to-blue-100/50 cursor-pointer transition-all shadow-sm hover:shadow-md"
              >
                <div class="px-4 py-3">
                  <div class="flex items-center justify-between">
                    <div class="flex items-center gap-2">
                      <div class="w-2 h-2 rounded-full bg-blue-500"></div>
                      <span class="text-xs font-medium text-gray-600">
                        {{ getParametersPreview() }}
                      </span>
                    </div>
                    <span class="text-xs text-gray-400">
                      点击展开查看完整配置
                    </span>
                  </div>
                </div>
              </div>
              <!-- 展开状态 -->
              <div
                v-show="parametersExpanded"
                class="rounded-xl border border-gray-200 bg-white shadow-sm overflow-hidden"
              >
                <JsonEditor
                  v-model="parametersJson"
                  label=""
                  hint="JSON 格式的参数配置列表，用于定义 temperature、top_p 等可调节参数"
                  :height="'300px'"
                  @error="handleJsonError"
                />
              </div>
            </div>

            <!-- 按钮 -->
            <div class="flex justify-end gap-3 pt-4 border-t border-gray-200">
              <button
                @click="closeDialog"
                type="button"
                class="inline-flex items-center justify-center rounded-xl border-2 border-gray-300 bg-white px-5 py-2 text-sm font-semibold text-gray-700 shadow-sm transition-all duration-200 hover:bg-gray-50 hover:border-gray-400 hover:shadow-md hover:-translate-y-0.5 active:translate-y-0 active:shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-gray-500 focus-visible:ring-offset-2 h-9"
              >
                取消
              </button>
              <button
                type="submit"
                :disabled="submitting || jsonError !== null"
                class="inline-flex items-center justify-center rounded-xl bg-gradient-to-r from-blue-600 to-blue-700 px-5 py-2 text-sm font-semibold text-white shadow-md shadow-blue-500/30 transition-all duration-200 hover:from-blue-700 hover:to-blue-800 hover:shadow-lg hover:shadow-blue-500/40 hover:-translate-y-0.5 active:translate-y-0 active:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:translate-y-0 disabled:hover:shadow-md h-9"
              >
                {{ submitting ? '提交中...' : isEditMode ? '更新' : '创建' }}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  createLLMConfig,
  disableLLMConfig,
  enableLLMConfig,
  getLLMConfigs,
  updateLLMConfig,
  type LLMConfig,
  type LLMConfigCreate,
  type LLMConfigUpdate,
  type PaginationResponse,
} from '@/services/llmConfigApi'
import JsonEditor from '@/components/ui/JsonEditor.vue'
import { useToast } from '@/composables/useToast'
import { getProviderColorClass } from '@/utils/colorUtils'
import { ChevronDown, Plus, X } from 'lucide-vue-next'
import { onMounted, reactive, ref } from 'vue'

// Toast 通知
const toast = useToast()

// 数据
const llmConfigs = ref<LLMConfig[]>([])
const loading = ref(false)
const pagination = ref<PaginationResponse | null>(null)
const currentPage = ref(1)
const pageSize = ref(20)

// 筛选条件
const selectedProvider = ref<string>('')
const availableProviders = ref<Array<{ provider: string; displayName: string }>>([])

// 对话框
const showDialog = ref(false)
const isEditMode = ref(false)
const submitting = ref(false)
const parametersExpanded = ref(false)

// 当前编辑的模型
const currentProvider = ref('')
const currentModelName = ref('')

const formData = reactive<LLMConfigCreate & { id?: number }>({
  provider: '',
  provider_display_name: '',
  model_name: '',
  model_display_name: '',
  model_type: 'chat',
  description: null,
  base_url: null,
  api_version: null,
  region: null,
  auth_type: 'bearer',
  max_input_tokens: null,
  max_output_tokens: null,
  context_window: null,
  support_vision: false,
  support_function: false,
  support_stream: true,
  parameters: [],
  is_enabled: true,
})

// 参数配置 JSON 字符串
const parametersJson = ref('')
const jsonError = ref<string | null>(null)

// 获取模型类型标签
const getModelTypeLabel = (type: string): string => {
  const labels: Record<string, string> = {
    chat: '对话',
    completion: '补全',
    image: '图像',
  }
  return labels[type] || type
}

// 获取模型类型颜色
const getModelTypeColorClass = (type: string): string => {
  const colors: Record<string, string> = {
    chat: 'bg-blue-100 text-blue-800',
    completion: 'bg-green-100 text-green-800',
    image: 'bg-purple-100 text-purple-800',
  }
  return colors[type] || 'bg-gray-100 text-gray-800'
}

// 格式化上下文窗口显示（1K=1000, 1M=1000K）
const formatContextWindow = (contextWindow: number | null): string => {
  if (!contextWindow) return '-'
  if (contextWindow >= 1000000) {
    return (contextWindow / 1000000).toFixed(0).replace(/\.0$/, '') + 'M'
  }
  if (contextWindow >= 1000) {
    return (contextWindow / 1000).toFixed(0).replace(/\.0$/, '') + 'K'
  }
  return contextWindow.toString()
}

// 将 parametersJson 转换为 parameters
const parseParameters = (): Array<Record<string, any>> | null => {
  if (!parametersJson.value.trim()) {
    return []
  }
  try {
    const parsed = JSON.parse(parametersJson.value)
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return null
  }
}

// 将 parameters 转换为 JSON 字符串
const formatParameters = (params: Array<Record<string, any>> | null): string => {
  if (!params || !Array.isArray(params) || params.length === 0) {
    return '[]'
  }
  try {
    return JSON.stringify(params, null, 2)
  } catch {
    return '[]'
  }
}

// 加载数据
const loadLLMConfigs = async () => {
  loading.value = true
  try {
    const response = await getLLMConfigs(
      currentPage.value,
      pageSize.value,
      selectedProvider.value || undefined
    )
    if (response.success) {
      llmConfigs.value = response.data.items
      pagination.value = response.data.pagination

      // 提取所有唯一的供应商（provider 和 display_name）
      const providersMap = new Map<string, string>()
      response.data.items.forEach((item) => {
        if (item.provider && !providersMap.has(item.provider)) {
          providersMap.set(item.provider, item.provider_display_name)
        }
      })
      // 如果当前没有筛选，更新供应商列表
      if (!selectedProvider.value) {
        availableProviders.value = Array.from(providersMap.entries())
          .map(([provider, displayName]) => ({ provider, displayName }))
          .sort((a, b) => a.displayName.localeCompare(b.displayName, 'zh-CN'))
      }
    }
  } catch (_error) {
    toast.error('加载LLM配置失败，请稍后重试')
  } finally {
    loading.value = false
  }
}

// 加载所有供应商（不分页，用于筛选下拉框）
const loadAllProviders = async () => {
  try {
    // 获取第一页大量数据以获取所有供应商
    const response = await getLLMConfigs(1, 1000)
    if (response.success) {
      const providersMap = new Map<string, string>()
      response.data.items.forEach((item) => {
        if (item.provider && !providersMap.has(item.provider)) {
          providersMap.set(item.provider, item.provider_display_name)
        }
      })
      availableProviders.value = Array.from(providersMap.entries())
        .map(([provider, displayName]) => ({ provider, displayName }))
        .sort((a, b) => a.displayName.localeCompare(b.displayName, 'zh-CN'))
    }
  } catch (_error) {
    // 静默处理错误，供应商筛选失败时显示所有配置
  }
}

// 处理供应商筛选变更
const handleProviderChange = () => {
  currentPage.value = 1 // 重置到第一页
  loadLLMConfigs()
}

// 清除筛选
const clearFilter = () => {
  selectedProvider.value = ''
  currentPage.value = 1
  loadLLMConfigs()
}

// 切换页码
const changePage = (page: number) => {
  if (pagination.value && page >= 1 && page <= pagination.value.total_pages) {
    currentPage.value = page
    loadLLMConfigs()
  }
}

// 打开创建对话框
const openCreateDialog = () => {
  isEditMode.value = false
  formData.provider = ''
  formData.provider_display_name = ''
  formData.model_name = ''
  formData.model_display_name = ''
  formData.model_type = 'chat'
  formData.description = null
  formData.base_url = null
  formData.api_version = null
  formData.region = null
  formData.auth_type = 'bearer'
  formData.max_input_tokens = null
  formData.max_output_tokens = null
  formData.context_window = null
  formData.support_vision = false
  formData.support_function = false
  formData.support_stream = true
  formData.parameters = []
  formData.is_enabled = true
  parametersJson.value = '[]'
  jsonError.value = null
  parametersExpanded.value = false
  currentProvider.value = ''
  currentModelName.value = ''
  showDialog.value = true
}

// 打开编辑对话框
const openEditDialog = (item: LLMConfig) => {
  isEditMode.value = true
  formData.id = item.id
  formData.provider = item.provider
  formData.provider_display_name = item.provider_display_name
  formData.model_name = item.model_name
  formData.model_display_name = item.model_display_name
  formData.model_type = item.model_type
  formData.description = item.description || null
  formData.base_url = item.base_url || null
  formData.api_version = item.api_version || null
  formData.region = item.region || null
  formData.auth_type = item.auth_type
  formData.max_input_tokens = item.max_input_tokens
  formData.max_output_tokens = item.max_output_tokens
  formData.context_window = item.context_window
  formData.support_vision = item.support_vision
  formData.support_function = item.support_function
  formData.support_stream = item.support_stream
  formData.parameters = item.parameters || []
  currentProvider.value = item.provider
  currentModelName.value = item.model_name
  parametersJson.value = formatParameters(item.parameters)
  jsonError.value = null
  parametersExpanded.value = false
  showDialog.value = true
}

// 关闭对话框
const closeDialog = () => {
  showDialog.value = false
  submitting.value = false
  parametersExpanded.value = false
  jsonError.value = null
}

// 获取参数配置预览文本
const getParametersPreview = (): string => {
  try {
    const parsed = JSON.parse(parametersJson.value)
    if (Array.isArray(parsed) && parsed.length > 0) {
      const count = parsed.length
      return `已配置 ${count} 个参数项`
    }
    return '空配置（点击展开编辑）'
  } catch {
    return '无效的JSON格式（点击展开编辑）'
  }
}

// JSON错误处理
const handleJsonError = (error: string | null) => {
  jsonError.value = error
}

// 提交表单
const handleSubmit = async () => {
  submitting.value = true
  try {
    const parameters = parseParameters()
    if (parameters === null) {
      toast.warning('参数配置格式不正确，请输入有效的 JSON 格式')
      submitting.value = false
      return
    }
    if (jsonError.value) {
      toast.warning('请先修复 JSON 格式错误')
      submitting.value = false
      return
    }

    if (isEditMode.value) {
      const updateData: LLMConfigUpdate = {
        provider_display_name: formData.provider_display_name.trim(),
        model_display_name: formData.model_display_name.trim(),
        model_type: formData.model_type,
        description: formData.description?.trim() || null,
        base_url: formData.base_url?.trim() || null,
        api_version: formData.api_version?.trim() || null,
        region: formData.region?.trim() || null,
        auth_type: formData.auth_type,
        max_input_tokens: formData.max_input_tokens,
        max_output_tokens: formData.max_output_tokens,
        context_window: formData.context_window,
        support_vision: formData.support_vision,
        support_function: formData.support_function,
        support_stream: formData.support_stream,
        parameters: parameters,
      }
      const response = await updateLLMConfig(
        currentProvider.value,
        currentModelName.value,
        updateData
      )
      if (response.success) {
        toast.success('LLM配置更新成功')
        closeDialog()
        loadLLMConfigs()
      } else {
        toast.error(response.message || '更新失败')
      }
    } else {
      const createData: LLMConfigCreate = {
        provider: formData.provider.trim(),
        provider_display_name: formData.provider_display_name.trim(),
        model_name: formData.model_name.trim(),
        model_display_name: formData.model_display_name.trim(),
        model_type: formData.model_type,
        description: formData.description?.trim() || null,
        base_url: formData.base_url?.trim() || null,
        api_version: formData.api_version?.trim() || null,
        region: formData.region?.trim() || null,
        auth_type: formData.auth_type,
        max_input_tokens: formData.max_input_tokens,
        max_output_tokens: formData.max_output_tokens,
        context_window: formData.context_window,
        support_vision: formData.support_vision,
        support_function: formData.support_function,
        support_stream: formData.support_stream,
        parameters: parameters,
        is_enabled: formData.is_enabled ?? true,
      }
      const response = await createLLMConfig(createData)
      if (response.success) {
        toast.success('LLM配置创建成功')
        closeDialog()
        loadLLMConfigs()
      } else {
        toast.error(response.message || '创建失败')
      }
    }
  } catch (error: unknown) {
    const err = error as { response?: { data?: { detail?: string } }; message?: string }
    const message =
      err.response?.data?.detail || err.message || '操作失败，请稍后重试'
    toast.error(message)
  } finally {
    submitting.value = false
  }
}

// 启用配置
const handleEnable = async (item: LLMConfig) => {
  try {
    const response = await enableLLMConfig(item.provider, item.model_name)
    if (response.success) {
      toast.success('LLM配置已启用')
      loadLLMConfigs()
    } else {
      toast.error(response.message || '启用失败')
    }
  } catch (error: unknown) {
    const err = error as { response?: { data?: { detail?: string } }; message?: string }
    const message =
      err.response?.data?.detail || err.message || '启用失败，请稍后重试'
    toast.error(message)
  }
}

// 禁用配置
const handleDisable = async (item: LLMConfig) => {
  try {
    const response = await disableLLMConfig(item.provider, item.model_name)
    if (response.success) {
      toast.success('LLM配置已禁用')
      loadLLMConfigs()
    } else {
      toast.error(response.message || '禁用失败')
    }
  } catch (error: unknown) {
    const err = error as { response?: { data?: { detail?: string } }; message?: string }
    const message =
      err.response?.data?.detail || err.message || '禁用失败，请稍后重试'
    toast.error(message)
  }
}

// 初始化
onMounted(() => {
  loadAllProviders()
  loadLLMConfigs()
})
</script>
