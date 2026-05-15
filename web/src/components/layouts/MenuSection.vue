<template>
  <div class="nav-section">
    <button
      v-if="!collapsed"
      class="nav-section-toggle"
      type="button"
      @click="toggleExpanded"
    >
      <span class="nav-section-label">{{ title }}</span>
      <ChevronDown :size="14" :class="['nav-section-arrow', isExpanded ? 'is-open' : '']" />
    </button>
    <div v-show="collapsed || isExpanded">
      <slot />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from "vue";
import { ChevronDown } from "lucide-vue-next";

const props = defineProps<{
  title: string;
  collapsed?: boolean;
  defaultExpanded?: boolean;
  active?: boolean;
}>();

const isExpanded = ref(Boolean(props.defaultExpanded || props.active));

watch(
  () => props.active,
  (active) => {
    if (active) isExpanded.value = true;
  }
);

const toggleExpanded = () => {
  isExpanded.value = !isExpanded.value;
};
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
