<template>
  <router-link
    :to="to"
    :class="[
      'relative flex items-center gap-3 px-3 py-2 rounded-md text-sm font-medium transition-all duration-200',
      isActive
        ? 'bg-blue-50 text-blue-600 shadow-sm'
        : 'text-gray-700 hover:bg-gray-100 hover:text-gray-900 hover:translate-x-0.5',
      collapsed && 'justify-center',
    ]"
    :title="collapsed ? $slots.default?.()?.toString() : undefined"
  >
    <span
      v-if="isActive"
      class="absolute left-1 top-1/2 -translate-y-1/2 h-6 w-1 rounded-full bg-blue-500"
      aria-hidden="true"
    ></span>
    <component :is="iconComponent" :size="20" />
    <span v-if="!collapsed">
      <slot />
    </span>
  </router-link>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { useRoute } from "vue-router";
import {
  Upload,
  Scissors,
  FileText,
  Box,
  Database,
  Search,
  Folder,
  Settings,
  Package,
  LayoutGrid,
  Cpu,
  Server,
  Wrench,
  Bot,
} from "lucide-vue-next";

const props = defineProps<{
  to: string;
  icon: string;
  collapsed: boolean;
}>();

const route = useRoute();
const isActive = computed(() => route.path === props.to);

const iconMap: Record<string, unknown> = {
  Upload,
  Scissors,
  FileText,
  Box,
  Database,
  Search,
  Folder,
  Settings,
  Package,
  LayoutGrid,
  Cpu,
  Server,
  Wrench,
  Bot,
};

const iconComponent = computed(() => iconMap[props.icon] || FileText);
</script>
