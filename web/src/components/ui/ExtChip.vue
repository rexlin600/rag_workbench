<template>
  <span
    class="inline-flex items-center px-1.5 py-0.5 rounded text-xs font-mono font-semibold uppercase"
    :class="colorClass"
  >
    {{ ext }}
  </span>
</template>

<script setup lang="ts">
import { computed } from "vue";

interface Props {
  ext: string;
}

const props = defineProps<Props>();

/** 扩展名颜色映射：背景色 + 文字色 */
const extColorMap: Record<string, string> = {
  pdf: "bg-red-100 text-red-700",
  doc: "bg-blue-100 text-blue-700",
  docx: "bg-blue-100 text-blue-700",
  xls: "bg-green-100 text-green-700",
  xlsx: "bg-green-100 text-green-700",
  ppt: "bg-orange-100 text-orange-700",
  pptx: "bg-orange-100 text-orange-700",
  csv: "bg-teal-100 text-teal-700",
  json: "bg-amber-100 text-amber-700",
  jsonl: "bg-amber-100 text-amber-700",
  md: "bg-purple-100 text-purple-700",
  txt: "bg-gray-100 text-gray-700",
};

/** 获取当前扩展名对应的颜色样式类 */
const colorClass = computed(() => {
  const key = props.ext.toLowerCase();
  return extColorMap[key] ?? "bg-gray-100 text-gray-600";
});
</script>
