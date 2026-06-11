<template>
  <div class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
    <div class="bg-white rounded-lg shadow-xl max-w-3xl w-full mx-4 max-h-[95vh] flex flex-col" @click.stop>
      <!-- 头部 -->
      <div class="flex items-center justify-between p-6 border-b border-gray-200">
        <div>
          <h3 class="text-xl font-semibold text-gray-900">新建集合</h3>
          <p class="text-sm text-gray-500 mt-1" v-if="vectorDb">
            {{ vectorDb.provider_display_name }} - {{ vectorDb.vector_db_display_name }}
          </p>
        </div>
        <button class="p-1 text-gray-400 hover:text-gray-600 transition-colors" @click="$emit('close')">
          <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>

      <!-- 步骤指示器 -->
      <div class="px-6 pt-6">
        <div class="flex items-center justify-between mb-8">
          <div
            v-for="(step, index) in steps"
            :key="index"
            class="flex items-center flex-1"
            :class="{ 'cursor-default': index >= currentStep }"
          >
            <div class="flex items-center">
              <div
                class="w-10 h-10 rounded-full flex items-center justify-center font-semibold transition-all"
                :class="{
                  'bg-blue-600 text-white': currentStep >= index,
                  'bg-gray-200 text-gray-500': currentStep < index
                }"
              >
                <svg v-if="currentStep > index" class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7" />
                </svg>
                <span v-else>{{ index + 1 }}</span>
              </div>
              <span
                class="ml-2 font-medium transition-all"
                :class="{
                  'text-blue-600': currentStep === index,
                  'text-gray-900': currentStep > index,
                  'text-gray-400': currentStep < index
                }"
              >
                {{ step.label }}
              </span>
            </div>
            <div
              v-if="index < steps.length - 1"
              class="flex-1 h-1 mx-4 transition-all"
              :class="{
                'bg-blue-600': currentStep > index,
                'bg-gray-200': currentStep <= index
              }"
            ></div>
          </div>
        </div>
      </div>

      <!-- 内容区 -->
      <div class="flex-1 overflow-y-auto px-6 pb-6">
        <!-- 步骤 1: 基本信息 -->
        <div v-show="currentStep === 0" class="space-y-4">
          <h4 class="text-lg font-medium text-gray-900 mb-4">基本信息</h4>

          <!-- 集合名称 -->
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-1.5">
              集合名称 <span class="text-red-500">*</span>
            </label>
            <input
              v-model="formData.name"
              type="text"
              placeholder="3-32位字母、数字、下划线、中划线"
              class="w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-500 transition-all"
              :class="{ 'border-red-300': errors.name }"
            />
            <p v-if="errors.name" class="mt-1 text-sm text-red-600">{{ errors.name }}</p>
          </div>

          <!-- 集合描述 -->
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-1.5">
              集合描述
            </label>
            <textarea
              v-model="formData.description"
              rows="2"
              placeholder="可选，添加集合的描述信息"
              class="w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-500 transition-all"
            ></textarea>
          </div>

          <!-- 动态渲染基本信息字段 -->
          <template v-for="param in basicParams" :key="param.name">
            <div>
              <label class="block text-sm font-medium text-gray-700 mb-1.5 flex items-center gap-2">
                <span>{{ param.label }}</span>
                <span v-if="param.required" class="text-red-500">*</span>
                <span v-if="isMetricFieldLocked(param)" class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-purple-100 text-purple-700">
                  <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z"/></svg>
                  混合检索锁定
                </span>
              </label>

              <!-- Select 类型 -->
              <select
                v-if="param.widget === 'select'"
                v-model="formData.parameters[param.name]"
                :disabled="isMetricFieldLocked(param)"
                class="w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-500 transition-all"
                :class="{ 'border-red-300': errors[param.name], 'bg-gray-100 cursor-not-allowed text-gray-500': isMetricFieldLocked(param) }"
              >
                <option
                  v-for="opt in param.options"
                  :key="opt.value"
                  :value="opt.value"
                >
                  {{ opt.label || opt.value }}
                </option>
              </select>

              <!-- 锁定提示 -->
              <p v-if="isMetricFieldLocked(param)" class="mt-1 text-xs text-purple-700">
                混合检索仅支持 <code class="px-1 bg-purple-100 rounded">dotproduct</code>
              </p>
              <p v-else-if="param.description" class="mt-1 text-sm text-gray-500">{{ param.description }}</p>
              <p v-if="errors[param.name]" class="mt-1 text-sm text-red-600">{{ errors[param.name] }}</p>
            </div>
          </template>
        </div>

        <!-- 步骤 2: 高级信息 -->
        <div v-show="currentStep === 1" class="space-y-4">
          <h4 class="text-lg font-medium text-gray-900 mb-4">高级配置</h4>

          <!-- DashVector 高级参数（dtype / quantize_type / timeout） -->
          <div v-if="isDashVector" class="grid grid-cols-3 gap-3">
            <div>
              <label class="block text-sm font-medium text-gray-700 mb-1.5">向量数据类型</label>
              <select v-model="dashDtype" class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm">
                <option value="FLOAT">FLOAT（默认）</option>
                <option value="INT">INT</option>
              </select>
            </div>
            <div>
              <label class="block text-sm font-medium text-gray-700 mb-1.5">量化类型</label>
              <select v-model="dashQuantize" class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm">
                <option :value="''">不量化</option>
                <option value="DUODECIM">DUODECIM</option>
                <option value="FLOAT16">FLOAT16</option>
              </select>
            </div>
            <div>
              <label class="block text-sm font-medium text-gray-700 mb-1.5">建表超时（秒）</label>
              <input v-model.number="dashTimeout" type="number" min="-1" step="1" placeholder="留空=同步默认"
                class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm" />
            </div>
          </div>

          <!-- 启用混合检索（BM25 + 向量 RRF） -->
          <div class="bg-purple-50 border border-purple-200 rounded-lg p-4">
            <div class="flex items-center justify-between">
              <div class="pr-4">
                <h5 class="font-medium text-purple-900">启用混合检索</h5>
                <p v-if="isDashVector" class="text-sm text-purple-700 mt-1">
                  开启后度量锁定为 dotproduct，入库与检索自动写入稀疏向量。
                </p>
                <p v-else-if="isMilvus" class="text-sm text-purple-700 mt-1">
                  开启后自动建 BM25 + 稀疏字段（需 Milvus 2.5+）。
                </p>
                <p v-else class="text-sm text-purple-700 mt-1">
                  当前向量库可能不支持，开启后按能力自动降级。
                </p>
              </div>
              <label class="relative inline-flex items-center cursor-pointer flex-shrink-0">
                <input type="checkbox" v-model="enableHybridSearch" class="sr-only peer">
                <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-4 peer-focus:ring-purple-300 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-purple-600"></div>
              </label>
            </div>
          </div>

          <!-- 用于父子切块（Small-to-Big） -->
          <div class="bg-sky-50 border border-sky-200 rounded-lg p-4">
            <div class="flex items-center justify-between">
              <div class="pr-4">
                <h5 class="font-medium text-sky-900">用于父子切块（Small-to-Big）</h5>
                <p class="text-sm text-sky-700 mt-1">
                  自动声明 <code class="px-1 bg-sky-100 rounded">chunk_level</code> / <code class="px-1 bg-sky-100 rounded">parent_id</code> 字段，
                  配合「父子切块」策略入库后，问答侧可按命中子块回捞父块上下文。
                </p>
              </div>
              <label class="relative inline-flex items-center cursor-pointer flex-shrink-0">
                <input type="checkbox" v-model="enableParentChild" class="sr-only peer">
                <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-4 peer-focus:ring-sky-300 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-sky-600"></div>
              </label>
            </div>
          </div>

          <div v-if="advancedParams.length === 0" class="text-center py-8 text-gray-500">
            该向量数据库没有额外的配置选项
          </div>

          <template v-for="param in advancedParams" :key="param.name">
            <div>
              <label class="block text-sm font-medium text-gray-700 mb-1.5 flex items-center gap-2">
                <span>{{ param.label }}</span>
                <span v-if="param.required" class="text-red-500">*</span>
                <span v-if="isMetricFieldLocked(param)" class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-purple-100 text-purple-700">
                  <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z"/></svg>
                  混合检索锁定
                </span>
              </label>

              <!-- Select 类型 -->
              <select
                v-if="param.widget === 'select'"
                v-model="formData.parameters[param.name]"
                :disabled="isMetricFieldLocked(param)"
                class="w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-500 transition-all"
                :class="{ 'bg-gray-100 cursor-not-allowed text-gray-500': isMetricFieldLocked(param) }"
              >
                <option
                  v-for="opt in param.options"
                  :key="opt.value ?? opt"
                  :value="opt.value ?? opt"
                >
                  {{ opt.label || opt.value || opt }}
                </option>
              </select>

              <!-- Boolean 类型 -->
              <div v-else-if="param.type === 'boolean'" class="flex items-center gap-4">
                <label class="flex items-center">
                  <input
                    type="radio"
                    :name="param.name"
                    :value="true"
                    v-model="formData.parameters[param.name]"
                    class="mr-2"
                  />
                  启用
                </label>
                <label class="flex items-center">
                  <input
                    type="radio"
                    :name="param.name"
                    :value="false"
                    v-model="formData.parameters[param.name]"
                    class="mr-2"
                  />
                  禁用
                </label>
              </div>

              <!-- Number 类型 -->
              <input
                v-else-if="param.type === 'number'"
                v-model.number="formData.parameters[param.name]"
                type="number"
                class="w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-500 transition-all"
              />

              <p v-if="isMetricFieldLocked(param)" class="mt-1 text-xs text-purple-700">
                混合检索仅支持 <code class="px-1 bg-purple-100 rounded">dotproduct</code>
              </p>
              <p v-else-if="param.description" class="mt-1 text-sm text-gray-500">{{ param.description }}</p>
            </div>
          </template>
        </div>

        <!-- 步骤 3: Schema 信息 -->
        <div v-show="currentStep === 2" class="space-y-4">
          <h4 class="text-lg font-medium text-gray-900 mb-4">Schema 配置</h4>

          <!-- 动态字段开关 -->
          <div class="bg-blue-50 border border-blue-200 rounded-lg p-4 mb-4">
            <div class="flex items-center justify-between">
              <div>
                <h5 class="font-medium text-blue-900">启用动态字段</h5>
                <p class="text-sm text-blue-700 mt-1">允许插入未在 Schema 中定义的字段</p>
              </div>
              <label class="relative inline-flex items-center cursor-pointer">
                <input type="checkbox" v-model="enableDynamicField" class="sr-only peer">
                <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-4 peer-focus:ring-blue-300 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-blue-600"></div>
              </label>
            </div>
          </div>

          <!-- 系统预置字段（只读展示） -->
          <div v-if="hasSystemFields" class="border border-gray-200 rounded-lg overflow-hidden mb-4">
            <div class="bg-gray-100 px-4 py-2.5 flex items-center gap-2">
              <svg class="w-4 h-4 text-gray-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
              </svg>
              <span class="text-sm font-medium text-gray-700">系统预置字段（只读）</span>
              <span class="text-xs text-gray-400 ml-1">由系统自动创建，无需手动添加</span>
            </div>

            <!-- Milvus 基础字段 -->
            <div v-if="visibleBaseFields.length > 0" class="px-4 pt-3 pb-2">
              <p class="text-xs font-medium text-gray-500 uppercase tracking-wide mb-2">基础字段（始终创建）</p>
              <div class="flex flex-wrap gap-1.5">
                <span
                  v-for="f in visibleBaseFields"
                  :key="f.name"
                  class="inline-flex items-center gap-1 px-2 py-1 bg-gray-50 border border-gray-200 rounded text-xs font-mono text-gray-700"
                  :title="f.note"
                >
                  <span class="font-semibold">{{ f.name }}</span>
                  <span class="text-gray-400">{{ f.type }}</span>
                </span>
              </div>
            </div>

            <!-- 父子切块自动注入字段 -->
            <div v-if="autoInjectedFields.length > 0" class="px-4 pt-2 pb-3" :class="visibleBaseFields.length > 0 ? 'border-t border-gray-200' : ''">
              <p class="text-xs font-medium text-sky-600 uppercase tracking-wide mb-2">父子切块字段（自动注入）</p>
              <div class="flex flex-wrap gap-1.5">
                <span
                  v-for="f in autoInjectedFields"
                  :key="f.name"
                  class="inline-flex items-center gap-1 px-2 py-1 bg-sky-50 border border-sky-200 rounded text-xs font-mono text-sky-700"
                  :title="f.note"
                >
                  <span class="font-semibold">{{ f.name }}</span>
                  <span class="text-sky-400">{{ f.type }}</span>
                </span>
              </div>
            </div>

            <!-- DashVector/Chroma：仅父子切块字段，无基础字段展示 -->
            <div v-if="visibleBaseFields.length === 0 && autoInjectedFields.length === 0" class="px-4 py-3 text-xs text-gray-400">
              当前向量库为 Schema-Free，系统字段动态存储，无需预声明。
            </div>
          </div>

          <!-- 用户自定义预定义字段列表 -->
          <div>
            <div class="flex items-center justify-between mb-3">
              <h5 class="font-medium text-gray-900">预定义字段</h5>
              <div class="flex items-center gap-2">
                <button
                  type="button"
                  @click="addRecommendedFields"
                  class="inline-flex items-center px-3 py-1.5 text-sm font-medium text-emerald-600 bg-emerald-50 rounded-lg hover:bg-emerald-100 transition-colors"
                >
                  <svg class="w-4 h-4 mr-1" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
                  </svg>
                  推荐字段
                </button>
                <button
                  type="button"
                  @click="addSchemaField"
                  class="inline-flex items-center px-3 py-1.5 text-sm font-medium text-blue-600 bg-blue-50 rounded-lg hover:bg-blue-100 transition-colors"
                >
                  <svg class="w-4 h-4 mr-1" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4" />
                  </svg>
                  添加字段
                </button>
              </div>
            </div>

            <div v-if="formData.schema_fields.length === 0" class="text-center py-6 bg-gray-50 rounded-lg text-gray-500 text-sm">
              暂无预定义字段，点击上方按钮添加
            </div>

            <div v-else class="space-y-2">
              <div
                v-for="(field, index) in formData.schema_fields"
                :key="index"
                class="flex items-center gap-2 p-3 bg-gray-50 rounded-lg"
              >
                <input
                  v-model="field.name"
                  type="text"
                  placeholder="字段名"
                  class="flex-1 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-500 text-sm"
                />

                <select
                  v-model="field.type"
                  class="px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-500 text-sm"
                >
                  <option value="">选择类型</option>
                  <option
                    v-for="type in availableFieldTypes"
                    :key="type.value"
                    :value="type.value"
                  >
                    {{ type.label }}
                  </option>
                </select>

                <button
                  type="button"
                  @click="removeSchemaField(index)"
                  class="p-2 text-red-600 hover:bg-red-50 rounded-lg transition-colors"
                >
                  <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                  </svg>
                </button>
              </div>
            </div>
          </div>
        </div>

        <!-- 预览 -->
        <div v-if="currentStep === 3" class="space-y-4">
          <h4 class="text-lg font-medium text-gray-900 mb-4">确认信息</h4>

          <div class="bg-gray-50 rounded-lg p-4 space-y-3">
            <div class="grid grid-cols-2 gap-4">
              <div>
                <span class="text-sm text-gray-500">集合名称</span>
                <p class="font-medium text-gray-900">{{ formData.name }}</p>
              </div>
              <div>
                <span class="text-sm text-gray-500">向量维度</span>
                <p class="font-medium text-gray-900">{{ formData.dimension }}</p>
              </div>
              <div>
                <span class="text-sm text-gray-500">度量类型</span>
                <p class="font-medium text-gray-900">{{ formData.metric_type }}</p>
              </div>
              <div>
                <span class="text-sm text-gray-500">索引类型</span>
                <p class="font-medium text-gray-900">{{ formData.parameters.index_type || '-' }}</p>
              </div>
              <div>
                <span class="text-sm text-gray-500">混合检索</span>
                <p class="font-medium" :class="enableHybridSearch ? 'text-purple-700' : 'text-gray-400'">
                  {{ enableHybridSearch ? '已启用 (BM25 + 向量 RRF)' : '未启用' }}
                </p>
              </div>
              <div>
                <span class="text-sm text-gray-500">父子切块</span>
                <p class="font-medium" :class="enableParentChild ? 'text-sky-700' : 'text-gray-400'">
                  {{ enableParentChild ? '已启用 (chunk_level / parent_id)' : '未启用' }}
                </p>
              </div>
            </div>

            <div v-if="formData.description">
              <span class="text-sm text-gray-500">描述</span>
              <p class="text-sm text-gray-700 mt-1">{{ formData.description }}</p>
            </div>

            <div v-if="formData.schema_fields.length > 0 || autoInjectedFields.length > 0">
              <span class="text-sm text-gray-500">
                预定义字段 ({{ formData.schema_fields.length + autoInjectedFields.length }})
              </span>
              <div class="mt-2 flex flex-wrap gap-2">
                <span
                  v-for="field in formData.schema_fields"
                  :key="field.name"
                  class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-blue-100 text-blue-800"
                >
                  {{ field.name }}: {{ field.type }}
                </span>
                <span
                  v-for="field in autoInjectedFields"
                  :key="field.name"
                  class="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-sky-100 text-sky-800"
                  title="由「父子切块」开关自动注入"
                >
                  {{ field.name }}: {{ field.type }}
                  <svg class="w-3 h-3 text-sky-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
                  </svg>
                </span>
              </div>
            </div>

            <div v-if="Object.keys(formData.parameters).length > 1">
              <span class="text-sm text-gray-500">其他参数</span>
              <div class="mt-2 grid grid-cols-2 gap-2 text-sm">
                <div
                  v-for="(value, key) in formData.parameters"
                  :key="key"
                  v-show="key !== 'index_type'"
                  class="bg-white rounded px-2 py-1"
                >
                  <span class="text-gray-500">{{ key }}:</span>
                  <span class="font-medium ml-1">{{ value }}</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- 底部按钮 -->
      <div class="flex items-center justify-between p-6 border-t border-gray-200">
        <button
          v-if="currentStep > 0"
          @click="prevStep"
          class="px-4 py-2 border border-gray-300 rounded-lg text-sm font-medium text-gray-700 hover:bg-gray-50 transition-colors"
        >
          上一步
        </button>
        <div v-else></div>

        <div class="flex gap-3">
          <button
            v-if="currentStep < 3"
            @click="nextStep"
            :disabled="!canProceed"
            class="px-6 py-2 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-700 disabled:bg-gray-300 disabled:cursor-not-allowed transition-colors"
          >
            {{ currentStep === 2 ? '预览' : '下一步' }}
          </button>
          <button
            v-if="currentStep === 3"
            @click="handleCreate"
            :disabled="creating"
            class="px-6 py-2 bg-green-600 text-white rounded-lg text-sm font-medium hover:bg-green-700 disabled:bg-gray-300 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
          >
            <svg v-if="creating" class="animate-spin h-4 w-4" fill="none" viewBox="0 0 24 24">
              <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
              <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
            </svg>
            {{ creating ? '创建中...' : '创建集合' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, watch } from 'vue'
import { createCollection, type CollectionCreate } from '@/services/resource/collectionApi'
import { useToast } from '@/composables/useToast'

const props = defineProps<{
  vectorDb: any
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'created'): void
}>()

const toast = useToast()

// 步骤定义
const steps = [
  { label: '基本信息' },
  { label: '高级配置' },
  { label: 'Schema配置' },
  { label: '确认信息' }
]

const currentStep = ref(0)
const creating = ref(false)
const enableDynamicField = ref(true)
const enableHybridSearch = ref(false)
const enableParentChild = ref(false)

const dbNameLower = computed(() => props.vectorDb?.vector_db_name?.toLowerCase() || '')
const isDashVector = computed(() => dbNameLower.value.includes('dashvector'))
const isMilvus = computed(() => dbNameLower.value.includes('milvus'))

// DashVector 高级参数
const dashDtype = ref<'FLOAT' | 'INT'>('FLOAT')
const dashQuantize = ref<string>('')
const dashTimeout = ref<number | null>(null)

// Milvus 始终创建的基础字段（flat 格式对齐）
const MILVUS_BASE_FIELDS = [
  { name: 'id',           type: 'INT64',   note: '主键，自增' },
  { name: 'vector',       type: 'FLOAT_VECTOR', note: '向量数据' },
  { name: 'content',      type: 'VARCHAR', note: '文本内容' },
  { name: 'embedding_id', type: 'VARCHAR', note: '嵌入 ID' },
  { name: 'word_count',   type: 'INT64',   note: '字符数' },
  { name: 'token_count',  type: 'INT64',   note: 'Token 数' },
  { name: 'dimension',    type: 'INT64',   note: '向量维度' },
  { name: 'ref_chunk_id', type: 'VARCHAR', note: '来源切块 ID' },
]

// 父子切块自动注入的字段（enable_parent_child=true 时生效）
const PARENT_CHILD_INJECTED_FIELDS = [
  { name: 'chunk_level', type: 'string', note: 'parent / child' },
  { name: 'parent_id',   type: 'string', note: '父块 embedding_id' },
]

// 当前向量库展示的基础字段（Milvus 有 schema，DashVector/Chroma schema-free 不展示）
const visibleBaseFields = computed(() =>
  isMilvus.value ? MILVUS_BASE_FIELDS : []
)

// 当前自动注入的字段
const autoInjectedFields = computed(() =>
  enableParentChild.value ? PARENT_CHILD_INJECTED_FIELDS : []
)

// 是否有任何系统预置字段需要展示
const hasSystemFields = computed(() =>
  visibleBaseFields.value.length > 0 || autoInjectedFields.value.length > 0
)

// 判断字段是否被「混合检索」锁定（DashVector hybrid 强制 metric=dotproduct）
const METRIC_FIELD_NAMES = new Set(['metric', 'metric_type', 'distance_metric'])
const isMetricFieldLocked = (param: any): boolean => {
  if (!param || !isDashVector.value || !enableHybridSearch.value) return false
  return METRIC_FIELD_NAMES.has(param.name)
}

// 表单数据
const formData = reactive({
  name: '',
  description: '',
  dimension: 0,
  metric_type: '',
  vector_type: 'FLOAT',
  parameters: {} as Record<string, any>,
  schema_fields: [] as Array<{name: string, type: string}>
})

// 错误信息
const errors = reactive<Record<string, string>>({})

// 获取向量数据库参数配置
const vectorDbParams = computed(() => {
  const params = props.vectorDb?.parameters || []
  const dbName = props.vectorDb?.vector_db_name?.toLowerCase() || ''

  // 为 Milvus 数据库自动添加缺失的参数
  if (dbName.includes('milvus')) {
    const hasDimension = params.some((p: any) => p.name === 'dimension')
    const hasMetricType = params.some((p: any) => p.name === 'metric_type')
    const hasIndexType = params.some((p: any) => p.name === 'index_type')

    const additionalParams = []
    if (!hasDimension) {
      additionalParams.push({
        name: 'dimension',
        type: 'number',
        label: '向量维度',
        widget: 'select',
        default: 768,
        options: [
          { label: '384 (MiniLM)', value: 384 },
          { label: '512', value: 512 },
          { label: '768 (Base)', value: 768 },
          { label: '1024 (Large)', value: 1024 },
          { label: '1536 (OpenAI)', value: 1536 },
          { label: '2048', value: 2048 },
          { label: '3072 (text-embedding-3)', value: 3072 },
          { label: '32768 (最大值)', value: 32768 }
        ],
        required: true,
        description: '向量维度，必须与嵌入模型的输出维度一致。范围：1-32768'
      })
    }
    if (!hasMetricType) {
      additionalParams.push({
        name: 'metric_type',
        type: 'string',
        label: '距离度量类型',
        widget: 'select',
        default: 'COSINE',
        options: [
          { label: 'COSINE (余弦相似度)', value: 'COSINE' },
          { label: 'L2 (欧氏距离)', value: 'L2' },
          { label: 'IP (内积)', value: 'IP' }
        ],
        required: true,
        description: '向量距离度量方式，影响搜索结果的相关性计算'
      })
    }
    if (!hasIndexType) {
      additionalParams.push({
        name: 'index_type',
        type: 'string',
        label: '索引类型',
        widget: 'select',
        default: 'AUTOINDEX',
        options: [
          { label: 'AUTOINDEX (自动选择，推荐)', value: 'AUTOINDEX' },
          { label: 'HNSW (高性能)', value: 'HNSW' },
          { label: 'IVF_FLAT (高召回率)', value: 'IVF_FLAT' },
          { label: 'FLAT (精确搜索)', value: 'FLAT' }
        ],
        required: true,
        description: '索引类型决定了查询性能和资源消耗'
      })
    }

    return [...params, ...additionalParams]
  }

  return params
})

// 基本信息字段（维度、度量类型、索引类型等）
const basicParams = computed(() => {
  return vectorDbParams.value.filter((p: any) =>
    ['dimension', 'metric_type', 'index_type', 'dtype', 'vector_type'].includes(p.name)
  )
})

// 高级配置字段（排除不应该在表单中显示的特殊参数）
const advancedParams = computed(() => {
  // 这些参数不应该作为普通表单字段显示：
  // - dimension, metric_type, index_type, dtype, vector_type: 基本参数，已在第1步处理
  // - fields_schema, schema_fields: 在第3步 Schema 配置中处理
  // - collection_name, collection_description: 直接使用 formData.name 和 formData.description
  // - vectorize, vectorize_config: 向量化配置，需要特殊处理
  const excludedParams = [
    // 基本参数
    'dimension', 'metric_type', 'index_type', 'dtype', 'vector_type',
    // Schema 相关参数
    'fields_schema', 'schema_fields', 'field_schema', 'fields_definition', 'field_definition',
    'collection_fields', 'schema', 'field_types',
    // 名称和描述参数
    'collection_name', 'collection_description', 'collection_name_alias',
    'description', 'collection_desc', 'desc', 'name',
    // 向量化配置
    'vectorize', 'vectorize_config', 'embedding_config',
    // 其他特殊参数
    'enable_dynamic_field', 'auto_id', 'primary_key'
  ]

  // 同时检查参数名和标签
  return vectorDbParams.value.filter((p: any) => {
    // 如果参数名在排除列表中，过滤掉
    if (excludedParams.includes(p.name)) {
      return false
    }

    // 检查标签是否包含需要特殊处理的字段
    const label = (p.label || '').toLowerCase()
    const desc = (p.description || '').toLowerCase()

    // 排除标签为"字段定义"、"集合名称"、"集合描述"、"向量化配置"等的参数
    const excludedLabels = [
      '字段定义', '集合名称', '集合描述', '向量化配置',
      'fields definition', 'collection name', 'collection description',
      'schema', 'vectorize'
    ]

    const isExcludedByLabel = excludedLabels.some(excluded =>
      label.includes(excluded) || excluded.includes(label)
    )

    // 排除描述中包含"必须包含一个主键字段"等的参数（这是 fields_schema 的特征描述）
    const isExcludedByDesc = desc.includes('主键字段') || desc.includes('向量化字段')

    return !isExcludedByLabel && !isExcludedByDesc
  })
})

// 可用的字段类型（根据向量数据库类型返回）
const availableFieldTypes = computed(() => {
  const dbName = props.vectorDb?.vector_db_name?.toLowerCase() || ''

  if (dbName.includes('dashvector')) {
    // 阿里云 DashVector 支持的类型
    // 参考：https://help.aliyun.com/document_detail/2510228.html
    // 列表类型不支持 Schema Free，必须预定义
    return [
      // ===== 基础类型（支持 Schema Free） =====
      { label: 'Str (字符串)', value: 'str', description: '字符串类型，支持动态字段' },
      { label: 'Float (浮点数)', value: 'float', description: '浮点数类型，支持动态字段' },
      { label: 'Int (32位整数)', value: 'int', description: '整数类型，支持动态字段' },
      { label: 'Long (64位整数)', value: 'long', description: '长整数类型，支持动态字段' },
      { label: 'Bool (布尔值)', value: 'bool', description: '布尔值类型，支持动态字段' },
      // ===== 列表类型（不支持 Schema Free，必须预定义） =====
      // 注意：value 必须与后端 list_type_map 的键完全一致，使用方括号形式
      { label: 'List[Str] (字符串数组)', value: 'list[str]', description: '字符串列表，必须预定义' },
      { label: 'List[Int] (整数数组)', value: 'list[int]', description: '整数列表，必须预定义' },
      { label: 'List[Long] (长整数数组)', value: 'list[long]', description: '长整数列表，必须预定义' },
      { label: 'List[Float] (浮点数数组)', value: 'list[float]', description: '浮点数列表，必须预定义' },
      { label: 'List[Bool] (布尔数组)', value: 'list[bool]', description: '布尔值列表，必须预定义' }
    ]
  } else if (dbName.includes('milvus')) {
    // Milvus 支持的类型（参考官方文档：https://milvus.io/api-reference/pymilvus/v2.4.x/MilvusClient/Collections/DataType.md）
    return [
      { label: 'Bool (布尔值)', value: 'bool', description: 'Boolean 类型' },
      { label: 'Int8 (8位整数)', value: 'int8', description: 'Int8 类型，范围 -128 到 127' },
      { label: 'Int16 (16位整数)', value: 'int16', description: 'Int16 类型' },
      { label: 'Int32 (32位整数)', value: 'int32', description: 'Int32 类型' },
      { label: 'Int64 (64位整数)', value: 'int64', description: 'Int64 类型' },
      { label: 'Float (浮点数)', value: 'float', description: 'Float 类型' },
      { label: 'Double (双精度)', value: 'double', description: 'Double 类型' },
      { label: 'VarChar (可变字符串)', value: 'varchar', description: 'VarChar 类型，最大长度 65535' },
      { label: 'JSON (JSON对象)', value: 'json', description: 'JSON 类型，用于存储复杂结构' },
      { label: 'Array (数组)', value: 'array', description: 'Array 类型' }
    ]
  } else {
    // 默认类型
    return [
      { label: 'String (字符串)', value: 'string' },
      { label: 'Integer (整数)', value: 'integer' },
      { label: 'Float (浮点数)', value: 'float' },
      { label: 'Boolean (布尔值)', value: 'boolean' }
    ]
  }
})

// 初始化表单默认值 - 监听所有参数（包括自动添加的）
watch(() => vectorDbParams.value, (params) => {
  if (params && params.length > 0) {
    params.forEach((param: any) => {
      if (param.default !== undefined && param.default !== null) {
        // 处理布尔值的转换（数据库可能存储为 0/1）
        let value = param.default
        if (param.type === 'boolean') {
          value = Boolean(param.default)
        }
        // 直接赋值给响应式对象
        formData.parameters[param.name] = value
      }
    })
  }
}, { immediate: true, deep: true })

// 监听 dimension 和 metric_type 变化
watch(() => formData.parameters, (params) => {
  formData.dimension = params.dimension || 0
  formData.metric_type = params.metric_type || ''
  formData.vector_type = params.dtype || params.vector_type || 'FLOAT'
}, { deep: true, immediate: true })

// 监听动态字段开关，同步到 parameters
watch(enableDynamicField, (val) => {
  formData.parameters.enable_dynamic_field = val
}, { immediate: true })

// 混合检索开关：DashVector 启用时联动锁 metric=dotproduct
watch(enableHybridSearch, (val) => {
  if (val && isDashVector.value) {
    formData.parameters.metric = 'dotproduct'
    formData.metric_type = 'dotproduct'
  }
})

// 检查是否可以进入下一步
const canProceed = computed(() => {
  if (currentStep.value === 0) {
    // 验证集合名称
    if (!formData.name || formData.name.length < 3 || !/^[a-zA-Z0-9_-]+$/.test(formData.name)) {
      return false
    }
    // 基本信息必填验证
    const requiredParams = basicParams.value.filter((p: any) => p.required)
    for (const param of requiredParams) {
      const value = formData.parameters[param.name]
      if (value === undefined || value === null || value === '') {
        return false
      }
    }
  }
  if (currentStep.value === 1) {
    // 第二步：高级配置必填验证
    const requiredParams = advancedParams.value.filter((p: any) => p.required)
    for (const param of requiredParams) {
      const value = formData.parameters[param.name]
      if (value === undefined || value === null || value === '') {
        return false
      }
    }
  }
  if (currentStep.value === 2) {
    // 第三步：字段验证
    const hasEmptyFields = formData.schema_fields.some(f => !f.name || !f.type)
    if (hasEmptyFields) return false
    // P1: DashVector 单集合字段数硬限 ≤ 64
    if (isDashVector.value && formData.schema_fields.length > 64) return false
  }
  return true
})

// 下一步
const nextStep = () => {
  if (currentStep.value === 0) {
    validateBasicInfo()
    if (Object.keys(errors).length > 0) return
  }
  if (currentStep.value === 1) {
    validateAdvancedInfo()
    if (Object.keys(errors).length > 0) return
  }
  if (currentStep.value === 2) {
    validateSchemaInfo()
    if (Object.keys(errors).length > 0) return
  }
  currentStep.value++
}

// 上一步
const prevStep = () => {
  if (currentStep.value > 0) {
    currentStep.value--
  }
}

// 验证基本信息
const validateBasicInfo = () => {
  delete errors.name

  if (!formData.name) {
    errors.name = '请输入集合名称'
    return
  }

  if (formData.name.length < 3) {
    errors.name = '集合名称至少需要3个字符'
    return
  }

  if (formData.name.length > 32) {
    errors.name = '集合名称不能超过32个字符'
    return
  }

  if (!/^[a-zA-Z0-9_-]+$/.test(formData.name)) {
    errors.name = '集合名称只能包含字母、数字、下划线和中划线'
    return
  }

  // 验证必填参数
  basicParams.value.forEach((param: any) => {
    if (param.required && !formData.parameters[param.name]) {
      errors[param.name] = `请选择${param.label}`
    } else {
      delete errors[param.name]
    }
  })
}

// 验证高级信息
const validateAdvancedInfo = () => {
  advancedParams.value.forEach((param: any) => {
    if (param.required && !formData.parameters[param.name]) {
      errors[param.name] = `请选择${param.label}`
    } else {
      delete errors[param.name]
    }
  })
}

// 验证 Schema 信息
const validateSchemaInfo = () => {
  formData.schema_fields.forEach((field, index) => {
    if (!field.name) {
      errors[`field_${index}_name`] = '请输入字段名'
    } else if (!field.type) {
      errors[`field_${index}_type`] = '请选择字段类型'
    } else {
      delete errors[`field_${index}_name`]
      delete errors[`field_${index}_type`]
    }
  })
}

// 添加字段
const addSchemaField = () => {
  formData.schema_fields.push({ name: '', type: '' })
}

// 移除字段
const removeSchemaField = (index: number) => {
  formData.schema_fields.splice(index, 1)
}

// 添加推荐字段（content、metadata）
const addRecommendedFields = () => {
  const dbName = props.vectorDb?.vector_db_name?.toLowerCase() || ''

  // 检查是否已存在这些字段
  const hasContent = formData.schema_fields.some(f => f.name === 'content')
  const hasMetadata = formData.schema_fields.some(f => f.name === 'metadata')

  if (!hasContent) {
    if (dbName.includes('milvus')) {
      formData.schema_fields.push({ name: 'content', type: 'varchar' })
    } else if (dbName.includes('dashvector')) {
      formData.schema_fields.push({ name: 'content', type: 'str' })
    } else {
      formData.schema_fields.push({ name: 'content', type: 'string' })
    }
  }
  if (!hasMetadata) {
    if (dbName.includes('milvus')) {
      formData.schema_fields.push({ name: 'metadata', type: 'json' })
    } else if (dbName.includes('dashvector')) {
      // DashVector 也使用 str 存储复杂结构
      formData.schema_fields.push({ name: 'metadata', type: 'str' })
    } else {
      formData.schema_fields.push({ name: 'metadata', type: 'string' })
    }
  }

  toast.success('已添加推荐字段：content、metadata')
}

// 创建集合
const handleCreate = async () => {
  creating.value = true
  try {
    const data: CollectionCreate & Record<string, any> = {
      name: formData.name,
      description: formData.description || undefined,
      dimension: formData.dimension || 0,
      metric_type: formData.metric_type || 'COSINE',
      vector_type: formData.vector_type,
      parameters: { ...formData.parameters },
      schema_fields: [...formData.schema_fields],
      enable_hybrid_search: enableHybridSearch.value,
      enable_parent_child: enableParentChild.value
    }

    // DashVector 高级参数（顶层透传）
    if (isDashVector.value) {
      if (dashDtype.value) data.dtype = dashDtype.value
      if (dashQuantize.value) data.quantize_type = dashQuantize.value
      if (dashTimeout.value !== null && dashTimeout.value !== undefined && !Number.isNaN(dashTimeout.value)) {
        data.timeout = dashTimeout.value
      }
    }

    const res = await createCollection(
      props.vectorDb.provider,
      props.vectorDb.vector_db_name,
      data
    )

    if (res.success) {
      toast.success('集合创建成功')
      emit('created')
      emit('close')
    } else {
      toast.error(res.message || '集合创建失败')
    }
  } catch (error: any) {
    toast.error(error.response?.data?.detail || '集合创建失败')
  } finally {
    creating.value = false
  }
}
</script>
