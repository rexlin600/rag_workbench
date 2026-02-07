<template>
  <div class="min-h-screen bg-gray-50">
    <div class="flex">
      <!-- 侧边栏 -->
      <aside
        :class="[
          'fixed left-0 top-0 h-screen bg-white border-r border-gray-200 transition-all duration-300 z-30 flex flex-col',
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
          <div v-if="isSidebarLoading" class="space-y-2 px-3">
            <div v-for="i in 8" :key="i" class="nav-skeleton">
              <div class="nav-skeleton-icon"></div>
              <div v-if="!isCollapsed" class="nav-skeleton-line"></div>
            </div>
          </div>
          <div v-else class="space-y-1 px-2">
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
              v-if="isSystem"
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
              v-if="isSystem"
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
              v-if="isSystem"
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
        <div class="mt-auto py-4 flex justify-center">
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
          <div class="ml-auto flex items-center gap-4 text-sm text-gray-600">
            <template v-if="currentUser">
              <div class="relative" ref="userMenuRef">
                <button
                  @click="toggleUserMenu"
                  class="flex items-center gap-3 rounded-full bg-gray-50/70 px-3 py-1.5 hover:bg-gray-100 transition-colors"
                  aria-haspopup="menu"
                  :aria-expanded="isUserMenuOpen"
                >
                  <div
                    class="w-7 h-7 rounded-full flex items-center justify-center text-[11px] font-semibold text-white"
                    :style="{ backgroundColor: avatarColor }"
                    aria-hidden="true"
                  >
                    {{ avatarLabel }}
                  </div>
                  <div class="hidden sm:flex flex-col leading-tight items-start">
                    <span class="text-xs font-medium text-gray-900 tracking-wide">
                      {{ displayName }}
                    </span>
                    <span class="text-[11px] text-gray-500 mt-0.5">
                      {{ roleLabel }}
                    </span>
                  </div>
                </button>
                <div
                  v-if="isUserMenuOpen"
                  class="absolute right-0 mt-2 w-44 rounded-lg border border-gray-200 bg-white shadow-lg z-30 overflow-hidden"
                  role="menu"
                >
                  <button
                    class="w-full text-left px-3 py-2.5 text-sm text-gray-700 hover:bg-gray-50 flex items-center gap-2"
                    @click="openSettings"
                    role="menuitem"
                  >
                    <Settings :size="16" />
                    设置
                  </button>
                  <div class="h-px bg-gray-100"></div>
                  <button
                    class="w-full text-left px-3 py-2.5 text-sm text-gray-700 hover:bg-gray-50 flex items-center gap-2"
                    @click="handleLogout"
                    role="menuitem"
                  >
                    <LogOut :size="16" />
                    注销
                  </button>
                </div>
              </div>
            </template>
            <template v-else>
              <button
                @click="router.push('/login')"
                class="px-3 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50 transition-colors"
              >
                登录
              </button>
              <button
                @click="router.push('/register')"
                class="px-3 py-1.5 rounded-md bg-gray-900 text-white hover:bg-gray-800 transition-colors"
              >
                注册
              </button>
            </template>
          </div>
        </header>

        <!-- 页面内容 -->
        <main class="p-6 h-[calc(100vh-4rem)] overflow-y-auto">
          <RouterView />
        </main>
      </div>
    </div>
  </div>

  <div
    v-if="isSettingsOpen"
    class="fixed inset-0 z-40 flex items-center justify-center bg-black/40 px-4"
    @click.self="closeSettings"
  >
    <div class="w-full max-w-lg rounded-xl bg-white shadow-xl">
      <div class="flex items-center justify-between border-b border-gray-100 px-6 py-4">
        <div>
          <p class="text-sm text-gray-500">账户设置</p>
          <h3 class="text-base font-semibold text-gray-900">用户信息</h3>
        </div>
        <button
          class="rounded-full px-2 py-1 text-sm text-gray-500 hover:bg-gray-50"
          @click="closeSettings"
        >
          关闭
        </button>
      </div>
      <div class="px-6 py-5 space-y-4">
        <div class="flex items-center gap-3 rounded-lg bg-gray-50 px-3 py-2">
          <div
            class="w-9 h-9 rounded-full flex items-center justify-center text-xs font-semibold text-white"
            :style="{ backgroundColor: avatarColor }"
          >
            {{ avatarLabel }}
          </div>
          <div class="flex flex-col">
            <span class="text-sm font-medium text-gray-900">
              {{ displayName || '未命名用户' }}
            </span>
            <span class="text-xs text-gray-500">
              {{ currentUser?.email || '未绑定邮箱' }}
            </span>
          </div>
        </div>

        <div>
          <label class="text-xs font-medium text-gray-600">账号</label>
          <input
            v-model="settingsForm.account"
            class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-gray-900/10"
            placeholder="请输入账号"
          />
        </div>
        <div>
          <label class="text-xs font-medium text-gray-600">昵称</label>
          <input
            v-model="settingsForm.nickname"
            class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-gray-900/10"
            placeholder="请输入昵称"
          />
        </div>
        <div>
          <label class="text-xs font-medium text-gray-600">新密码</label>
          <input
            v-model="settingsForm.password"
            type="password"
            class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-gray-900/10"
            placeholder="留空则不修改"
          />
        </div>
        <div>
          <label class="text-xs font-medium text-gray-600">确认密码</label>
          <input
            v-model="settingsForm.confirmPassword"
            type="password"
            class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-gray-900/10"
            placeholder="再次输入新密码"
          />
        </div>

        <p v-if="settingsError" class="text-sm text-red-600">
          {{ settingsError }}
        </p>
        <p v-if="settingsSuccess" class="text-sm text-emerald-600">
          {{ settingsSuccess }}
        </p>
      </div>
      <div class="flex items-center justify-end gap-2 border-t border-gray-100 px-6 py-4">
        <button
          class="rounded-lg px-4 py-2 text-sm text-gray-600 hover:bg-gray-50"
          @click="closeSettings"
        >
          取消
        </button>
        <button
          class="rounded-lg bg-gray-900 px-4 py-2 text-sm text-white hover:bg-gray-800 disabled:opacity-60"
          :disabled="isSavingSettings"
          @click="saveSettings"
        >
          保存
        </button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { LogOut, Menu as MenuIcon, Settings } from "lucide-vue-next";
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import MenuItem from "./MenuItem.vue";
import MenuSection from "./MenuSection.vue";
import { logout, updateProfile } from "@/services/authApi";

const route = useRoute();
const router = useRouter();
const isCollapsed = ref(false);
const isSidebarLoading = ref(true);
let sidebarLoadingTimer: ReturnType<typeof setTimeout> | null = null;
const isUserMenuOpen = ref(false);
const userMenuRef = ref<HTMLElement | null>(null);
const isSettingsOpen = ref(false);
const isSavingSettings = ref(false);
const settingsError = ref("");
const settingsSuccess = ref("");
const settingsForm = ref({
  account: "",
  nickname: "",
  password: "",
  confirmPassword: "",
});

const currentPageTitle = computed(() => {
  return (route.meta.title as string) || "RAG Workbench";
});

const currentUser = ref<any | null>(null);

const loadCurrentUser = () => {
  const raw = localStorage.getItem("user_info");
  if (!raw) {
    currentUser.value = null;
    return;
  }
  try {
    currentUser.value = JSON.parse(raw);
  } catch {
    currentUser.value = null;
  }
};

loadCurrentUser();

const avatarPalette = [
  "#2563EB",
  "#0EA5E9",
  "#14B8A6",
  "#10B981",
  "#84CC16",
  "#F59E0B",
  "#F97316",
  "#EF4444",
  "#EC4899",
  "#A855F7",
];

const getAvatarSeed = (user: any) => user?.email || "";

const hashString = (value: string) => {
  let hash = 0;
  for (let i = 0; i < value.length; i += 1) {
    hash = (hash << 5) - hash + value.charCodeAt(i);
    hash |= 0;
  }
  return Math.abs(hash);
};

const getAvatarLabel = (user: any) => {
  const raw = user?.nickname || user?.account || user?.email || "";
  if (!raw) return "U";
  const trimmed = String(raw).trim();
  const letter = trimmed[0] || "U";
  return letter.toUpperCase();
};

const avatarColor = computed(() => {
  const seed = getAvatarSeed(currentUser.value);
  if (!seed) return avatarPalette[0];
  const idx = hashString(seed) % avatarPalette.length;
  return avatarPalette[idx];
});

const avatarLabel = computed(() => getAvatarLabel(currentUser.value));
const displayName = computed(() => {
  const user = currentUser.value;
  return user?.nickname || user?.account || user?.email || "";
});
const roleLabel = computed(() =>
  currentUser.value?.role === "system" ? "系统账号" : "普通账号"
);

const isSystem = computed(() => currentUser.value?.role === "system");

const handleLogout = async () => {
  try {
    await logout();
  } catch {
    // ignore
  } finally {
    localStorage.removeItem("access_token");
    localStorage.removeItem("user_info");
    currentUser.value = null;
    router.push("/login");
  }
};

const toggleUserMenu = () => {
  isUserMenuOpen.value = !isUserMenuOpen.value;
};

const closeUserMenu = () => {
  isUserMenuOpen.value = false;
};

const handleClickOutside = (event: MouseEvent) => {
  const target = event.target as Node;
  if (!userMenuRef.value || userMenuRef.value.contains(target)) return;
  closeUserMenu();
};

const openSettings = () => {
  if (!currentUser.value) return;
  settingsForm.value.account = currentUser.value.account || "";
  settingsForm.value.nickname = currentUser.value.nickname || "";
  settingsForm.value.password = "";
  settingsForm.value.confirmPassword = "";
  settingsError.value = "";
  settingsSuccess.value = "";
  isSettingsOpen.value = true;
  closeUserMenu();
};

const closeSettings = () => {
  isSettingsOpen.value = false;
};

const saveSettings = async () => {
  if (!currentUser.value) return;
  settingsError.value = "";
  settingsSuccess.value = "";

  if (!settingsForm.value.account.trim()) {
    settingsError.value = "账号不能为空";
    return;
  }

  if (settingsForm.value.password) {
    if (settingsForm.value.password.length < 6) {
      settingsError.value = "密码长度至少 6 位";
      return;
    }
    if (settingsForm.value.password !== settingsForm.value.confirmPassword) {
      settingsError.value = "两次输入的密码不一致";
      return;
    }
  }

  try {
    isSavingSettings.value = true;
    const updated = await updateProfile({
      account: settingsForm.value.account.trim(),
      nickname: settingsForm.value.nickname.trim() || null,
      password: settingsForm.value.password || undefined,
    });
    localStorage.setItem("user_info", JSON.stringify(updated));
    currentUser.value = updated;
    settingsSuccess.value = "保存成功";
  } catch (error: any) {
    settingsError.value = error?.response?.data?.detail || "保存失败，请稍后重试";
  } finally {
    isSavingSettings.value = false;
  }
};

onMounted(() => {
  sidebarLoadingTimer = setTimeout(() => {
    isSidebarLoading.value = false;
  }, 320);
  document.addEventListener("click", handleClickOutside);
});

onBeforeUnmount(() => {
  if (sidebarLoadingTimer) clearTimeout(sidebarLoadingTimer);
  document.removeEventListener("click", handleClickOutside);
});
</script>

<style scoped>
.nav-skeleton {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  border-radius: 10px;
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.9), rgba(248, 250, 252, 0.9));
  border: 1px solid rgba(229, 231, 235, 0.8);
  position: relative;
  overflow: hidden;
}

.nav-skeleton::after {
  content: "";
  position: absolute;
  top: 0;
  left: -100%;
  width: 140%;
  height: 100%;
  background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.8), transparent);
  animation: navShimmer 1.4s infinite;
}

.nav-skeleton-icon {
  width: 18px;
  height: 18px;
  border-radius: 6px;
  background: linear-gradient(90deg, #e5e7eb, #f1f5f9);
}

.nav-skeleton-line {
  height: 8px;
  flex: 1;
  border-radius: 999px;
  background: linear-gradient(90deg, #e5e7eb, #f1f5f9);
}

@keyframes navShimmer {
  0% {
    transform: translateX(-100%);
  }
  100% {
    transform: translateX(100%);
  }
}
</style>
