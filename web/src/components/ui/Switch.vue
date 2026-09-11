<template>
  <button
    type="button"
    role="switch"
    :aria-checked="modelValue"
    :disabled="disabled"
    class="ui-switch"
    :class="{ 'is-on': modelValue, 'is-disabled': disabled }"
    @click="toggle"
  >
    <span class="ui-switch-thumb" />
  </button>
</template>

<script setup lang="ts">
interface Props {
  modelValue: boolean
  disabled?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  disabled: false,
})

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
}>()

const toggle = () => {
  if (props.disabled) return
  emit('update:modelValue', !props.modelValue)
}
</script>

<style scoped>
.ui-switch {
  position: relative;
  display: inline-flex;
  align-items: center;
  width: var(--switch-w);
  height: var(--switch-h);
  padding: 0;
  border: 0;
  border-radius: 999px;
  background: var(--ink-200);
  cursor: pointer;
  flex-shrink: 0;
  transition: background var(--dur-fast) var(--ease-out);
}
.ui-switch.is-on { background: var(--ink-950); }
.ui-switch.is-disabled { opacity: 0.45; cursor: not-allowed; }
.ui-switch:focus-visible {
  outline: none;
  box-shadow: var(--ring-focus-soft);
}
.ui-switch-thumb {
  display: block;
  width: var(--switch-thumb);
  height: var(--switch-thumb);
  border-radius: 999px;
  background: #fff;
  box-shadow: var(--shadow-xs);
  transform: translateX(2px);
  transition: transform var(--dur-fast) var(--ease-out);
}
.ui-switch.is-on .ui-switch-thumb {
  transform: translateX(18px);
}
</style>
