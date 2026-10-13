<template>
  <div class="flex flex-col h-full">
    <PageHead title="提示词模版" subtitle="按场景组织 — 问答 / 摘要 / 抽取 / 自定义">
      <template #meta>
        <div class="flex items-center gap-2">
          <button
            type="button"
            @click="loadTemplates"
            :disabled="loading"
            class="btn"
          >
            <RefreshCw class="h-4 w-4" :class="{ 'animate-spin': loading }" />
            {{ loading ? '刷新中...' : '刷新' }}
          </button>
          <button
            @click="openCreateDialog"
            class="btn btn-primary"
          >
            <Plus class="h-4 w-4" />
            新增模板
          </button>
        </div>
      </template>
    </PageHead>

    <div class="flex-1 overflow-y-auto p-6">
      <!-- 筛选条件 -->
      <div class="mb-4 flex items-center gap-3">
        <label class="text-sm font-medium text-gray-700">模板类型筛选：</label>
        <select
          v-model="selectedTemplateType"
          @change="handleTemplateTypeChange"
          class="px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white shadow-sm transition-all hover:border-gray-400 w-60"
        >
          <option value="">全部类型</option>
          <option v-for="(label, value) in TEMPLATE_TYPE_OPTIONS" :key="value" :value="value">
            {{ label }}
          </option>
        </select>
        <button
          v-if="selectedTemplateType"
          @click="clearFilter"
          class="inline-flex items-center gap-1 px-3 py-2 text-sm text-gray-600 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-colors"
        >
          <X class="h-4 w-4" />
          清除筛选
        </button>
      </div>

      <!-- 表格 -->
      <div class="bg-white border border-gray-200 rounded-lg overflow-hidden">
        <div class="overflow-x-auto">
          <table class="w-full border-collapse">
            <thead>
              <tr class="border-b border-gray-200 bg-gray-50/50 hover:bg-gray-50/80">
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">
                  模板类型
                </th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">
                  模板名称
                </th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">
                  描述
                </th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">
                  语言
                </th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">
                  版本
                </th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">
                  状态
                </th>
                <th class="h-12 px-4 text-left align-middle font-medium text-gray-700 text-sm">
                  操作
                </th>
              </tr>
            </thead>
            <tbody class="[&_tr:last-child]:border-0">
              <tr v-if="loading" class="border-b border-gray-200 transition-colors">
                <td colspan="9" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  <div class="flex items-center justify-center gap-2">
                    <div class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></div>
                    <span>加载中...</span>
                  </div>
                </td>
              </tr>
              <tr v-else-if="templates.length === 0" class="border-b border-gray-200 transition-colors">
                <td colspan="9" class="h-24 px-4 text-center align-middle text-sm text-gray-500">
                  暂无数据
                </td>
              </tr>
              <tr
                v-else
                v-for="item in templates"
                :key="item.id"
                class="border-b border-gray-200 transition-colors hover:bg-gray-50/50 data-[state=selected]:bg-gray-50"
              >
                <td class="h-12 px-4 align-middle text-sm">
                  <span
                    :class="getTemplateTypeColorClass(item.template_type)"
                    class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                  >
                    {{ item.template_type_name || TEMPLATE_TYPE_OPTIONS[item.template_type] }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span class="font-medium text-gray-900">{{ item.template_name }}</span>
                </td>
                <td class="h-12 px-4 align-middle text-sm text-gray-600 max-w-[300px]">
                  <div class="truncate" :title="item.description || '暂无描述'">
                    {{ item.description || '-' }}
                  </div>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span class="text-gray-700">
                    {{ item.language_name || LANGUAGE_OPTIONS[item.language] }}
                  </span>
                </td>
                <td class="h-12 px-4 align-middle text-sm">
                  <span class="font-mono text-xs text-gray-600 bg-gray-100 px-2 py-1 rounded">
                    {{ item.version }}
                  </span>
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
                      @click="handleDelete(item)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-red-600 hover:text-red-900 hover:underline h-9 px-3"
                    >
                      删除
                    </button>
                    <button
                      v-if="item.is_enabled"
                      @click="handleToggle(item, false)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 text-orange-600 hover:text-orange-900 hover:underline h-9 px-3"
                    >
                      禁用
                    </button>
                    <button
                      v-else
                      @click="handleToggle(item, true)"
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
            class="btn btn-sm"
          >
            上一页
          </button>
          <span class="text-sm text-gray-700 px-2">
            第 {{ pagination.page }} / {{ pagination.total_pages }} 页
          </span>
          <button
            @click="changePage(pagination.page + 1)"
            :disabled="pagination.page >= pagination.total_pages"
            class="btn btn-sm"
          >
            下一页
          </button>
        </div>
      </div>

    <!-- 新增/编辑对话框 -->
    <div
      v-if="showDialog"
      class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4"
    >
      <div
        class="bg-white rounded-2xl shadow-xl w-full max-w-6xl mx-auto flex flex-col max-h-[95vh] overflow-hidden"
        @click.stop
      >
        <!-- 标题栏 -->
        <div class="flex items-center justify-between px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white shrink-0">
          <h3 class="text-xl font-semibold text-gray-900">
            {{ isEditMode ? '编辑提示词模版' : '新增提示词模版' }}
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
          <form @submit.prevent="handleSubmit" class="space-y-4">

            <!-- 区块 A：基础信息 -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">基础信息</h4>
              <div class="space-y-4">
                <!-- 第一行：模板标识码、模板名称 -->
                <div class="grid grid-cols-2 gap-4">
                  <div>
                    <label class="block text-sm font-medium text-gray-700 mb-2">
                      模板标识码<span class="text-red-500 ml-1">*</span>
                    </label>
                    <input
                      v-model="formData.template_code"
                      type="text"
                      :disabled="isEditMode"
                      required
                      class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white transition-all disabled:bg-gray-50 disabled:cursor-not-allowed font-mono"
                      placeholder="例如: rag_default"
                    />
                    <p v-if="isEditMode" class="text-xs text-gray-500 mt-1">
                      模板标识码创建后不可修改
                    </p>
                  </div>
                  <div>
                    <label class="block text-sm font-medium text-gray-700 mb-2">
                      模板名称<span class="text-red-500 ml-1">*</span>
                    </label>
                    <input
                      v-model="formData.template_name"
                      type="text"
                      required
                      class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white transition-all"
                      placeholder="例如: RAG标准查询"
                    />
                  </div>
                </div>

                <!-- 第二行：模板类型、语言、版本 -->
                <div class="grid grid-cols-3 gap-4">
                  <div>
                    <label class="block text-sm font-medium text-gray-700 mb-2">
                      模板类型<span class="text-red-500 ml-1">*</span>
                    </label>
                    <select
                      v-model="formData.template_type"
                      required
                      class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white transition-all"
                    >
                      <option v-for="(label, value) in creatableTypeOptions" :key="value" :value="Number(value)">
                        {{ label }}
                      </option>
                    </select>
                  </div>
                  <div>
                    <label class="block text-sm font-medium text-gray-700 mb-2">
                      语言<span class="text-red-500 ml-1">*</span>
                    </label>
                    <select
                      v-model="formData.language"
                      required
                      class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white transition-all"
                    >
                      <option v-for="(label, value) in LANGUAGE_OPTIONS" :key="value" :value="Number(value)">
                        {{ label }}
                      </option>
                    </select>
                  </div>
                  <div>
                    <label class="block text-sm font-medium text-gray-700 mb-2">
                      版本号<span class="text-red-500 ml-1">*</span>
                    </label>
                    <input
                      v-model="formData.version"
                      type="text"
                      required
                      class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm bg-white transition-all font-mono"
                      placeholder="例如: v1.0"
                    />
                  </div>
                </div>

                <!-- 描述 -->
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">
                    描述
                  </label>
                  <textarea
                    v-model="formData.description"
                    rows="2"
                    class="w-full px-3 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-400 text-sm resize-none bg-white transition-all"
                    placeholder="请输入模板描述"
                  ></textarea>
                </div>

                <!-- 选项（仅创建时显示） -->
                <div v-if="!isEditMode" class="flex gap-6">
                  <label class="flex items-center gap-2 cursor-pointer">
                    <input
                      v-model="formData.is_enabled"
                      type="checkbox"
                      class="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
                    />
                    <span class="text-sm text-gray-700">启用此模板</span>
                  </label>
                </div>
              </div>
            </div>

            <!-- 区块 B：提示词内容 -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">提示词内容</h4>
              <div class="space-y-4">
                <!-- 系统提示词 -->
                <div>
                  <div class="flex items-center justify-between mb-2">
                    <label class="block text-sm font-medium text-gray-700">
                      系统提示词 (System Prompt)<span class="text-red-500 ml-1">*</span>
                    </label>
                    <div class="flex items-center gap-3">
                      <button
                        type="button"
                        :disabled="optimizing.system || !(formData.system_prompt || '').trim()"
                        @click="onOptimizeClick('system')"
                        class="inline-flex items-center gap-1 rounded-md border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100 disabled:opacity-50 disabled:cursor-not-allowed"
                        title="调用问答默认应答 LLM 自动优化提示词"
                      >
                        <Sparkles class="w-3.5 h-3.5" />
                        {{ optimizing.system ? '优化中…' : '一键优化' }}
                      </button>
                      <span class="text-xs text-gray-500">必填 • 支持 Markdown</span>
                    </div>
                  </div>
                  <MarkdownEditor
                    v-model="systemPrompt"
                    placeholder="请输入系统提示词，用于定义AI助手的行为和角色...&#10;&#10;**示例：**&#10;你是一个专业的智能助手，擅长..."
                    height="300px"
                  />
                </div>

                <!-- 用户提示词模板 -->
                <div>
                  <div class="flex items-center justify-between mb-2">
                    <label class="block text-sm font-medium text-gray-700">
                      用户提示词模板<span class="text-red-500 ml-1">*</span>
                    </label>
                    <div class="flex items-center gap-3">
                      <button
                        type="button"
                        :disabled="optimizing.user || !(formData.user_prompt_template || '').trim()"
                        @click="onOptimizeClick('user')"
                        class="inline-flex items-center gap-1 rounded-md border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100 disabled:opacity-50 disabled:cursor-not-allowed"
                        title="调用问答默认应答 LLM 自动优化提示词"
                      >
                        <Sparkles class="w-3.5 h-3.5" />
                        {{ optimizing.user ? '优化中…' : '一键优化' }}
                      </button>
                      <span class="text-xs text-gray-500">必填 • 支持 Markdown</span>
                    </div>
                  </div>
                  <MarkdownEditor
                    v-model="formData.user_prompt_template"
                    placeholder="请输入用户提示词模板，支持占位符如 {{context}}, {{question}}...&#10;&#10;**示例：**&#10;## 任务说明&#10;请基于以下上下文信息回答用户问题。&#10;&#10;## 上下文信息&#10;```&#10;{{context}}&#10;```&#10;&#10;## 用户问题&#10;```&#10;{{question}}&#10;```"
                    height="400px"
                  />
                  <div class="mt-2 p-3 bg-blue-50 rounded-lg border border-blue-100">
                    <div class="flex items-center gap-1.5 mb-2">
                      <svg class="w-4 h-4 text-blue-600 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                      </svg>
                      <p class="text-xs font-medium text-gray-700">
                        支持的占位符
                        <span v-if="placeholderHints" class="text-gray-400 font-normal ml-1">— {{ placeholderHints.typeName }}</span>
                      </p>
                    </div>
                    <template v-if="placeholderHints">
                      <div class="space-y-1.5">
                        <div
                          v-for="param in placeholderHints.params"
                          :key="param.name"
                          class="flex items-start gap-2 text-xs"
                        >
                          <span class="shrink-0 px-1.5 py-0.5 bg-blue-100 text-blue-700 rounded font-mono">{{ param.name }}</span>
                          <span class="text-gray-500 leading-5">{{ param.description }}</span>
                        </div>
                      </div>
                    </template>
                    <template v-else>
                      <p class="text-xs text-gray-500">当前模板类型无特定占位符约束，可自由定义变量。</p>
                    </template>
                  </div>
                </div>

                <!-- 变量定义 -->
                <div>
                  <div class="flex items-center justify-between mb-2">
                    <label class="block text-sm font-medium text-gray-700">
                      变量定义 (JSON Schema)
                    </label>
                    <button
                      type="button"
                      @click="formatVariablesJson"
                      class="text-xs text-blue-600 hover:text-blue-800 hover:underline"
                    >
                      格式化 JSON
                    </button>
                  </div>
                  <div class="rounded-xl border overflow-hidden" :class="jsonError ? 'border-red-300 bg-red-50' : 'border-gray-300 bg-gray-50'">
                    <textarea
                      v-model="variablesJson"
                      @input="validateVariablesJson"
                      rows="8"
                      class="w-full px-4 py-3 text-sm font-mono resize-none focus:outline-none focus:ring-2 focus:ring-purple-500"
                      :class="jsonError ? 'bg-red-50' : 'bg-gray-50'"
                      placeholder='{
  "context": {
    "type": "string",
    "description": "检索到的上下文信息",
    "required": true
  },
  "query": {
    "type": "string",
    "description": "用户的查询问题",
    "required": true
  }
}'
                    ></textarea>
                  </div>
                  <p v-if="jsonError" class="text-xs text-red-600 mt-1 flex items-center gap-1">
                    <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                    </svg>
                    {{ jsonError }}
                  </p>
                </div>
              </div>
            </div>

            <!-- 区块 C：示例数据（可选） -->
            <div class="border border-gray-200 rounded-xl p-4 bg-gray-50/50">
              <h4 class="text-sm font-semibold text-gray-700 mb-3">示例数据（可选）</h4>
              <div class="grid grid-cols-2 gap-4">
                <!-- 示例输入 -->
                <div>
                  <div class="flex items-center justify-between mb-2">
                    <label class="block text-sm font-medium text-gray-700">
                      示例输入 (JSON)
                    </label>
                    <button
                      type="button"
                      @click="formatExampleInputJson"
                      class="text-xs text-blue-600 hover:text-blue-800 hover:underline"
                    >
                      格式化 JSON
                    </button>
                  </div>
                  <div class="rounded-xl border overflow-hidden" :class="exampleInputError ? 'border-red-300 bg-red-50' : 'border-gray-300 bg-gray-50'">
                    <textarea
                      v-model="exampleInputJson"
                      @input="validateExampleInputJson"
                      rows="10"
                      class="w-full px-4 py-3 text-sm font-mono resize-none focus:outline-none focus:ring-2 focus:ring-green-500"
                      :class="exampleInputError ? 'bg-red-50' : 'bg-gray-50'"
                      placeholder='{
  "context": "Python是一种高级编程语言...",
  "query": "Python是什么时候创建的？"
}'
                    ></textarea>
                  </div>
                  <p v-if="exampleInputError" class="text-xs text-red-600 mt-1 flex items-center gap-1">
                    <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                    </svg>
                    {{ exampleInputError }}
                  </p>
                </div>

                <!-- 示例输出 -->
                <div>
                  <label class="block text-sm font-medium text-gray-700 mb-2">
                    示例输出
                  </label>
                  <div class="rounded-xl border border-gray-300 overflow-hidden bg-gray-50">
                    <textarea
                      v-model="formData.example_output"
                      rows="10"
                      class="w-full px-4 py-3 text-sm font-mono bg-gray-50 resize-none focus:outline-none focus:ring-2 focus:ring-green-500"
                      placeholder="Python由Guido van Rossum于1991年创建。"
                    ></textarea>
                  </div>
                </div>
              </div>
            </div>

            <!-- 按钮区 -->
            <div class="flex justify-end gap-3 pt-4 border-t border-gray-200">
              <button
                @click="closeDialog"
                type="button"
                class="inline-flex items-center justify-center rounded-xl border-2 border-gray-300 bg-white px-5 py-2 text-sm font-semibold text-gray-700 shadow-sm transition-all hover:bg-gray-50 hover:border-gray-400 h-9"
              >
                取消
              </button>
              <button
                type="submit"
                :disabled="submitting || hasJsonError"
                class="btn"
              >
                {{ submitting ? '提交中...' : isEditMode ? '更新' : '创建' }}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>

    <!-- 一键优化结果对比对话框 -->
    <div
      v-if="optimizeDialog.visible"
      class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4"
      @click.self="closeOptimizeDialog"
    >
      <div class="bg-white rounded-2xl shadow-xl w-full max-w-5xl mx-auto p-6 max-h-[90vh] flex flex-col" @click.stop>
        <div class="flex items-center justify-between mb-3">
          <h3 class="text-xl font-semibold text-gray-900 flex items-center gap-2">
            <Sparkles class="w-5 h-5 text-indigo-500" />
            提示词优化结果 · {{ optimizeDialog.scope === 'system' ? '系统提示词' : '用户提示词模板' }}
          </h3>
          <button
            type="button"
            class="p-1 text-gray-400 hover:text-gray-600"
            @click="closeOptimizeDialog"
            aria-label="关闭"
          >
            <X class="w-5 h-5" />
          </button>
        </div>
        <p class="text-xs text-gray-500 mb-4">
          模型：<span class="font-mono">{{ optimizeDialog.provider }} / {{ optimizeDialog.model }}</span>
          <span v-if="optimizeDialog.outputTokens != null" class="ml-3">输出 tokens：{{ optimizeDialog.outputTokens }}</span>
        </p>
        <div class="grid grid-cols-2 gap-4 flex-1 overflow-hidden">
          <div class="flex flex-col min-h-0">
            <div class="text-xs font-semibold text-gray-600 mb-2">原始</div>
            <pre class="flex-1 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-gray-200 bg-gray-50 p-3 text-base leading-6 text-gray-700">{{ optimizeDialog.original }}</pre>
          </div>
          <div class="flex flex-col min-h-0">
            <div class="text-xs font-semibold text-indigo-700 mb-2">优化后</div>
            <pre class="flex-1 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-indigo-200 bg-indigo-50/40 p-3 text-base leading-6 text-gray-800">{{ optimizeDialog.optimized }}</pre>
          </div>
        </div>
        <div class="flex justify-end gap-3 mt-5">
          <button
            type="button"
            class="inline-flex items-center justify-center rounded-xl border-2 border-gray-300 bg-white px-5 py-2 text-sm font-semibold text-gray-700 shadow-sm hover:bg-gray-50 hover:border-gray-400 h-9"
            @click="closeOptimizeDialog"
          >
            取消
          </button>
          <button
            type="button"
            class="inline-flex items-center justify-center rounded-xl bg-indigo-600 px-5 py-2 text-sm font-semibold text-white shadow-sm hover:bg-indigo-700 h-9"
            @click="applyOptimize"
          >
            应用优化结果
          </button>
        </div>
      </div>
    </div>

    <!-- 删除确认对话框 -->
    <div
      v-if="showDeleteDialog"
      class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4"
    >
      <div class="bg-white rounded-2xl shadow-xl w-full max-w-md mx-auto p-6" @click.stop>
        <h3 class="text-xl font-semibold text-gray-900 mb-4">确认删除</h3>
        <p class="text-gray-600 mb-6">
          确定要删除模板 "{{ deleteItem?.template_name }}" 吗？此操作不可撤销。
        </p>
        <div class="flex justify-end gap-3">
          <button
            @click="showDeleteDialog = false"
            type="button"
            class="inline-flex items-center justify-center rounded-xl border-2 border-gray-300 bg-white px-5 py-2 text-sm font-semibold text-gray-700 shadow-sm transition-all hover:bg-gray-50 hover:border-gray-400 h-9"
          >
            取消
          </button>
          <button
            @click="confirmDelete"
            type="button"
            :disabled="deleting"
            class="inline-flex items-center justify-center rounded-xl bg-red-600 px-5 py-2 text-sm font-semibold text-white shadow-sm transition-all hover:bg-red-700 disabled:opacity-50 disabled:cursor-not-allowed h-9"
          >
            {{ deleting ? '删除中...' : '确认删除' }}
          </button>
        </div>
      </div>
    </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import MarkdownEditor from '@/components/editors/MarkdownEditor.vue'
import PageHead from '@/components/ui/PageHead.vue'
import { useToast } from '@/composables/useToast'
import {
  createPromptTemplate,
  deletePromptTemplate,
  getPromptTemplates,
  optimizePromptTemplate,
  togglePromptTemplate,
  updatePromptTemplate,
  type PaginationResponse,
  type PromptTemplate,
  type PromptTemplateCreate,
  type PromptTemplateUpdate,
} from '@/services/ai-config/promptTemplateApi'
import { Plus, RefreshCw, Sparkles, X } from 'lucide-vue-next'
import { computed, onMounted, reactive, ref } from 'vue'

// Toast 通知
const toast = useToast()

// 模板类型选项
const TEMPLATE_TYPE_OPTIONS: Record<number, string> = {
  1: 'RAG查询',
  2: '规划检索',
  3: 'HyDE',
  4: '重排序',
  5: '内容摘要',
  6: '查询扩展',
  7: '查询分解',
  8: '编程问答',
  9: '文本翻译',
  10: '答案精炼',
  11: '格式转换',
  12: '意图识别',
  13: '文档分级',
  14: '提示词优化',
  15: '上下文压缩',
  16: '直接生成',
  17: '用户画像提炼',
  18: '长期记忆抽取',
  19: '图谱抽取',
  20: 'RAGAS评测',
}

// 无状态化后已废弃的记忆场景类型：仅用于存量模板的展示，不再允许新建
const DEPRECATED_TYPE_IDS = new Set([17, 18])
const creatableTypeOptions = Object.fromEntries(
  Object.entries(TEMPLATE_TYPE_OPTIONS).filter(([id]) => !DEPRECATED_TYPE_IDS.has(Number(id)))
)

// 语言选项
const LANGUAGE_OPTIONS: Record<number, string> = {
  1: '中文',
  2: '英文',
  3: '多语言',
}

// 数据
const templates = ref<PromptTemplate[]>([])
const loading = ref(false)
const pagination = ref<PaginationResponse | null>(null)
const currentPage = ref(1)
const pageSize = ref(20)

// 筛选条件
const selectedTemplateType = ref<string>('')

// 提示词模板参数注册表（与后端 template_params.py 保持严格一致）
// 修改时需同步更新后端 rag_workbench/utils/template_params.py
interface TemplateParam {
  name: string
  description: string
  example: string
}

interface TemplateTypeSpec {
  typeName: string
  params: TemplateParam[]
}

const TEMPLATE_TYPE_SPECS: Record<number, TemplateTypeSpec> = {
  1: {
    typeName: 'RAG查询',
    params: [
      { name: '{{context}}',  description: '向量检索到的文档内容',                          example: '[doc:1] ...' },
      { name: '{{question}}', description: '用户当前问题',                                  example: '宁姚的功法有哪些？' },
      { name: '{{history}}',  description: '调用方随请求提供的会话历史（无状态短期记忆；为空时仅按当前问题作答）', example: 'Q1: ...\nA1: ...' },
    ],
  },
  2: {
    typeName: '规划检索',
    params: [
      { name: '{{history}}',  description: '调用方随请求提供的会话历史（用于指代消解；为空时仅按当前单句规划）', example: 'Q1: ...\nA1: ...' },
      { name: '{{question}}', description: '用户当前问题',                                  example: '她的功法有哪些？' },
    ],
  },
  3:  { typeName: 'HyDE',     params: [{ name: '{{question}}', description: '用户当前问题', example: '' }] },
  5: {
    typeName: '内容摘要',
    params: [
      { name: '{{dialog}}',  description: '本轮 Q&A 对话内容（格式: Q: ...\\nA: ...，可含多轮）', example: 'Q: 宁姚的功法？\\nA: 宁姚修炼的是...' },
      { name: '{{summary}}', description: '历史会话摘要（上轮摘要结果，用于增量合并；新会话时为空）', example: '用户询问了宁姚的功法...' },
    ],
  },
  6:  { typeName: '查询扩展', params: [{ name: '{{question}}', description: '用户当前问题', example: '' }] },
  7:  { typeName: '查询分解', params: [{ name: '{{question}}', description: '用户当前问题', example: '' }] },
  9:  { typeName: '文本翻译', params: [{ name: '{{question}}', description: '待翻译文本',   example: '' }] },
  10: { typeName: '答案精炼', params: [{ name: '{{question}}', description: '待精炼答案',   example: '' }] },
  11: { typeName: '格式转换', params: [{ name: '{{question}}', description: '待转换内容',   example: '' }] },
  12: { typeName: '意图识别', params: [{ name: '{{question}}', description: '用户当前问题', example: '宁姚的功法有哪些？' }] },
  13: { typeName: '文档分级', params: [
    { name: '{{question}}', description: '用户当前问题', example: '宁姚的功法有哪些？' },
    { name: '{{document}}', description: '待评估的文档片段（代码内部构建，最多 800 字）', example: '宁姚自幼习剑，以纯粹剑意著称...' },
  ]},
  14: { typeName: '提示词优化', params: [] },
  15: { typeName: '上下文压缩', params: [
    { name: '{{question}}', description: '用户当前问题', example: '宁姚的功法有哪些？' },
    { name: '{{document}}', description: '待压缩的文档片段内容', example: '宁姚自幼习剑，以纯粹剑意著称...' },
  ]},
  16: { typeName: '直接生成', params: [
    { name: '{{question}}', description: '用户当前问题', example: '解释一下什么是 RAG？' },
    { name: '{{history}}', description: '调用方随请求提供的会话历史（可为空）', example: 'Q1: ...\nA1: ...' },
  ]},
  17: { typeName: '用户画像提炼', params: [
    { name: '{{memories}}', description: '待提炼的长期记忆事实列表', example: '- 用户偏好中文回答\n- 用户关注 RAG 配置' },
  ]},
  18: { typeName: '长期记忆抽取', params: [] },
  19: {
    typeName: '图谱抽取',
    params: [
      { name: '{{schema}}',  description: '图谱类型白名单（实体/关系类型 JSON）', example: '{"entity_types": ...}' },
      { name: '{{passage}}', description: '待抽取的文本窗口（[C1..] 编号）',        example: '[C1] ...' },
    ],
  },
  20: {
    typeName: 'RAGAS评测',
    params: [
      { name: '{{question}}', description: '用户当前问题',                          example: '港珠澳大桥珠海公路口岸出入境车辆记录？' },
      { name: '{{context}}',  description: '待评估的检索切块（Context Chunk）',    example: '港珠澳大桥珠海公路口岸出入境车辆持续攀升...' },
      { name: '{{answer}}',   description: '参考答案（Ground Truth）',             example: '8月6日首次突破单日1万辆次...' },
    ],
  },
}

const placeholderHints = computed(() => {
  return TEMPLATE_TYPE_SPECS[formData.template_type] ?? null
})

// 对话框
const showDialog = ref(false)
const isEditMode = ref(false)
const submitting = ref(false)

// 删除对话框
const showDeleteDialog = ref(false)
const deleteItem = ref<PromptTemplate | null>(null)
const deleting = ref(false)

// 一键优化
const optimizing = reactive<{ system: boolean; user: boolean }>({ system: false, user: false })
const optimizeDialog = reactive<{
  visible: boolean
  scope: 'system' | 'user'
  original: string
  optimized: string
  provider: string
  model: string
  inputTokens: number | null
  outputTokens: number | null
}>({
  visible: false,
  scope: 'system',
  original: '',
  optimized: '',
  provider: '',
  model: '',
  inputTokens: null,
  outputTokens: null,
})

const onOptimizeClick = async (scope: 'system' | 'user') => {
  const content = scope === 'system'
    ? (formData.system_prompt || '').trim()
    : (formData.user_prompt_template || '').trim()
  if (!content) {
    toast.warning('请先填写内容再优化')
    return
  }
  optimizing[scope] = true
  try {
    const counterpart = scope === 'system'
      ? (formData.user_prompt_template || '').trim() || undefined
      : (formData.system_prompt || '').trim() || undefined
    const res = await optimizePromptTemplate({
      scope,
      content,
      template_type: formData.template_type,
      language: formData.language,
      description: formData.description || undefined,
      counterpart,
    })
    if (!res.success) {
      toast.error(res.message || '优化失败')
      return
    }
    optimizeDialog.scope = res.data.scope
    optimizeDialog.original = res.data.original
    optimizeDialog.optimized = res.data.optimized
    optimizeDialog.provider = res.data.provider
    optimizeDialog.model = res.data.model
    optimizeDialog.inputTokens = res.data.input_tokens ?? null
    optimizeDialog.outputTokens = res.data.output_tokens ?? null
    optimizeDialog.visible = true
  } catch (e: any) {
    toast.error(e?.response?.data?.detail || e?.message || '优化失败')
  } finally {
    optimizing[scope] = false
  }
}

const closeOptimizeDialog = () => {
  optimizeDialog.visible = false
}

const applyOptimize = () => {
  if (optimizeDialog.scope === 'system') {
    formData.system_prompt = optimizeDialog.optimized
  } else {
    formData.user_prompt_template = optimizeDialog.optimized
  }
  optimizeDialog.visible = false
  toast.success('已应用优化结果')
}

const formData = reactive<PromptTemplateCreate & { id?: number }>({
  template_code: '',
  template_name: '',
  template_type: 1,
  language: 1,
  version: 'v1.0',
  system_prompt: '',
  user_prompt_template: '',
  variables: {},
  example_input: null,
  example_output: '',
  description: '',
  is_enabled: true,
})

// JSON 字段
const variablesJson = ref('{}')
const exampleInputJson = ref('')

// JSON 错误
const jsonError = ref<string | null>(null)
const exampleInputError = ref<string | null>(null)

const hasJsonError = computed(() => jsonError.value !== null || exampleInputError.value !== null)

// 系统提示词计算属性（处理 null 情况）
const systemPrompt = computed({
  get: () => formData.system_prompt || '',
  set: (value: string) => {
    formData.system_prompt = value || null
  }
})

// 获取模板类型颜色
const getTemplateTypeColorClass = (type: number): string => {
  const colors: Record<number, string> = {
    1: 'bg-blue-100 text-blue-800 border-blue-200',       // RAG查询 - 蓝色（核心功能）
    2: 'bg-indigo-100 text-indigo-800 border-indigo-200', // 查询重写 - 靛蓝色（修改优化）
    3: 'bg-purple-100 text-purple-800 border-purple-200', // HyDE - 紫色（假设生成）
    4: 'bg-orange-100 text-orange-800 border-orange-200', // 重排序 - 橙色（排序调整）
    5: 'bg-yellow-100 text-yellow-800 border-yellow-200', // 内容摘要 - 黄色（提炼精华）
    6: 'bg-teal-100 text-teal-800 border-teal-200',       // 查询扩展 - 青绿色（扩展延伸）
    7: 'bg-pink-100 text-pink-800 border-pink-200',       // 查询分解 - 粉色（拆分）
    8: 'bg-green-100 text-green-800 border-green-200',    // 问题问答 - 绿色（直接回答）
    9: 'bg-cyan-100 text-cyan-800 border-cyan-200',       // 文本翻译 - 青色（语言转换）
    10: 'bg-emerald-100 text-emerald-800 border-emerald-200', // 答案精炼 - 翠绿色（精炼提升）
    11: 'bg-violet-100 text-violet-800 border-violet-200', // 格式转换 - 蓝紫色（结构转换）
    12: 'bg-amber-100 text-amber-800 border-amber-200',   // 意图识别 - 琥珀色（判断分类）
    13: 'bg-orange-100 text-orange-800 border-orange-200', // 文档分级 - 橙色（质量评估）
    14: 'bg-rose-100 text-rose-800 border-rose-200',       // 提示词优化 - 玫瑰色（优化改进）
    15: 'bg-violet-100 text-violet-800 border-violet-200', // 上下文压缩 - 紫罗兰色（与压缩卡片配色一致）
    16: 'bg-sky-100 text-sky-800 border-sky-200',          // 直接生成 - 天蓝色（无检索路径）
    17: 'bg-purple-100 text-purple-800 border-purple-200', // 用户画像提炼 - 紫色（用户特征）
    18: 'bg-teal-100 text-teal-800 border-teal-200',       // 长期记忆抽取 - 青绿色（记忆存储）
    19: 'bg-emerald-100 text-emerald-800 border-emerald-200', // 图谱抽取 - 翠绿色
    20: 'bg-red-100 text-red-800 border-red-200',          // RAGAS评测 - 红色（评测裁判）
  }
  return colors[type] || 'bg-gray-100 text-gray-800 border-gray-200'
}

// 解析 variables JSON
const parseVariables = (): Record<string, unknown> | null => {
  if (!variablesJson.value.trim()) {
    return {}
  }
  try {
    const parsed = JSON.parse(variablesJson.value)
    jsonError.value = null
    return typeof parsed === 'object' && parsed !== null ? parsed : null
  } catch (_e) {
    jsonError.value = '无效的 JSON 格式'
    return null
  }
}

// 格式化 variables JSON
const formatVariables = (variables: Record<string, unknown> | null): string => {
  if (!variables || Object.keys(variables).length === 0) {
    return '{}'
  }
  try {
    return JSON.stringify(variables, null, 2)
  } catch {
    return '{}'
  }
}

// 解析 example_input JSON
const parseExampleInput = (): Record<string, unknown> | null => {
  if (!exampleInputJson.value.trim()) {
    return null
  }
  try {
    const parsed = JSON.parse(exampleInputJson.value)
    exampleInputError.value = null
    return typeof parsed === 'object' && parsed !== null ? parsed : null
  } catch (_e) {
    exampleInputError.value = '无效的 JSON 格式'
    return null
  }
}

// 格式化 example_input JSON
const formatExampleInput = (input: Record<string, unknown> | null): string => {
  if (!input) {
    return ''
  }
  try {
    return JSON.stringify(input, null, 2)
  } catch {
    return ''
  }
}

// 监听 JSON 字段变化
const validateJsonFields = () => {
  parseVariables()
  parseExampleInput()
}

// 格式化 variables JSON (按钮触发)
const formatVariablesJson = () => {
  try {
    const parsed = JSON.parse(variablesJson.value)
    variablesJson.value = JSON.stringify(parsed, null, 2)
    jsonError.value = null
    toast.success('JSON 格式化成功')
  } catch {
    toast.error('JSON 格式错误，无法格式化')
  }
}

// 格式化 example_input JSON (按钮触发)
const formatExampleInputJson = () => {
  if (!exampleInputJson.value.trim()) {
    toast.warning('内容为空，无法格式化')
    return
  }
  try {
    const parsed = JSON.parse(exampleInputJson.value)
    exampleInputJson.value = JSON.stringify(parsed, null, 2)
    exampleInputError.value = null
    toast.success('JSON 格式化成功')
  } catch {
    toast.error('JSON 格式错误，无法格式化')
  }
}

// 验证 variables JSON (实时验证)
const validateVariablesJson = () => {
  if (!variablesJson.value.trim()) {
    jsonError.value = null
    return
  }
  try {
    JSON.parse(variablesJson.value)
    jsonError.value = null
  } catch {
    jsonError.value = '无效的 JSON 格式'
  }
}

// 验证 example_input JSON (实时验证)
const validateExampleInputJson = () => {
  if (!exampleInputJson.value.trim()) {
    exampleInputError.value = null
    return
  }
  try {
    JSON.parse(exampleInputJson.value)
    exampleInputError.value = null
  } catch {
    exampleInputError.value = '无效的 JSON 格式'
  }
}

// 加载数据
const loadTemplates = async () => {
  loading.value = true
  try {
    const query: {
      template_type?: number
      sort_by?: string
      sort_order?: 'asc' | 'desc'
    } = {}

    if (selectedTemplateType.value) {
      query.template_type = Number(selectedTemplateType.value)
    }

    // 添加排序参数：按模板类型升序排列
    query.sort_by = 'template_type'
    query.sort_order = 'asc'

    const response = await getPromptTemplates(
      currentPage.value,
      pageSize.value,
      Object.keys(query).length > 0 ? query : undefined
    )
    if (response.success) {
      templates.value = response.data.items
      pagination.value = response.data.pagination
    }
  } catch (_error) {
    toast.error('加载提示词模版失败，请稍后重试')
  } finally {
    loading.value = false
  }
}

// 处理模板类型筛选变更
const handleTemplateTypeChange = () => {
  currentPage.value = 1
  loadTemplates()
}

// 清除筛选
const clearFilter = () => {
  selectedTemplateType.value = ''
  currentPage.value = 1
  loadTemplates()
}

// 切换页码
const changePage = (page: number) => {
  if (pagination.value && page >= 1 && page <= pagination.value.total_pages) {
    currentPage.value = page
    loadTemplates()
  }
}

// 打开创建对话框
const openCreateDialog = () => {
  isEditMode.value = false
  formData.template_code = ''
  formData.template_name = ''
  formData.template_type = 1
  formData.language = 1
  formData.version = 'v1.0'
  formData.system_prompt = ''
  formData.user_prompt_template = ''
  formData.variables = {}
  formData.example_input = null
  formData.example_output = ''
  formData.description = ''
  formData.is_enabled = true
  variablesJson.value = '{}'
  exampleInputJson.value = ''
  jsonError.value = null
  exampleInputError.value = null
  showDialog.value = true
}

// 打开编辑对话框
const openEditDialog = (item: PromptTemplate) => {
  isEditMode.value = true
  formData.id = item.id
  formData.template_code = item.template_code
  formData.template_name = item.template_name
  formData.template_type = item.template_type
  formData.language = item.language
  formData.version = item.version
  formData.system_prompt = item.system_prompt || ''
  formData.user_prompt_template = item.user_prompt_template
  formData.variables = item.variables || {}
  formData.example_input = item.example_input
  formData.example_output = item.example_output || ''
  formData.description = item.description || ''
  formData.is_enabled = item.is_enabled
  variablesJson.value = formatVariables(item.variables)
  exampleInputJson.value = formatExampleInput(item.example_input)
  jsonError.value = null
  exampleInputError.value = null
  showDialog.value = true
}

// 关闭对话框
const closeDialog = () => {
  showDialog.value = false
  submitting.value = false
  jsonError.value = null
  exampleInputError.value = null
}

// 提交表单
const handleSubmit = async () => {
  // 验证 JSON 字段
  validateJsonFields()
  if (hasJsonError.value) {
    toast.warning('请先修复 JSON 格式错误')
    return
  }

  submitting.value = true
  try {
    const variables = parseVariables()
    const exampleInput = parseExampleInput()

    if (isEditMode.value) {
      const updateData: PromptTemplateUpdate = {
        template_name: formData.template_name.trim(),
        template_type: formData.template_type,
        language: formData.language,
        version: (formData.version || '').trim(),
        system_prompt: (formData.system_prompt || '').trim() || null,
        user_prompt_template: formData.user_prompt_template.trim(),
        variables: variables || {},
        example_input: exampleInput,
        example_output: formData.example_output?.trim() || null,
        description: formData.description?.trim() || null,
      }
      const response = await updatePromptTemplate(formData.id!, updateData)
      if (response.success) {
        toast.success('提示词模版更新成功')
        closeDialog()
        loadTemplates()
      } else {
        toast.error(response.message || '更新失败')
      }
    } else {
      const createData: PromptTemplateCreate = {
        template_code: formData.template_code.trim(),
        template_name: formData.template_name.trim(),
        template_type: formData.template_type,
        language: formData.language,
        version: (formData.version || '').trim(),
        system_prompt: (formData.system_prompt || '').trim() || null,
        user_prompt_template: formData.user_prompt_template.trim(),
        variables: variables || {},
        example_input: exampleInput,
        example_output: formData.example_output?.trim() || null,
        description: formData.description?.trim() || null,
        is_enabled: formData.is_enabled ?? true,
      }
      const response = await createPromptTemplate(createData)
      if (response.success) {
        toast.success('提示词模版创建成功')
        closeDialog()
        loadTemplates()
      } else {
        toast.error(response.message || '创建失败')
      }
    }
  } catch (error: unknown) {
    const message =
      (error as any).response?.data?.detail || (error as Error).message || '操作失败，请稍后重试'
    toast.error(message)
  } finally {
    submitting.value = false
  }
}

// 启用/禁用模板
const handleToggle = async (item: PromptTemplate, enabled: boolean) => {
  try {
    const response = await togglePromptTemplate(item.id, enabled)
    if (response.success) {
      toast.success(enabled ? '模板已启用' : '模板已禁用')
      loadTemplates()
    } else {
      toast.error(response.message || '操作失败')
    }
  } catch (error: unknown) {
    const message =
      (error as any).response?.data?.detail || (error as Error).message || '操作失败，请稍后重试'
    toast.error(message)
  }
}

// 删除模板
const handleDelete = (item: PromptTemplate) => {
  deleteItem.value = item
  showDeleteDialog.value = true
}

// 确认删除
const confirmDelete = async () => {
  if (!deleteItem.value) return

  deleting.value = true
  try {
    const response = await deletePromptTemplate(deleteItem.value.id)
    if (response.success) {
      toast.success('提示词模版删除成功')
      showDeleteDialog.value = false
      loadTemplates()
    } else {
      toast.error(response.message || '删除失败')
    }
  } catch (error: unknown) {
    const message =
      (error as any).response?.data?.detail || (error as Error).message || '删除失败，请稍后重试'
    toast.error(message)
  } finally {
    deleting.value = false
  }
}

// 初始化
onMounted(() => {
  loadTemplates()
})
</script>
