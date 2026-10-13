<template>
  <div :class="['app', isCollapsed ? 'collapsed' : '']">
    <aside class="sidebar">
      <div class="sidebar-head">
        <template v-if="!isCollapsed">
          <div class="brand-mark">R</div>
          <div class="brand-text">RAG Workbench</div>
          <div class="brand-version">v2.0</div>
        </template>
        <div v-else class="brand-mark">R</div>
      </div>

      <div class="sidebar-search">
        <div class="sidebar-search-inner" @click="openCommandPalette">
          <Search :size="14" />
          <span>跳转 / 搜索</span>
          <span class="kbd">⌘K</span>
        </div>
      </div>

      <nav class="sidebar-nav">
        <MenuItem :collapsed="isCollapsed" :nested="false" to="/workbench/qna" icon="FileSearch" label="知识问答">知识问答</MenuItem>

        <MenuSection
          v-if="isSystem"
          :collapsed="isCollapsed"
          title="问答配置"
          icon="Settings2"
          :expanded="sectionExpanded['问答配置'] ?? true"
          :active="isQaConfigGroupActive"
          @toggle="toggleSection('问答配置')"
          @expand-sidebar="expandSidebar"
        >
          <MenuItem :collapsed="isCollapsed" to="/qa-config/chat" icon="Settings2" label="问答编排">问答编排</MenuItem>
        </MenuSection>

        <MenuSection
          v-if="isSystem"
          :collapsed="isCollapsed"
          title="问答评估"
          icon="ClipboardList"
          :expanded="sectionExpanded['问答评估'] ?? false"
          :active="isEvaluationGroupActive"
          @toggle="toggleSection('问答评估')"
          @expand-sidebar="expandSidebar"
        >
          <MenuItem :collapsed="isCollapsed" to="/evaluation/eval-sets" icon="ClipboardList" label="评测数据">评测数据</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/evaluation/runs" icon="PlayCircle" label="评测任务">评测任务</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/evaluation/analysis" icon="BarChart2" label="评测分析">评测分析</MenuItem>
        </MenuSection>

        <MenuSection
          v-if="isSystem"
          :collapsed="isCollapsed"
          title="文档加工"
          icon="Layers"
          :expanded="sectionExpanded['文档加工'] ?? false"
          :active="route.path.startsWith('/pipeline')"
          @toggle="toggleSection('文档加工')"
          @expand-sidebar="expandSidebar"
        >
          <MenuItem :collapsed="isCollapsed" to="/pipeline/document-load" icon="Upload" label="文档加载">文档加载</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/pipeline/document-chunk" icon="Scissors" label="文档切块">文档切块</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/pipeline/graph-build" icon="Share2" label="图谱构建">图谱构建</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/pipeline/graph-explore" icon="Network" label="图谱浏览">图谱浏览</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/pipeline/graph-schema" icon="ListTree" label="图谱词表">图谱词表</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/pipeline/document-embed" icon="Box" label="向量嵌入">向量嵌入</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/pipeline/collection-func" icon="Layers" label="集合管理">集合管理</MenuItem>
        </MenuSection>

        <MenuSection
          v-if="isSystem"
          :collapsed="isCollapsed"
          title="AI 配置"
          icon="Sparkles"
          :expanded="sectionExpanded['AI 配置'] ?? false"
          :active="route.path.startsWith('/ai-config')"
          @toggle="toggleSection('AI 配置')"
          @expand-sidebar="expandSidebar"
        >
          <MenuItem :collapsed="isCollapsed" to="/ai-config/llm-configs" icon="Bot" label="大语言模型">大语言模型</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/ai-config/embedding-configs" icon="Cpu" label="嵌入模型">嵌入模型</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/ai-config/vector-databases" icon="Database" label="向量数据库">向量数据库</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/ai-config/rerank-configs" icon="SortAsc" label="重排序模型">重排序模型</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/ai-config/prompt-templates" icon="FileCode" label="提示词模版">提示词模版</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/ai-config/web-search-configs" icon="Globe" label="联网检索">联网检索</MenuItem>
        </MenuSection>
      </nav>

      <div class="sidebar-foot">
        <div class="account-shell">
          <div :class="['account-bar', isCollapsed ? 'is-collapsed' : '']">
            <div v-if="!isCollapsed" class="account-meta">
              <div class="avatar-name">Stateless RAG</div>
              <div class="avatar-role">身份与记忆由调用方管理</div>
            </div>
            <button
              class="sidebar-collapse-toggle"
              type="button"
              :title="isCollapsed ? '展开侧边栏' : '折叠侧边栏'"
              @click.stop="toggleSidebar"
            >
              <ChevronRight v-if="isCollapsed" :size="16" />
              <ChevronLeft v-else :size="16" />
            </button>
          </div>
        </div>
      </div>
    </aside>

    <div class="main">
      <div class="content">
        <router-view v-slot="{ Component }">
          <transition name="fade" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </div>
    </div>

    <!-- Command Palette -->
    <CommandPalette v-model:open="isCommandPaletteOpen" />

  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch } from "vue";
import { useRoute } from "vue-router";
import MenuItem from "./MenuItem.vue";
import MenuSection from "./MenuSection.vue";
import CommandPalette from "./CmdPalette.vue";
import { Search, ChevronLeft, ChevronRight } from "lucide-vue-next";

const route = useRoute();

const SECTION_STORAGE_KEY = "sidebar_sections";
let savedSections: Record<string, boolean> = {}
try {
  savedSections = JSON.parse(sessionStorage.getItem(SECTION_STORAGE_KEY) || '{}')
  if (savedSections['评估'] !== undefined && savedSections['问答评估'] === undefined) {
    savedSections['问答评估'] = savedSections['评估']
  }
  if (savedSections['配置'] !== undefined && savedSections['配置管理'] === undefined) {
    savedSections['配置管理'] = savedSections['配置']
  }
  if (savedSections['配置管理'] !== undefined) {
    if (savedSections['AI 配置'] === undefined) {
      savedSections['AI 配置'] = savedSections['配置管理']
    }
  }
  if (savedSections['问答配置'] === undefined) {
    if (savedSections['智能问答'] !== undefined) {
      savedSections['问答配置'] = savedSections['智能问答']
    } else if (savedSections['问答工作台'] !== undefined) {
      savedSections['问答配置'] = savedSections['问答工作台']
    }
  }
} catch {
  sessionStorage.removeItem(SECTION_STORAGE_KEY)
}
const sectionExpanded = ref<Record<string, boolean>>(savedSections);

const persistSectionState = () => {
  sessionStorage.setItem(SECTION_STORAGE_KEY, JSON.stringify(sectionExpanded.value));
};

const toggleSection = (name: string) => {
  sectionExpanded.value = {
    ...sectionExpanded.value,
    [name]: !(sectionExpanded.value[name] ?? false),
  };
  persistSectionState();
};

const isCollapsed = ref(sessionStorage.getItem("sidebar_collapsed") === "true");
const isCommandPaletteOpen = ref(false);
const isSystem = computed(() => true);
const isEvaluationGroupActive = computed(() => {
  const path = route.path;
  return path.startsWith('/evaluation');
});
const isQaConfigGroupActive = computed(() => {
  const path = route.path;
  return path.startsWith('/qa-config');
});

const toggleSidebar = () => {
  isCollapsed.value = !isCollapsed.value;
  sessionStorage.setItem("sidebar_collapsed", String(isCollapsed.value));
};

const expandSidebar = () => {
  if (!isCollapsed.value) return;
  isCollapsed.value = false;
  sessionStorage.setItem("sidebar_collapsed", "false");
};

const openCommandPalette = () => {
  isCommandPaletteOpen.value = true;
};

const SECTION_BY_PREFIX: [string, string][] = [
  ["/workbench/qna", ""],
  ["/evaluation", "问答评估"],
  ["/pipeline", "文档加工"],
  ["/resource", "文档加工"],
  ["/ai-config", "AI 配置"],
  ["/qa-config", "问答配置"],
];

const currentGroup = computed(() => {
  for (const [prefix, name] of SECTION_BY_PREFIX) {
    if (route.path.startsWith(prefix)) return name;
  }
  return "";
});

const ensureCurrentSectionOpen = () => {
  const name = currentGroup.value;
  if (!name) return;
  if (sectionExpanded.value[name] ?? false) return;
  sectionExpanded.value = { ...sectionExpanded.value, [name]: true };
  persistSectionState();
};

watch(() => route.path, ensureCurrentSectionOpen, { immediate: true });

</script>

<style scoped>
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.15s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>
