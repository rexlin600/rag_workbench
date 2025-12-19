<template>
  <div class="space-y-4">
    <div v-for="(param, index) in parameters" :key="index" class="space-y-2">
      <!-- 分组参数（嵌套） -->
      <div v-if="param.widget === 'group' || param.type === 'object'">
        <div class="border border-gray-200 rounded-lg p-4 bg-gray-50">
          <label class="block text-sm font-medium text-gray-700 mb-3">
            {{ param.label || param.name }}
          </label>
          <ParameterForm
            v-if="param.children"
            :parameters="param.children"
            :model-value="getNestedValue(param.name)"
            @update:model-value="updateNestedValue(param.name, $event)"
          />
        </div>
      </div>

      <!-- 下拉选择框 -->
      <div v-else-if="param.widget === 'select'">
        <label class="block text-sm font-medium text-gray-700 mb-1">
          {{ param.label || param.name }}
        </label>
        <select
          :value="getParamValue(param)"
          class="w-full px-3 py-2 border border-gray-300 rounded-md bg-white focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
          @change="
            updateParamValue(param, ($event.target as HTMLSelectElement).value)
          "
        >
          <option
            v-for="option in param.options"
            :key="option.value"
            :value="option.value"
          >
            {{ option.label || option.value }}
          </option>
        </select>
      </div>

      <!-- 文本输入框 -->
      <div v-else-if="param.widget === 'input' || param.type === 'string'">
        <label class="block text-sm font-medium text-gray-700 mb-1">
          {{ param.label || param.name }}
        </label>
        <input
          :type="param.type === 'number' ? 'number' : 'text'"
          :value="getParamValue(param)"
          class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
          @input="
            updateParamValue(param, ($event.target as HTMLInputElement).value)
          "
        />
      </div>

      <!-- 数字输入框 -->
      <div v-else-if="param.type === 'number'">
        <label class="block text-sm font-medium text-gray-700 mb-1">
          {{ param.label || param.name }}
        </label>
        <input
          type="number"
          :value="getParamValue(param)"
          class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
          @input="
            updateParamValue(
              param,
              Number(($event.target as HTMLInputElement).value)
            )
          "
        />
      </div>

      <!-- 布尔值（复选框） -->
      <div v-else-if="param.type === 'boolean'">
        <label class="flex items-center gap-2">
          <input
            type="checkbox"
            :checked="getParamValue(param)"
            class="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
            @change="
              updateParamValue(
                param,
                ($event.target as HTMLInputElement).checked
              )
            "
          />
          <span class="text-sm font-medium text-gray-700">
            {{ param.label || param.name }}
          </span>
        </label>
      </div>

      <!-- 文本域 -->
      <div v-else-if="param.widget === 'textarea'">
        <label class="block text-sm font-medium text-gray-700 mb-1">
          {{ param.label || param.name }}
        </label>
        <textarea
          :value="getParamValue(param)"
          rows="3"
          class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
          @input="
            updateParamValue(
              param,
              ($event.target as HTMLTextAreaElement).value
            )
          "
        />
      </div>

      <!-- 默认：文本输入框 -->
      <div v-else>
        <label class="block text-sm font-medium text-gray-700 mb-1">
          {{ param.label || param.name }}
        </label>
        <input
          type="text"
          :value="getParamValue(param)"
          class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
          @input="
            updateParamValue(param, ($event.target as HTMLInputElement).value)
          "
        />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";

interface Props {
  parameters: Array<Record<string, any>>;
  modelValue?: Record<string, any>;
}

const props = withDefaults(defineProps<Props>(), {
  modelValue: () => ({}),
});

const emit = defineEmits<{
  "update:modelValue": [value: Record<string, any>];
}>();

// 获取参数值（优先使用value，否则使用default）
const getParamValue = (param: Record<string, any>) => {
  return param.value !== undefined ? param.value : param.default;
};

// 更新参数值
const updateParamValue = (param: Record<string, any>, value: any) => {
  // 更新当前参数的value字段
  param.value = value;

  // 触发更新事件，传递更新后的参数值
  const updatedValue = { ...props.modelValue };
  updatedValue[param.name] = value;
  emit("update:modelValue", updatedValue);
};

// 获取嵌套参数的值
const getNestedValue = (paramName: string): Record<string, any> => {
  return props.modelValue[paramName] || {};
};

// 更新嵌套参数的值
const updateNestedValue = (paramName: string, value: Record<string, any>) => {
  const updatedValue = { ...props.modelValue };
  updatedValue[paramName] = value;
  emit("update:modelValue", updatedValue);
};
</script>
