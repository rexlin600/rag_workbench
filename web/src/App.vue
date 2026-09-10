<template>
  <RouterView />
  <Toast />
</template>

<script setup lang="ts">
import { onMounted, onUnmounted } from "vue";
import Toast from "@/components/ui/Toast.vue";
import { RouterView } from "vue-router";
import { watchResizableTables } from "@/composables/useResizableColumns";

let stopWatch: (() => void) | undefined;

onMounted(() => {
  const root = document.getElementById("app");
  if (root) stopWatch = watchResizableTables(root);
});

onUnmounted(() => {
  stopWatch?.();
});
</script>
