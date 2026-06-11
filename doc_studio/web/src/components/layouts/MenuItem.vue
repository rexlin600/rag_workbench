<template>
  <router-link
    :to="to"
    custom
    v-slot="{ navigate, isActive, isExactActive }"
  >
    <div
      :class="['nav-item', collapsed ? 'is-collapsed' : '', (isActive || isExactActive) ? 'active' : '']"
      @click="navigate"
      role="link"
      :title="collapsed ? labelText : undefined"
    >
      <span class="nav-icon">
        <component :is="iconComponent" :size="15" />
      </span>
      <span v-if="!collapsed" class="nav-label"><slot /></span>
      <span v-if="!collapsed && badge" class="nav-badge">{{ badge }}</span>
    </div>
  </router-link>
</template>

<script setup lang="ts">
import { computed } from "vue";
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
  FileSearch,
  Sparkles,
  Layers,
  SortAsc,
  FileCode,
  Settings2,
  BarChart2,
  ClipboardList,
  ThumbsUp,
  GitBranch,
  BrainCircuit,
} from "lucide-vue-next";

const props = defineProps<{
  to: string;
  icon: string;
  label: string;
  badge?: string;
  collapsed?: boolean;
}>();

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
  FileSearch,
  Sparkles,
  Layers,
  SortAsc,
  FileCode,
  Settings2,
  BarChart2,
  ClipboardList,
  ThumbsUp,
  GitBranch,
  BrainCircuit,
};

const iconComponent = computed(() => iconMap[props.icon] || FileText);
const labelText = computed(() => props.label);
</script>
