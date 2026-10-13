<template>
  <div class="nav-section">
    <button
      :class="['nav-group', collapsed ? 'is-collapsed' : '', expanded ? 'is-open' : '', active && collapsed ? 'is-active' : '']"
      type="button"
      :title="title"
      @click="onClick"
    >
      <span class="nav-icon">
        <component :is="iconComponent" :size="16" />
      </span>
      <span v-if="!collapsed" class="nav-group-label">{{ title }}</span>
      <ChevronRight v-if="!collapsed" :size="14" :class="['nav-group-arrow', expanded ? 'is-open' : '']" />
    </button>
    <div v-show="!collapsed && expanded" class="nav-children">
      <slot />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import {
  ChevronRight,
  ClipboardList,
  Folder,
  Layers,
  Settings2,
  Sparkles,
} from "lucide-vue-next";

const props = defineProps<{
  title: string;
  icon?: string;
  collapsed?: boolean;
  expanded?: boolean;
  active?: boolean;
}>();

const emit = defineEmits<{
  toggle: [];
  expandSidebar: [];
}>();

const iconMap: Record<string, unknown> = {
  ClipboardList,
  Layers,
  Folder,
  Sparkles,
  Settings2,
};

const iconComponent = computed(() => iconMap[props.icon || ""] || Folder);

const onClick = () => {
  if (props.collapsed) {
    emit("expandSidebar");
    if (!props.expanded) emit("toggle");
    return;
  }
  emit("toggle");
};
</script>
