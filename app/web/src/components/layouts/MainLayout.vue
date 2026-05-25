<template>
  <div :class="['app', isCollapsed ? 'collapsed' : '']">
    <aside class="sidebar">
      <div class="sidebar-head">
        <button
          class="sidebar-head-toggle"
          :title="isCollapsed ? '展开侧边栏' : '折叠侧边栏'"
          @click="toggleSidebar"
        >
          <Menu :size="14" />
        </button>
        <template v-if="!isCollapsed">
          <div class="brand-mark">R</div>
          <div class="brand-text">RAG Workbench</div>
          <div class="brand-version">v2.0</div>
        </template>
      </div>

      <div class="sidebar-search">
        <div class="sidebar-search-inner" @click="openCommandPalette">
          <Search :size="14" />
          <span>跳转 / 搜索</span>
          <span class="kbd">⌘K</span>
        </div>
      </div>

      <nav class="sidebar-nav">
        <div class="nav-section">
          <div v-if="!isCollapsed" class="nav-section-label">工作台</div>
          <MenuItem v-if="isSystem" :collapsed="isCollapsed" to="/chat/rag-flow" icon="GitBranch" label="流程编排">流程编排</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/chat/document-retrieval" icon="FileSearch" label="知识问答">知识问答</MenuItem>
        </div>

        <MenuSection
          v-if="isSystem"
          :collapsed="isCollapsed"
          title="评估与分析"
          :expanded="sectionExpanded['评估与分析'] ?? false"
          @toggle="toggleSection('评估与分析')"
        >
          <MenuItem :collapsed="isCollapsed" to="/evaluation/eval-history" icon="BarChart2" label="评估历史">评估历史</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/evaluation/eval-sets" icon="ClipboardList" label="评估数据集">评估数据集</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/chat/feedback-stats" icon="ThumbsUp" label="用户反馈">用户反馈</MenuItem>
        </MenuSection>

        <MenuSection
          v-if="isSystem"
          :collapsed="isCollapsed"
          title="文档加工"
          :expanded="sectionExpanded['文档加工'] ?? false"
          @toggle="toggleSection('文档加工')"
        >
          <MenuItem :collapsed="isCollapsed" to="/pipeline/document-load" icon="Upload" label="文档加载">文档加载</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/pipeline/document-chunk" icon="Scissors" label="文档切块">文档切块</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/pipeline/document-embed" icon="Box" label="文档嵌入">文档嵌入</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/pipeline/collection-func" icon="Layers" label="集合功能">集合功能</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/pipeline/vector-store" icon="Database" label="向量存储">向量存储</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/pipeline/vector-retrieval" icon="Search" label="相似度检索">相似度检索</MenuItem>
        </MenuSection>

        <MenuSection
          v-if="isSystem"
          :collapsed="isCollapsed"
          title="资源管理"
          :expanded="sectionExpanded['资源管理'] ?? false"
          @toggle="toggleSection('资源管理')"
        >
          <MenuItem :collapsed="isCollapsed" to="/resource/loaded-documents" icon="FileText" label="加载文档">加载文档</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/resource/chunked-documents" icon="Scissors" label="切块文档">切块文档</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/resource/embedded-documents" icon="Box" label="嵌入文档">嵌入文档</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/resource/collections" icon="Layers" label="集合资源">集合资源</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/resource/vector-stores" icon="Database" label="向量存储">向量存储</MenuItem>
        </MenuSection>

        <MenuSection
          v-if="isSystem"
          :collapsed="isCollapsed"
          title="配置管理"
          :expanded="sectionExpanded['配置管理'] ?? false"
          @toggle="toggleSection('配置管理')"
        >
          <MenuItem :collapsed="isCollapsed" to="/configuration/loaders" icon="Package" label="加载器">加载器</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/configuration/chunking-strategies" icon="LayoutGrid" label="切块策略">切块策略</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/configuration/embedding-models" icon="Cpu" label="嵌入模型">嵌入模型</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/configuration/rerank-models" icon="SortAsc" label="Rerank 模型">Rerank 模型</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/configuration/vector-databases" icon="Server" label="向量数据库">向量数据库</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/configuration/prompt-templates" icon="FileCode" label="提示词模板">提示词模板</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/configuration/llm-config" icon="Bot" label="LLM 模型">LLM 模型</MenuItem>
          <MenuItem :collapsed="isCollapsed" to="/configuration/qa-defaults" icon="Settings2" label="问答默认配置">问答默认配置</MenuItem>
        </MenuSection>
      </nav>

      <div class="sidebar-foot">
        <div class="account-shell">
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
      <div class="topbar">
        <div class="crumbs">
          <span class="crumb">{{ currentGroup }}</span>
          <span class="sep"><ChevronRight :size="12" /></span>
          <span class="crumb is-leaf">{{ currentTitle }}</span>
        </div>
      </div>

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
import { ref, computed, onMounted, onBeforeUnmount } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useUserStore } from "../../stores/user";
import { updateProfile } from "@/services/auth/authApi";
import MenuItem from "./MenuItem.vue";
import MenuSection from "./MenuSection.vue";
import CommandPalette from "./CmdPalette.vue"; // cache-buster-v3
import {
  Search, ChevronRight, Menu, UserRound, X, ClipboardList, ThumbsUp
} from "lucide-vue-next";

const route = useRoute();
const router = useRouter();
const userStore = useUserStore();

const SECTION_STORAGE_KEY = "sidebar_sections";
let savedSections: Record<string, boolean> = {}
try {
  savedSections = JSON.parse(sessionStorage.getItem(SECTION_STORAGE_KEY) || '{}')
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
const displayName = computed(() => userStore.currentUser?.nickname || userStore.currentUser?.username || "root@admin");
const accountInitial = computed(() => displayName.value.charAt(0).toUpperCase());

const toggleSidebar = () => {
  isCollapsed.value = !isCollapsed.value;
  sessionStorage.setItem("sidebar_collapsed", String(isCollapsed.value));
  isAccountMenuOpen.value = false;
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

// 简单的面包屑逻辑
const currentGroup = computed(() => {
  if (route.path.startsWith("/resource")) return "资源管理";
  if (route.path.startsWith("/configuration")) return "配置管理";
  if (route.path.startsWith("/evaluation")) return "评估与分析";
  if (route.path.startsWith("/pipeline")) return "文档加工";
  if (route.path.startsWith("/chat")) return "工作台";
  return "工作台";
});

const currentTitle = computed(() => {
  return route.meta.title || "RAG Workbench";
});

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
