<template>
  <div class="page-head-bar">
    <div class="page-head-copy">
      <h1 class="page-head-title">{{ title }}</h1>
      <p v-if="subtitle" class="page-head-sub">{{ subtitle }}</p>
    </div>
    <div class="page-head-spacer"></div>
    <div class="page-head-actions">
      <slot name="meta"></slot>
    </div>
  </div>
</template>

<script setup lang="ts">
interface Props {
  title: string;
  subtitle?: string;
}

defineProps<Props>();
</script>

<style scoped>
.page-head-bar {
  display: flex;
  align-items: flex-start;
  gap: 16px;
  padding: 20px 24px 12px;
  background: transparent;
}
.page-head-copy {
  display: flex;
  flex-direction: column;
  justify-content: center;
  min-width: 0;
}
.page-head-title {
  margin: 0;
  font-size: var(--text-xl);
  line-height: var(--leading-snug);
  font-weight: var(--fw-semibold);
  letter-spacing: var(--tracking-tight);
  color: var(--fg-strong);
}
.page-head-sub {
  margin: 4px 0 0;
  font-size: var(--text-base);
  line-height: var(--leading-base);
  color: var(--fg-muted);
}
.page-head-spacer {
  flex: 1;
}
.page-head-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
  padding-top: 2px;
}
</style>
