<template>
  <div :class="['grid gap-x-6 gap-y-5', cols === 1 ? 'grid-cols-1' : 'grid-cols-1 md:grid-cols-2']">
    <div 
      v-for="(param, index) in parameters" 
      :key="index" 
      class="space-y-2"
      :class="{
        'col-span-full': cols !== 1 && (param.widget === 'group' || param.type === 'object' || param.type === 'array' || param.widget === 'textarea')
      }"
    >
      <!-- 分组参数（嵌套） -->
      <div v-if="param.widget === 'group' || param.type === 'object'">
        <div class="border-2 border-gray-200 rounded-lg p-4 bg-white shadow-sm hover:shadow-md transition-shadow">
          <label class="block text-sm font-semibold text-gray-800 mb-3 flex items-center gap-2">
            <svg
              class="h-4 w-4 text-gray-500"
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
            {{ param.label || param.name }}
            <span v-if="param.required" class="text-red-500 ml-1">*</span>
          </label>
          <p v-if="param.description" class="text-xs text-gray-600 mb-3 pl-6">
            {{ param.description }}
          </p>
          <div class="pl-2 border-l-2 border-gray-200">
            <ParameterForm
              v-if="param.children"
              :parameters="param.children"
              :model-value="getNestedValue(param.name)"
              @update:model-value="updateNestedValue(param.name, $event)"
            />
          </div>
        </div>
      </div>

      <!-- 下拉选择框 -->
      <div v-else-if="param.widget === 'select'">
        <label class="block text-sm font-semibold text-gray-800 mb-2">
          {{ param.label || param.name }}
          <span v-if="param.required" class="text-red-500 ml-1">*</span>
          <span
            v-if="param.required"
            class="ml-2 text-xs font-normal text-gray-500"
          >
            (必填)
          </span>
          <span v-if="param.disabled" class="ml-2 text-xs font-normal text-amber-600 bg-amber-50 px-2 py-0.5 rounded">
            已锁定
          </span>
        </label>
        <p v-if="param.description" class="text-xs text-gray-600 mb-2">
          {{ param.description }}
        </p>
        <p v-if="param.disabledReason" class="text-xs text-amber-700 mb-2 bg-amber-50 px-2 py-1 rounded border border-amber-200">
          {{ param.disabledReason }}
        </p>
        <!-- 数组类型：多选 -->
        <div v-if="param.type === 'array'">
          <!-- 操作栏：全选/全不选 + 选中数量 -->
          <div class="flex items-center justify-between mb-3">
            <div class="flex items-center gap-2">
              <button
                type="button"
                @click="selectAllArrayOptions(param)"
                :disabled="param.disabled || param.readonly"
                class="text-xs px-2.5 py-1 rounded-md border border-gray-300 bg-white text-gray-700 hover:bg-gray-50 transition-colors"
                :class="{
                  'cursor-not-allowed opacity-50': param.disabled || param.readonly
                }"
              >
                全选
              </button>
              <button
                type="button"
                @click="clearAllArrayOptions(param)"
                :disabled="param.disabled || param.readonly"
                class="text-xs px-2.5 py-1 rounded-md border border-gray-300 bg-white text-gray-700 hover:bg-gray-50 transition-colors"
                :class="{
                  'cursor-not-allowed opacity-50': param.disabled || param.readonly
                }"
              >
                清空
              </button>
            </div>
            <span class="text-xs text-gray-500">
              已选择 {{ getSelectedSeparators(param).length }} / {{ param.options?.length || 0 }} 项
            </span>
          </div>

          <!-- 选项列表 -->
          <div class="space-y-1.5 max-h-[60vh] overflow-y-auto pr-1 custom-scrollbar">
            <div
              v-for="option in param.options"
              :key="String(option.value)"
              class="flex items-start gap-3 p-2.5 rounded-lg border-2 cursor-pointer transition-all group"
              :class="
                isOptionSelected(param, option.value)
                  ? 'border-blue-500 bg-blue-50 shadow-sm'
                  : 'border-gray-200 hover:border-blue-300 hover:bg-blue-50/30'
              "
              @click="!param.disabled && !param.readonly && toggleArrayOption(param, option.value)"
            >
              <input
                type="checkbox"
                :checked="isOptionSelected(param, option.value)"
                :disabled="param.disabled || param.readonly"
                class="mt-0.5 w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
                :class="{
                  'cursor-not-allowed opacity-50': param.disabled || param.readonly
                }"
                @change.stop="!param.disabled && !param.readonly && toggleArrayOption(param, option.value)"
                @click.stop
              />
              <div class="flex-1 min-w-0">
                <div class="flex items-center gap-2">
                  <span class="text-sm font-medium text-gray-800">
                    {{ option.label || option.value }}
                  </span>
                  <span
                    v-if="isOptionSelected(param, option.value)"
                    class="inline-flex items-center px-1.5 py-0.5 rounded text-xs font-medium bg-blue-100 text-blue-700"
                  >
                    已选
                  </span>
                </div>
                <p v-if="option.desc" class="text-xs text-gray-600 mt-1 leading-relaxed">
                  {{ option.desc }}
                </p>
                <!-- 显示 value 的代码块（仅在选中时显示） -->
                <code
                  v-if="isOptionSelected(param, option.value) && option.value !== undefined"
                  class="mt-1.5 block text-xs bg-gray-800 text-gray-100 px-2 py-1 rounded font-mono whitespace-pre-wrap break-all"
                >
                  {{ formatSeparatorForDisplay(option.value) }}
                </code>
              </div>
            </div>
          </div>
        </div>
        <!-- 非数组类型：单选 -->
        <select
          v-else
          :value="getParamValue(param)"
          :required="param.required"
          :disabled="param.disabled || param.readonly"
          class="w-full px-3 py-2.5 border-2 rounded-lg bg-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 transition-all"
          :class="{
            'border-red-400 focus:border-red-500': getValidationError(param),
            'border-gray-200 focus:border-blue-500 hover:border-gray-300': !getValidationError(param),
            'bg-gray-100 cursor-not-allowed opacity-60': param.disabled || param.readonly,
          }"
          @change="
            !param.disabled && !param.readonly && updateParamValue(param, ($event.target as HTMLSelectElement).value)
          "
        >
          <option v-if="!param.required" value="">请选择</option>
          <option
            v-for="option in param.options"
            :key="String(option.value)"
            :value="option.value"
          >
            {{ option.label || option.value }}
          </option>
        </select>
        <!-- 显示选中项的 desc（仅单选时显示） -->
        <div
          v-if="param.type !== 'array' && getSelectedOptionDesc(param)"
          class="text-xs text-blue-700 mt-2 font-medium bg-blue-50 px-3 py-1.5 rounded-md border border-blue-200"
        >
          <p class="mb-1">{{ getSelectedOptionDescText(param) }}</p>
          <code
            v-if="getSelectedOptionValue(param) !== undefined"
            class="block text-xs bg-gray-800 text-gray-100 px-2 py-1 rounded font-mono whitespace-pre-wrap break-all"
          >
            {{ getSelectedOptionValueDisplay(param) }}
          </code>
        </div>
        <p v-if="getValidationError(param)" class="text-xs text-red-600 mt-1.5 font-medium">
          {{ getValidationError(param) }}
        </p>
      </div>

      <!-- 单选按钮组 -->
      <div v-else-if="param.widget === 'radio'">
        <label class="block text-sm font-semibold text-gray-800 mb-2">
          {{ param.label || param.name }}
          <span v-if="param.required" class="text-red-500 ml-1">*</span>
        </label>
        <p v-if="param.description" class="text-xs text-gray-600 mb-3">
          {{ param.description }}
        </p>
        <div class="space-y-2">
          <label
            v-for="option in param.options"
            :key="String(option.value)"
            class="flex items-center gap-3 p-2.5 rounded-lg border-2 cursor-pointer transition-all"
            :class="
              getParamValue(param) === option.value
                ? 'border-blue-500 bg-blue-50'
                : 'border-gray-200 hover:border-gray-300 hover:bg-gray-50'
            "
          >
            <input
              type="radio"
              :name="param.name"
              :value="option.value"
              :checked="getParamValue(param) === option.value"
              class="w-4 h-4 text-blue-600 border-gray-300 focus:ring-blue-500"
              @change="updateParamValue(param, option.value)"
            />
            <div class="flex-1 min-w-0">
              <span class="text-sm font-medium text-gray-800">
                {{ option.label || option.value }}
              </span>
              <p v-if="option.desc" class="text-xs text-gray-500 mt-0.5 leading-relaxed">
                {{ option.desc }}
              </p>
            </div>
          </label>
        </div>
        <!-- 选项已自带说明时不再重复展示选中值 -->
        <div
          v-if="getSelectedOptionDesc(param) && !param.options?.some(o => o.desc)"
          class="text-xs text-blue-700 mt-3 font-medium bg-blue-50 px-3 py-2 rounded-md border border-blue-200"
        >
          <p class="mb-1">{{ getSelectedOptionDescText(param) }}</p>
          <code
            v-if="getSelectedOptionValue(param) !== undefined"
            class="block text-xs bg-gray-800 text-gray-100 px-2 py-1 rounded font-mono whitespace-pre-wrap break-all"
          >
            {{ getSelectedOptionValueDisplay(param) }}
          </code>
        </div>
        <p v-if="getValidationError(param)" class="text-xs text-red-600 mt-1.5 font-medium">
          {{ getValidationError(param) }}
        </p>
      </div>

      <!-- 文本输入框 -->
      <div v-else-if="param.widget === 'input' || (param.type === 'string' && !param.widget)">
        <label class="block text-sm font-semibold text-gray-800 mb-2">
          {{ param.label || param.name }}
          <span v-if="param.required" class="text-red-500 ml-1">*</span>
          <span
            v-if="param.required"
            class="ml-2 text-xs font-normal text-gray-500"
          >
            (必填)
          </span>
          <span v-if="param.disabled" class="ml-2 text-xs font-normal text-amber-600 bg-amber-50 px-2 py-0.5 rounded">
            已锁定
          </span>
        </label>
        <!-- 如果有 placeholder 且没有 description，将 placeholder 作为提示信息显示 -->
        <p
          v-if="param.placeholder && !param.description"
          class="text-xs text-gray-600 mb-2 bg-gray-50 px-2 py-1 rounded border border-gray-200"
          :title="param.placeholder"
        >
          {{ param.placeholder }}
        </p>
        <p v-else-if="param.description" class="text-xs text-gray-600 mb-2">
          {{ param.description }}
        </p>
        <p v-if="param.disabledReason" class="text-xs text-amber-700 mb-2 bg-amber-50 px-2 py-1 rounded border border-amber-200">
          {{ param.disabledReason }}
        </p>
        <div class="relative">
          <input
            :type="(param.widget as string) === 'password' ? 'password' : 'text'"
            :value="getParamValue(param)"
            :placeholder="getTruncatedPlaceholder(param)"
            :title="param.placeholder || (param.required ? '请输入' + (param.label || param.name) : '')"
            :required="param.required"
            :disabled="param.disabled || param.readonly"
            :readonly="param.readonly"
            class="w-full px-3 py-2.5 border-2 rounded-lg bg-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 transition-all"
            :class="{
              'border-red-400 focus:border-red-500': getValidationError(param),
              'border-gray-200 focus:border-blue-500 hover:border-gray-300': !getValidationError(param),
              'bg-gray-100 cursor-not-allowed opacity-60': param.disabled || param.readonly,
            }"
            @input="
              !param.disabled && !param.readonly && updateParamValue(param, ($event.target as HTMLInputElement).value)
            "
            @blur="
              !param.disabled && !param.readonly && updateParamValue(param, ($event.target as HTMLInputElement).value)
            "
          />
        </div>
        <p v-if="getValidationError(param)" class="text-xs text-red-600 mt-1.5 font-medium">
          {{ getValidationError(param) }}
        </p>
      </div>

      <!-- 数字输入框 -->
      <div v-else-if="param.type === 'number'">
        <label class="block text-sm font-semibold text-gray-800 mb-2">
          {{ param.label || param.name }}
          <span v-if="param.required" class="text-red-500 ml-1">*</span>
          <span
            v-if="param.required"
            class="ml-2 text-xs font-normal text-gray-500"
          >
            (必填)
          </span>
        </label>
        <!-- 如果有 placeholder 且没有 description，将 placeholder 作为提示信息显示 -->
        <p
          v-if="param.placeholder && !param.description"
          class="text-xs text-gray-600 mb-2 bg-gray-50 px-2 py-1 rounded border border-gray-200"
          :title="param.placeholder"
        >
          {{ param.placeholder }}
        </p>
        <p v-else-if="param.description" class="text-xs text-gray-600 mb-2">
          {{ param.description }}
        </p>
        <div class="flex items-center gap-2">
          <input
            type="number"
            :value="getParamValue(param)"
            :placeholder="getTruncatedPlaceholder(param)"
            :title="param.placeholder || (param.required ? '请输入' + (param.label || param.name) : '')"
            :min="param.min"
            :max="param.max"
            :step="param.step"
            :required="param.required"
            class="flex-1 px-3 py-2.5 border-2 rounded-lg bg-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 transition-all"
            :class="{
              'border-red-400 focus:border-red-500': getValidationError(param),
              'border-gray-200 focus:border-blue-500 hover:border-gray-300': !getValidationError(param),
            }"
            @input="
              (() => {
                const inputValue = ($event.target as HTMLInputElement).value;
                // 如果输入框为空，传递空字符串（由验证函数处理）
                if (inputValue === '') {
                  updateParamValue(param, '');
                } else {
                  // 尝试转换为数字
                  const numValue = Number(inputValue);
                  // 如果是有效数字，传递数字；否则传递原始字符串（让验证函数处理）
                  updateParamValue(param, isNaN(numValue) ? inputValue : numValue);
                }
              })()
            "
            @blur="
              (() => {
                const inputValue = ($event.target as HTMLInputElement).value;
                // 如果输入框为空，传递空字符串（由验证函数处理）
                if (inputValue === '') {
                  updateParamValue(param, '');
                } else {
                  // 尝试转换为数字
                  const numValue = Number(inputValue);
                  // 如果是有效数字，传递数字；否则传递原始字符串（让验证函数处理）
                  updateParamValue(param, isNaN(numValue) ? inputValue : numValue);
                }
              })()
            "
          />
          <!-- 显示数值范围提示 -->
          <div
            v-if="param.min !== undefined || param.max !== undefined || param.step !== undefined"
            class="text-xs text-gray-600 whitespace-nowrap bg-gray-100 px-2.5 py-1.5 rounded-lg border border-gray-200 font-medium"
          >
            <span v-if="param.min !== undefined && param.max !== undefined">
              [{{ param.min }}, {{ param.max }}]
            </span>
            <span v-else-if="param.min !== undefined">≥ {{ param.min }}</span>
            <span v-else-if="param.max !== undefined">≤ {{ param.max }}</span>
            <span v-if="param.step !== undefined" class="ml-1">
              (步长: {{ param.step }})
            </span>
          </div>
        </div>
        <p v-if="getValidationError(param)" class="text-xs text-red-600 mt-1.5 font-medium">
          {{ getValidationError(param) }}
        </p>
      </div>

      <!-- 布尔值（复选框） -->
      <div v-else-if="param.type === 'boolean' && param.widget !== 'switch'">
        <label class="flex items-center gap-3 p-3 rounded-lg border-2 border-gray-200 hover:border-gray-300 hover:bg-gray-50 transition-all cursor-pointer">
          <input
            type="checkbox"
            :checked="!!getParamValue(param)"
            class="w-5 h-5 text-blue-600 border-gray-300 rounded focus:ring-blue-500 focus:ring-2"
            @change="
              updateParamValue(
                param,
                ($event.target as HTMLInputElement).checked
              )
            "
          />
          <div class="flex-1">
            <span class="text-sm font-semibold text-gray-800">
              {{ param.label || param.name }}
              <span v-if="param.required" class="text-red-500 ml-1">*</span>
            </span>
            <p v-if="param.description" class="text-xs text-gray-600 mt-0.5">
              {{ param.description }}
            </p>
          </div>
        </label>
        <p v-if="getValidationError(param)" class="text-xs text-red-600 mt-1.5 font-medium">
          {{ getValidationError(param) }}
        </p>
      </div>

      <!-- Switch 开关 -->
      <div v-else-if="param.widget === 'switch'">
        <div class="p-3 rounded-lg border-2 border-gray-200 hover:border-gray-300 hover:bg-gray-50 transition-all">
          <label class="flex items-center gap-3 cursor-pointer">
            <div class="relative inline-flex items-center">
              <input
                type="checkbox"
                :checked="!!getParamValue(param)"
                class="sr-only peer"
                @change="
                  updateParamValue(
                    param,
                    ($event.target as HTMLInputElement).checked
                  )
                "
              />
              <div
                class="relative w-12 h-6 rounded-full transition-colors duration-200 ease-in-out cursor-pointer peer-focus:outline-none peer-focus:ring-4 peer-focus:ring-blue-300 shadow-inner"
                :class="
                  getParamValue(param)
                    ? 'bg-blue-600'
                    : 'bg-gray-300'
                "
              >
                <div
                  class="absolute top-[2px] left-[2px] w-5 h-5 bg-white border-2 border-gray-200 rounded-full transition-transform duration-200 ease-in-out shadow-md"
                  :class="
                    getParamValue(param)
                      ? 'translate-x-6'
                      : 'translate-x-0'
                  "
                ></div>
              </div>
            </div>
            <div class="flex-1">
              <span class="text-sm font-semibold text-gray-800">
                {{ param.label || param.name }}
                <span v-if="param.required" class="text-red-500 ml-1">*</span>
              </span>
              <p v-if="param.description" class="text-xs text-gray-600 mt-0.5">
                {{ param.description }}
              </p>
            </div>
          </label>
        </div>
        <p v-if="getValidationError(param)" class="text-xs text-red-600 mt-1.5 font-medium">
          {{ getValidationError(param) }}
        </p>
      </div>

      <!-- 文本域 -->
      <div v-else-if="param.widget === 'textarea'">
        <label class="block text-sm font-semibold text-gray-800 mb-2">
          {{ param.label || param.name }}
          <span v-if="param.required" class="text-red-500 ml-1">*</span>
          <span
            v-if="param.required"
            class="ml-2 text-xs font-normal text-gray-500"
          >
            (必填)
          </span>
        </label>
        <!-- 如果有 placeholder 且没有 description，将 placeholder 作为提示信息显示 -->
        <p
          v-if="param.placeholder && !param.description"
          class="text-xs text-gray-600 mb-2 bg-gray-50 px-2 py-1 rounded border border-gray-200"
          :title="param.placeholder"
        >
          {{ param.placeholder }}
        </p>
        <p v-else-if="param.description" class="text-xs text-gray-600 mb-2">
          {{ param.description }}
        </p>
        <textarea
          :value="String(getParamValue(param) ?? '')"
          :placeholder="getTruncatedPlaceholder(param)"
          :title="param.placeholder || (param.required ? '请输入' + (param.label || param.name) : '')"
          :rows="param.rows || 3"
          :required="param.required"
          class="w-full px-3 py-2.5 border-2 rounded-lg bg-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 transition-all resize-y"
          :class="{
            'border-red-400 focus:border-red-500': getValidationError(param),
            'border-gray-200 focus:border-blue-500 hover:border-gray-300': !getValidationError(param),
          }"
          @input="
            updateParamValue(
              param,
              ($event.target as HTMLTextAreaElement).value
            )
          "
          @blur="
            updateParamValue(
              param,
              ($event.target as HTMLTextAreaElement).value
            )
          "
        />
        <p v-if="getValidationError(param)" class="text-xs text-red-600 mt-1.5 font-medium">
          {{ getValidationError(param) }}
        </p>
      </div>

      <!-- 日期时间选择器 -->
      <div v-else-if="['date', 'time', 'datetime'].includes(param.widget || '')">
        <label class="block text-sm font-semibold text-gray-800 mb-2">
          {{ param.label || param.name }}
          <span v-if="param.required" class="text-red-500 ml-1">*</span>
        </label>
        <p v-if="param.description" class="text-xs text-gray-600 mb-2">
          {{ param.description }}
        </p>
        <input
          :type="param.widget"
          :value="getParamValue(param)"
          :required="param.required"
          class="w-full px-3 py-2.5 border-2 rounded-lg bg-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 transition-all"
          :class="{
            'border-red-400 focus:border-red-500': getValidationError(param),
            'border-gray-200 focus:border-blue-500 hover:border-gray-300': !getValidationError(param),
          }"
          @input="
            updateParamValue(param, ($event.target as HTMLInputElement).value)
          "
        />
        <p v-if="getValidationError(param)" class="text-xs text-red-600 mt-1.5 font-medium">
          {{ getValidationError(param) }}
        </p>
      </div>

      <!-- 文件上传 -->
      <div v-else-if="['file', 'image', 'video', 'audio'].includes(param.widget || '')">
        <label class="block text-sm font-semibold text-gray-800 mb-2">
          {{ param.label || param.name }}
          <span v-if="param.required" class="text-red-500 ml-1">*</span>
        </label>
        <p v-if="param.description" class="text-xs text-gray-600 mb-2">
          {{ param.description }}
        </p>
        <input
          type="file"
          :accept="getFileAccept(param.widget)"
          :required="param.required"
          class="w-full px-3 py-2.5 border-2 rounded-lg bg-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 transition-all file:mr-4 file:py-2 file:px-4 file:rounded-md file:border-0 file:text-sm file:font-semibold file:bg-blue-50 file:text-blue-700 hover:file:bg-blue-100"
          :class="{
            'border-red-400 focus:border-red-500': getValidationError(param),
            'border-gray-200 focus:border-blue-500 hover:border-gray-300': !getValidationError(param),
          }"
          @change="
            updateParamValue(
              param,
              ($event.target as HTMLInputElement).files?.[0] || null
            )
          "
        />
        <p v-if="getValidationError(param)" class="text-xs text-red-600 mt-1.5 font-medium">
          {{ getValidationError(param) }}
        </p>
      </div>

      <!-- 动态数组（widget: 'array'） -->
      <div v-else-if="param.widget === 'array' && param.type === 'array' && param.children">
        <label class="block text-sm font-semibold text-gray-800 mb-2">
          {{ param.label || param.name }}
          <span v-if="param.required" class="text-red-500 ml-1">*</span>
        </label>
        <p v-if="param.description" class="text-xs text-gray-600 mb-2">
          {{ param.description }}
        </p>
        <div class="space-y-3 max-h-[40vh] overflow-y-auto pr-2">
          <!-- 数组项列表 -->
          <div
            v-for="(_, itemIndex) in getArrayItems(param)"
            :key="itemIndex"
            class="border-2 border-gray-200 rounded-lg p-4 bg-white shadow-sm hover:shadow-md transition-shadow"
          >
            <div class="flex items-center justify-between mb-3">
              <span class="text-sm font-semibold text-gray-700">
                项 {{ itemIndex + 1 }}
              </span>
              <button
                type="button"
                @click="removeArrayItem(param, itemIndex)"
                class="text-red-600 hover:text-red-800 hover:bg-red-50 rounded p-1.5 transition-colors"
                title="删除此项"
              >
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                </svg>
              </button>
            </div>
            <div class="pl-2 border-l-2 border-gray-200">
              <ParameterForm
                :parameters="param.children"
                :model-value="getArrayItemValue(param, itemIndex)"
                @update:model-value="updateArrayItemValue(param, itemIndex, $event)"
              />
            </div>
          </div>
          <!-- 添加新项按钮 -->
          <button
            type="button"
            @click="addArrayItem(param)"
            class="w-full px-4 py-2.5 border-2 border-dashed border-gray-300 rounded-lg bg-gray-50 text-sm font-medium text-gray-700 hover:border-blue-400 hover:bg-blue-50 hover:text-blue-700 transition-all flex items-center justify-center gap-2"
          >
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4" />
            </svg>
            添加新项
          </button>
        </div>
        <p v-if="getValidationError(param)" class="text-xs text-red-600 mt-1.5 font-medium">
          {{ getValidationError(param) }}
        </p>
      </div>

      <!-- 默认：文本输入框 -->
      <div v-else>
        <label class="block text-sm font-semibold text-gray-800 mb-2">
          {{ param.label || param.name }}
          <span v-if="param.required" class="text-red-500 ml-1">*</span>
        </label>
        <p v-if="param.description" class="text-xs text-gray-600 mb-2">
          {{ param.description }}
        </p>
        <input
          type="text"
          :value="getParamValue(param)"
          :placeholder="getTruncatedPlaceholder(param)"
          :title="param.placeholder"
          :required="param.required"
          class="w-full px-3 py-2.5 border-2 rounded-lg bg-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 transition-all"
          :class="{
            'border-red-400 focus:border-red-500': getValidationError(param),
            'border-gray-200 focus:border-blue-500 hover:border-gray-300': !getValidationError(param),
          }"
          @input="
            updateParamValue(param, ($event.target as HTMLInputElement).value)
          "
        />
        <p v-if="getValidationError(param)" class="text-xs text-red-600 mt-1.5 font-medium">
          {{ getValidationError(param) }}
        </p>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { ParameterDefinition, ParameterValue } from "@/types/parameter";
import type { JsonValue } from "@/types/common";
import { validateParameterValue } from "@/utils/parameterConverter";
import { ref } from "vue";

interface Props {
  parameters: ParameterDefinition[];
  modelValue?: ParameterValue;
  cols?: number;
}

const props = withDefaults(defineProps<Props>(), {
  modelValue: () => ({}),
  cols: 2,
});

const emit = defineEmits<{
  "update:modelValue": [value: ParameterValue];
  "validation-error": [errors: Record<string, string>];
}>();

// 验证错误存储
const validationErrors = ref<Record<string, string>>({});

// 获取参数值（优先使用 modelValue，否则使用 default）
const getParamValue = (param: ParameterDefinition) => {
  const value = props.modelValue[param.name];
  return value !== undefined ? value : param.default;
};

// 获取验证错误
const getValidationError = (param: ParameterDefinition): string | undefined => {
  return validationErrors.value[param.name];
};

// 更新参数值并验证
const updateParamValue = (param: ParameterDefinition, value: unknown) => {
  // 验证参数值
  const validation = validateParameterValue(param, value);
  if (!validation.valid) {
    validationErrors.value[param.name] = validation.message || "";
  } else {
    delete validationErrors.value[param.name];
  }

  // 触发更新事件
  const updatedValue: ParameterValue = { ...props.modelValue };
  (updatedValue as Record<string, JsonValue>)[param.name] = value as JsonValue;
  emit("update:modelValue", updatedValue);

  // 触发验证错误事件
  emit("validation-error", { ...validationErrors.value });
};

// 获取嵌套参数的值
const getNestedValue = (paramName: string): ParameterValue => {
  const value = props.modelValue[paramName];
  return (value && typeof value === 'object') ? value as ParameterValue : {};
};

// 更新嵌套参数的值
const updateNestedValue = (paramName: string, value: ParameterValue) => {
  const updatedValue = { ...props.modelValue };
  updatedValue[paramName] = value;
  emit("update:modelValue", updatedValue);
};

// 获取文件上传的 accept 属性
const getFileAccept = (widget?: string): string => {
  switch (widget) {
    case "image":
      return "image/*";
    case "video":
      return "video/*";
    case "audio":
      return "audio/*";
    default:
      return "*/*";
  }
};

// 获取截断后的 placeholder（限制长度，避免超长）
// 注意：由于输入框宽度限制，placeholder 仍然可能被截断
// 完整的 placeholder 信息会通过 title 属性显示，或者在 description 中展示
const getTruncatedPlaceholder = (param: ParameterDefinition): string => {
  const placeholder = param.placeholder || (param.required ? '请输入' + (param.label || param.name) : '');
  // 不截断 placeholder，让浏览器自然处理
  // 如果 placeholder 包含重要信息（如范围），可以考虑在 description 中显示
  return placeholder;
};

// 获取选中选项的描述文本（不包含 value）
const getSelectedOptionDescText = (
  param: ParameterDefinition
): string | undefined => {
  if (!param.options || param.options.length === 0) {
    return undefined;
  }

  const currentValue = getParamValue(param);
  if (currentValue === undefined || currentValue === null || currentValue === "") {
    return undefined;
  }

  const selectedOption = param.options.find(
    (option) => option.value === currentValue
  );

  if (!selectedOption || !selectedOption.desc) {
    return undefined;
  }

  return selectedOption.desc;
};

// 获取选中选项的 value
const getSelectedOptionValue = (
  param: ParameterDefinition
): unknown => {
  if (!param.options || param.options.length === 0) {
    return undefined;
  }

  const currentValue = getParamValue(param);
  if (currentValue === undefined || currentValue === null || currentValue === "") {
    return undefined;
  }

  const selectedOption = param.options.find(
    (option) => option.value === currentValue
  );

  return selectedOption?.value;
};

// 格式化 value 用于代码块显示（将转义字符转换为可见形式）
const getSelectedOptionValueDisplay = (
  param: ParameterDefinition
): string => {
  const value = getSelectedOptionValue(param);
  if (value === undefined || value === null) {
    return "";
  }

  // 将 value 转换为字符串，并处理转义字符以便在代码块中显示
  let valueStr = String(value);
  
  // 将常见的转义字符转换为可见形式
  valueStr = valueStr
    .replace(/\\/g, "\\\\")  // 反斜杠
    .replace(/\n/g, "\\n")   // 换行符
    .replace(/\r/g, "\\r")   // 回车符
    .replace(/\t/g, "\\t")   // 制表符
    .replace(/"/g, '\\"')    // 双引号
    .replace(/'/g, "\\'");   // 单引号
  
  return valueStr;
};

// 获取选中选项的描述（用于判断是否显示）
const getSelectedOptionDesc = (
  param: ParameterDefinition
): boolean => {
  if (!param.options || param.options.length === 0) {
    return false;
  }

  const currentValue = getParamValue(param);
  if (currentValue === undefined || currentValue === null || currentValue === "") {
    return false;
  }

  const selectedOption = param.options.find(
    (option) => option.value === currentValue
  );

  return !!selectedOption && !!selectedOption.desc;
};

// 检查选项是否被选中（用于数组类型的多选）
const isOptionSelected = (
  param: ParameterDefinition,
  optionValue: unknown
): boolean => {
  const currentValue = getParamValue(param);
  if (!Array.isArray(currentValue)) {
    return false;
  }
  return currentValue.includes(optionValue);
};

// 切换数组选项的选中状态
const toggleArrayOption = (
  param: ParameterDefinition,
  optionValue: unknown
): void => {
  const currentValue = getParamValue(param);
  let newValue: unknown[];

  if (!Array.isArray(currentValue)) {
    // 如果当前值不是数组，初始化为空数组
    newValue = [optionValue];
  } else {
    // 如果已选中，则移除；如果未选中，则添加
    if (currentValue.includes(optionValue)) {
      newValue = currentValue.filter((v) => v !== optionValue);
    } else {
      newValue = [...currentValue, optionValue];
    }
  }

  updateParamValue(param, newValue);
};

// 全选数组选项
const selectAllArrayOptions = (param: ParameterDefinition): void => {
  if (!param.options || param.options.length === 0) {
    return;
  }
  const allValues = param.options.map((opt) => opt.value);
  updateParamValue(param, allValues);
};

// 清空数组选项
const clearAllArrayOptions = (param: ParameterDefinition): void => {
  updateParamValue(param, []);
};


// 获取已选中的分隔符列表（用于数组类型）
const getSelectedSeparators = (
  param: ParameterDefinition
): unknown[] => {
  const currentValue = getParamValue(param);
  if (!Array.isArray(currentValue)) {
    return [];
  }
  // 仅过滤掉 null 和 undefined，保留所有字符串（包括空格、换行符等）
  return currentValue.filter((sep) => sep !== null && sep !== undefined);
};

// 格式化分隔符用于显示
const formatSeparatorForDisplay = (separator: unknown): string => {
  if (separator === null || separator === undefined) {
    return "";
  }
  let valueStr = String(separator);
  
  // 特殊处理空字符串和空白字符
  if (valueStr === "") {
    return "(空字符串)";
  }
  if (valueStr.trim() === "" && valueStr.length > 0) {
    // 只包含空白字符的情况
    if (valueStr === " ") {
      return "(空格)";
    }
    // 其他空白字符组合，显示为转义形式
    return valueStr
      .replace(/ /g, "\\s")
      .replace(/\n/g, "\\n")
      .replace(/\r/g, "\\r")
      .replace(/\t/g, "\\t");
  }
  
  // 将常见的转义字符转换为可见形式
  valueStr = valueStr
    .replace(/\\/g, "\\\\")
    .replace(/\n/g, "\\n")
    .replace(/\r/g, "\\r")
    .replace(/\t/g, "\\t")
    .replace(/"/g, '\\"')
    .replace(/'/g, "\\'");
  return valueStr;
};

// 获取动态数组的项列表
const getArrayItems = (param: ParameterDefinition): unknown[] => {
  const currentValue = getParamValue(param);
  if (!Array.isArray(currentValue)) {
    // 如果当前值不是数组，返回空数组或包含一个默认项的数组
    return param.default && Array.isArray(param.default) && param.default.length > 0
      ? param.default
      : [{}];
  }
  // 如果数组为空，至少返回一个空对象，以便用户可以添加内容
  return currentValue.length > 0 ? currentValue : [{}];
};

// 获取动态数组项的值
const getArrayItemValue = (param: ParameterDefinition, itemIndex: number): ParameterValue => {
  const currentValue = getParamValue(param);
  if (!Array.isArray(currentValue) || itemIndex >= currentValue.length) {
    return {};
  }
  const value = currentValue[itemIndex];
  return (value && typeof value === 'object') ? value as ParameterValue : {};
};

// 更新动态数组项的值
const updateArrayItemValue = (
  param: ParameterDefinition,
  itemIndex: number,
  value: ParameterValue
): void => {
  const currentValue = getParamValue(param);
  let newArray: unknown[];
  
  if (!Array.isArray(currentValue)) {
    newArray = [];
  } else {
    newArray = [...currentValue];
  }
  
  // 确保数组长度足够
  while (newArray.length <= itemIndex) {
    newArray.push({});
  }
  
  // 更新指定索引的值
  newArray[itemIndex] = value;
  
  updateParamValue(param, newArray);
};

// 添加动态数组项
const addArrayItem = (param: ParameterDefinition): void => {
  const currentValue = getParamValue(param);
  let newArray: unknown[];
  
  if (!Array.isArray(currentValue)) {
    newArray = [{}];
  } else {
    newArray = [...currentValue, {}];
  }
  
  updateParamValue(param, newArray);
};

// 删除动态数组项
const removeArrayItem = (param: ParameterDefinition, itemIndex: number): void => {
  const currentValue = getParamValue(param);
  if (!Array.isArray(currentValue) || itemIndex >= currentValue.length) {
    return;
  }
  
  const newArray = currentValue.filter((_, index) => index !== itemIndex);
  // 如果删除后数组为空，至少保留一个空对象
  updateParamValue(param, newArray.length > 0 ? newArray : [{}]);
};
</script>
