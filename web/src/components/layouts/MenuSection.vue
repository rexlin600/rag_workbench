<template>
  <div>
    <!-- 一级目录标题（可点击展开/收起） -->
    <button
      v-if="!collapsed"
      @click="isExpanded = !isExpanded"
      :class="[
        'w-full flex items-center gap-3 px-3 py-2 rounded-md text-sm font-medium transition-colors',
        'text-gray-700 hover:bg-gray-100 hover:text-gray-900',
      ]"
    >
      <component :is="iconComponent" :size="20" />
      <span class="flex-1 text-left">{{ title }}</span>
      <component
        :is="isExpanded ? ChevronDown : ChevronRight"
        :size="16"
        class="text-gray-400 transition-transform"
      />
    </button>
    <!-- 侧边栏收起状态下只显示图标 -->
    <div v-else class="px-3 py-2 flex justify-center">
      <component :is="iconComponent" :size="20" class="text-gray-600" />
    </div>
    <!-- 子菜单（展开时显示，且侧边栏未收起） -->
    <Transition name="menu">
      <div v-show="isExpanded && !collapsed" class="mt-1 space-y-1 pl-6">
        <slot />
      </div>
    </Transition>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted } from "vue";
import { useRoute } from "vue-router";
import {
  Wrench,
  Folder,
  Settings,
  ChevronDown,
  ChevronRight,
} from "lucide-vue-next";

const props = defineProps<{
  title: string;
  icon: string;
  collapsed: boolean;
  defaultExpanded?: boolean;
  pathPrefix?: string; // 用于匹配路由路径的前缀，如 '/function'
  excludePaths?: string[]; // 排除的路径，即使匹配 pathPrefix 也不展开
}>();

const route = useRoute();
const isExpanded = ref(props.defaultExpanded ?? false);

// 检查当前路由是否属于此目录
const checkRouteMatch = () => {
  if (props.pathPrefix && route.path.startsWith(props.pathPrefix)) {
    // 检查是否在排除列表中
    if (props.excludePaths && props.excludePaths.some(path => route.path.startsWith(path))) {
      isExpanded.value = false;
    } else {
      isExpanded.value = true;
    }
  }
};

// 初始化和路由变化时检查
onMounted(() => {
  checkRouteMatch();
});

watch(
  () => route.path,
  () => {
    checkRouteMatch();
  }
);

const iconMap: Record<string, unknown> = {
  Wrench,
  Folder,
  Settings,
};

const iconComponent = computed(() => iconMap[props.icon] || Folder);
</script>

<style scoped>
.menu-enter-active {
  transition: opacity 180ms ease, transform 180ms ease;
}

.menu-leave-active {
  transition: opacity 140ms ease, transform 140ms ease;
}

.menu-enter-from,
.menu-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}
</style>
