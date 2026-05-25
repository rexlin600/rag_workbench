<template>
  <div class="nav-section">
    <button
      v-if="!collapsed"
      class="nav-section-toggle"
      type="button"
      @click="$emit('toggle')"
    >
      <span class="nav-section-label">{{ title }}</span>
      <ChevronDown :size="14" :class="['nav-section-arrow', expanded ? 'is-open' : '']" />
    </button>
    <div v-show="collapsed || expanded">
      <slot />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ChevronDown } from "lucide-vue-next";

defineProps<{
  title: string;
  collapsed?: boolean;
  expanded?: boolean;
}>();

defineEmits<{
  toggle: [];
}>();
</script>

<style scoped>
.nav-section-toggle {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 10px;
  border-radius: var(--radius-md);
  background: transparent;
  color: var(--fg-subtle);
  cursor: pointer;
  transition: background 0.12s ease, color 0.12s ease;
}
.nav-section-toggle:hover {
  background: var(--ink-50);
  color: var(--fg-default);
}
.nav-section-toggle .nav-section-label {
  padding: 0;
}
.nav-section-arrow {
  transition: transform 0.15s ease;
}
.nav-section-arrow.is-open {
  transform: rotate(180deg);
}
</style>
