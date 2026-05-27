<template>
  <span class="inline-flex items-center gap-1.5 text-sm">
    <span
      class="w-2 h-2 rounded-full inline-block"
      :class="dotClass"
    ></span>
    <span>{{ label }}</span>
  </span>
</template>

<script setup lang="ts">
import { computed } from "vue";

interface Props {
  status: string;
}

const props = defineProps<Props>();

/** 状态配置映射：圆点颜色 + 中文标签 */
const statusMap: Record<string, { dotClass: string; label: string }> = {
  done: { dotClass: "bg-green-500", label: "完成" },
  active: { dotClass: "bg-blue-500", label: "进行中" },
  failed: { dotClass: "bg-red-500", label: "失败" },
  idle: { dotClass: "bg-gray-400", label: "等待中" },
  embedding: { dotClass: "bg-blue-500", label: "嵌入中" },
  indexing: { dotClass: "bg-blue-500", label: "索引中" },
};

/** 获取当前状态对应的圆点样式类 */
const dotClass = computed(() => {
  return statusMap[props.status]?.dotClass ?? "bg-gray-400";
});

/** 获取当前状态对应的中文标签 */
const label = computed(() => {
  return statusMap[props.status]?.label ?? props.status;
});
</script>
