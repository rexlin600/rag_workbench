<template>
  <div class="flex flex-col h-full">
    <PageHead title="知识问答默认配置" subtitle="新建对话时的默认参数。每次对话仍可单独调整" />

    <div class="flex-1 overflow-y-auto p-6">
    <div class="bg-white rounded-xl shadow-sm ring-1 ring-gray-200/70">
      <!-- Tab 导航 -->
      <div class="border-b border-gray-200/80 px-4">
        <nav class="flex flex-wrap gap-2 py-3" aria-label="Tabs">
          <button
            v-for="tab in tabs"
            :key="tab.key"
            @click="activeTab = tab.key"
            :class="[
              'px-4 py-2 text-[15px] font-semibold rounded-full transition-colors',
              activeTab === tab.key
                ? 'bg-blue-600 text-white shadow-sm'
                : 'text-gray-600 hover:text-gray-900 hover:bg-gray-100'
            ]"
          >
            {{ tab.label }}
          </button>
        </nav>
      </div>

      <!-- Tab 内容 -->
      <div class="p-6">
        <!-- 头部 -->
        <div class="flex flex-col gap-4 md:flex-row md:items-center md:justify-between mb-6">
          <div>
            <p class="text-[15px] leading-6 text-gray-600">
              {{ activeTabDescription }}
            </p>
          </div>
          <div class="flex gap-2">
            <button
              @click="confirmRefresh"
              :disabled="loading || initialLoading"
              class="inline-flex items-center justify-center rounded-md border border-gray-300 bg-white px-4 py-2 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed h-9"
            >
              刷新
            </button>
            <button
              @click="handleSave"
              :disabled="loading || !hasChanges || anyLlmParseError"
              :title="anyLlmParseError ? '存在参数 JSON 格式错误，请先修正' : ''"
              class="inline-flex items-center justify-center rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed h-9"
            >
              {{ loading ? '保存中...' : '保存配置' }}
            </button>
          </div>
        </div>

        <!-- 错误提示 -->
        <div v-if="error" class="p-3 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">
          {{ error }}
        </div>

        <!-- 加载状态 -->
        <div v-if="initialLoading" class="flex items-center justify-center py-12">
          <div class="text-gray-500">加载中...</div>
        </div>

        <!-- 配置内容 -->
        <div v-else class="space-y-6">
          <!-- 记忆配置 -->
          <section v-show="activeTab === 'memory'" class="rounded-xl border border-gray-200 bg-white p-6 shadow-sm">
            <div class="flex items-center justify-between mb-4">
              <div>
                <h3 class="text-lg font-bold text-indigo-600 flex items-center gap-2">
                  <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 6v6l4 2M4 6h2m12 0h2M5 10h14M5 14h14M5 18h14" />
                  </svg>
                  记忆配置
                </h3>
                <p class="mt-1 text-sm leading-6 text-gray-500">控制历史消息加载、代词消解检测、噪声过滤、去重与相关性筛选策略</p>
              </div>
            </div>

            <!-- 启用开关 -->
            <div class="flex items-center gap-3">
              <label class="inline-flex items-center gap-2 cursor-pointer">
                <div class="relative">
                  <input v-model="config.memory_config.enabled" type="checkbox" class="sr-only peer">
                  <div class="w-11 h-6 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-indigo-300 rounded-full peer peer-checked:bg-indigo-500"></div>
                  <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-white"></div>
                </div>
                <span class="text-sm font-medium text-gray-700">启用记忆</span>
              </label>
              <span class="text-sm text-gray-500">关闭后不注入任何会话记忆，后续所有选项不生效</span>
            </div>

            <!-- 代词消解检测开关 -->
            <div class="flex items-center gap-3 mt-3" :class="{ 'opacity-40 pointer-events-none': !config.memory_config.enabled }">
              <label class="inline-flex items-center gap-2 cursor-pointer">
                <div class="relative">
                  <input v-model="config.memory_config.coreference_detection_enabled" type="checkbox" class="sr-only peer">
                  <div class="w-11 h-6 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-indigo-300 rounded-full peer peer-checked:bg-indigo-500"></div>
                  <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-white"></div>
                </div>
                <span class="text-sm font-medium text-gray-700">代词消解检测</span>
              </label>
              <span class="text-sm text-gray-500">开启后仅当问题含代词（它/这/他等）或续接词时才注入历史，避免无关历史污染重写</span>
            </div>

            <div class="flex flex-col gap-6 xl:flex-row" :class="{ 'opacity-40 pointer-events-none': !config.memory_config.enabled }">
              <div class="min-w-0 space-y-4 xl:w-[65%] pl-8">

                <!-- 扫描上限 -->
                <div class="flex flex-nowrap items-center gap-3 overflow-x-auto">
                  <label class="text-sm font-medium text-gray-700 shrink-0">检索范围上限</label>
                  <input
                    v-model.number="config.memory_config.scan_limit_turns"
                    type="number"
                    min="1"
                    max="10"
                    class="w-20 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 text-sm"
                  >
                  <span class="text-sm text-gray-500">轮（1轮=1组Q+A；从当前 session 最近 {{ config.memory_config.scan_limit_turns ?? 3 }} 轮历史中筛选，最多 10 轮）</span>
                </div>

                <!-- 相关性阈值 -->
                <div class="flex flex-nowrap items-center gap-3 overflow-x-auto">
                  <label class="text-sm font-semibold text-indigo-600 shrink-0">相关性阈值</label>
                  <input
                    v-model.number="config.memory_config.relevance_min_score"
                    type="range"
                    min="0.0"
                    max="1.0"
                    step="0.05"
                    class="range-indigo !w-[10.5rem] shrink-0 h-2 rounded-lg appearance-none cursor-pointer"
                    :style="getRangeStyle(config.memory_config.relevance_min_score, 0, 1, '#6366f1')"
                  >
                  <span class="text-sm font-semibold font-mono text-indigo-600 w-10">{{ config.memory_config.relevance_min_score?.toFixed(2) }}</span>
                  <span class="text-sm leading-6 text-gray-500">低于此值的历史轮次不参与答案注入（embedding 余弦相似度，推荐 0.45–0.60）</span>
                </div>

                <!-- 重写上下文相关性阈值 -->
                <div class="flex flex-nowrap items-center gap-3 overflow-x-auto">
                  <label class="text-sm font-semibold text-purple-600 shrink-0">重写上下文阈值</label>
                  <input
                    v-model.number="config.memory_config.rewrite_context_min_score"
                    type="range"
                    min="0.0"
                    max="0.8"
                    step="0.05"
                    class="range-indigo !w-[10.5rem] shrink-0 h-2 rounded-lg appearance-none cursor-pointer"
                    :style="getRangeStyle(config.memory_config.rewrite_context_min_score, 0, 0.8, '#9333ea')"
                  >
                  <span class="text-sm font-semibold font-mono text-purple-600 w-10">{{ (config.memory_config.rewrite_context_min_score ?? 0.3).toFixed(2) }}</span>
                  <span class="text-sm leading-6 text-gray-500">最近历史与当前问题相似度低于此值时不注入重写上下文（推荐 0.25–0.45）</span>
                </div>

                <!-- 去重阈值 -->
                <div class="flex flex-nowrap items-center gap-3 overflow-x-auto">
                  <label class="text-sm font-semibold text-indigo-600 shrink-0">相似去重阈值</label>
                  <input
                    v-model.number="config.memory_config.dedup_threshold"
                    type="range"
                    min="0.5"
                    max="1.0"
                    step="0.05"
                    class="range-indigo !w-[10.5rem] shrink-0 h-2 rounded-lg appearance-none cursor-pointer"
                    :style="getRangeStyle(config.memory_config.dedup_threshold, 0.5, 1.0, '#6366f1')"
                  >
                  <span class="text-sm font-semibold font-mono text-indigo-600 w-10">{{ config.memory_config.dedup_threshold?.toFixed(2) }}</span>
                  <span class="text-sm leading-6 text-gray-500">相似度高于此值时只保留最新一条（推荐 0.85–0.95）</span>
                </div>

                <!-- Top-N 注入 -->
                <div class="flex flex-nowrap items-center gap-3 overflow-x-auto">
                  <label class="text-sm font-medium text-gray-700 shrink-0">注入历史 Top-N</label>
                  <input
                    v-model.number="config.memory_config.related_top_n"
                    type="number"
                    min="1"
                    :max="config.memory_config.scan_limit_turns"
                    class="w-20 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 text-sm"
                    :class="{ 'border-red-500': config.memory_config.related_top_n > config.memory_config.scan_limit_turns }"
                  >
                  <span class="text-sm text-gray-500">轮（1轮=1组Q+A；经相关性过滤和去重后，取最相关的前 N 轮注入，不得超过检索上限 {{ config.memory_config.scan_limit_turns ?? 3 }}）</span>
                </div>

                <div class="rounded-lg border border-indigo-200 bg-indigo-50 p-4 text-sm text-indigo-800">
                  <p class="mb-2 text-sm font-semibold">配置说明</p>
                  <div class="grid gap-x-4 gap-y-2 text-sm leading-6 text-indigo-700 md:grid-cols-2">
                    <p>• <strong>检索范围上限</strong>：候选池大小，从 session 最近 N 轮历史中筛选</p>
                    <p>• <strong>注入 Top-N</strong>：最终注入 LLM 的对话轮数上限</p>
                    <p>• <strong>相关性阈值</strong>：仅保留与当前问题语义相关的历史（答案注入）</p>
                    <p>• <strong>相似去重</strong>：相似内容只保留较新的一条</p>
                    <p>• <strong>代词消解检测</strong>：问题无指代词时跳过历史注入，防止独立问题被污染</p>
                    <p>• <strong>重写上下文阈值</strong>：最近历史不相关时跳过重写上下文注入</p>
                  </div>
                </div>
              </div>

              <div class="shrink-0 xl:w-[35%]">
                <div class="sticky top-6 rounded-xl border border-gray-200 bg-gradient-to-b from-gray-50 to-white p-4">
                  <h4 class="mb-3 text-[15px] font-bold text-gray-700 text-center">记忆执行流程</h4>
                  <div class="flex flex-col items-center">

                    <!-- 起点 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-gray-600 flex items-center justify-center shrink-0">
                        <svg class="w-3.5 h-3.5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
                        </svg>
                      </div>
                      <div class="flex-1 bg-gray-100 rounded-lg px-3 py-2 border border-gray-200">
                        <p class="text-sm font-semibold text-gray-700">用户新问题</p>
                        <p class="text-[13px] leading-5 text-gray-500">进入会话时触发记忆构建与意图分类</p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- Phase 1 标签 -->
                    <div class="w-full mb-1">
                      <span class="text-[11px] font-semibold text-purple-600 bg-purple-50 border border-purple-200 rounded px-2 py-0.5">阶段一：历史预加载（与意图分类并行）</span>
                    </div>

                    <!-- Step 1: 历史加载 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-purple-500 flex items-center justify-center shrink-0">
                        <span class="text-xs font-bold text-white">1</span>
                      </div>
                      <div class="flex-1 bg-purple-50 rounded-lg px-3 py-2 border border-purple-200">
                        <p class="text-sm font-semibold text-purple-700">历史加载</p>
                        <p class="text-[13px] leading-5 text-purple-600">从 session 加载最近 {{ config.memory_config.scan_limit_turns ?? 3 }} 轮（每轮=1问+1答）作为候选池</p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- Step 2: 低价值去噪 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-purple-500 flex items-center justify-center shrink-0">
                        <span class="text-xs font-bold text-white">2</span>
                      </div>
                      <div class="flex-1 bg-purple-50 rounded-lg px-3 py-2 border border-purple-200">
                        <p class="text-sm font-semibold text-purple-700">低价值去噪</p>
                        <p class="text-[13px] leading-5 text-purple-600">自动过滤寒暄、确认、口头反馈等无实质内容的轮次</p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- Step 3: Gate 1 代词检测 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-purple-500 flex items-center justify-center shrink-0">
                        <span class="text-xs font-bold text-white">3</span>
                      </div>
                      <div class="flex-1 bg-purple-50 rounded-lg px-3 py-2 border border-purple-200">
                        <div class="flex items-center gap-1.5 mb-0.5">
                          <span class="text-[10px] font-bold text-purple-500 bg-purple-100 border border-purple-300 rounded px-1">Gate 1</span>
                          <p class="text-sm font-semibold text-purple-700">代词 / 指代词检测</p>
                        </div>
                        <p class="text-[13px] leading-5 text-purple-600">问题含代词（它/这/他/她等）或续接词（继续/接着等）→ 进入 Gate 2；否则 → 走独立重写路径</p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- Step 4: Gate 2 重写上下文相关性验证 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-purple-500 flex items-center justify-center shrink-0">
                        <span class="text-xs font-bold text-white">4</span>
                      </div>
                      <div class="flex-1 bg-purple-50 rounded-lg px-3 py-2 border border-purple-200">
                        <div class="flex items-center gap-1.5 mb-0.5">
                          <span class="text-[10px] font-bold text-purple-500 bg-purple-100 border border-purple-300 rounded px-1">Gate 2</span>
                          <p class="text-sm font-semibold text-purple-700">重写上下文相关性验证</p>
                        </div>
                        <p class="text-[13px] leading-5 text-purple-600">最近历史与当前问题相似度 ≥ {{ (config.memory_config.rewrite_context_min_score ?? 0.3).toFixed(2) }} → 注入重写上下文；否则 → 走独立重写路径</p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- 查询重写阶段标签 -->
                    <div class="w-full mb-1">
                      <span class="text-[11px] font-semibold text-amber-600 bg-amber-50 border border-amber-200 rounded px-2 py-0.5">查询重写（意图分类完成后执行）</span>
                    </div>

                    <!-- Step 5: 查询重写 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-amber-500 flex items-center justify-center shrink-0">
                        <span class="text-xs font-bold text-white">5</span>
                      </div>
                      <div class="flex-1 bg-amber-50 rounded-lg px-3 py-2 border border-amber-200">
                        <p class="text-sm font-semibold text-amber-700">记忆辅助重写 / 独立重写</p>
                        <p class="text-[13px] leading-5 text-amber-600">Gate 1+2 均通过：以最近 1 轮 Q&A 为上下文做指代消解重写；任一门控未通过：以原始问题独立重写</p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- Phase 2 标签 -->
                    <div class="w-full mb-1">
                      <span class="text-[11px] font-semibold text-indigo-600 bg-indigo-50 border border-indigo-200 rounded px-2 py-0.5">阶段二：答案注入（查询重写完成后）</span>
                    </div>

                    <!-- Step 6: 相关性过滤 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-indigo-500 flex items-center justify-center shrink-0">
                        <span class="text-xs font-bold text-white">6</span>
                      </div>
                      <div class="flex-1 bg-indigo-50 rounded-lg px-3 py-2 border border-indigo-200">
                        <p class="text-sm font-semibold text-indigo-700">相关性过滤</p>
                        <p class="text-[13px] leading-5 text-indigo-600">以重写后查询对预加载轮次做向量相似度评分，低于 {{ config.memory_config.relevance_min_score?.toFixed(2) }} 的历史不参与答案注入</p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- Step 7: 相似去重 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-indigo-500 flex items-center justify-center shrink-0">
                        <span class="text-xs font-bold text-white">7</span>
                      </div>
                      <div class="flex-1 bg-indigo-50 rounded-lg px-3 py-2 border border-indigo-200">
                        <p class="text-sm font-semibold text-indigo-700">相似去重</p>
                        <p class="text-[13px] leading-5 text-indigo-600">高于 {{ config.memory_config.dedup_threshold?.toFixed(2) }} 的重复历史只保留最新记录</p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- 输出 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-blue-500 flex items-center justify-center shrink-0">
                        <svg class="w-3.5 h-3.5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
                        </svg>
                      </div>
                      <div class="flex-1 bg-blue-50 rounded-lg px-3 py-2 border border-blue-200">
                        <p class="text-sm font-semibold text-blue-700">注入 Top-{{ config.memory_config.related_top_n ?? 3 }} 轮至 LLM（仅 Q&A 轮次）</p>
                        <p class="text-[13px] leading-5 text-blue-600">整理后的近期对话轮次送入回答生成；会话摘要不参与注入，避免历史摘要中的错误信息污染回答方向</p>
                      </div>
                    </div>
                  </div>

                  <div class="mt-4 pt-3 border-t border-gray-200">
                    <p class="text-[13px] leading-6 text-gray-500">
                      <span class="font-semibold text-gray-600">并行优化：</span>阶段一（历史预加载）与意图分类同步执行，互不等待。<br>
                      <span class="font-semibold text-gray-600">重写门控：</span>Gate 1（代词检测）+ Gate 2（相关性验证）任一未通过，均走独立重写路径，防止无关历史污染查询。<br>
                      <span class="font-semibold text-gray-600">相关性过滤</span>在重写后执行，使用重写后查询做 embedding 评分，降级时回退字符序列相似度。<br>
                      <span class="font-semibold text-gray-600">低价值去噪</span>（"好的"/"谢谢"等）由系统自动处理，无需配置。
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </section>


          <!-- 应答 LLM 配置 -->
          <section v-show="activeTab === 'answer-llm'" class="rounded-xl border border-gray-200 bg-white p-6 shadow-sm">
              <div class="mb-4">
                <h3 class="text-lg font-bold text-orange-600 flex items-center gap-2">
                  <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
                  </svg>
                  应答 & 摘要配置
                </h3>
                <p class="text-xs text-gray-500 mt-1">应答 LLM 始终必须；摘要场景可按需启用</p>
              </div>

              <div class="grid grid-cols-1 xl:grid-cols-2 gap-6">
                <!-- 左列：应答 LLM Presets 紧凑列表 -->
                <div class="space-y-3">
                  <!-- 标题 + 新增按钮 -->
                  <div class="flex items-center justify-between mb-2">
                    <h4 class="text-sm font-semibold text-orange-600 flex items-center gap-2">
                      <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
                      </svg>
                      应答 LLM
                      <span class="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold bg-orange-100 text-orange-700">必须</span>
                    </h4>
                    <button
                      type="button"
                      @click="addPreset"
                      class="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-medium bg-orange-50 text-orange-700 hover:bg-orange-100 border border-orange-200 transition-colors"
                    >
                      <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M12 4v16m8-8H4"/>
                      </svg>
                      添加模型
                    </button>
                  </div>

                  <!-- Preset 列表 -->
                  <div v-if="presets.length === 0" class="p-4 bg-gray-50 rounded-lg border border-dashed border-gray-300 text-center text-sm text-gray-500">
                    点击「添加模型」配置至少一个应答 LLM
                  </div>

                  <div class="space-y-2">
                    <div
                      v-for="(preset, idx) in presets"
                      :key="preset.id"
                      class="flex items-center gap-3 p-2.5 rounded-lg border border-gray-200 bg-white hover:border-orange-300 hover:shadow-sm transition-all group"
                      :class="{ 'border-orange-200 bg-orange-50/30': preset.is_default }"
                    >
                      <!-- 左侧颜色条 -->
                      <div class="w-1.5 h-8 rounded-full shrink-0" :style="{ backgroundColor: presetAccentColor(idx) }"></div>

                      <!-- 核心信息 -->
                      <div class="flex-1 min-w-0 cursor-pointer" @click="editPreset(idx)">
                        <div class="flex items-center gap-2 mb-0.5">
                          <span class="text-sm font-bold text-gray-800 truncate">
                            {{ preset.label || availableLLMs.find(l => l.id === preset.llm_config_id)?.model_name || availableLLMs.find(l => l.id === preset.llm_config_id)?.model_display_name || '未配置模型' }}
                          </span>
                          <span v-if="preset.is_default" class="px-1.5 py-0.5 rounded text-[10px] font-bold bg-orange-100 text-orange-700">默认</span>
                        </div>
                        <div class="text-[11px] text-gray-500 truncate">
                          {{ availableLLMs.find(l => l.id === preset.llm_config_id) ? llmLabel(availableLLMs.find(l => l.id === preset.llm_config_id)!) : '请选择模型...' }}
                        </div>
                      </div>

                      <!-- 操作按钮 -->
                      <div class="flex items-center gap-1 shrink-0">
                        <button
                          type="button"
                          @click="editPreset(idx)"
                          class="p-1.5 rounded text-gray-400 hover:text-blue-600 hover:bg-blue-50 transition-colors"
                          title="编辑配置"
                        >
                          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
                          </svg>
                        </button>
                        <button
                          v-if="!preset.is_default"
                          type="button"
                          @click="setDefaultPreset(idx)"
                          class="p-1.5 rounded text-gray-400 hover:text-orange-600 hover:bg-orange-50 transition-colors"
                          title="设为默认"
                        >
                          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7" />
                          </svg>
                        </button>
                        <button
                          v-if="presets.length > 1"
                          type="button"
                          @click="removePreset(idx)"
                          class="p-1.5 rounded text-gray-400 hover:text-red-500 hover:bg-red-50 transition-colors"
                          title="删除模型"
                        >
                          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-4v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                          </svg>
                        </button>
                      </div>
                    </div>
                  </div>
                </div>

                <!-- 右列：标题生成场景 -->
                <div class="p-4 bg-teal-50 rounded-lg border border-teal-200 space-y-3 self-start">
                  <!-- 标题行 + 开关 -->
                  <div class="flex items-center justify-between">
                    <h4 class="text-sm font-semibold text-teal-700 flex items-center gap-2">
                      <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 12h8m-8 6h16" />
                      </svg>
                      会话标题生成
                    </h4>
                    <label class="inline-flex items-center gap-2 cursor-pointer">
                      <div class="relative">
                        <input
                          type="checkbox"
                          class="sr-only peer"
                          :checked="config.memory_config.summary_scene?.enabled"
                          @change="toggleSummaryScene(($event.target as HTMLInputElement).checked)"
                        >
                        <div class="w-11 h-6 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-teal-300 rounded-full peer peer-checked:bg-teal-500"></div>
                        <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-white"></div>
                      </div>
                      <span class="text-sm text-gray-600">{{ config.memory_config.summary_scene?.enabled ? '已启用' : '已停用' }}</span>
                    </label>
                  </div>

                  <template v-if="config.memory_config.summary_scene?.enabled">
                    <LLMSceneSelector
                      v-model:llm-config-id="config.memory_config.summary_scene.llm_config_id"
                      v-model:params="summarySceneLlmParametersEditor"
                      v-model:prompt-template-id="config.memory_config.summary_scene.prompt_template_id"
                      :show-prompt-template="true"
                      :llm-list="availableLLMs"
                      :template-list="availableTemplates"
                      :loading-llm="loadingLLMs"
                      :loading-templates="loadingTemplates"
                      model-placeholder="请选择标题模型"
                      @parse-error="summarySceneLlmParseError = $event"
                    >
                      <template #extra>
                        <div class="flex items-center gap-2">
                          <label class="text-sm text-gray-600 w-16 shrink-0">最大 Tokens</label>
                          <input
                            v-model.number="config.memory_config.summary_scene.summary_max_tokens"
                            type="number" min="0"
                            class="w-28 px-3 py-1.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-teal-500 focus:border-teal-500 text-sm"
                          >
                          <span class="text-xs text-gray-400">与模型的 max_tokens 取更小值</span>
                        </div>
                        <div class="flex items-center gap-2">
                          <label class="text-sm text-gray-600 w-16 shrink-0">更新策略</label>
                          <select
                            v-model="config.memory_config.summary_scene.summary_update"
                            class="flex-1 min-w-0 px-3 py-1.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-teal-500 focus:border-teal-500 text-sm"
                          >
                            <option value="on_overflow">超过窗口再更新</option>
                            <option value="every_turn">每轮更新</option>
                          </select>
                        </div>
                      </template>
                    </LLMSceneSelector>
                  </template>
                  <p v-else class="text-sm text-teal-600/70">启用后配置会话标题生成 LLM 模型</p>
                </div>
              </div>
          </section>

          <!-- 检索配置 -->
          <section v-show="activeTab === 'retrieval'" class="rounded-xl border border-gray-200 bg-white p-6 shadow-sm">
            <div class="flex items-center justify-between mb-4">
              <div>
                <h3 class="text-lg font-bold text-cyan-600 flex items-center gap-2">
                  <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
                  </svg>
                  检索配置
                </h3>
                <p class="mt-1 text-sm leading-6 text-gray-500">查询重写、向量检索、BM25 混合与 Rerank 配置</p>
              </div>
            </div>

            <div class="flex gap-6">
              <!-- 左侧：配置控件 -->
              <div class="w-[65%] min-w-0 space-y-4">

                <!-- 查询重写场景 -->
                <div>
                  <h4 class="mb-3 flex items-center gap-2 text-base font-semibold text-amber-600">
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
                    </svg>
                    查询重写
                  </h4>
                  <div class="flex flex-wrap items-center gap-3 pl-8">
                    <label class="inline-flex items-center gap-2 cursor-pointer">
                      <div class="relative">
                        <input
                          type="checkbox"
                          class="sr-only peer"
                          :checked="config.retrieval_config.rewrite_scene?.enabled"
                          @change="toggleRewriteScene(($event.target as HTMLInputElement).checked)"
                        >
                        <div class="w-11 h-6 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-amber-300 rounded-full peer peer-checked:bg-amber-500"></div>
                        <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-white"></div>
                      </div>
                      <span class="text-sm font-medium text-gray-700">启用查询重写（独立 LLM 优化改写查询，提升检索效果）</span>
                    </label>
                  </div>
                  <div v-if="config.retrieval_config.rewrite_scene?.enabled" class="mt-3 pl-8 p-4 bg-amber-50 rounded-lg border border-amber-200">
                    <LLMSceneSelector
                      v-model:llm-config-id="config.retrieval_config.rewrite_scene.llm_config_id"
                      v-model:params="rewriteSceneLlmParametersEditor"
                      v-model:prompt-template-id="config.retrieval_config.rewrite_scene.prompt_template_id"
                      :show-prompt-template="true"
                      :llm-list="availableLLMs"
                      :template-list="availableTemplates"
                      :loading-llm="loadingLLMs"
                      :loading-templates="loadingTemplates"
                      model-placeholder="请选择重写模型"
                      @parse-error="rewriteSceneLlmParseError = $event"
                    />
                  </div>
                </div>

                <!-- 查询扩展配置 -->
                <div>
                  <h4 class="mb-3 flex items-center gap-2 text-base font-semibold text-cyan-500">
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 12h8m-8 6h16" />
                    </svg>
                    查询扩展
                  </h4>
                  <div class="flex flex-wrap items-center gap-3 pl-8">
                    <label class="inline-flex items-center gap-2 cursor-pointer">
                      <div class="relative">
                        <input
                          type="checkbox"
                          class="sr-only peer"
                          :checked="config.retrieval_config.query_expansion_enabled"
                          @change="toggleQueryExpansion(($event.target as HTMLInputElement).checked)"
                        >
                        <div class="w-11 h-6 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-cyan-300 rounded-full peer peer-checked:bg-cyan-500"></div>
                        <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-white"></div>
                      </div>
                      <span class="text-sm font-medium text-gray-700">启用查询扩展（独立 LLM 生成语义变体，多路 RRF 融合）</span>
                    </label>
                  </div>

                  <div v-if="config.retrieval_config.query_expansion_enabled" class="space-y-3 mt-3 pl-8">
                    <LLMSceneSelector
                      v-model:llm-config-id="config.retrieval_config.expansion_scene!.llm_config_id"
                      v-model:params="expansionSceneLlmParametersEditor"
                      :llm-list="availableLLMs"
                      :loading-llm="loadingLLMs"
                      model-placeholder="请选择扩展模型"
                      @parse-error="expansionSceneLlmParseError = $event"
                    >
                      <template #extra>
                        <div class="flex flex-wrap items-center gap-3">
                          <label class="text-sm font-medium text-gray-700 shrink-0">变体数</label>
                          <input
                            v-model.number="config.retrieval_config.query_expansion_count"
                            type="number" min="1" max="4"
                            class="w-20 px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-cyan-500 focus:border-cyan-500"
                          >
                          <span class="text-sm leading-6 text-cyan-500">
                            生成 {{ config.retrieval_config.query_expansion_count ?? 2 }} 个查询变体，多路检索后 RRF 融合
                          </span>
                        </div>
                      </template>
                    </LLMSceneSelector>
                  </div>
                </div>

                <!-- 向量检索配置 -->
                <div class="space-y-3">
                  <h4 class="mb-3 flex items-center gap-2 text-base font-semibold text-cyan-600">
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
                    </svg>
                    向量检索配置
                  </h4>

                  <div class="flex flex-nowrap items-center gap-3 overflow-x-auto pl-8">
                    <label class="text-sm font-medium text-gray-700">向量检索候选数 Top-N</label>
                    <input
                      v-model.number="config.retrieval_config.retrieve_n"
                      type="number"
                      min="10"
                      max="1000"
                      class="w-28 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-cyan-500 focus:border-cyan-500 text-sm"
                    >

                    <label class="text-sm font-medium text-gray-700">召回数量 Top-K</label>
                    <input
                      v-model.number="config.retrieval_config.top_k"
                      type="number"
                      min="1"
                      :max="config.retrieval_config.retrieve_n || 10"
                      class="w-24 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-cyan-500 focus:border-cyan-500 text-sm"
                    >

                    <label class="text-sm font-semibold text-cyan-600">相似度阈值</label>
                    <input
                      v-model.number="config.retrieval_config.similarity_threshold"
                      type="range"
                      min="0"
                      max="1"
                      step="0.01"
                      class="!w-[10.5rem] shrink-0 h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-blue-600 range-cyan"
                      :style="getRangeStyle(config.retrieval_config.similarity_threshold, 0, 1, '#06b6d4')"
                    >
                    <span class="text-sm font-semibold text-cyan-600">{{ (config.retrieval_config.similarity_threshold || 0).toFixed(2) }}</span>
                  </div>
                </div>

                <!-- BM25 混合检索 -->
                <div>
                  <h4 class="mb-3 flex items-center gap-2 text-base font-semibold text-indigo-500">
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                    </svg>
                    BM25 混合检索
                  </h4>
                  <div class="space-y-3 pl-8">
                    <div class="flex flex-wrap items-center gap-3">
                      <label class="inline-flex items-center gap-2 cursor-pointer">
                        <div class="relative">
                          <input
                            v-model="config.retrieval_config.enable_hybrid_search"
                            type="checkbox"
                            class="sr-only peer"
                          >
                          <div class="w-11 h-6 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-indigo-300 rounded-full peer peer-checked:bg-indigo-500"></div>
                          <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-white"></div>
                        </div>
                        <span class="text-sm font-medium text-gray-700">启用混合检索（BM25 + 向量 RRF 融合）</span>
                      </label>
                    </div>

                    <!-- 降级策略（仅在启用时显示） -->
                    <div v-if="config.retrieval_config.enable_hybrid_search" class="flex flex-wrap items-center gap-3">
                      <label class="text-sm font-medium text-gray-700 shrink-0">降级策略</label>
                      <select
                        v-model="config.retrieval_config.hybrid_fallback_strategy"
                        class="px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                      >
                        <option value="dense_only">静默降级为纯向量检索（推荐）</option>
                        <option value="reject">不支持时直接报错</option>
                      </select>
                      <span class="text-xs text-gray-400">当前向量库不支持混合检索时的处理方式</span>
                    </div>
                  </div>
                </div>

                <!-- 父块上下文注入（Small-to-Big） -->
                <div>
                  <h4 class="mb-3 flex items-center gap-2 text-base font-semibold text-sky-600">
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 8V6a2 2 0 012-2h2M4 16v2a2 2 0 002 2h2m8-16h2a2 2 0 012 2v2m-4 12h2a2 2 0 002-2v-2" />
                    </svg>
                    父块上下文注入（Small-to-Big）
                  </h4>
                  <div class="space-y-3 pl-8">
                    <div class="flex flex-wrap items-center gap-3">
                      <label class="inline-flex items-center gap-2 cursor-pointer">
                        <div class="relative">
                          <input
                            v-model="config.retrieval_config.enable_parent_context"
                            type="checkbox"
                            class="sr-only peer"
                          >
                          <div class="w-11 h-6 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-sky-300 rounded-full peer peer-checked:bg-sky-500"></div>
                          <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-white"></div>
                        </div>
                        <span class="text-sm font-medium text-gray-700">启用父块上下文注入</span>
                      </label>
                      <span class="text-xs text-gray-400">仅对「父子切块」策略入库的集合生效；命中子块后注入完整父块提升回答忠实度</span>
                    </div>

                    <div v-if="config.retrieval_config.enable_parent_context" class="flex flex-wrap items-center gap-3">
                      <label class="text-sm font-medium text-gray-700 shrink-0">父块 Token 总预算</label>
                      <input
                        v-model.number="config.retrieval_config.parent_max_tokens"
                        type="number"
                        min="512"
                        max="64000"
                        step="512"
                        class="w-28 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-sky-500 focus:border-sky-500 text-sm"
                      >
                      <span class="text-xs text-gray-400">注入父块的累计 token 上限，超出部分截断或回退子块</span>
                    </div>
                  </div>
                </div>

                <!-- Rerank 配置 -->
                <div>
                  <h4 class="mb-3 flex items-center gap-2 text-base font-semibold text-green-500">
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 16V4m0 0L3 8m4-4l4 4m6 0v12m0 0l4-4m-4 4l-4-4" />
                    </svg>
                    Rerank配置
                  </h4>

                  <div class="flex flex-nowrap items-center gap-3 overflow-x-auto pl-8">
                    <label class="inline-flex items-center gap-2 cursor-pointer">
                      <div class="relative">
                        <input
                          v-model="enableRerank"
                          type="checkbox"
                          class="sr-only peer"
                        >
                        <div class="w-11 h-6 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-green-300 rounded-full peer peer-checked:bg-green-500"></div>
                        <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-white"></div>
                      </div>
                      <span class="text-sm font-medium text-gray-700">启用 Rerank</span>
                    </label>

                    <label class="text-sm font-medium text-gray-700">Rerank 模型</label>
                    <select
                      v-model.number="config.retrieval_config.rerank_model_id"
                      class="w-60 px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-green-500 focus:border-green-500"
                      :disabled="loadingRerankModels || !enableRerank"
                    >
                      <option :value="undefined">{{ loadingRerankModels ? '加载中' : (enableRerank ? '请选择模型' : '需先启用') }}</option>
                      <option
                        v-for="model in availableRerankModels"
                        :key="model.id"
                        :value="model.id"
                      >
                        {{ rerankModelLabel(model) }}
                      </option>
                    </select>

                    <label class="text-sm font-medium text-gray-700">返回条数</label>
                    <input
                      v-model.number="config.retrieval_config.rerank_top_n"
                      type="number"
                      min="1"
                      :max="config.retrieval_config.top_k || 5"
                      class="w-24 px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-green-500 focus:border-green-500"
                      :disabled="!enableRerank"
                    >

                    <label class="text-sm font-semibold text-green-500">Rerank 阈值</label>
                    <input
                      v-model.number="config.retrieval_config.rerank_threshold"
                      type="range"
                      min="0"
                      max="1"
                      step="0.01"
                      class="!w-[10.5rem] shrink-0 h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer range-green"
                      style="accent-color: #10b981;"
                      :style="getRangeStyle(config.retrieval_config.rerank_threshold, 0, 1, '#10b981')"
                      :disabled="!enableRerank"
                    >
                    <span class="text-sm font-semibold text-green-500">{{ (config.retrieval_config.rerank_threshold || 0).toFixed(2) }}</span>
                  </div>
                </div>

                <!-- 文档分级 -->
                <div>
                  <h4 class="mb-3 flex items-center gap-2 text-base font-semibold text-amber-500">
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4" />
                    </svg>
                    文档分级
                  </h4>

                  <div class="flex flex-wrap items-center gap-3 pl-8">
                    <label class="inline-flex items-center gap-2 cursor-pointer">
                      <div class="relative">
                        <input
                          type="checkbox"
                          class="sr-only peer"
                          :checked="config.retrieval_config.grading_scene?.enabled ?? false"
                          @change="toggleGradingScene(($event.target as HTMLInputElement).checked)"
                        >
                        <div class="w-11 h-6 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-amber-300 rounded-full peer peer-checked:bg-amber-500"></div>
                        <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-white"></div>
                      </div>
                      <span class="text-sm font-medium text-gray-700">启用文档分级（用 LLM 对召回结果打相关性分，全部无关时触发兜底）</span>
                    </label>
                  </div>

                  <div v-if="config.retrieval_config.grading_scene?.enabled" class="mt-3 pl-8 space-y-4">
                    <LLMSceneSelector
                      v-model:llm-config-id="config.retrieval_config.grading_scene!.llm_config_id"
                      v-model:params="gradingSceneLlmParametersEditor"
                      v-model:prompt-template-id="config.retrieval_config.grading_scene!.prompt_template_id"
                      :show-prompt-template="true"
                      :llm-list="availableLLMs"
                      :template-list="availableTemplates"
                      :loading-llm="loadingLLMs"
                      :loading-templates="loadingTemplates"
                      @parse-error="gradingSceneLlmParseError = $event"
                    />

                    <!-- 兜底阈值 -->
                    <div class="flex flex-wrap items-center gap-3">
                      <label class="text-sm font-semibold text-amber-600 shrink-0">兜底阈值</label>
                      <input
                        v-model.number="config.retrieval_config.grading_scene!.irrelevant_threshold"
                        type="range"
                        min="0"
                        max="100"
                        step="10"
                        class="!w-[10.5rem] shrink-0 h-2 rounded-lg appearance-none cursor-pointer"
                        :style="getRangeStyle(config.retrieval_config.grading_scene!.irrelevant_threshold ?? 100, 0, 100, '#f59e0b')"
                      >
                      <span class="text-sm font-semibold text-amber-500 w-10">{{ config.retrieval_config.grading_scene!.irrelevant_threshold ?? 100 }}%</span>
                      <span class="text-sm leading-6 text-gray-500">无关占比达到此值时触发兜底回复（100% = 全部无关才兜底）</span>
                    </div>
                  </div>
                </div>

                <!-- CRAG 纠错循环区块 -->
                <div class="space-y-4 pt-4 border-t border-gray-200">
                  <div class="flex items-center justify-between">
                    <div>
                      <h4 class="text-sm font-medium text-gray-900">CRAG 纠错循环</h4>
                      <p class="text-xs text-gray-500 mt-0.5">全部无关时触发查询重写 + 重新检索，需配合文档分级启用</p>
                    </div>
                    <label class="relative inline-flex items-center cursor-pointer">
                      <input
                        type="checkbox"
                        class="sr-only peer"
                        :checked="cragEnabled"
                        @change="cragEnabled = ($event.target as HTMLInputElement).checked"
                      />
                      <div
                        class="w-11 h-6 rounded-full transition-colors duration-200 ease-in-out"
                        :class="cragEnabled ? 'bg-red-500' : 'bg-gray-300'"
                      ></div>
                      <div
                        class="absolute left-0.5 top-0.5 w-5 h-5 bg-white rounded-full shadow transition-transform duration-200 ease-in-out"
                        :class="cragEnabled ? 'translate-x-5' : 'translate-x-0'"
                      ></div>
                    </label>
                  </div>

                  <template v-if="cragEnabled">
                    <div class="space-y-2">
                      <label class="text-xs text-gray-600 font-medium">最大纠错轮次</label>
                      <p class="text-xs text-gray-400">每轮触发查询重写 + 重新检索；超出轮次后返回兜底回复</p>
                      <div class="flex gap-2 mt-1">
                        <button
                          v-for="n in [1, 2, 3, 4, 5]"
                          :key="n"
                          type="button"
                          @click="(config.retrieval_config as any).crag_config.max_correction_rounds = n"
                          class="w-10 h-10 rounded-lg text-sm font-medium border transition-colors"
                          :class="(config.retrieval_config as any).crag_config?.max_correction_rounds === n
                            ? 'bg-red-500 text-white border-red-500'
                            : 'bg-white text-gray-600 border-gray-300 hover:border-red-400 hover:text-red-600'"
                        >
                          {{ n }}
                        </button>
                      </div>
                      <p class="text-xs text-gray-400 mt-1">
                        建议设为 2（兼顾效果与延迟），最多 5 轮
                      </p>
                    </div>
                  </template>
                </div>

                <!-- 配置说明 -->
                <div class="rounded-lg border border-blue-200 bg-blue-50 p-4 text-sm text-blue-800">
                  <p class="mb-2 text-sm font-semibold">配置说明</p>
                  <div class="grid grid-cols-2 gap-x-4 gap-y-2 text-sm leading-6 text-blue-700">
                    <p>• <strong>查询重写</strong>: LLM 优化改写查询，提升检索精度</p>
                    <p>• <strong>查询扩展</strong>: 生成语义变体，多路检索后 RRF 融合</p>
                    <p>• <strong>N</strong>: 向量检索候选数，建议 100</p>
                    <p>• <strong>K</strong>: 最终返回数量，≤ N</p>
                    <p>• <strong>相似度阈值</strong>: 0 = 不过滤</p>
                    <p>• <strong>混合检索</strong>: BM25 + 向量 RRF 融合，需向量库支持（Milvus/DashVector）</p>
                    <p>• <strong>Rerank</strong>: 重排序提高相关性，增加延迟</p>
                  </div>
                </div>
              </div>

              <!-- 右侧：检索流程图 -->
              <div class="w-[35%] shrink-0">
                <div class="sticky top-6 rounded-xl border border-gray-200 bg-gradient-to-b from-gray-50 to-white p-4">
                  <h4 class="mb-3 text-[15px] font-bold text-gray-700 text-center">检索执行流程</h4>
                  <div class="flex flex-col items-center">
                    <!-- Step 1: 用户查询 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-gray-600 flex items-center justify-center shrink-0">
                        <svg class="w-3.5 h-3.5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
                        </svg>
                      </div>
                      <div class="flex-1 bg-gray-100 rounded-lg px-3 py-2 border border-gray-200">
                        <p class="text-sm font-semibold text-gray-700">用户查询</p>
                        <p class="text-[13px] leading-5 text-gray-500">输入问题文本</p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- Step 1: 查询重写 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full flex items-center justify-center shrink-0"
                        :class="config.retrieval_config.rewrite_scene?.enabled ? 'bg-amber-500' : 'bg-gray-300'"
                      >
                        <span class="text-xs font-bold text-white">1</span>
                      </div>
                      <div class="flex-1 rounded-lg px-3 py-2 border"
                        :class="config.retrieval_config.rewrite_scene?.enabled
                          ? 'bg-amber-50 border-amber-200'
                          : 'bg-gray-50 border-gray-200 opacity-50'"
                      >
                        <p class="text-sm font-semibold"
                          :class="config.retrieval_config.rewrite_scene?.enabled ? 'text-amber-700' : 'text-gray-400'"
                        >查询重写</p>
                        <p class="text-[13px] leading-5"
                          :class="config.retrieval_config.rewrite_scene?.enabled ? 'text-amber-600' : 'text-gray-400'"
                        >LLM 优化改写用户查询</p>
                      </div>
                      <span v-if="!config.retrieval_config.rewrite_scene?.enabled"
                        class="rounded-full border border-gray-200 bg-gray-100 px-2 py-0.5 text-[11px] text-gray-500 whitespace-nowrap"
                      >可选</span>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- Step 2: 查询扩展 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full flex items-center justify-center shrink-0"
                        :class="config.retrieval_config.query_expansion_enabled ? 'bg-cyan-400' : 'bg-gray-300'"
                      >
                        <span class="text-xs font-bold text-white">2</span>
                      </div>
                      <div class="flex-1 rounded-lg px-3 py-2 border"
                        :class="config.retrieval_config.query_expansion_enabled
                          ? 'bg-cyan-50 border-cyan-200'
                          : 'bg-gray-50 border-gray-200 opacity-50'"
                      >
                        <p class="text-sm font-semibold"
                          :class="config.retrieval_config.query_expansion_enabled ? 'text-cyan-600' : 'text-gray-400'"
                        >查询扩展</p>
                        <p class="text-[13px] leading-5"
                          :class="config.retrieval_config.query_expansion_enabled ? 'text-cyan-500' : 'text-gray-400'"
                        >生成 {{ config.retrieval_config.query_expansion_count ?? 2 }} 个查询变体</p>
                      </div>
                      <span v-if="!config.retrieval_config.query_expansion_enabled"
                        class="rounded-full border border-gray-200 bg-gray-100 px-2 py-0.5 text-[11px] text-gray-500 whitespace-nowrap"
                      >可选</span>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- Step 3: 向量检索 / BM25 混合检索 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full flex items-center justify-center shrink-0"
                        :class="config.retrieval_config.enable_hybrid_search ? 'bg-indigo-500' : 'bg-cyan-500'"
                      >
                        <span class="text-xs font-bold text-white">3</span>
                      </div>
                      <div class="flex-1 rounded-lg px-3 py-2 border"
                        :class="config.retrieval_config.enable_hybrid_search
                          ? 'bg-indigo-50 border-indigo-200'
                          : 'bg-cyan-50 border-cyan-200'"
                      >
                        <p class="text-sm font-semibold"
                          :class="config.retrieval_config.enable_hybrid_search ? 'text-indigo-700' : 'text-cyan-700'"
                        >{{ config.retrieval_config.enable_hybrid_search ? 'BM25 混合检索' : '向量检索' }}</p>
                        <p class="text-[13px] leading-5"
                          :class="config.retrieval_config.enable_hybrid_search ? 'text-indigo-600' : 'text-cyan-600'"
                        >{{ config.retrieval_config.enable_hybrid_search
                          ? '稀疏（BM25）+ 稠密向量并行召回，服务端 RRF 融合 Top-N'
                          : '从向量库召回 Top-N 候选文档' }}</p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- Step 4: 多路 RRF 合并（仅查询扩展时） -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full flex items-center justify-center shrink-0"
                        :class="config.retrieval_config.query_expansion_enabled ? 'bg-purple-500' : 'bg-gray-300'"
                      >
                        <span class="text-xs font-bold text-white">4</span>
                      </div>
                      <div class="flex-1 rounded-lg px-3 py-2 border"
                        :class="config.retrieval_config.query_expansion_enabled
                          ? 'bg-purple-50 border-purple-200'
                          : 'bg-gray-50 border-gray-200 opacity-50'"
                      >
                        <p class="text-sm font-semibold"
                          :class="config.retrieval_config.query_expansion_enabled ? 'text-purple-700' : 'text-gray-400'"
                        >多路 RRF 合并</p>
                        <p class="text-[13px] leading-5"
                          :class="config.retrieval_config.query_expansion_enabled ? 'text-purple-600' : 'text-gray-400'"
                        >{{ config.retrieval_config.query_expansion_enabled
                          ? `${(config.retrieval_config.query_expansion_count ?? 2) + 1} 路检索结果（原始查询 + 扩展变体）RRF 合并去重`
                          : '查询扩展未启用，跳过此步骤' }}</p>
                      </div>
                      <span v-if="!config.retrieval_config.query_expansion_enabled"
                        class="rounded-full border border-gray-200 bg-gray-100 px-2 py-0.5 text-[11px] text-gray-500 whitespace-nowrap"
                      >可选</span>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- Step 5: Rerank -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full flex items-center justify-center shrink-0"
                        :class="enableRerank ? 'bg-green-500' : 'bg-gray-300'"
                      >
                        <span class="text-xs font-bold text-white">5</span>
                      </div>
                      <div class="flex-1 rounded-lg px-3 py-2 border"
                        :class="enableRerank
                          ? 'bg-green-50 border-green-200'
                          : 'bg-gray-50 border-gray-200 opacity-50'"
                      >
                        <p class="text-sm font-semibold"
                          :class="enableRerank ? 'text-green-700' : 'text-gray-400'"
                        >Rerank 精排</p>
                        <p class="text-[13px] leading-5"
                          :class="enableRerank ? 'text-green-600' : 'text-gray-400'"
                        >模型重排序，输出高相关性结果</p>
                      </div>
                      <span v-if="!enableRerank"
                        class="rounded-full border border-gray-200 bg-gray-100 px-2 py-0.5 text-[11px] text-gray-500 whitespace-nowrap"
                      >可选</span>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- Step 6: 输出 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-blue-500 flex items-center justify-center shrink-0">
                        <svg class="w-3.5 h-3.5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
                        </svg>
                      </div>
                      <div class="flex-1 bg-blue-50 rounded-lg px-3 py-2 border border-blue-200">
                        <p class="text-sm font-semibold text-blue-700">最终结果</p>
                        <p class="text-[13px] leading-5 text-blue-600">送入 LLM 生成回答</p>
                      </div>
                    </div>
                  <!-- 补充说明 -->
                  <div class="mt-4 pt-3 border-t border-gray-200">
                    <p class="text-[13px] leading-6 text-gray-500">
                      <span class="font-semibold text-gray-600">执行顺序：</span>
                      查询重写（可选）→ 查询扩展（可选）→ {{ config.retrieval_config.enable_hybrid_search ? 'BM25 混合检索' : '向量检索' }} → 多路 RRF 合并（查询扩展时）→ Rerank（可选）→ 输出。<br>
                      <span class="font-semibold text-gray-600">查询扩展</span> 调用独立 LLM 生成变体，各路检索完成后做一次 RRF 合并去重；<br>
                      <span class="font-semibold text-gray-600">Rerank</span> 调用模型推理，会增加少量延迟；<br>
                      <span class="font-semibold text-indigo-600">BM25 混合检索</span> 需向量库声明 hybrid_support=native（Milvus 2.5+/DashVector）；不支持时按降级策略处理。
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </div>
          </section>

          <!-- 逻辑与意图配置 -->
          <section v-show="activeTab === 'logic-intent'" class="rounded-xl border border-gray-200 bg-white p-6 shadow-sm">
            <div class="mb-4">
              <h3 class="text-lg font-bold text-amber-600 flex items-center gap-2">
                <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z" />
                </svg>
                逻辑与意图配置
              </h3>
              <p class="text-xs text-gray-500 mt-1">配置意图识别模型（Fast LLM）；查询重写 LLM 在「检索与重排」Tab 中配置。</p>
            </div>

            <div class="grid grid-cols-1 xl:grid-cols-2 gap-6">
              <!-- 意图识别模型 -->
              <div class="space-y-4">
                <div class="p-4 bg-amber-50 rounded-lg border border-amber-200">
                  <h4 class="text-sm font-semibold text-amber-700 flex items-center gap-2 mb-3">
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4" />
                    </svg>
                    意图识别 / 流程控制模型
                  </h4>

                  <LLMSceneSelector
                    v-model:llm-config-id="config.intent_llm_config.llm_config_id"
                    v-model:params="intentLlmParametersEditor"
                    v-model:prompt-template-id="config.intent_llm_config.prompt_template_id"
                    :show-prompt-template="true"
                    :llm-list="availableLLMs"
                    :template-list="availableTemplates"
                    :loading-llm="loadingLLMs"
                    :loading-templates="loadingTemplates"
                    model-placeholder="不使用独立模型（默认沿用配置）"
                    @parse-error="intentLlmParseError = $event"
                  />
                </div>

                <div class="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
                  <p class="mb-2 text-sm font-semibold">配置说明</p>
                  <p>• <strong>意图识别</strong>：系统通过该模型判断用户意图（RAG 问答 / 闲聊 / 超范围）。</p>
                  <p>• <strong>成本控制</strong>：建议使用便宜且快速的模型（如 DeepSeek-V3 或 Qwen-Turbo）。</p>
                  <p>• <strong>并发分流</strong>：使用独立模型可避免与核心应答模型抢占 API 并发配额。</p>
                </div>
              </div>
            </div>
          </section>
        </div>

      </div>
    </div>

    </div>
    <!-- LLM Preset 编辑抽屉 -->
    <Drawer
      :open="isPresetDrawerOpen"
      :title="currentEditingPresetIdx !== null ? `编辑应答模型: ${presets[currentEditingPresetIdx]?.label || '未命名'}` : '模型配置'"
      @close="isPresetDrawerOpen = false"
    >
      <div v-if="currentEditingPresetIdx !== null && presets[currentEditingPresetIdx]" class="space-y-6">
        <div class="space-y-4">
          <div class="flex flex-col gap-1.5">
            <label class="text-sm font-medium text-gray-700">配置别名</label>
            <input
              v-model="presets[currentEditingPresetIdx].label"
              type="text"
              placeholder="例如: 生产模型 / 测试模型"
              class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-orange-500 focus:border-orange-500 text-sm"
            >
          </div>

          <LLMSceneSelector
            :llm-config-id="presets[currentEditingPresetIdx].llm_config_id"
            @update:llm-config-id="presets[currentEditingPresetIdx].llm_config_id = $event"
            :params="getPresetParamsForEditor(presets[currentEditingPresetIdx])"
            @update:params="setPresetParams(presets[currentEditingPresetIdx], $event)"
            :prompt-template-id="presets[currentEditingPresetIdx].prompt_template_id"
            @update:prompt-template-id="presets[currentEditingPresetIdx].prompt_template_id = $event"
            :show-prompt-template="true"
            :llm-list="availableLLMs"
            :template-list="availableTemplates"
            :loading-llm="loadingLLMs"
            :loading-templates="loadingTemplates"
            @change="onPresetLLMChange(currentEditingPresetIdx)"
            @parse-error="presetParseErrors[presets[currentEditingPresetIdx].id] = $event"
          />
        </div>

        <div class="rounded-lg border border-orange-200 bg-orange-50 p-4 text-sm text-orange-800">
          <p class="mb-1 text-xs font-semibold uppercase tracking-wider">提示</p>
          <p class="text-xs leading-5">配置将实时同步，您可以直接关闭抽屉。默认模型将在对话开始时优先选用。</p>
        </div>
      </div>
      <template #footer>
        <button
          @click="isPresetDrawerOpen = false"
          class="px-4 py-2 bg-orange-600 text-white rounded-lg text-sm font-semibold hover:bg-orange-700 transition-colors"
        >
          完成
        </button>
      </template>
    </Drawer>
  </div>
</template>

<script setup lang="ts">
import { getLLMConfigs, type LLMConfig } from '@/services/configuration/llmConfigApi'
import { getPromptTemplates, type PromptTemplate } from '@/services/configuration/promptTemplateApi'
import { getQAConfigDefaults, updateQAConfigDefaults } from '@/services/configuration/qaConfigApi'
import PageHead from '@/components/ui/PageHead.vue'
import Drawer from '@/components/ui/Drawer.vue'
import LLMParametersEditor from '@/components/llm/LLMParametersEditor.vue'
import LLMSceneSelector from '@/components/llm/LLMSceneSelector.vue'
import { getProviderExample } from '@/constants/providerExamples'
import { useToast } from '@/composables/useToast'
import { computed, onMounted, ref, watch, type Ref } from 'vue'

const { success: toastSuccess, error: toastError } = useToast()

// UI 状态
const isPresetDrawerOpen = ref(false)
const currentEditingPresetIdx = ref<number | null>(null)

// Tab 定义
const tabs = [
  { key: 'answer-llm', label: '核心问答' },
  { key: 'retrieval', label: '检索与重排' },
  { key: 'logic-intent', label: '逻辑与意图' },
  { key: 'memory', label: '记忆与摘要' }
]

const activeTab = ref('answer-llm')
const activeTabDescription = computed(() => {
  const descriptions: Record<string, string> = {
    'answer-llm': '配置核心回答模型（如 DeepSeek-Reasoner）与应答提示词模板。',
    retrieval: '配置向量检索、BM25 混合检索、重排序 (Rerank) 以及查询扩展。',
    'logic-intent': '配置意图识别模型（Fast LLM）；查询重写 LLM 已移至「检索与重排」Tab 统一管理。',
    memory: '配置会话记忆加载、代词消解检测、噪声过滤以及会话标题生成。'
  }
  return descriptions[activeTab.value] || ''
})

// 配置数据（JSONB 分区）
const MEMORY_DEFAULTS = {
  enabled: true,
  related_top_n: 3,
  scan_limit_turns: 3,
  relevance_min_score: 0.5,
  dedup_threshold: 0.9,
  coreference_detection_enabled: true,
  rewrite_context_min_score: 0.3,
}

const RETRIEVAL_DEFAULTS = {
  retrieve_n: 100,
  top_k: 10,
  similarity_threshold: 0.35,
  enable_rerank: false,
  rerank_model_id: undefined as number | undefined,
  rerank_top_n: 5,
  rerank_threshold: 0.5,
  enable_hybrid_search: false,
  hybrid_fallback_strategy: 'dense_only',
  query_expansion_enabled: false,
  query_expansion_count: 2,
  enable_parent_context: false,
  parent_max_tokens: 8000,
}

const createEmptyPreset = (): any => ({
  id: `preset-${Date.now()}`,
  llm_config_id: undefined as number | undefined,
  llm_parameters: {} as Record<string, any>,
  prompt_template_id: undefined as number | undefined,
  thinking: { supported: false },
  is_default: true,
})

const createEmptyConfig = () => ({
  answer_llm_config: {
    prompt_template_mode: undefined as string | undefined,
    prompt_template_id: undefined as number | undefined,
    presets: [] as any[],
    // 向后兼容字段（无 presets 时使用）
    llm_config_id: undefined as number | undefined,
    llm_parameters: {} as Record<string, any>,
  },
  intent_llm_config: {
    llm_config_id: undefined as number | undefined,
    llm_parameters: {} as Record<string, any>,
    prompt_template_id: undefined as number | undefined,
  },
  retrieval_config: {
    ...RETRIEVAL_DEFAULTS,
    expansion_scene: undefined as any,
    rewrite_scene: { enabled: false, llm_config_id: undefined as number | undefined, llm_parameters: {}, prompt_template_id: undefined as number | undefined, prompt_template_mode: 'system' } as any,
  },
  memory_config: { ...MEMORY_DEFAULTS, enabled: false, summary_scene: undefined as any }
})
const config = ref<any>(createEmptyConfig())

// Rerank 开关状态
const enableRerank = ref(false)

const llmParameters = ref<Record<string, any>>({})
const intentLlmParameters = ref<Record<string, any>>({})
const summarySceneLlmParameters = ref<Record<string, any>>({})
const rewriteSceneLlmParameters = ref<Record<string, any>>({})
const expansionSceneLlmParameters = ref<Record<string, any>>({})
const gradingSceneLlmParameters = ref<Record<string, any>>({})

// 原始配置（用于比较是否有变化）
const originalConfig = ref<any>({})
const hasExistingConfig = ref(false)

// 可用数据
const availableTemplates = ref<PromptTemplate[]>([])
const availableLLMs = ref<LLMConfig[]>([])
const availableRerankModels = ref<any[]>([])

const llmLabel = (llm: LLMConfig) => {
  const provider = llm.provider_display_name || llm.provider || '未知厂商'
  const model = llm.model_display_name || llm.model_name || '未知模型'
  return `${provider} - ${model}`
}

const rerankModelLabel = (model: any) => {
  const provider = model.provider_display_name || model.provider
  const modelName = model.model_display_name || model.model_name || `模型 ${model.id}`
  return provider ? `${provider} - ${modelName}` : modelName
}

// 加载状态
const initialLoading = ref(true)
const loadingTemplates = ref(false)
const loadingLLMs = ref(false)
const loadingRerankModels = ref(false)
const loading = ref(false)

// UI 状态
const error = ref('')

// 计算属性：当前选中的模板
const selectedTemplate = computed(() =>
  availableTemplates.value.find(t => t.id === config.value.answer_llm_config.prompt_template_id)
)

// 计算属性：当前选中的 LLM（向后兼容单 preset 模式）
const selectedLLM = computed(() =>
  availableLLMs.value.find(l => l.id === config.value.answer_llm_config.llm_config_id)
)

// Preset 管理
const presets = computed<any[]>(() => config.value.answer_llm_config.presets || [])

const addPreset = () => {
  if (!config.value.answer_llm_config.presets) {
    config.value.answer_llm_config.presets = []
  }
  const p = createEmptyPreset()
  if (config.value.answer_llm_config.presets.length === 0) {
    p.is_default = true
  } else {
    p.is_default = false
    p.label = `模型 ${config.value.answer_llm_config.presets.length + 1}`
  }
  config.value.answer_llm_config.presets.push(p)
  // 自动打开抽屉进行编辑
  editPreset(config.value.answer_llm_config.presets.length - 1)
}

const editPreset = (idx: number) => {
  currentEditingPresetIdx.value = idx
  isPresetDrawerOpen.value = true
}

const removePreset = (idx: number) => {
  const ps = config.value.answer_llm_config.presets as any[]
  const wasDefault = ps[idx]?.is_default
  ps.splice(idx, 1)
  // 如果删除的是默认，把第一个设为默认
  if (wasDefault && ps.length > 0) {
    ps[0].is_default = true
  }
  // 如果正在编辑当前项，关闭抽屉
  if (currentEditingPresetIdx.value === idx) {
    isPresetDrawerOpen.value = false
    currentEditingPresetIdx.value = null
  } else if (currentEditingPresetIdx.value !== null && currentEditingPresetIdx.value > idx) {
    currentEditingPresetIdx.value--
  }
}

const setDefaultPreset = (idx: number) => {
  const ps = config.value.answer_llm_config.presets as any[]
  ps.forEach((p, i) => { p.is_default = i === idx })
}

const onPresetLLMChange = (idx: number) => {
  const ps = config.value.answer_llm_config.presets as any[]
  const preset = ps[idx]
  if (!preset) return
  const llm = availableLLMs.value.find(l => l.id === preset.llm_config_id)
  if (!preset.thinking) preset.thinking = { supported: false }
  preset.thinking.supported = llm?.supports_reasoning ?? false

  // 每次切换模型都重置参数：清空旧值，填入对应厂商预设
  if (!llm) return
  const example = getProviderExample(llm.provider)
  const extraTpl = llm.supports_reasoning
    ? example.thinking_provider_extra_example
    : example.provider_extra_example
  preset.llm_parameters = {
    default_parameters: { ...example.default_parameters_example },
    provider_extra: { ...extraTpl },
  }
}

// 根据 preset 选择的 LLM，获取对应厂商的思考模式参数提示
const getPresetThinkingHint = (preset: any): string => {
  const llm = availableLLMs.value.find(l => l.id === preset.llm_config_id)
  if (!llm) return ''
  return getProviderExample(llm.provider).thinking_hint ?? ''
}

// 每张 preset 卡片的左侧强调色（inline style，避免 Tailwind JIT 裁剪）
const PRESET_ACCENT_COLORS = ['#f97316', '#3b82f6', '#a855f7', '#14b8a6', '#ec4899', '#f59e0b', '#06b6d4']
const presetAccentColor = (idx: number) => PRESET_ACCENT_COLORS[idx % PRESET_ACCENT_COLORS.length]

// Preset LLM 参数编辑器辅助
const presetParseErrors = ref<Record<string, boolean>>({})

const getPresetParamsForEditor = (preset: any) => {
  const p = preset.llm_parameters || {}
  return {
    default_parameters: { ...(p.default_parameters || {}) },
    provider_extra: { ...(p.provider_extra || {}) },
    extra_headers: p.extra_headers ?? null,
  }
}

const setPresetParams = (preset: any, v: any) => {
  const next: Record<string, any> = {}
  if (v.default_parameters && Object.keys(v.default_parameters).length > 0) next.default_parameters = v.default_parameters
  if (v.provider_extra && Object.keys(v.provider_extra).length > 0) next.provider_extra = v.provider_extra
  if (v.extra_headers && Object.keys(v.extra_headers).length > 0) next.extra_headers = v.extra_headers
  preset.llm_parameters = next
}

const _hasNonEmptyParams = (p: Record<string, any>) => {
  if (!p || Object.keys(p).length === 0) return false
  if ('default_parameters' in p || 'provider_extra' in p) {
    const d = p.default_parameters || {}
    const e = p.provider_extra || {}
    return Object.keys(d).length > 0 || Object.keys(e).length > 0
  }
  return true
}

const hasAnswerOverrideParams = computed(() => _hasNonEmptyParams(llmParameters.value))
const hasSummaryOverrideParams = computed(() => _hasNonEmptyParams(summarySceneLlmParameters.value))
const hasRewriteOverrideParams = computed(() => _hasNonEmptyParams(rewriteSceneLlmParameters.value))
const hasExpansionOverrideParams = computed(() => _hasNonEmptyParams(expansionSceneLlmParameters.value))
const hasGradingOverrideParams = computed(() => _hasNonEmptyParams(gradingSceneLlmParameters.value))

const selectedSummarySceneLLM = computed(() => {
  const scene = config.value.memory_config?.summary_scene
  return scene?.enabled ? availableLLMs.value.find(l => l.id === scene.llm_config_id) : undefined
})

const selectedRewriteSceneLLM = computed(() => {
  const scene = config.value.retrieval_config?.rewrite_scene
  return scene?.llm_config_id ? availableLLMs.value.find(l => l.id === scene.llm_config_id) : undefined
})

const selectedExpansionSceneLLM = computed(() => {
  const scene = config.value.retrieval_config?.expansion_scene
  return scene?.llm_config_id ? availableLLMs.value.find(l => l.id === scene.llm_config_id) : undefined
})


const intentLlmParametersEditor = llmParametersEditorBinding(intentLlmParameters)
const summarySceneLlmParametersEditor = llmParametersEditorBinding(summarySceneLlmParameters)
const rewriteSceneLlmParametersEditor = llmParametersEditorBinding(rewriteSceneLlmParameters)
const expansionSceneLlmParametersEditor = llmParametersEditorBinding(expansionSceneLlmParameters)
const gradingSceneLlmParametersEditor = llmParametersEditorBinding(gradingSceneLlmParameters)

// ── LLMParametersEditor 接口 ──────────────────────────────────────────
// 后端接受两种 shape:
//   1. 双层 (新): { default_parameters: {...}, provider_extra: {...}, extra_headers?: {...} }
//   2. 平铺 (旧): 直接是 key/value dict
// 此页面统一以双层 shape 与 LLMParametersEditor 通信；
// loadCurrentConfig 中自动将旧平铺 shape 转为双层。

const STD_PARAM_KEYS = new Set([
  'temperature', 'top_p', 'max_tokens', 'max_completion_tokens', 'stop',
  'presence_penalty', 'frequency_penalty', 'seed', 'reasoning_effort',
  'response_format',
])

function normalizeLlmParametersShape(raw: Record<string, any>): Record<string, any> {
  if (!raw || typeof raw !== 'object') return { default_parameters: {}, provider_extra: {} }
  // 已经是双层
  if ('default_parameters' in raw || 'provider_extra' in raw) {
    const hdrs = raw.extra_headers && Object.keys(raw.extra_headers).length > 0
      ? raw.extra_headers : null
    return {
      default_parameters: { ...(raw.default_parameters || {}) },
      provider_extra: { ...(raw.provider_extra || {}) },
      extra_headers: hdrs,
    }
  }
  // 旧平铺 shape：按白名单拆分
  const defaults: Record<string, any> = {}
  const extra: Record<string, any> = {}
  let headers: Record<string, string> | null = null
  for (const [k, v] of Object.entries(raw)) {
    if (v === null || v === undefined || v === '') continue
    if (['stream', 'result_format', 'base_url', 'api_key', 'timeout'].includes(k)) continue
    if (k === 'extra_headers') { headers = v; continue }
    if (STD_PARAM_KEYS.has(k)) defaults[k] = v
    else extra[k] = v
  }
  return { default_parameters: defaults, provider_extra: extra, extra_headers: headers }
}

function llmParametersEditorBinding(refState: Ref<Record<string, any>>) {
  return computed({
    get: () => ({
      default_parameters: { ...(refState.value.default_parameters || {}) },
      provider_extra: { ...(refState.value.provider_extra || {}) },
      extra_headers: refState.value.extra_headers ?? null,
    }),
    set: (v) => {
      const defaults = v.default_parameters && Object.keys(v.default_parameters).length > 0
        ? v.default_parameters : {}
      const extra = v.provider_extra && Object.keys(v.provider_extra).length > 0
        ? v.provider_extra : {}
      const next: Record<string, any> = {}
      if (Object.keys(defaults).length > 0) next.default_parameters = defaults
      if (Object.keys(extra).length > 0) next.provider_extra = extra
      // 保留 extra_headers —— LLMParametersEditor 默认不展示该字段（showExtraHeaders=false），
      // 但若上层启用后忘记同步会被静默清空。
      if (v.extra_headers && Object.keys(v.extra_headers).length > 0) {
        next.extra_headers = v.extra_headers
      }
      refState.value = next
    },
  })
}

const answerLlmParametersEditor = llmParametersEditorBinding(llmParameters)

// LLMParametersEditor 的 JSON 解析错误状态（任意一个为 true 则禁用保存）
const answerLlmParseError = ref(false)
const intentLlmParseError = ref(false)
const summarySceneLlmParseError = ref(false)
const rewriteSceneLlmParseError = ref(false)
const expansionSceneLlmParseError = ref(false)
const gradingSceneLlmParseError = ref(false)
const anyLlmParseError = computed(
  () => answerLlmParseError.value
    || intentLlmParseError.value
    || summarySceneLlmParseError.value
    || rewriteSceneLlmParseError.value
    || expansionSceneLlmParseError.value
    || gradingSceneLlmParseError.value
    || Object.values(presetParseErrors.value).some(Boolean)
)

const buildRewriteScenePayload = () => {
  const scene = config.value.retrieval_config.rewrite_scene
  return {
    ...scene,
    llm_parameters: { ...rewriteSceneLlmParameters.value }
  }
}

const buildSummaryScenePayload = () => {
  const scene = config.value.memory_config.summary_scene
  if (!scene?.enabled) return undefined
  return {
    ...scene,
    llm_parameters: { ...summarySceneLlmParameters.value }
  }
}

const buildExpansionScenePayload = () => {
  const scene = config.value.retrieval_config.expansion_scene
  if (!scene?.llm_config_id) return undefined
  return {
    ...scene,
    llm_parameters: { ...expansionSceneLlmParameters.value }
  }
}

const buildGradingScenePayload = () => {
  const scene = config.value.retrieval_config.grading_scene
  if (!scene?.enabled) return undefined
  return {
    ...scene,
    llm_parameters: { ...gradingSceneLlmParameters.value }
  }
}

function buildCRAGPayload(): Record<string, any> | null {
  const r = config.value.retrieval_config as any
  const crag = r.crag_config
  if (!crag) return null
  return {
    enabled: crag.enabled ?? false,
    max_correction_rounds: crag.max_correction_rounds ?? 2,
  }
}

const buildRetrievalConfigPayload = () => ({
  ...config.value.retrieval_config,
  enable_rerank: Boolean(config.value.retrieval_config.enable_rerank && config.value.retrieval_config.rerank_model_id),
  expansion_scene: buildExpansionScenePayload(),
  rewrite_scene: buildRewriteScenePayload(),
  grading_scene: buildGradingScenePayload(),
  crag_config: buildCRAGPayload(),
})

const buildAnswerLLMConfigPayload = () => {
  const ps = config.value.answer_llm_config.presets as any[]
  if (ps && ps.length > 0) {
    return {
      prompt_template_mode: 'system',
      presets: ps.map(p => ({ ...p })),
    }
  }
  // 向后兼容：无 presets 时用单 LLM 字段
  return {
    ...config.value.answer_llm_config,
    llm_parameters: { ...llmParameters.value },
  }
}

const buildIntentLLMConfigPayload = () => {
  return {
    ...config.value.intent_llm_config,
    llm_parameters: { ...intentLlmParameters.value }
  }
}

const buildCurrentSnapshot = () => ({
  ...config.value,
  answer_llm_config: buildAnswerLLMConfigPayload(),
  intent_llm_config: buildIntentLLMConfigPayload(),
  retrieval_config: buildRetrievalConfigPayload(),
  memory_config: {
    ...config.value.memory_config,
    summary_scene: buildSummaryScenePayload()
  }
})

// 计算属性：是否有变化
const hasChanges = computed(() => {
  return JSON.stringify(buildCurrentSnapshot()) !== JSON.stringify(originalConfig.value || {})
})

// range slider 进度条样式
const getRangeStyle = (value: unknown, min: unknown, max: unknown, color = '#3b82f6') => {
  const parsedMin = Number(min ?? 0)
  const parsedMax = Number(max ?? 1)
  const parsedValue = Number(value ?? parsedMin)
  const safeRange = parsedMax - parsedMin || 1
  const clampedValue = Math.min(Math.max(parsedValue, parsedMin), parsedMax)
  const percentage = ((clampedValue - parsedMin) / safeRange) * 100

  return {
    '--progress': `${percentage}%`,
    '--progress-color': color
  }
}

const toggleSummaryScene = (enabled: boolean) => {
  if (!config.value.memory_config.summary_scene) {
    config.value.memory_config.summary_scene = {
      enabled: false,
      llm_config_id: undefined,
      llm_parameters: {},
      prompt_template_id: undefined,
      summary_max_tokens: 512,
      summary_update: 'on_overflow',
    } as any
  }
  config.value.memory_config.summary_scene.enabled = enabled
}

const toggleQueryExpansion = (enabled: boolean) => {
  config.value.retrieval_config.query_expansion_enabled = enabled
  if (!enabled) {
    config.value.retrieval_config.expansion_scene = undefined
    expansionSceneLlmParameters.value = {}
  } else if (!config.value.retrieval_config.expansion_scene) {
    config.value.retrieval_config.expansion_scene = {
      llm_config_id: undefined,
      llm_parameters: {},
    } as any
  }
}

const toggleRewriteScene = (enabled: boolean) => {
  config.value.retrieval_config.rewrite_scene.enabled = enabled
}

const toggleGradingScene = (enabled: boolean) => {
  if (!config.value.retrieval_config.grading_scene) {
    config.value.retrieval_config.grading_scene = {
      enabled: false,
      llm_config_id: undefined,
      llm_parameters: {},
      prompt_template_id: undefined,
      prompt_template_mode: 'system',
      irrelevant_threshold: 100,
    } as any
  }
  config.value.retrieval_config.grading_scene.enabled = enabled
  if (!enabled) {
    gradingSceneLlmParameters.value = {}
  }
}

const cragEnabled = computed({
  get: () => (config.value.retrieval_config as any).crag_config?.enabled ?? false,
  set: (val: boolean) => {
    const r = config.value.retrieval_config as any
    if (!r.crag_config) {
      r.crag_config = { enabled: val, max_correction_rounds: 2 }
    } else {
      r.crag_config.enabled = val
    }
  }
})

// 加载提示词模板（仅加载 RAG 查询类型的模板 template_type=1）
const loadTemplates = async () => {
  loadingTemplates.value = true
  try {
    const res = await getPromptTemplates(1, 100, { is_enabled: true, sort_by: 'template_type', sort_order: 'asc' })
    if (res.success && res.data) {
      availableTemplates.value = res.data.items
    }
  } catch (err) {
    console.error('加载提示词模板失败:', err)
  } finally {
    loadingTemplates.value = false
  }
}

// 加载 LLM 配置
const loadLLMs = async () => {
  loadingLLMs.value = true
  try {
    const res = await getLLMConfigs(1, 100)
    if (res.success && res.data) {
      availableLLMs.value = res.data.items.filter(llm => llm.is_enabled)
    }
  } catch (err) {
    console.error('加载 LLM 配置失败:', err)
  } finally {
    loadingLLMs.value = false
  }
}

// 加载 Rerank 配置
const loadRerankModels = async () => {
  loadingRerankModels.value = true
  try {
    const { getRerankModels } = await import('@/services/configuration/rerankModelApi')
    const res = await getRerankModels(1, 100)
    if (res.success && res.data) {
      availableRerankModels.value = res.data.items.filter(m => m.is_enabled)
    }
  } catch (err) {
    console.error('加载 Rerank 配置失败:', err)
  } finally {
    loadingRerankModels.value = false
  }
}

// 标记是否正在加载配置，避免 watch 误触发
const isLoadingConfig = ref(false)

// 加载当前配置
const loadCurrentConfig = async () => {
  isLoadingConfig.value = true
  initialLoading.value = true
  try {
    const res = await getQAConfigDefaults()
    if (res.success && res.data) {
      hasExistingConfig.value = true
      const data = res.data
      const answer = data.answer_llm_config || {}
      const intent = data.intent_llm_config || {}
      const retrieval = data.retrieval_config || {}
      const memory = data.memory_config || {}

      // 向后兼容：老数据只有 llm_config_id，转换为单 preset
      let loadedPresets: any[] = []
      if (Array.isArray(answer.presets) && answer.presets.length > 0) {
        loadedPresets = answer.presets.map((p: any) => {
          // 优先用后端 enrich 后的值；若 availableLLMs 已加载则再次以实际 supports_reasoning 兜底
          const llm = availableLLMs.value.find((l: any) => l.id === p.llm_config_id)
          const thinkingSupported = llm ? (llm.supports_reasoning ?? false) : (p.thinking?.supported ?? false)
          return {
            id: p.id,
            llm_config_id: p.llm_config_id,
            llm_parameters: normalizeLlmParametersShape(p.llm_parameters || {}),
            prompt_template_id: p.prompt_template_id ?? answer.prompt_template_id ?? undefined,
            thinking: { supported: thinkingSupported },
            is_default: p.is_default ?? false,
            model_display_name: p.model_display_name,
          }
        })
      } else if (answer.llm_config_id) {
        const llm = availableLLMs.value.find((l: any) => l.id === answer.llm_config_id)
        loadedPresets = [{
          id: 'preset-default',
          llm_config_id: answer.llm_config_id,
          llm_parameters: normalizeLlmParametersShape(answer.llm_parameters || {}),
          prompt_template_id: answer.prompt_template_id ?? undefined,
          thinking: { supported: llm?.supports_reasoning ?? false },
          is_default: true,
        }]
      }

      config.value = {
        answer_llm_config: {
          llm_config_id: answer.llm_config_id,
          llm_parameters: { ...(answer.llm_parameters || {}) },
          prompt_template_mode: answer.prompt_template_mode,
          prompt_template_id: answer.prompt_template_id,
          presets: loadedPresets,
        },
        intent_llm_config: {
          llm_config_id: intent.llm_config_id,
          llm_parameters: { ...(intent.llm_parameters || {}) },
          prompt_template_id: intent.prompt_template_id,
        },
        retrieval_config: {
          retrieve_n: retrieval.retrieve_n ?? RETRIEVAL_DEFAULTS.retrieve_n,
          top_k: retrieval.top_k ?? RETRIEVAL_DEFAULTS.top_k,
          similarity_threshold: retrieval.similarity_threshold ?? RETRIEVAL_DEFAULTS.similarity_threshold,
          enable_rerank: retrieval.enable_rerank ?? RETRIEVAL_DEFAULTS.enable_rerank,
          rerank_model_id: retrieval.rerank_model_id ?? undefined,
          rerank_top_n: retrieval.rerank_top_n ?? RETRIEVAL_DEFAULTS.rerank_top_n,
          rerank_threshold: retrieval.rerank_threshold ?? RETRIEVAL_DEFAULTS.rerank_threshold,
          // 向后兼容：旧字段 enable_bm25 → enable_hybrid_search
          enable_hybrid_search: retrieval.enable_hybrid_search ?? retrieval.enable_bm25 ?? RETRIEVAL_DEFAULTS.enable_hybrid_search,
          hybrid_fallback_strategy: retrieval.hybrid_fallback_strategy ?? RETRIEVAL_DEFAULTS.hybrid_fallback_strategy,
          query_expansion_enabled: retrieval.query_expansion_enabled ?? RETRIEVAL_DEFAULTS.query_expansion_enabled,
          query_expansion_count: retrieval.query_expansion_count ?? RETRIEVAL_DEFAULTS.query_expansion_count,
          expansion_scene: retrieval.expansion_scene
            ?? (retrieval.query_expansion_enabled ? { llm_config_id: undefined, llm_parameters: {} } : undefined),
          rewrite_scene: retrieval.rewrite_scene ?? { enabled: false, llm_config_id: undefined, llm_parameters: {}, prompt_template_id: undefined, prompt_template_mode: 'system' },
          enable_parent_context: retrieval.enable_parent_context ?? RETRIEVAL_DEFAULTS.enable_parent_context,
          parent_max_tokens: retrieval.parent_max_tokens ?? RETRIEVAL_DEFAULTS.parent_max_tokens,
          grading_scene: retrieval.grading_scene ?? undefined,
        },
        memory_config: {
          enabled: memory.enabled ?? MEMORY_DEFAULTS.enabled,
          related_top_n: memory.related_top_n ?? MEMORY_DEFAULTS.related_top_n,
          scan_limit_turns: memory.scan_limit_turns ?? MEMORY_DEFAULTS.scan_limit_turns,
          relevance_min_score: memory.relevance_min_score ?? MEMORY_DEFAULTS.relevance_min_score,
          dedup_threshold: memory.dedup_threshold ?? MEMORY_DEFAULTS.dedup_threshold,
          coreference_detection_enabled: memory.coreference_detection_enabled ?? MEMORY_DEFAULTS.coreference_detection_enabled,
          rewrite_context_min_score: memory.rewrite_context_min_score ?? MEMORY_DEFAULTS.rewrite_context_min_score,
          summary_scene: memory.summary_scene ?? undefined,
        }
      }
      enableRerank.value = config.value.retrieval_config.enable_rerank ?? false
      llmParameters.value = normalizeLlmParametersShape(answer.llm_parameters || {})
      intentLlmParameters.value = normalizeLlmParametersShape(intent.llm_parameters || {})
      const summaryScene = memory.summary_scene
      if (summaryScene?.enabled && summaryScene.llm_parameters) {
        summarySceneLlmParameters.value = normalizeLlmParametersShape(summaryScene.llm_parameters)
      } else {
        summarySceneLlmParameters.value = {}
      }
      const rewriteScene = retrieval.rewrite_scene
      if (rewriteScene?.enabled && rewriteScene.llm_parameters) {
        rewriteSceneLlmParameters.value = normalizeLlmParametersShape(rewriteScene.llm_parameters)
      } else {
        rewriteSceneLlmParameters.value = {}
      }
      const expansionScene = retrieval.expansion_scene
      if (expansionScene?.llm_config_id && expansionScene.llm_parameters) {
        expansionSceneLlmParameters.value = normalizeLlmParametersShape(expansionScene.llm_parameters)
      } else {
        expansionSceneLlmParameters.value = {}
      }
      const gradingScene = retrieval.grading_scene
      if (gradingScene?.enabled && gradingScene.llm_parameters) {
        gradingSceneLlmParameters.value = normalizeLlmParametersShape(gradingScene.llm_parameters)
      } else {
        gradingSceneLlmParameters.value = {}
      }
      // CRAG 纠错循环
      const cragData = retrieval.crag_config
      if (cragData) {
        ;(config.value.retrieval_config as any).crag_config = {
          enabled: cragData.enabled ?? false,
          max_correction_rounds: cragData.max_correction_rounds ?? 2,
        }
      } else {
        ;(config.value.retrieval_config as any).crag_config = undefined
      }
      originalConfig.value = JSON.parse(JSON.stringify(buildCurrentSnapshot()))
    } else {
      hasExistingConfig.value = false
      config.value = createEmptyConfig()
      enableRerank.value = false
      llmParameters.value = {}
      intentLlmParameters.value = {}
      summarySceneLlmParameters.value = {}
      rewriteSceneLlmParameters.value = {}
      expansionSceneLlmParameters.value = {}
      gradingSceneLlmParameters.value = {}
      originalConfig.value = JSON.parse(JSON.stringify(buildCurrentSnapshot()))
    }
  } catch (err) {
    console.error('加载配置失败:', err)
    error.value = '加载配置失败，请稍后重试'
  } finally {
    initialLoading.value = false
    // 延迟重置标志，确保 watch 不会在初始化时触发
    setTimeout(() => {
      isLoadingConfig.value = false
    }, 100)
  }
}

// 保存配置
const handleSave = async () => {
  loading.value = true
  error.value = ''

  const errors: string[] = []

  // 验证配置（按 Tab 分区）
  if (!hasExistingConfig.value) {
    // 应答 LLM 始终必须：至少有一个 preset 且每个 preset 都有 llm_config_id 和 prompt_template_id
    const ps = config.value.answer_llm_config.presets as any[]
    if (!ps || ps.length === 0) {
      errors.push('至少需要配置一个应答 LLM Preset')
    } else if (ps.some((p: any) => !p.llm_config_id)) {
      errors.push('所有应答 LLM Preset 都需要选择模型')
    } else if (ps.some((p: any) => !p.prompt_template_id)) {
      errors.push('所有应答 LLM Preset 都需要选择提示词模板')
    }
    // 摘要场景仅启用时必须
    const summaryScene = config.value.memory_config.summary_scene
    if (summaryScene?.enabled && !summaryScene.llm_config_id) {
      errors.push('摘要场景 LLM 模型')
    }
    // 重写场景仅启用时必须
    const rewriteScene = config.value.retrieval_config.rewrite_scene
    if (rewriteScene?.enabled && !rewriteScene.llm_config_id) {
      errors.push('重写场景 LLM 模型')
    }
    if (errors.length > 0) {
      error.value = `首次保存需完成以下配置：${errors.join('、')}`
      loading.value = false
      return
    }
  }

  const tabErrors: string[] = []

  if (activeTab.value === 'retrieval') {
    if (
      config.value.retrieval_config.top_k &&
      config.value.retrieval_config.retrieve_n &&
      config.value.retrieval_config.top_k > config.value.retrieval_config.retrieve_n
    ) {
      tabErrors.push('召回数量 K 不得超过向量检索候选数 N')
    }

    if (
      config.value.retrieval_config.rerank_top_n &&
      config.value.retrieval_config.top_k &&
      config.value.retrieval_config.rerank_top_n > config.value.retrieval_config.top_k
    ) {
      tabErrors.push('Rerank 返回数不得超过召回数量 K')
    }

    if (
      config.value.retrieval_config.similarity_threshold &&
      config.value.retrieval_config.rerank_threshold &&
      config.value.retrieval_config.rerank_threshold < config.value.retrieval_config.similarity_threshold
    ) {
      tabErrors.push('Rerank 阈值不得低于相似度阈值')
    }
  }

  if (activeTab.value === 'answer-llm') {
    const ps = config.value.answer_llm_config.presets as any[]
    if (!ps || ps.length === 0) tabErrors.push('至少需要配置一个应答 LLM Preset')
    else if (ps.some((p: any) => !p.llm_config_id)) tabErrors.push('所有应答 LLM Preset 都需要选择模型')
    else if (ps.some((p: any) => !p.prompt_template_id)) tabErrors.push('所有应答 LLM Preset 都需要选择提示词模板')
    const summaryScene = config.value.memory_config.summary_scene
    if (summaryScene?.enabled && !summaryScene.llm_config_id) {
      tabErrors.push('摘要场景：请选择摘要模型')
    }
  }

  if (activeTab.value === 'memory') {
    if (config.value.memory_config.scan_limit_turns < 1 || config.value.memory_config.scan_limit_turns > 10) {
      tabErrors.push('检索范围上限必须在 1-10 之间')
    }
    if (config.value.memory_config.related_top_n > config.value.memory_config.scan_limit_turns) {
      tabErrors.push('注入历史 Top-N 不得超过检索范围上限')
    }
  }

  if (tabErrors.length > 0) {
    error.value = tabErrors.join('；')
    loading.value = false
    return
  }

  try {
    const payload: any = {}
    if (!hasExistingConfig.value) {
      payload.answer_llm_config = buildAnswerLLMConfigPayload()
      payload.retrieval_config = buildRetrievalConfigPayload()
      payload.memory_config = {
        ...config.value.memory_config,
        summary_scene: buildSummaryScenePayload()
      }
    } else if (activeTab.value === 'answer-llm') {
      payload.answer_llm_config = buildAnswerLLMConfigPayload()
      payload.memory_config = {
        ...config.value.memory_config,
        summary_scene: buildSummaryScenePayload()
      }
    } else if (activeTab.value === 'logic-intent') {
      payload.intent_llm_config = buildIntentLLMConfigPayload()
    } else if (activeTab.value === 'retrieval') {
      payload.retrieval_config = {
        ...buildRetrievalConfigPayload()
      }
    } else if (activeTab.value === 'memory') {
      payload.memory_config = {
        ...config.value.memory_config,
        summary_scene: buildSummaryScenePayload()
      }
    }

    const res = await updateQAConfigDefaults(payload)

    if (res.success) {
      toastSuccess('配置保存成功')
      await loadCurrentConfig()
    } else {
      toastError(res.message || '保存失败')
    }
  } catch (err: any) {
    toastError(err.response?.data?.detail || err.response?.data?.message || '保存失败，请稍后重试')
  } finally {
    loading.value = false
  }
}

// 刷新配置
const confirmRefresh = async () => {
  loading.value = true
  error.value = ''

  try {
    await loadCurrentConfig()
  } catch (err: any) {
    toastError(err.response?.data?.detail || err.response?.data?.message || '刷新失败，请稍后重试')
  } finally {
    loading.value = false
  }
}

// 监听 LLM 选择变化：切到新 LLM 时清空 override（用户重新选择则不再继承上一个模型的覆盖参数）
watch(() => config.value.answer_llm_config.llm_config_id, (newId, oldId) => {
  if (newId !== oldId && !isLoadingConfig.value) {
    llmParameters.value = {}
  }
})

watch(() => config.value.memory_config.summary_scene?.llm_config_id, (newId, oldId) => {
  if (newId !== oldId && !isLoadingConfig.value) {
    summarySceneLlmParameters.value = {}
  }
})

watch(() => config.value.retrieval_config.rewrite_scene?.llm_config_id, (newId, oldId) => {
  if (newId !== oldId && !isLoadingConfig.value) {
    rewriteSceneLlmParameters.value = {}
  }
})

// 监听 Rerank 开关状态，同步到 config
watch(() => enableRerank.value, (newValue) => {
  config.value.retrieval_config.enable_rerank = newValue
  if (!newValue) {
    config.value.retrieval_config.rerank_model_id = undefined
  }
})

// 监听记忆开关：开启时补全未设置的默认值
watch(() => config.value.memory_config.enabled, (enabled) => {
  if (enabled) {
    const mc = config.value.memory_config
    if (mc.scan_limit_turns == null) mc.scan_limit_turns = MEMORY_DEFAULTS.scan_limit_turns
    if (mc.related_top_n == null) mc.related_top_n = MEMORY_DEFAULTS.related_top_n
    if (mc.relevance_min_score == null) mc.relevance_min_score = MEMORY_DEFAULTS.relevance_min_score
    if (mc.dedup_threshold == null) mc.dedup_threshold = MEMORY_DEFAULTS.dedup_threshold
    if (mc.coreference_detection_enabled == null) mc.coreference_detection_enabled = MEMORY_DEFAULTS.coreference_detection_enabled
    if (mc.rewrite_context_min_score == null) mc.rewrite_context_min_score = MEMORY_DEFAULTS.rewrite_context_min_score
  }
})

onMounted(async () => {
  // loadLLMs 先完成，确保 loadCurrentConfig 处理 presets 时 availableLLMs 已就绪
  await loadLLMs()
  await Promise.all([
    loadTemplates(),
    loadRerankModels(),
    loadCurrentConfig()
  ])
})
</script>

<style scoped>
.tooltip-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  position: relative;
}

.tooltip-icon::before {
  content: attr(title);
  position: absolute;
  left: 100%;
  top: 50%;
  transform: translateY(-50%);
  margin-left: 0.5rem;
  padding: 0.5rem 0.75rem;
  background-color: white;
  color: #111827;
  font-size: 0.875rem;
  font-weight: normal;
  border: 1px solid #d1d5db;
  border-radius: 0.5rem;
  white-space: normal;
  opacity: 0;
  visibility: hidden;
  pointer-events: none;
  transition: all 0.2s;
  z-index: 50;
  width: 12rem;
  box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);
}

.tooltip-icon:hover::before {
  opacity: 1;
  visibility: visible;
}

/* 滑块样式 */
input[type="range"] {
  -webkit-appearance: none;
  appearance: none;
  background: transparent;
}

input[type="range"]::-webkit-slider-thumb {
  -webkit-appearance: none;
  appearance: none;
  width: 16px;
  height: 16px;
  background: #fff;
  border: 2px solid #2563eb;
  border-radius: 50%;
  cursor: pointer;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
  margin-top: -6px;
}

input[type="range"]::-moz-range-thumb {
  width: 16px;
  height: 16px;
  background: #fff;
  border: 2px solid #2563eb;
  border-radius: 50%;
  cursor: pointer;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
}

input[type="range"]::-webkit-slider-thumb:hover {
  transform: scale(1.1);
}

input[type="range"]::-moz-range-thumb:hover {
  transform: scale(1.1);
}

/* 滑块轨道进度条 */
input[type="range"]::-webkit-slider-runnable-track {
  background: linear-gradient(to right, var(--progress-color, #3b82f6) 0%, var(--progress-color, #3b82f6) var(--progress, 0%), #e5e7eb var(--progress, 0%));
  border-radius: 4px;
  height: 4px;
}

input[type="range"]::-moz-range-track {
  background: linear-gradient(to right, var(--progress-color, #3b82f6) 0%, var(--progress-color, #3b82f6) var(--progress, 0%), #e5e7eb var(--progress, 0%));
  border-radius: 4px;
  height: 4px;
}

/* Rerank 滑块绿色进度条 */
input[type="range"].range-green {
  accent-color: #10b981 !important;
}

input[type="range"].range-green::-webkit-slider-thumb {
  border: 2px solid #10b981 !important;
}

input[type="range"].range-green::-moz-range-thumb {
  border: 2px solid #10b981 !important;
}

input[type="range"].range-green::-webkit-slider-runnable-track {
  background: linear-gradient(to right, var(--progress-color, #10b981) 0%, var(--progress-color, #10b981) var(--progress, 0%), #e5e7eb var(--progress, 0%)) !important;
}

input[type="range"].range-green::-moz-range-track {
  background: linear-gradient(to right, var(--progress-color, #10b981) 0%, var(--progress-color, #10b981) var(--progress, 0%), #e5e7eb var(--progress, 0%)) !important;
}

/* 青色滑块 */
input[type="range"].range-cyan {
  accent-color: #06b6d4 !important;
}

input[type="range"].range-cyan::-webkit-slider-thumb {
  border: 2px solid #06b6d4 !important;
}

input[type="range"].range-cyan::-moz-range-thumb {
  border: 2px solid #06b6d4 !important;
}

input[type="range"].range-cyan::-webkit-slider-runnable-track {
  background: linear-gradient(to right, var(--progress-color, #06b6d4) 0%, var(--progress-color, #06b6d4) var(--progress, 0%), #e5e7eb var(--progress, 0%)) !important;
}

input[type="range"].range-cyan::-moz-range-track {
  background: linear-gradient(to right, var(--progress-color, #06b6d4) 0%, var(--progress-color, #06b6d4) var(--progress, 0%), #e5e7eb var(--progress, 0%)) !important;
}

/* 靛蓝色滑块 */
input[type="range"].range-indigo {
  accent-color: #6366f1 !important;
}

input[type="range"].range-indigo::-webkit-slider-thumb {
  border: 2px solid #6366f1 !important;
}

input[type="range"].range-indigo::-moz-range-thumb {
  border: 2px solid #6366f1 !important;
}

input[type="range"].range-indigo::-webkit-slider-runnable-track {
  background: linear-gradient(to right, var(--progress-color, #6366f1) 0%, var(--progress-color, #6366f1) var(--progress, 0%), #e5e7eb var(--progress, 0%)) !important;
}

input[type="range"].range-indigo::-moz-range-track {
  background: linear-gradient(to right, var(--progress-color, #6366f1) 0%, var(--progress-color, #6366f1) var(--progress, 0%), #e5e7eb var(--progress, 0%)) !important;
}

/* 禁用状态 */
input[type="range"]:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

input[type="range"]:disabled::-webkit-slider-thumb {
  cursor: not-allowed;
}

input[type="range"]:disabled::-moz-range-thumb {
  cursor: not-allowed;
}

</style>
