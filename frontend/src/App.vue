<template>
  <RouterView />
  <Toast />
</template>

<script setup lang="ts">
import Toast from "@/components/ui/Toast.vue";
import { RouterView } from "vue-router";
</script>
