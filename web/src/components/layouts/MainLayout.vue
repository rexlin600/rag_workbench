<template>
  <div class="min-h-screen bg-gray-50">
    <div class="flex">
      <!-- 侧边栏 -->
      <aside
        :class="[
          'fixed left-0 top-0 h-screen bg-white border-r border-gray-200 transition-all duration-300 z-30',
          isCollapsed ? 'w-16' : 'w-64',
        ]"
      >
        <!-- Logo -->
        <div
          class="h-16 flex items-center justify-center border-b border-gray-200"
        >
          <span
            :class="[
              'font-bold text-blue-600 transition-all',
              isCollapsed ? 'text-sm' : 'text-base',
            ]"
          >
            {{ isCollapsed ? "RAG" : "RAG Workbench" }}
          </span>
        </div>

        <!-- 菜单 -->
        <nav class="flex-1 overflow-y-auto py-4">
          <div class="space-y-1 px-2">
            <!-- 知识问答 -->
            <MenuItem
              to="/function/document-retrieval"
              icon="FileSearch"
              :collapsed="isCollapsed"
            >
              知识问答
            </MenuItem>

            <!-- 文档加工 -->
            <MenuSection
              title="文档加工"
              icon="Wrench"
              :collapsed="isCollapsed"
              :default-expanded="false"
              path-prefix="/function"
              :exclude-paths="['/function/document-retrieval']"
            >
              <MenuItem
                to="/function/document-load"
                icon="Upload"
                :collapsed="isCollapsed"
              >
                文档加载
              </MenuItem>
              <MenuItem
                to="/function/document-chunk"
                icon="Scissors"
                :collapsed="isCollapsed"
              >
                文档切块
              </MenuItem>
              <MenuItem
                to="/function/document-embed"
                icon="Box"
                :collapsed="isCollapsed"
              >
                文档嵌入
              </MenuItem>
              <MenuItem
                to="/function/collection-func"
                icon="Layers"
                :collapsed="isCollapsed"
              >
                集合功能
              </MenuItem>
              <MenuItem
                to="/function/vector-store"
                icon="Database"
                :collapsed="isCollapsed"
              >
                向量存储
              </MenuItem>
              <MenuItem
                to="/function/vector-retrieval"
                icon="Search"
                :collapsed="isCollapsed"
              >
                相似度检索
              </MenuItem>
            </MenuSection>

            <!-- 资源管理 -->
            <MenuSection
              title="资源管理"
              icon="Folder"
              :collapsed="isCollapsed"
              :default-expanded="false"
              path-prefix="/resource"
            >
              <MenuItem
                to="/resource/loaded-documents"
                icon="FileText"
                :collapsed="isCollapsed"
              >
                加载文档管理
              </MenuItem>
              <MenuItem
                to="/resource/chunked-documents"
                icon="Scissors"
                :collapsed="isCollapsed"
              >
                切块文档管理
              </MenuItem>
              <MenuItem
                to="/resource/embedded-documents"
                icon="Box"
                :collapsed="isCollapsed"
              >
                嵌入文档管理
              </MenuItem>
              <MenuItem
                to="/resource/collections"
                icon="Layers"
                :collapsed="isCollapsed"
              >
                集合资源管理
              </MenuItem>
              <MenuItem
                to="/resource/vector-stores"
                icon="Database"
                :collapsed="isCollapsed"
              >
                向量存储管理
              </MenuItem>
            </MenuSection>

            <!-- 配置管理 -->
            <MenuSection
              title="配置管理"
              icon="Settings"
              :collapsed="isCollapsed"
              :default-expanded="false"
              path-prefix="/config"
            >
              <MenuItem
                to="/config/loaders"
                icon="Package"
                :collapsed="isCollapsed"
              >
                加载器管理
              </MenuItem>
              <MenuItem
                to="/config/chunking-strategies"
                icon="LayoutGrid"
                :collapsed="isCollapsed"
              >
                切块策略管理
              </MenuItem>
              <MenuItem
                to="/config/embedding-models"
                icon="Cpu"
                :collapsed="isCollapsed"
              >
                嵌入模型管理
              </MenuItem>
              <MenuItem
                to="/config/rerank-models"
                icon="SortAsc"
                :collapsed="isCollapsed"
              >
                Rerank模型管理
              </MenuItem>
              <MenuItem
                to="/config/vector-databases"
                icon="Server"
                :collapsed="isCollapsed"
              >
                向量数据库管理
              </MenuItem>
              <MenuItem
                to="/config/prompt-templates"
                icon="FileCode"
                :collapsed="isCollapsed"
              >
                提示词模板管理
              </MenuItem>
              <MenuItem
                to="/config/llm-config"
                icon="Bot"
                :collapsed="isCollapsed"
              >
                LLM模型管理
              </MenuItem>
              <MenuItem
                to="/config/qa-defaults"
                icon="Settings2"
                :collapsed="isCollapsed"
              >
                知识问答配置
              </MenuItem>
            </MenuSection>
          </div>
        </nav>

        <!-- 折叠按钮 -->
        <div class="absolute bottom-4 left-0 right-0 flex justify-center">
          <button
            @click="isCollapsed = !isCollapsed"
            class="p-2 rounded-md hover:bg-gray-100 transition-colors"
          >
            <MenuIcon :size="20" />
          </button>
        </div>
      </aside>

      <!-- 主内容区 -->
      <div
        :class="[
          'flex-1 transition-all duration-300',
          isCollapsed ? 'ml-16' : 'ml-64',
        ]"
      >
        <!-- 顶部导航栏 -->
        <header
          class="h-16 bg-white border-b border-gray-200 flex items-center px-6 sticky top-0 z-20"
        >
          <h1 class="text-base font-semibold text-gray-900">
            {{ currentPageTitle }}
          </h1>
        </header>

        <!-- 页面内容 -->
        <main class="p-6 h-[calc(100vh-4rem)] overflow-y-auto">
          <RouterView />
        </main>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Menu as MenuIcon } from "lucide-vue-next";
import { computed, ref } from "vue";
import { useRoute } from "vue-router";
import MenuItem from "./MenuItem.vue";
import MenuSection from "./MenuSection.vue";

const route = useRoute();
const isCollapsed = ref(false);

const currentPageTitle = computed(() => {
  return (route.meta.title as string) || "RAG Workbench";
});
</script>
