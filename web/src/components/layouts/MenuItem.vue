<template>
  <router-link
    :to="to"
    custom
    v-slot="{ navigate, isActive, isExactActive }"
  >
    <div
      :class="['nav-item', collapsed ? 'is-collapsed' : '', nested ? 'is-nested' : '', (isActive || isExactActive || isNestedActive) ? 'active' : '']"
      @click="navigate"
      role="link"
      :title="collapsed ? labelText : undefined"
    >
      <span v-if="!collapsed && !nested" class="nav-icon">
        <component :is="iconComponent" :size="16" />
      </span>
      <span v-if="collapsed" class="nav-icon">
        <component :is="iconComponent" :size="16" />
      </span>
      <span v-if="!collapsed" class="nav-label"><slot /></span>
      <span v-if="!collapsed && badge" class="nav-badge">{{ badge }}</span>
    </div>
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
  Brain,
  Globe,
  PlayCircle,
  Share2,
  ListTree,
  Network,
} from "lucide-vue-next";

const props = withDefaults(defineProps<{
  to: string;
  icon: string;
  label: string;
  badge?: string;
  collapsed?: boolean;
  nested?: boolean;
}>(), {
  nested: true,
});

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
  Brain,
  Globe,
  PlayCircle,
  Share2,
  ListTree,
  Network,
};

const route = useRoute();
const iconComponent = computed(() => iconMap[props.icon] || FileText);
const labelText = computed(() => props.label);
const isNestedActive = computed(() => {
  const base = props.to.endsWith("/") ? props.to.slice(0, -1) : props.to;
  return route.path === base || route.path.startsWith(`${base}/`);
});
</script>
