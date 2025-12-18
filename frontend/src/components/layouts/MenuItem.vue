<template>
  <router-link
    :to="to"
    :class="[
      'flex items-center gap-3 px-3 py-2 rounded-md text-sm font-medium transition-colors',
      isActive
        ? 'bg-blue-50 text-blue-600'
        : 'text-gray-700 hover:bg-gray-100 hover:text-gray-900',
      collapsed && 'justify-center',
    ]"
    :title="collapsed ? $slots.default?.()?.toString() : undefined"
  >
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
  Sparkles,
  Server,
  Bot,
  FileType2,
  Wrench,
} from "lucide-vue-next";

const props = defineProps<{
  to: string;
  icon: string;
  collapsed: boolean;
}>();

const route = useRoute();
const isActive = computed(() => route.path === props.to);

const iconMap: Record<string, any> = {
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
  Sparkles,
  Server,
  Bot,
  FileType: FileType2,
  FileType2,
  Wrench,
};

const iconComponent = computed(() => iconMap[props.icon] || FileText);
</script>
