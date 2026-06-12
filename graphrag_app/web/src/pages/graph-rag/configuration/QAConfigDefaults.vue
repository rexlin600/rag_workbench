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
              'px-4 py-2 text-sm font-semibold rounded-full transition-colors',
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
              <div class="min-w-0 space-y-3 xl:w-[65%] pl-8">

                <!-- 扫描上限 -->
                <div class="flex flex-nowrap items-center gap-3 overflow-x-auto">
                  <label class="text-sm font-medium text-gray-700 shrink-0">检索范围上限</label>
                  <input
                    v-model.number="config.memory_config.scan_limit_turns"
                    type="number"
                    min="1"
                    max="10"
                    class="w-20 px-2 py-1.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 text-sm"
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
                    class="w-20 px-2 py-1.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 text-sm"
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
                      <div class="flex-1 bg-gray-100 rounded-lg px-2 py-1.5 border border-gray-200">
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
                      <div class="flex-1 bg-purple-50 rounded-lg px-2 py-1.5 border border-purple-200">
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
                      <div class="flex-1 bg-purple-50 rounded-lg px-2 py-1.5 border border-purple-200">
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
                      <div class="flex-1 bg-purple-50 rounded-lg px-2 py-1.5 border border-purple-200">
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
                      <div class="flex-1 bg-purple-50 rounded-lg px-2 py-1.5 border border-purple-200">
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
                      <div class="flex-1 bg-amber-50 rounded-lg px-2 py-1.5 border border-amber-200">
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
                      <div class="flex-1 bg-indigo-50 rounded-lg px-2 py-1.5 border border-indigo-200">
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
                      <div class="flex-1 bg-indigo-50 rounded-lg px-2 py-1.5 border border-indigo-200">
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
                      <div class="flex-1 bg-blue-50 rounded-lg px-2 py-1.5 border border-blue-200">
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
                      <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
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
                          <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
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
                          <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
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
                          <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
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
                      <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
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
              <div class="w-[65%] min-w-0 space-y-6 pb-6">

                <!-- 阶段 1：查询预处理 -->
                <div class="space-y-2">
                  <div @click="stage1Expanded = !stage1Expanded" 
                       class="flex items-center justify-between cursor-pointer p-2 rounded-lg transition-all border border-transparent"
                       :class="stage1Expanded ? 'bg-amber-50 border-amber-100 shadow-sm' : 'bg-gray-50 hover:bg-gray-100 border-gray-100'">
                    <div class="flex items-center gap-3">
                      <div class="w-1 h-6 rounded-full transition-colors" :class="stage1Expanded ? 'bg-amber-500' : 'bg-gray-300'"></div>
                      <div>
                        <h3 class="text-[12px] font-bold uppercase tracking-wider flex items-center gap-2"
                            :class="stage1Expanded ? 'text-amber-800' : 'text-gray-500'">
                          阶段 1：查询预处理
                        </h3>
                        <p v-if="!stage1Expanded" class="text-[10px] text-gray-400 mt-0.5 font-normal lowercase">查询改写与语义扩展配置</p>
                      </div>
                    </div>
                    <div class="flex items-center gap-2">
                      <span v-if="!stage1Expanded" class="text-[10px] text-amber-600 bg-amber-100/50 px-1.5 py-0.5 rounded font-medium">点击展开配置</span>
                      <svg class="w-4 h-4 transition-transform duration-300" :class="stage1Expanded ? 'rotate-180 text-amber-500' : 'text-gray-400'" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" /></svg>
                    </div>
                  </div>
                  <div v-if="stage1Expanded" class="pl-8 space-y-3 mt-2 animate-in fade-in slide-in-from-left-1 duration-200">

                    <!-- 卡片 1：查询重写 -->
                    <div class="border rounded-xl p-3 transition-colors shadow-sm" 
                         :class="config.retrieval_config.rewrite_scene?.enabled ? 'border-amber-400 bg-amber-50/30 ring-1 ring-amber-400/10 shadow-sm' : 'border-dashed border-gray-300 bg-gray-50/30'">
                      <div class="flex items-center justify-between">
                        <div class="flex items-center gap-3">
                          <div class="w-7 h-7 rounded-lg flex items-center justify-center transition-opacity" :class="config.retrieval_config.rewrite_scene?.enabled ? 'bg-amber-100 text-amber-600' : 'bg-gray-100 text-gray-400 opacity-50'">
                            <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" /></svg>
                          </div>
                          <div>
                            <h4 class="text-sm font-semibold transition-colors" :class="config.retrieval_config.rewrite_scene?.enabled ? 'text-amber-700' : 'text-gray-400'">查询重写</h4>
                            <p class="text-xs text-gray-400 mt-0.5">独立 LLM 优化改写查询，提升检索效果</p>
                          </div>
                        </div>
                        <label class="relative inline-flex items-center cursor-pointer shrink-0">
                          <input type="checkbox" class="sr-only peer" :checked="config.retrieval_config.rewrite_scene?.enabled" @change="toggleRewriteScene(($event.target as HTMLInputElement).checked)">
                          <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-amber-300 rounded-full peer peer-checked:bg-amber-500"></div>
                          <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                        </label>
                      </div>
                      <div v-if="config.retrieval_config.rewrite_scene?.enabled" class="mt-3 pt-3 border-t border-amber-200/60">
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

                    <!-- 卡片 2：查询扩展 -->
                    <div class="border rounded-xl p-3 transition-colors shadow-sm" 
                         :class="config.retrieval_config.query_expansion_enabled ? 'border-cyan-400 bg-cyan-50/30 ring-1 ring-cyan-400/10 shadow-sm' : 'border-dashed border-gray-300 bg-gray-50/30'">
                      <div class="flex items-center justify-between">
                        <div class="flex items-center gap-3">
                          <div class="w-7 h-7 rounded-lg flex items-center justify-center transition-opacity" :class="config.retrieval_config.query_expansion_enabled ? 'bg-cyan-100 text-cyan-600' : 'bg-gray-100 text-gray-400 opacity-50'">
                            <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 12h8m-8 6h16" /></svg>
                          </div>
                          <div>
                            <h4 class="text-sm font-semibold transition-colors" :class="config.retrieval_config.query_expansion_enabled ? 'text-cyan-700' : 'text-gray-400'">查询扩展</h4>
                            <p class="text-xs text-gray-400 mt-0.5">独立 LLM 生成语义变体，多路 RRF 融合</p>
                          </div>
                        </div>
                        <label class="relative inline-flex items-center cursor-pointer shrink-0">
                          <input type="checkbox" class="sr-only peer" :checked="config.retrieval_config.query_expansion_enabled" @change="toggleQueryExpansion(($event.target as HTMLInputElement).checked)">
                          <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-cyan-300 rounded-full peer peer-checked:bg-cyan-500"></div>
                          <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                        </label>
                      </div>
                      <div v-if="config.retrieval_config.query_expansion_enabled" class="mt-3 pt-3 border-t border-cyan-200/60">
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
                              <label class="text-xs font-medium text-gray-700 shrink-0">变体数</label>
                              <input
                                v-model.number="config.retrieval_config.query_expansion_count"
                                type="number" min="1" max="4"
                                class="w-16 px-2 py-1 text-xs border border-gray-300 rounded-lg focus:ring-1 focus:ring-cyan-500 focus:border-cyan-500"
                              >
                              <span class="text-xs leading-6 text-cyan-600">
                                生成 {{ config.retrieval_config.query_expansion_count ?? 2 }} 个变体
                              </span>
                            </div>
                          </template>
                        </LLMSceneSelector>
                      </div>
                    </div>
                  </div>
                </div>

                <!-- 阶段 2：知识召回 -->
                <div class="space-y-2">
                  <div @click="stage2Expanded = !stage2Expanded" 
                       class="flex items-center justify-between cursor-pointer p-2 rounded-lg transition-all border border-transparent mt-4"
                       :class="stage2Expanded ? 'bg-blue-50 border-blue-100 shadow-sm' : 'bg-gray-50 hover:bg-gray-100 border-gray-100'">
                    <div class="flex items-center gap-3">
                      <div class="w-1 h-6 rounded-full transition-colors" :class="stage2Expanded ? 'bg-blue-500' : 'bg-gray-300'"></div>
                      <div>
                        <h3 class="text-[12px] font-bold uppercase tracking-wider flex items-center gap-2"
                            :class="stage2Expanded ? 'text-blue-800' : 'text-gray-500'">
                          阶段 2：知识召回
                        </h3>
                        <p v-if="!stage2Expanded" class="text-[10px] text-gray-400 mt-0.5 font-normal lowercase">向量检索与混合召回参数</p>
                      </div>
                    </div>
                    <div class="flex items-center gap-2">
                      <span v-if="!stage2Expanded" class="text-[10px] text-blue-600 bg-blue-100/50 px-1.5 py-0.5 rounded font-medium">点击展开配置</span>
                      <svg class="w-4 h-4 transition-transform duration-300" :class="stage2Expanded ? 'rotate-180 text-blue-500' : 'text-gray-400'" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" /></svg>
                    </div>
                  </div>
                  <div v-if="stage2Expanded" class="pl-8 space-y-3 mt-2 animate-in fade-in slide-in-from-left-1 duration-200">

                    <!-- 基础卡片：向量检索 -->
                    <div class="border border-blue-400 bg-blue-50/30 rounded-xl p-3 shadow-sm ring-1 ring-blue-400/10">
                      <div class="flex items-center gap-3 mb-4 transition-opacity">
                        <div class="w-7 h-7 rounded-lg bg-blue-100 text-blue-600 flex items-center justify-center">
                          <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" /></svg>
                        </div>
                        <div>
                          <h4 class="text-sm font-semibold text-blue-800">向量检索 (基础配置)</h4>
                          <p class="text-xs text-blue-600/80 mt-0.5">从向量库召回的基础参数设置</p>
                        </div>
                      </div>
                      <div class="grid grid-cols-2 md:grid-cols-4 gap-4 bg-white/60 p-3 rounded-lg border border-blue-100/50 shadow-inner">
                        <div class="flex flex-col gap-1">
                          <label class="text-[11px] font-medium text-blue-600/70 uppercase">候选数 Top-N</label>
                          <input v-model.number="config.retrieval_config.retrieve_n" type="number" min="10" max="1000" class="w-full px-2 py-1 border border-blue-200 rounded focus:ring-1 focus:ring-blue-400 focus:border-blue-400 text-sm outline-none">
                        </div>
                        <div class="flex flex-col gap-1">
                          <label class="text-[11px] font-medium text-blue-600/70 uppercase">召回数 Top-K</label>
                          <input v-model.number="config.retrieval_config.top_k" type="number" min="1" :max="config.retrieval_config.retrieve_n || 10" class="w-full px-2 py-1 border border-blue-200 rounded focus:ring-1 focus:ring-blue-400 focus:border-blue-400 text-sm outline-none">
                        </div>
                        <div class="flex flex-col gap-1 col-span-2">
                          <div class="flex justify-between items-center mb-1">
                             <label class="text-[11px] font-medium text-blue-600/70 uppercase">相似度阈值</label>
                             <span class="text-xs font-bold text-blue-600">{{ (config.retrieval_config.similarity_threshold || 0).toFixed(2) }}</span>
                          </div>
                          <input v-model.number="config.retrieval_config.similarity_threshold" type="range" min="0" max="1" step="0.01" class="w-full h-1.5 bg-blue-100 rounded-lg appearance-none cursor-pointer accent-blue-600" :style="getRangeStyle(config.retrieval_config.similarity_threshold, 0, 1, '#2563eb')">
                        </div>
                      </div>
                    </div>

                    <!-- 卡片 3：BM25 混合检索 -->
                    <div class="border rounded-xl p-3 transition-colors shadow-sm" 
                         :class="config.retrieval_config.enable_hybrid_search ? 'border-indigo-400 bg-indigo-50/30 ring-1 ring-indigo-400/10 shadow-sm' : 'border-dashed border-gray-300 bg-gray-50/30'">
                      <div class="flex items-center justify-between">
                        <div class="flex items-center gap-3">
                          <div class="w-7 h-7 rounded-lg flex items-center justify-center transition-opacity" :class="config.retrieval_config.enable_hybrid_search ? 'bg-indigo-100 text-indigo-600' : 'bg-gray-100 text-gray-400 opacity-50'">
                            <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" /></svg>
                          </div>
                          <div>
                            <h4 class="text-sm font-semibold transition-colors" :class="config.retrieval_config.enable_hybrid_search ? 'text-indigo-700' : 'text-gray-400'">BM25 混合检索</h4>
                            <p class="text-xs text-gray-400 mt-0.5">稀疏与稠密向量并行召回，服务端 RRF 融合</p>
                          </div>
                        </div>
                        <label class="relative inline-flex items-center cursor-pointer shrink-0">
                          <input v-model="config.retrieval_config.enable_hybrid_search" type="checkbox" class="sr-only peer">
                          <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-indigo-300 rounded-full peer peer-checked:bg-indigo-500"></div>
                          <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                        </label>
                      </div>
                      <div v-if="config.retrieval_config.enable_hybrid_search" class="mt-3 pt-3 border-t border-indigo-200/60 flex flex-wrap items-center gap-3">
                        <label class="text-xs font-medium text-gray-700 shrink-0">降级策略</label>
                        <select v-model="config.retrieval_config.hybrid_fallback_strategy" class="px-2 py-1 text-xs border border-gray-300 rounded-lg focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500">
                          <option value="dense_only">静默降级为纯向量检索（推荐）</option>
                          <option value="reject">不支持时直接报错</option>
                        </select>
                        <span class="text-[10px] text-gray-400">当前向量库不支持混合检索时的处理方式</span>
                      </div>
                    </div>
                  </div>
                </div>

                <!-- 阶段 3：精排与后处理 -->
                <div class="space-y-2">
                  <div @click="stage3Expanded = !stage3Expanded" 
                       class="flex items-center justify-between cursor-pointer p-2 rounded-lg transition-all border border-transparent mt-4"
                       :class="stage3Expanded ? 'bg-green-50 border-green-100 shadow-sm' : 'bg-gray-50 hover:bg-gray-100 border-gray-100'">
                    <div class="flex items-center gap-3">
                      <div class="w-1 h-6 rounded-full transition-colors" :class="stage3Expanded ? 'bg-green-500' : 'bg-gray-300'"></div>
                      <div>
                        <h3 class="text-[12px] font-bold uppercase tracking-wider flex items-center gap-2"
                            :class="stage3Expanded ? 'text-green-800' : 'text-gray-500'">
                          阶段 3：精排与后处理
                        </h3>
                        <p v-if="!stage3Expanded" class="text-[10px] text-gray-400 mt-0.5 font-normal lowercase">Rerank 排序与文档分级质量控制</p>
                      </div>
                    </div>
                    <div class="flex items-center gap-2">
                      <span v-if="!stage3Expanded" class="text-[10px] text-green-600 bg-green-100/50 px-1.5 py-0.5 rounded font-medium">点击展开配置</span>
                      <svg class="w-4 h-4 transition-transform duration-300" :class="stage3Expanded ? 'rotate-180 text-green-500' : 'text-gray-400'" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" /></svg>
                    </div>
                  </div>
                  <div v-if="stage3Expanded" class="pl-8 space-y-3 mt-2 animate-in fade-in slide-in-from-left-1 duration-200">

                    <!-- 卡片 5：Rerank 精排 -->
                    <div class="border rounded-xl p-3 transition-colors shadow-sm" 
                         :class="enableRerank ? 'border-green-400 bg-green-50/30 ring-1 ring-green-400/10 shadow-sm' : 'border-dashed border-gray-300 bg-gray-50/30'">
                      <div class="flex items-center justify-between">
                        <div class="flex items-center gap-3">
                          <div class="w-7 h-7 rounded-lg flex items-center justify-center transition-opacity" :class="enableRerank ? 'bg-green-100 text-green-600' : 'bg-gray-100 text-gray-400 opacity-50'">
                            <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 16V4m0 0L3 8m4-4l4 4m6 0v12m0 0l4-4m-4 4l-4-4" /></svg>
                          </div>
                          <div>
                            <h4 class="text-sm font-semibold transition-colors" :class="enableRerank ? 'text-green-700' : 'text-gray-400'">Rerank 精排</h4>
                            <p class="text-xs text-gray-400 mt-0.5">调用重排序模型，过滤无关内容并输出高相关性结果</p>
                          </div>
                        </div>
                        <label class="relative inline-flex items-center cursor-pointer shrink-0">
                          <input v-model="enableRerank" type="checkbox" class="sr-only peer">
                          <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-green-300 rounded-full peer peer-checked:bg-green-500"></div>
                          <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                        </label>
                      </div>
                      <div v-if="enableRerank" class="mt-3 pt-3 border-t border-green-200/60 flex flex-wrap items-center gap-3 bg-white/40 p-3 rounded-lg border border-green-50">
                        <label class="text-xs font-medium text-gray-700">模型</label>
                        <select v-model.number="config.retrieval_config.rerank_model_id" class="w-48 px-2 py-1 text-xs border border-gray-300 rounded-lg focus:ring-1 focus:ring-green-500 focus:border-green-500" :disabled="loadingRerankModels">
                          <option :value="undefined">{{ loadingRerankModels ? '加载中' : '请选择模型' }}</option>
                          <option v-for="model in availableRerankModels" :key="model.id" :value="model.id">{{ rerankModelLabel(model) }}</option>
                        </select>

                        <label class="text-xs font-medium text-gray-700 ml-2">返回条数</label>
                        <input v-model.number="config.retrieval_config.rerank_top_n" type="number" min="1" :max="config.retrieval_config.top_k || 5" class="w-16 px-2 py-1 text-xs border border-gray-300 rounded-lg focus:ring-1 focus:ring-green-500 focus:border-green-500">

                        <label class="text-[11px] font-semibold text-green-600 ml-2 uppercase">阈值</label>
                        <input v-model.number="config.retrieval_config.rerank_threshold" type="range" min="0" max="1" step="0.01" class="w-20 h-1 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-green-600" :style="getRangeStyle(config.retrieval_config.rerank_threshold, 0, 1, '#10b981')">
                        <span class="text-xs font-semibold text-green-600 w-8">{{ (config.retrieval_config.rerank_threshold || 0).toFixed(2) }}</span>
                      </div>
                    </div>

                    <!-- 卡片 6：父块上下文注入 -->
                    <div class="border rounded-xl p-3 transition-colors shadow-sm" 
                         :class="config.retrieval_config.enable_parent_context ? 'border-sky-400 bg-sky-50/30 ring-1 ring-sky-400/10 shadow-sm' : 'border-dashed border-gray-300 bg-gray-50/30'">
                      <div class="flex items-center justify-between">
                        <div class="flex items-center gap-3">
                          <div class="w-7 h-7 rounded-lg flex items-center justify-center transition-opacity" :class="config.retrieval_config.enable_parent_context ? 'bg-sky-100 text-sky-600' : 'bg-gray-100 text-gray-400 opacity-50'">
                            <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 8V6a2 2 0 012-2h2M4 16v2a2 2 0 002 2h2m8-16h2a2 2 0 012 2v2m-4 12h2a2 2 0 002-2v-2" /></svg>
                          </div>
                          <div>
                            <h4 class="text-sm font-semibold transition-colors" :class="config.retrieval_config.enable_parent_context ? 'text-sky-700' : 'text-gray-400'">父块上下文注入 (Small-to-Big)</h4>
                            <p class="text-xs text-gray-400 mt-0.5">命中子块后注入完整父块提升回答忠实度</p>
                          </div>
                        </div>
                        <label class="relative inline-flex items-center cursor-pointer shrink-0">
                          <input v-model="config.retrieval_config.enable_parent_context" type="checkbox" class="sr-only peer">
                          <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-sky-300 rounded-full peer peer-checked:bg-sky-500"></div>
                          <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                        </label>
                      </div>
                      <div v-if="config.retrieval_config.enable_parent_context" class="mt-3 pt-3 border-t border-sky-200/60 flex flex-wrap items-center gap-3">
                        <label class="text-xs font-medium text-gray-700 shrink-0">父块 Token 上限</label>
                        <input v-model.number="config.retrieval_config.parent_max_tokens" type="number" min="512" max="64000" step="512" class="w-20 px-2 py-1 text-xs border border-gray-300 rounded-lg focus:ring-1 focus:ring-sky-500 focus:border-sky-500">
                        <span class="text-[10px] text-gray-400">单个父块超过此上限将被截断</span>
                      </div>
                    </div>

                    <!-- 卡片 8：上下文压缩 -->
                    <div class="border rounded-xl p-3 transition-colors shadow-sm"
                         :class="config.retrieval_config.compression_scene?.enabled ? 'border-violet-400 bg-violet-50/30 ring-1 ring-violet-400/10 shadow-sm' : 'border-dashed border-gray-300 bg-gray-50/30'">
                      <div class="flex items-center justify-between">
                        <div class="flex items-center gap-3">
                          <div class="w-7 h-7 rounded-lg flex items-center justify-center transition-opacity" :class="config.retrieval_config.compression_scene?.enabled ? 'bg-violet-100 text-violet-600' : 'bg-gray-100 text-gray-400 opacity-50'">
                            <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 4h13M3 8h9m-9 4h6m4 0l4-4m0 0l4 4m-4-4v12"/></svg>
                          </div>
                          <div>
                            <h4 class="text-sm font-semibold transition-colors" :class="config.retrieval_config.compression_scene?.enabled ? 'text-violet-700' : 'text-gray-400'">上下文压缩</h4>
                            <p class="text-xs text-gray-400 mt-0.5">喂给 LLM 前过滤 chunk 无关段落，减少 token 消耗 30-50%</p>
                          </div>
                        </div>
                        <label class="relative inline-flex items-center cursor-pointer shrink-0">
                          <input type="checkbox" class="sr-only peer" :checked="config.retrieval_config.compression_scene?.enabled ?? false" @change="toggleCompressionScene(($event.target as HTMLInputElement).checked)">
                          <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-violet-300 rounded-full peer peer-checked:bg-violet-500"></div>
                          <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                        </label>
                      </div>

                      <div v-if="config.retrieval_config.compression_scene?.enabled" class="mt-3 pt-3 border-t border-violet-200/60 space-y-3">
                        <!-- 模式选择 -->
                        <div class="flex items-center gap-3">
                          <label class="text-xs font-medium text-gray-700 shrink-0">压缩模式</label>
                          <div class="flex gap-1">
                            <button type="button" @click="config.retrieval_config.compression_scene!.mode = 'embedding'"
                                    class="px-3 py-1 text-xs rounded-md border transition-colors"
                                    :class="config.retrieval_config.compression_scene!.mode !== 'llm' ? 'bg-violet-500 text-white border-violet-500' : 'bg-white text-gray-500 border-gray-200 hover:border-violet-300'">
                              Embedding
                            </button>
                            <button type="button" @click="config.retrieval_config.compression_scene!.mode = 'llm'"
                                    class="px-3 py-1 text-xs rounded-md border transition-colors"
                                    :class="config.retrieval_config.compression_scene!.mode === 'llm' ? 'bg-violet-500 text-white border-violet-500' : 'bg-white text-gray-500 border-gray-200 hover:border-violet-300'">
                              LLM
                            </button>
                          </div>
                          <span class="text-[11px] text-gray-400">
                            <template v-if="config.retrieval_config.compression_scene!.mode !== 'llm'">余弦相似度段落过滤，低延迟</template>
                            <template v-else>LLM 精准抽取，高质量</template>
                          </span>
                        </div>

                        <!-- Embedding 模式参数 -->
                        <div v-if="config.retrieval_config.compression_scene!.mode !== 'llm'" class="bg-white/60 p-3 rounded-lg border border-violet-100 flex flex-wrap items-center gap-3">
                          <label class="text-xs font-medium text-gray-700 shrink-0">相似度阈值</label>
                          <input v-model.number="config.retrieval_config.compression_scene!.similarity_threshold"
                                 type="range" min="0" max="1" step="0.01"
                                 class="w-24 h-1 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-violet-600"
                                 :style="getRangeStyle(config.retrieval_config.compression_scene!.similarity_threshold, 0, 1, '#7c3aed')">
                          <span class="text-xs font-semibold text-violet-600 w-8">{{ (config.retrieval_config.compression_scene!.similarity_threshold ?? 0.3).toFixed(2) }}</span>
                          <label class="text-xs font-medium text-gray-700 ml-2 shrink-0">最少保留段落数</label>
                          <input v-model.number="config.retrieval_config.compression_scene!.min_segments"
                                 type="number" min="1" max="10"
                                 class="w-16 px-2 py-1 text-xs border border-gray-300 rounded-lg focus:ring-1 focus:ring-violet-500 focus:border-violet-500">
                        </div>

                        <!-- LLM 模式参数 -->
                        <div v-if="config.retrieval_config.compression_scene!.mode === 'llm'" class="bg-white/60 p-3 rounded-lg border border-violet-100">
                          <LLMSceneSelector
                            v-model:llm-config-id="config.retrieval_config.compression_scene!.llm_config_id"
                            v-model:params="compressionSceneLlmParametersEditor"
                            v-model:prompt-template-id="config.retrieval_config.compression_scene!.prompt_template_id"
                            :show-prompt-template="true"
                            :llm-list="availableLLMs"
                            :template-list="availableTemplates"
                            :loading-llm="loadingLLMs"
                            :loading-templates="loadingTemplates"
                            @parse-error="compressionSceneLlmParseError = $event"
                          />
                          <div class="mt-3 flex items-center gap-3">
                            <label class="text-xs font-medium text-gray-700 shrink-0">每 chunk 最大 Token</label>
                            <input v-model.number="config.retrieval_config.compression_scene!.max_extracted_tokens"
                                   type="number" min="50" max="2000" step="50"
                                   class="w-20 px-2 py-1 text-xs border border-gray-300 rounded-lg focus:ring-1 focus:ring-violet-500 focus:border-violet-500">
                            <span class="text-[10px] text-gray-400">LLM 从每个 chunk 中抽取的最大 token 数</span>
                          </div>
                        </div>
                      </div>
                    </div>

                    <!-- 卡片 7：文档分级与纠错 (CRAG) -->
                    <div class="border rounded-xl p-3 transition-colors shadow-sm" 
                         :class="config.retrieval_config.grading_scene?.enabled ? 'border-amber-400 bg-amber-50/30 ring-1 ring-amber-400/10 shadow-sm' : 'border-dashed border-gray-300 bg-gray-50/30'">
                      <div class="flex items-center justify-between">
                        <div class="flex items-center gap-3">
                          <div class="w-7 h-7 rounded-lg flex items-center justify-center transition-opacity" :class="config.retrieval_config.grading_scene?.enabled ? 'bg-amber-100 text-amber-600' : 'bg-gray-100 text-gray-400 opacity-50'">
                            <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4" /></svg>
                          </div>
                          <div>
                            <h4 class="text-sm font-semibold transition-colors" :class="config.retrieval_config.grading_scene?.enabled ? 'text-amber-700' : 'text-gray-400'">文档分级与纠错 (CRAG)</h4>
                            <p class="text-xs text-gray-400 mt-0.5">三档分流：相关→正常生成，部分相关→加免责生成，全无关→激活纠错循环重新检索</p>
                          </div>
                        </div>
                        <label class="relative inline-flex items-center cursor-pointer shrink-0">
                          <input type="checkbox" class="sr-only peer" :checked="config.retrieval_config.grading_scene?.enabled ?? false" @change="toggleGradingScene(($event.target as HTMLInputElement).checked)">
                          <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-amber-300 rounded-full peer peer-checked:bg-amber-500"></div>
                          <div class="absolute top-0.5 left-0.5 bg-white border border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-transparent shadow-sm"></div>
                        </label>
                      </div>

                      <div v-if="config.retrieval_config.grading_scene?.enabled" class="mt-3 pt-3 border-t border-amber-200/60 space-y-3">
                        <!-- 基础分级配置 -->
                        <div class="bg-white/60 p-3 rounded-lg border border-amber-100">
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
                        </div>

                        <!-- CRAG 纠错循环 -->
                        <div class="bg-red-50/30 p-3 rounded-lg border border-red-100">
                          <div class="flex items-center justify-between mb-2">
                            <div class="flex items-center gap-2">
                              <svg class="w-3.5 h-3.5 text-red-500" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" /></svg>
                              <h5 class="text-xs font-semibold text-red-600">CRAG 纠错循环</h5>
                            </div>
                            <label class="relative inline-flex items-center cursor-pointer shrink-0">
                              <input type="checkbox" class="sr-only peer" :checked="cragEnabled" @change="cragEnabled = ($event.target as HTMLInputElement).checked">
                              <div class="w-9 h-5 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-red-300 rounded-full peer peer-checked:bg-red-500"></div>
                              <div class="absolute top-[2px] left-[2px] bg-white border border-gray-300 rounded-full h-4 w-4 transition-all peer-checked:translate-x-4 peer-checked:border-transparent shadow-sm"></div>
                            </label>
                          </div>
                          <p class="text-[11px] text-gray-500 mb-2">当触发兜底条件时，不直接回复，而是执行「查询重写 + 重新检索」的循环。</p>

                          <div v-if="cragEnabled" class="flex flex-col gap-2 mt-2 pt-2 border-t border-red-100/50">
                            <div class="flex items-center gap-3">
                              <label class="text-xs text-gray-700 font-medium">最大纠错轮次</label>
                              <div class="flex gap-1">
                                <button v-for="n in [1, 2, 3, 4, 5]" :key="n" type="button" @click="(config.retrieval_config as any).crag_config.max_correction_rounds = n" 
                                        class="w-6 h-6 rounded text-[11px] font-medium border transition-colors" 
                                        :class="(config.retrieval_config as any).crag_config?.max_correction_rounds === n ? 'bg-red-500 text-white border-red-500' : 'bg-white text-gray-500 border-gray-200 hover:border-red-300'">
                                  {{ n }}
                                </button>
                              </div>
                            </div>
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>

                <!-- 配置说明 -->
                <div class="rounded-xl border border-gray-200 bg-gray-50 p-4 mt-6">
                  <p class="mb-2 text-[13px] font-semibold text-gray-600">配置说明</p>
                  <div class="grid grid-cols-2 gap-x-4 gap-y-2 text-[12px] leading-5 text-gray-500">
                    <p>• <strong>查询重写</strong>: LLM 优化改写查询，提升检索精度</p>
                    <p>• <strong>查询扩展</strong>: 生成语义变体，多路检索后 RRF 融合</p>
                    <p>• <strong>N / K</strong>: 检索候选数 / 最终返回数量 (K ≤ N)</p>
                    <p>• <strong>相似度阈值</strong>: 0 = 不过滤</p>
                    <p>• <strong>混合检索</strong>: 需向量库支持（如 Milvus / DashVector）</p>
                    <p>• <strong>Rerank</strong>: 重排序提高相关性，会增加部分延迟</p>
                    <p>• <strong>上下文压缩</strong>: Embedding 余弦相似度段落过滤（低延迟）/ LLM 精准抽取（高质量），喂给 LLM 前减少 token 消耗</p>
                  </div>
                </div>
              </div>

              <!-- 右侧：检索执行流程 -->
              <div class="shrink-0 xl:w-[35%]">
                <div class="sticky top-6 rounded-xl border border-gray-200 bg-gradient-to-b from-gray-50 to-white p-4">
                  <h4 class="mb-3 text-[15px] font-bold text-gray-700 text-center">检索执行流程</h4>
                  <div class="flex flex-col items-center">

                    <!-- 起点 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-gray-600 flex items-center justify-center shrink-0">
                        <svg class="w-3.5 h-3.5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 11c0 3.517-1.009 6.799-2.753 9.571m-3.44-2.04l.054-.09A10.003 10.003 0 0012 3c1.268 0 2.39.234 3.468.657m-3.468 2.343L12 6m0 14a8.967 8.967 0 01-3.064-1.536M12 14v4M12 14a2 2 0 100-4 2 2 0 000 4z" />
                        </svg>
                      </div>
                      <div class="flex-1 bg-gray-100 rounded-lg px-2 py-1.5 border border-gray-200">
                        <p class="text-sm font-semibold text-gray-700">检索输入</p>
                        <p class="text-[13px] leading-5 text-gray-500">原始问题或经过「记忆消解」后的重写问题</p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- Phase 1: 查询预处理 -->
                    <div class="w-full mb-1">
                      <span class="text-[11px] font-semibold rounded px-2 py-0.5 transition-colors"
                            :class="flowStep1Active ? 'text-amber-600 bg-amber-50 border border-amber-200' : 'text-gray-400 bg-gray-50 border border-gray-200'">阶段一：查询预处理</span>
                    </div>

                    <!-- 查询重写/扩展 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full flex items-center justify-center shrink-0 transition-colors"
                           :class="flowStep1Active ? 'bg-amber-500' : 'bg-gray-300'">
                        <span class="text-xs font-bold text-white">1</span>
                      </div>
                      <div class="flex-1 rounded-lg px-2 py-1.5 border transition-colors"
                           :class="flowStep1Active ? 'bg-amber-50 border-amber-200' : 'bg-gray-50 border-gray-200'">
                        <p class="text-sm font-semibold transition-colors"
                           :class="flowStep1Active ? 'text-amber-700' : 'text-gray-400'">查询改写与扩展</p>
                        <p class="text-[13px] leading-5 transition-colors"
                           :class="flowStep1Active ? 'text-amber-600' : 'text-gray-400'">
                          <span v-if="config.retrieval_config.rewrite_scene?.enabled">执行「查询重写」优化意图；</span>
                          <span v-if="config.retrieval_config.query_expansion_enabled">生成 {{ config.retrieval_config.query_expansion_count }} 个语义变体，开启多路检索。</span>
                          <span v-if="!config.retrieval_config.rewrite_scene?.enabled && !config.retrieval_config.query_expansion_enabled">未开启，直接进入检索。</span>
                        </p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- Phase 2: 知识召回 -->
                    <div class="w-full mb-1">
                      <span class="text-[11px] font-semibold text-blue-600 bg-blue-50 border border-blue-200 rounded px-2 py-0.5">阶段二：知识召回与融合</span>
                    </div>

                    <!-- 召回执行 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-blue-500 flex items-center justify-center shrink-0">
                        <span class="text-xs font-bold text-white">2</span>
                      </div>
                      <div class="flex-1 bg-blue-50 rounded-lg px-2 py-1.5 border border-blue-200">
                        <p class="text-sm font-semibold text-blue-700">多路并行召回</p>
                        <p class="text-[13px] leading-5 text-blue-600">
                          并发执行向量检索{{ config.retrieval_config.enable_hybrid_search ? '与 BM25 检索' : '' }}；
                          每路取 Top-{{ config.retrieval_config.retrieve_n }} 候选。
                        </p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- RRF 融合 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-blue-500 flex items-center justify-center shrink-0">
                        <span class="text-xs font-bold text-white">3</span>
                      </div>
                      <div class="flex-1 bg-blue-50 rounded-lg px-2 py-1.5 border border-blue-200">
                        <p class="text-sm font-semibold text-blue-700">RRF 融合去重</p>
                        <p class="text-[13px] leading-5 text-blue-600">合并多路结果，计算互惠排名分数，保留 Top-{{ config.retrieval_config.retrieve_n }} 候选池。</p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- Phase 3: 精排与处理 -->
                    <div class="w-full mb-1">
                      <span class="text-[11px] font-semibold rounded px-2 py-0.5 transition-colors"
                            :class="enableRerank || config.retrieval_config.enable_parent_context || config.retrieval_config.grading_scene?.enabled || config.retrieval_config.compression_scene?.enabled
                              ? 'text-green-600 bg-green-50 border border-green-200'
                              : 'text-gray-400 bg-gray-50 border border-gray-200'">阶段三：精排与后处理</span>
                    </div>

                    <!-- Rerank -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full flex items-center justify-center shrink-0 transition-colors"
                           :class="enableRerank ? 'bg-green-500' : 'bg-gray-300'">
                        <span class="text-xs font-bold text-white">4</span>
                      </div>
                      <div class="flex-1 rounded-lg px-2 py-1.5 border transition-colors"
                           :class="enableRerank ? 'bg-green-50 border-green-200' : 'bg-gray-50 border-gray-200'">
                        <div class="flex items-center justify-between">
                          <p class="text-sm font-semibold transition-colors"
                             :class="enableRerank ? 'text-green-700' : 'text-gray-400'">Rerank 重排序</p>
                          <span v-if="enableRerank" class="text-[10px] text-green-500 font-bold uppercase">ACTIVE</span>
                          <span v-else class="text-[10px] text-gray-400 font-bold uppercase">SKIP</span>
                        </div>
                        <p class="text-[13px] leading-5 transition-colors"
                           :class="enableRerank ? 'text-green-600' : 'text-gray-400'">
                          <span v-if="enableRerank">调用精排模型，筛选 Top-{{ config.retrieval_config.rerank_top_n }} 核心结果。</span>
                          <span v-else>未开启精排，直接截取 Top-{{ config.retrieval_config.top_k }}。</span>
                        </p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- 父块注入 -->
                    <div v-if="config.retrieval_config.enable_parent_context" class="w-full">
                      <div class="flex items-center gap-2 w-full">
                        <div class="w-7 h-7 rounded-full bg-sky-500 flex items-center justify-center shrink-0">
                          <span class="text-xs font-bold text-white">5</span>
                        </div>
                        <div class="flex-1 bg-sky-50 rounded-lg px-2 py-1.5 border border-sky-200">
                          <p class="text-sm font-semibold text-sky-700">父块上下文注入</p>
                          <p class="text-[13px] leading-5 text-sky-600">将命中子块替换为完整父块（单块上限: {{ config.retrieval_config.parent_max_tokens }} tokens）。</p>
                        </div>
                      </div>
                      <svg class="w-4 h-5 text-gray-400 my-0.5 mx-auto" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>
                    </div>

                    <!-- CRAG -->
                    <div v-if="config.retrieval_config.grading_scene?.enabled" class="w-full">
                      <div class="flex items-center gap-2 w-full">
                        <div class="w-7 h-7 rounded-full bg-amber-500 flex items-center justify-center shrink-0">
                          <span class="text-xs font-bold text-white">6</span>
                        </div>
                        <div class="flex-1 bg-amber-50 rounded-lg px-2 py-1.5 border border-amber-200">
                          <p class="text-sm font-semibold text-amber-700">文档分级与纠错 (CRAG)</p>
                          <p class="text-[13px] leading-5 text-amber-600">
                            相关→正常生成；部分相关→加免责前缀生成；
                            <span v-if="cragEnabled">全无关→纠错重检（最多 {{ (config.retrieval_config as any).crag_config?.max_correction_rounds }} 轮）。</span>
                            <span v-else>全无关→直接兜底回复。</span>
                          </p>
                        </div>
                      </div>
                      <svg class="w-4 h-5 text-gray-400 my-0.5 mx-auto" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>
                    </div>

                    <!-- 上下文压缩 -->
                    <div v-if="config.retrieval_config.compression_scene?.enabled" class="w-full">
                      <div class="flex items-center gap-2 w-full">
                        <div class="w-7 h-7 rounded-full bg-violet-500 flex items-center justify-center shrink-0">
                          <span class="text-xs font-bold text-white">7</span>
                        </div>
                        <div class="flex-1 bg-violet-50 rounded-lg px-2 py-1.5 border border-violet-200">
                          <p class="text-sm font-semibold text-violet-700">上下文压缩</p>
                          <p class="text-[13px] leading-5 text-violet-600">
                            <template v-if="config.retrieval_config.compression_scene!.mode !== 'llm'">
                              Embedding 相似度过滤（阈值 {{ (config.retrieval_config.compression_scene!.similarity_threshold ?? 0.3).toFixed(2) }}），每 chunk 至少保留 {{ config.retrieval_config.compression_scene!.min_segments ?? 1 }} 段。
                            </template>
                            <template v-else>
                              LLM 精准抽取（每 chunk 限 {{ config.retrieval_config.compression_scene!.max_extracted_tokens ?? 300 }} tokens）。
                            </template>
                          </p>
                        </div>
                      </div>
                      <svg class="w-4 h-5 text-gray-400 my-0.5 mx-auto" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>
                    </div>

                    <!-- 输出 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-blue-500 flex items-center justify-center shrink-0">
                        <svg class="w-3.5 h-3.5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
                        </svg>
                      </div>
                      <div class="flex-1 bg-blue-50 rounded-lg px-2 py-1.5 border border-blue-200">
                        <p class="text-sm font-semibold text-blue-700">最终 Context 注入 LLM</p>
                        <p class="text-[13px] leading-5 text-blue-600">完成检索管线，进入生成阶段。</p>
                      </div>
                    </div>
                  </div>

                  <div class="mt-4 pt-3 border-t border-gray-200">
                    <p class="text-[13px] leading-6 text-gray-500">
                      <span class="font-semibold text-gray-600">多路并行：</span>向量检索与 BM25（若开启）在阶段二并行执行，提升吞吐量。<br>
                      <span class="font-semibold text-gray-600">RRF 融合：</span>采用互惠排名融合算法，消除不同打分量级的差异。<br>
                      <span class="font-semibold text-gray-600">Rerank：</span>由专门的 Cross-Encoder 模型执行，计算 Query 与 Chunk 的真实相关性。<br>
                      <span v-if="config.retrieval_config.enable_parent_context" class="font-semibold text-gray-600">Small-to-Big：</span><span v-if="config.retrieval_config.enable_parent_context">通过子块命中保证召回率，通过父块注入保证语义完整性。<br></span>
                      <span v-if="config.retrieval_config.compression_scene?.enabled" class="font-semibold text-gray-600">上下文压缩：</span><span v-if="config.retrieval_config.compression_scene?.enabled">{{ config.retrieval_config.compression_scene!.mode !== 'llm' ? 'Embedding 相似度过滤，使用会话 embedding 模型，零额外配置。' : 'LLM 逐 chunk 并发抽取，fail-open 保障流程稳定。' }}</span>
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </section>

          <!-- 辅助 LLM 配置 -->
          <section v-show="activeTab === 'auxiliary-llm'" class="rounded-xl border border-gray-200 bg-white p-6 shadow-sm">
            <div class="mb-5">
              <h3 class="text-lg font-bold text-violet-600 flex items-center gap-2">
                <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 3H5a2 2 0 00-2 2v4m6-6h10a2 2 0 012 2v4M9 3v18m0 0h10a2 2 0 002-2V9M9 21H5a2 2 0 01-2-2V9m0 0h18" />
                </svg>
                辅助 LLM 配置
              </h3>
              <p class="text-xs text-gray-500 mt-1">独立于核心问答的辅助 LLM，按需配置。未指定时自动降级沿用核心应答模型。</p>
            </div>

            <div class="space-y-3">

              <!-- 意图识别 -->
              <div class="rounded-xl border border-gray-200 overflow-hidden">
                <button
                  type="button"
                  class="w-full flex items-center justify-between px-4 py-3 bg-gray-50 hover:bg-gray-100 transition-colors text-left"
                  @click="auxExpanded.intent = !auxExpanded.intent"
                >
                  <div class="flex items-center gap-3">
                    <div class="w-8 h-8 rounded-lg bg-amber-100 flex items-center justify-center shrink-0">
                      <svg class="w-4 h-4 text-amber-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
                      </svg>
                    </div>
                    <div>
                      <p class="text-sm font-semibold text-gray-800">意图识别（Intent）</p>
                      <p class="text-xs text-gray-500 mt-0.5">
                        {{ config.fast_llm_config.intent.llm_config_id
                          ? (availableLLMs.find(l => l.id === config.fast_llm_config.intent.llm_config_id)?.model_display_name || '已配置')
                          : '未配置 — 降级沿用应答模型' }}
                      </p>
                    </div>
                  </div>
                  <svg class="w-4 h-4 text-gray-400 transition-transform" :class="auxExpanded.intent ? 'rotate-180' : ''" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
                  </svg>
                </button>
                <div v-if="auxExpanded.intent" class="px-4 pb-4 pt-3 border-t border-gray-100 space-y-3">
                  <p class="text-xs text-gray-500">判断用户意图（RAG 问答 / 闲聊 / 超范围）。建议选轻量快速模型（如 DeepSeek-V3、Qwen-Turbo）与应答模型分流，降低成本与延迟。</p>
                  <LLMSceneSelector
                    v-model:llm-config-id="config.fast_llm_config.intent.llm_config_id"
                    v-model:params="intentLlmParametersEditor"
                    v-model:prompt-template-id="config.fast_llm_config.intent.prompt_template_id"
                    :show-prompt-template="true"
                    :llm-list="availableLLMs"
                    :template-list="availableTemplates"
                    :loading-llm="loadingLLMs"
                    :loading-templates="loadingTemplates"
                    model-placeholder="不使用独立模型（降级沿用应答模型）"
                    @parse-error="intentLlmParseError = $event"
                  />
                </div>
              </div>

              <!-- 提示词优化 -->
              <div class="rounded-xl border border-gray-200 overflow-hidden">
                <button
                  type="button"
                  class="w-full flex items-center justify-between px-4 py-3 bg-gray-50 hover:bg-gray-100 transition-colors text-left"
                  @click="auxExpanded.prompt_optimize = !auxExpanded.prompt_optimize"
                >
                  <div class="flex items-center gap-3">
                    <div class="w-8 h-8 rounded-lg bg-indigo-100 flex items-center justify-center shrink-0">
                      <svg class="w-4 h-4 text-indigo-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
                      </svg>
                    </div>
                    <div>
                      <p class="text-sm font-semibold text-gray-800">提示词优化</p>
                      <p class="text-xs text-gray-500 mt-0.5">
                        {{ config.fast_llm_config.prompt_optimize.llm_config_id
                          ? (availableLLMs.find(l => l.id === config.fast_llm_config.prompt_optimize.llm_config_id)?.model_display_name || '已配置')
                          : '未配置 — 降级沿用应答模型' }}
                      </p>
                    </div>
                  </div>
                  <svg class="w-4 h-4 text-gray-400 transition-transform" :class="auxExpanded.prompt_optimize ? 'rotate-180' : ''" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
                  </svg>
                </button>
                <div v-if="auxExpanded.prompt_optimize" class="px-4 pb-4 pt-3 border-t border-gray-100 space-y-3">
                  <p class="text-xs text-gray-500">提示词管理中「一键优化」功能调用此模型。建议选高质量创作型模型（如 GPT-4o、Qwen-Plus），无需与问答模型竞争并发。</p>
                  <LLMSceneSelector
                    v-model:llm-config-id="config.fast_llm_config.prompt_optimize.llm_config_id"
                    v-model:params="promptOptimizeLlmParametersEditor"
                    v-model:prompt-template-id="config.fast_llm_config.prompt_optimize.prompt_template_id"
                    :show-prompt-template="true"
                    :llm-list="availableLLMs"
                    :template-list="availableTemplates"
                    :loading-llm="loadingLLMs"
                    :loading-templates="loadingTemplates"
                    model-placeholder="不使用独立模型（降级沿用应答模型）"
                    @parse-error="promptOptimizeLlmParseError = $event"
                  />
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
        <div class="space-y-3">
          <div class="flex flex-col gap-1.5">
            <label class="text-sm font-medium text-gray-700">配置别名</label>
            <input
              v-model="presets[currentEditingPresetIdx].label"
              type="text"
              placeholder="例如: 生产模型 / 测试模型"
              class="w-full px-2 py-1.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-orange-500 focus:border-orange-500 text-sm"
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
import LLMSceneSelector from '@/components/llm/LLMSceneSelector.vue'
import { getProviderExample } from '@/constants/providerExamples'
import { useToast } from '@/composables/useToast'
import { computed, onMounted, ref, watch, type Ref } from 'vue'

const { success: toastSuccess, error: toastError } = useToast()

// UI 状态
const stage1Expanded = ref(false)
const stage2Expanded = ref(false)
const stage3Expanded = ref(false)
const isPresetDrawerOpen = ref(false)
const currentEditingPresetIdx = ref<number | null>(null)

// Tab 定义
const tabs = [
  { key: 'answer-llm', label: '核心问答' },
  { key: 'retrieval', label: '检索与重排' },
  { key: 'auxiliary-llm', label: '辅助LLM' },
  { key: 'memory', label: '记忆与摘要' }
]

const activeTab = ref('answer-llm')
const activeTabDescription = computed(() => {
  const descriptions: Record<string, string> = {
    'answer-llm': '配置核心回答模型（如 DeepSeek-Reasoner）与应答提示词模板。',
    retrieval: '配置向量检索、BM25 混合检索、重排序 (Rerank) 以及查询扩展。',
    'auxiliary-llm': '配置与核心问答解耦的辅助 LLM，按需启用，不影响主流程并发。',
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
  fast_llm_config: {
    intent:          { llm_config_id: undefined as number | undefined, llm_parameters: {} as Record<string, any>, prompt_template_id: undefined as number | undefined },
    prompt_optimize: { llm_config_id: undefined as number | undefined, llm_parameters: {} as Record<string, any>, prompt_template_id: undefined as number | undefined },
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

// 流程图激活状态
const flowStep1Active = computed(() =>
  !!(config.value.retrieval_config.rewrite_scene?.enabled || config.value.retrieval_config.query_expansion_enabled)
)

// 辅助LLM Tab 折叠状态（默认全部折叠）
const auxExpanded = ref<Record<string, boolean>>({
  intent: false,
  prompt_optimize: false,
})

const llmParameters = ref<Record<string, any>>({})
const intentLlmParameters = ref<Record<string, any>>({})
const promptOptimizeLlmParameters = ref<Record<string, any>>({})
const summarySceneLlmParameters = ref<Record<string, any>>({})
const rewriteSceneLlmParameters = ref<Record<string, any>>({})
const expansionSceneLlmParameters = ref<Record<string, any>>({})
const gradingSceneLlmParameters = ref<Record<string, any>>({})
const compressionSceneLlmParameters = ref<Record<string, any>>({})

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
  return llm.is_enabled ? `${provider} - ${model}` : `${provider} - ${model} [已禁用]`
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


const intentLlmParametersEditor = llmParametersEditorBinding(intentLlmParameters)
const promptOptimizeLlmParametersEditor = llmParametersEditorBinding(promptOptimizeLlmParameters)
const summarySceneLlmParametersEditor = llmParametersEditorBinding(summarySceneLlmParameters)
const rewriteSceneLlmParametersEditor = llmParametersEditorBinding(rewriteSceneLlmParameters)
const expansionSceneLlmParametersEditor = llmParametersEditorBinding(expansionSceneLlmParameters)
const gradingSceneLlmParametersEditor = llmParametersEditorBinding(gradingSceneLlmParameters)
const compressionSceneLlmParametersEditor = llmParametersEditorBinding(compressionSceneLlmParameters)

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


// LLMParametersEditor 的 JSON 解析错误状态（任意一个为 true 则禁用保存）
const answerLlmParseError = ref(false)
const intentLlmParseError = ref(false)
const summarySceneLlmParseError = ref(false)
const rewriteSceneLlmParseError = ref(false)
const expansionSceneLlmParseError = ref(false)
const gradingSceneLlmParseError = ref(false)
const compressionSceneLlmParseError = ref(false)
const promptOptimizeLlmParseError = ref(false)
const anyLlmParseError = computed(
  () => answerLlmParseError.value
    || intentLlmParseError.value
    || summarySceneLlmParseError.value
    || rewriteSceneLlmParseError.value
    || expansionSceneLlmParseError.value
    || gradingSceneLlmParseError.value
    || compressionSceneLlmParseError.value
    || promptOptimizeLlmParseError.value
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

const buildCompressionScenePayload = () => {
  const scene = (config.value.retrieval_config as any).compression_scene
  if (!scene?.enabled) return undefined
  const payload: Record<string, any> = {
    enabled: true,
    mode: scene.mode ?? 'embedding',
    similarity_threshold: scene.similarity_threshold ?? 0.3,
    min_segments: scene.min_segments ?? 1,
    max_extracted_tokens: scene.max_extracted_tokens ?? 300,
  }
  if (scene.mode === 'llm') {
    payload.llm_config_id = scene.llm_config_id
    payload.llm_parameters = { ...compressionSceneLlmParameters.value }
    payload.prompt_template_id = scene.prompt_template_id
  }
  return payload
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
  compression_scene: buildCompressionScenePayload(),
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

const buildFastLLMConfigPayload = () => ({
  intent: {
    ...config.value.fast_llm_config.intent,
    llm_parameters: { ...intentLlmParameters.value },
  },
  prompt_optimize: {
    ...config.value.fast_llm_config.prompt_optimize,
    llm_parameters: { ...promptOptimizeLlmParameters.value },
  },
})

const buildCurrentSnapshot = () => ({
  ...config.value,
  answer_llm_config: buildAnswerLLMConfigPayload(),
  fast_llm_config: buildFastLLMConfigPayload(),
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
    } as any
  }
  config.value.retrieval_config.grading_scene.enabled = enabled
  if (!enabled) {
    gradingSceneLlmParameters.value = {}
  }
}

const toggleCompressionScene = (enabled: boolean) => {
  const r = config.value.retrieval_config as any
  if (!r.compression_scene) {
    r.compression_scene = {
      enabled: false,
      mode: 'embedding',
      similarity_threshold: 0.3,
      min_segments: 1,
      llm_config_id: undefined,
      llm_parameters: {},
      prompt_template_id: undefined,
      max_extracted_tokens: 300,
    }
  }
  r.compression_scene.enabled = enabled
  if (!enabled) {
    compressionSceneLlmParameters.value = {}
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

// 加载 LLM 配置（含已禁用，确保已配置项能正常回显；启用优先排序）
const loadLLMs = async () => {
  loadingLLMs.value = true
  try {
    const res = await getLLMConfigs(1, 100)
    if (res.success && res.data) {
      const items = res.data.items
      availableLLMs.value = [
        ...items.filter(llm => llm.is_enabled),
        ...items.filter(llm => !llm.is_enabled),
      ]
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
      const fastLlmRaw = data.fast_llm_config || {}
      // 兼容：优先 fast_llm_config.intent，兜底旧字段 intent_llm_config
      const intent = fastLlmRaw.intent || data.intent_llm_config || {}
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
        fast_llm_config: {
          intent: {
            llm_config_id: intent.llm_config_id,
            llm_parameters: { ...(intent.llm_parameters || {}) },
            prompt_template_id: intent.prompt_template_id,
          },
          prompt_optimize: { llm_config_id: undefined, llm_parameters: {}, prompt_template_id: undefined },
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
          compression_scene: retrieval.compression_scene ?? undefined,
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

      if (fastLlmRaw.prompt_optimize) {
        config.value.fast_llm_config.prompt_optimize = {
          llm_config_id: fastLlmRaw.prompt_optimize.llm_config_id,
          llm_parameters: fastLlmRaw.prompt_optimize.llm_parameters || {},
          prompt_template_id: fastLlmRaw.prompt_optimize.prompt_template_id
        }
        promptOptimizeLlmParameters.value = normalizeLlmParametersShape(fastLlmRaw.prompt_optimize.llm_parameters || {})
      }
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
      // 上下文压缩
      const compressionScene = retrieval.compression_scene
      if (compressionScene?.enabled) {
        ;(config.value.retrieval_config as any).compression_scene = { ...compressionScene }
        if (compressionScene.mode === 'llm' && compressionScene.llm_parameters) {
          compressionSceneLlmParameters.value = normalizeLlmParametersShape(compressionScene.llm_parameters)
        } else {
          compressionSceneLlmParameters.value = {}
        }
      } else {
        compressionSceneLlmParameters.value = {}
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
      compressionSceneLlmParameters.value = {}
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
    } else if (activeTab.value === 'auxiliary-llm') {
      payload.fast_llm_config = buildFastLLMConfigPayload()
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
