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
          <MenuItem :collapsed="isCollapsed" to="/workbench/memory-management" icon="Brain" label="长期记忆">长期记忆</MenuItem>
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
          <MenuItem :collapsed="isCollapsed" to="/workbench/retrieval-quality" icon="BarChart2" label="检索质量">检索质量</MenuItem>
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
          <MenuItem :collapsed="isCollapsed" to="/pipeline/document-load" icon="Upload" label="加载文档">加载文档</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/pipeline/document-chunk" icon="Scissors" label="切分文档">切分文档</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/pipeline/document-embed" icon="Box" label="向量嵌入">向量嵌入</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/pipeline/vector-store" icon="Database" label="写入向量">写入向量</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/pipeline/collection-func" icon="Layers" label="管理集合">管理集合</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/pipeline/similarity-search" icon="Search" label="检索调试">检索调试</MenuItem>
        </MenuSection>

        <MenuSection
          v-if="isSystem"
          :collapsed="isCollapsed"
          title="资源管理"
          icon="Folder"
          :expanded="sectionExpanded['资源管理'] ?? false"
          :active="route.path.startsWith('/resource')"
          @toggle="toggleSection('资源管理')"
          @expand-sidebar="expandSidebar"
        >
          <MenuItem :collapsed="isCollapsed" to="/resource/loaded-documents" icon="FileText" label="加载记录">加载记录</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/resource/chunked-documents" icon="Scissors" label="切块记录">切块记录</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/resource/embedded-documents" icon="Box" label="嵌入记录">嵌入记录</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/resource/vector-stores" icon="Database" label="向量分区">向量分区</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/resource/collections" icon="Layers" label="集合列表">集合列表</MenuItem>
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
            <button
              :class="['account-trigger', isCollapsed ? 'is-collapsed' : '']"
              :title="displayName"
              @click.stop="toggleAccountMenu"
            >
              <div class="avatar">{{ accountInitial }}</div>
              <div v-if="!isCollapsed" class="account-meta">
                <div class="avatar-name">{{ displayName }}</div>
                <div class="avatar-role">{{ isSystem ? "系统账号" : "普通用户" }}</div>
              </div>
            </button>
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
          <div
            v-if="isAccountMenuOpen"
            :class="['account-menu', isCollapsed ? 'is-collapsed' : '']"
            @click.stop
          >
            <button class="account-menu-item" @click="openProfileDrawer">个人资料</button>
            <button class="account-menu-item danger" @click="handleLogout">退出登录</button>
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

    <Transition name="fade">
      <div v-if="isProfileDrawerOpen" class="drawer-mask" @click="closeProfileDrawer">
        <div class="drawer" @click.stop>
          <div class="drawer-head">
            <div class="drawer-badge">
              <UserRound :size="18" />
            </div>
            <div style="flex: 1;">
              <div class="t-section" style="margin: 0;">个人资料</div>
              <div class="t-caption" style="margin-top: 2px;">更新账号昵称或密码</div>
            </div>
            <button class="btn btn-ghost btn-sm" @click="closeProfileDrawer">
              <X :size="16" />
            </button>
          </div>
          <div class="drawer-body">
            <div class="stack-4">
              <label class="stack-3">
                <span class="t-eyebrow">账号</span>
                <input v-model="profileForm.account" class="input" placeholder="请输入账号" />
              </label>
              <label class="stack-3">
                <span class="t-eyebrow">昵称</span>
                <input v-model="profileForm.nickname" class="input" placeholder="请输入昵称" />
              </label>
              <label class="stack-3">
                <span class="t-eyebrow">新密码</span>
                <input v-model="profileForm.password" class="input" type="password" placeholder="留空则不修改" />
              </label>
              <label class="stack-3">
                <span class="t-eyebrow">确认密码</span>
                <input v-model="profileForm.confirmPassword" class="input" type="password" placeholder="再次输入新密码" />
              </label>
              <div v-if="profileError" class="profile-feedback is-error">{{ profileError }}</div>
              <div v-else-if="profileSuccess" class="profile-feedback is-success">{{ profileSuccess }}</div>
            </div>
          </div>
          <div class="drawer-foot">
            <button class="btn btn-ghost" @click="closeProfileDrawer">取消</button>
            <button class="btn btn-primary" :disabled="isSavingProfile" @click="saveProfile">
              {{ isSavingProfile ? "保存中..." : "保存" }}
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onBeforeUnmount } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useUserStore } from "../../stores/user";
import { updateProfile } from "@/services/auth/authApi";
import MenuItem from "./MenuItem.vue";
import MenuSection from "./MenuSection.vue";
import CommandPalette from "./CmdPalette.vue";
import {
  Search, ChevronLeft, ChevronRight, UserRound, X
} from "lucide-vue-next";

const route = useRoute();
const router = useRouter();
const userStore = useUserStore();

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
const isAccountMenuOpen = ref(false);
const isProfileDrawerOpen = ref(false);
const isSavingProfile = ref(false);
const profileError = ref("");
const profileSuccess = ref("");
const profileForm = ref({
  account: "",
  nickname: "",
  password: "",
  confirmPassword: "",
});

const isSystem = computed(() => userStore.currentUser?.role === 'system' || userStore.currentUser?.role === 'admin');
const isEvaluationGroupActive = computed(() => {
  const path = route.path;
  return path.startsWith('/evaluation') || path.startsWith('/workbench/retrieval-quality');
});
const isQaConfigGroupActive = computed(() => {
  const path = route.path;
  return path.startsWith('/qa-config') || path.startsWith('/workbench/memory-management');
});
const displayName = computed(() => userStore.currentUser?.nickname || userStore.currentUser?.username || "root@admin");
const accountInitial = computed(() => displayName.value.charAt(0).toUpperCase());

const toggleSidebar = () => {
  isCollapsed.value = !isCollapsed.value;
  sessionStorage.setItem("sidebar_collapsed", String(isCollapsed.value));
  isAccountMenuOpen.value = false;
};

const expandSidebar = () => {
  if (!isCollapsed.value) return;
  isCollapsed.value = false;
  sessionStorage.setItem("sidebar_collapsed", "false");
};

const handleLogout = async () => {
  isAccountMenuOpen.value = false;
  await userStore.logout();
  router.push("/login");
};

const openCommandPalette = () => {
  isCommandPaletteOpen.value = true;
};

const toggleAccountMenu = () => {
  isAccountMenuOpen.value = !isAccountMenuOpen.value;
};

const openProfileDrawer = () => {
  profileForm.value.account = userStore.currentUser?.username || "";
  profileForm.value.nickname = userStore.currentUser?.nickname || "";
  profileForm.value.password = "";
  profileForm.value.confirmPassword = "";
  profileError.value = "";
  profileSuccess.value = "";
  isAccountMenuOpen.value = false;
  isProfileDrawerOpen.value = true;
};

const closeProfileDrawer = () => {
  isProfileDrawerOpen.value = false;
};

const saveProfile = async () => {
  profileError.value = "";
  profileSuccess.value = "";

  if (!profileForm.value.account.trim()) {
    profileError.value = "账号不能为空";
    return;
  }

  if (profileForm.value.password) {
    if (profileForm.value.password.length < 6) {
      profileError.value = "密码长度至少 6 位";
      return;
    }
    if (profileForm.value.password !== profileForm.value.confirmPassword) {
      profileError.value = "两次输入的密码不一致";
      return;
    }
  }

  try {
    isSavingProfile.value = true;
    const updated = await updateProfile({
      account: profileForm.value.account.trim(),
      nickname: profileForm.value.nickname.trim() || null,
      password: profileForm.value.password || undefined,
    });
    userStore.currentUser = {
      id: updated.id,
      username: updated.account,
      email: updated.email,
      role: updated.role,
      nickname: updated.nickname,
    };
    localStorage.setItem("user_info", JSON.stringify(updated));
    profileSuccess.value = "保存成功";
  } catch (error: any) {
    profileError.value = error?.response?.data?.detail || "保存失败，请稍后重试";
  } finally {
    isSavingProfile.value = false;
  }
};

const closeFloatingPanels = () => {
  isAccountMenuOpen.value = false;
};

const handleGlobalClick = () => {
  closeFloatingPanels();
};

const SECTION_BY_PREFIX: [string, string][] = [
  ["/workbench/qna", ""],
  ["/workbench/retrieval-quality", "问答评估"],
  ["/workbench/memory-management", "问答配置"],
  ["/evaluation", "问答评估"],
  ["/pipeline", "文档加工"],
  ["/resource", "资源管理"],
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

onMounted(() => {
  window.addEventListener("click", handleGlobalClick);
});

onBeforeUnmount(() => {
  window.removeEventListener("click", handleGlobalClick);
});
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
