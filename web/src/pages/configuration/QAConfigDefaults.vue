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
            <h2 class="text-2xl font-bold text-gray-900">知识问答默认配置</h2>
            <p class="mt-1 text-[15px] leading-6 text-gray-600">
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
              :disabled="loading || !hasChanges"
              class="inline-flex items-center justify-center rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed h-9"
            >
              {{ loading ? '保存中...' : '保存配置' }}
            </button>
          </div>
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
                <p class="mt-1 text-sm leading-6 text-gray-500">控制历史消息加载、噪声过滤、去重与相关性筛选策略</p>
              </div>
            </div>

            <div class="flex flex-col gap-6 xl:flex-row">
              <div class="min-w-0 space-y-4 xl:w-[65%]">
                <div class="flex flex-nowrap items-center gap-3 overflow-x-auto">
                  <label class="inline-flex items-center gap-2 cursor-pointer">
                    <div class="relative">
                      <input
                        v-model="config.memory_config.enabled"
                        type="checkbox"
                        class="sr-only peer"
                      >
                      <div class="w-11 h-6 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-indigo-300 rounded-full peer peer-checked:bg-indigo-500"></div>
                      <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-white"></div>
                    </div>
                    <span class="text-sm font-medium text-gray-700">启用记忆</span>
                  </label>
                  <span class="text-sm text-gray-500">关闭后不注入任何会话记忆</span>

                  <label class="text-sm font-medium text-gray-700">相关历史 Top-N对话</label>
                  <input
                    v-model.number="config.memory_config.related_top_n"
                    type="number"
                    min="0"
                    class="w-24 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 text-sm"
                  >
                  <span class="text-sm text-gray-500">0 表示不注入</span>
                </div>

                <div class="flex flex-nowrap items-center gap-3 overflow-x-auto">
                  <label class="inline-flex items-center gap-2 cursor-pointer">
                    <div class="relative">
                      <input
                        v-model="config.memory_config.session_history_scan_enabled"
                        type="checkbox"
                        class="sr-only peer"
                      >
                      <div class="w-11 h-6 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-indigo-300 rounded-full peer peer-checked:bg-indigo-500"></div>
                      <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-white"></div>
                    </div>
                    <span class="text-sm font-medium text-gray-700">全量历史扫描（突破最近窗口，word-overlap Dice 召回）</span>
                  </label>
                  <label class="text-sm font-medium text-gray-700 shrink-0">最大消息数</label>
                  <input
                    v-model.number="config.memory_config.session_history_max_messages"
                    type="number"
                    min="100"
                    max="10000"
                    step="100"
                    class="w-24 px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                    :disabled="!config.memory_config.session_history_scan_enabled"
                  >
                  <span v-if="config.memory_config.session_history_scan_enabled" class="text-sm leading-6 text-indigo-500">
                    扫描最近 {{ config.memory_config.session_history_max_messages ?? 2000 }} 条消息（≈ {{ Math.round((config.memory_config.session_history_max_messages ?? 2000) / 2) }} 轮）
                  </span>
                </div>

                <div class="flex flex-wrap items-center gap-3">
                  <label class="inline-flex items-center gap-2 cursor-pointer">
                    <div class="relative">
                      <input
                        v-model="config.memory_config.denoise_enabled"
                        type="checkbox"
                        class="sr-only peer"
                      >
                      <div class="w-11 h-6 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-indigo-300 rounded-full peer peer-checked:bg-indigo-500"></div>
                      <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-white"></div>
                    </div>
                    <span class="text-sm font-medium text-gray-700">低价值消息过滤</span>
                  </label>
                  <span class="text-sm text-gray-500">过滤“好的 / 谢谢 / 嗯”等无实质信息轮次，降低记忆噪声</span>
                </div>

                <div class="flex flex-wrap items-center gap-3">
                  <label class="text-sm font-semibold text-indigo-600">相似去重阈值</label>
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
                  <span class="text-sm leading-6 text-gray-500">Q+A 联合相似度高于此值时只保留最新一条（1.0 = 关闭去重）</span>
                </div>

                <div class="flex flex-nowrap items-center gap-3 overflow-x-auto">
                  <label class="text-sm font-semibold text-indigo-600">相关性过滤阈值</label>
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
                  <span class="text-sm leading-6 text-gray-500">低于此分数的历史轮次将被过滤（embedding 余弦相似度推荐 0.2–0.5，0.0 = 不过滤）</span>
                </div>

                <div class="rounded-lg border border-indigo-200 bg-indigo-50 p-4 text-sm text-indigo-800">
                  <p class="mb-2 text-sm font-semibold">配置说明</p>
                  <div class="grid gap-x-4 gap-y-2 text-sm leading-6 text-indigo-700 md:grid-cols-2">
                    <p>• <strong>相关历史 Top-N</strong>: 控制短期对话记忆窗口</p>
                    <p>• <strong>全量历史扫描</strong>: 突破窗口，扫描更多历史（词重叠 Dice）</p>
                    <p>• <strong>低价值过滤</strong>: 去除寒暄与无信息量轮次</p>
                    <p>• <strong>相似去重</strong>: 相似内容仅保留较新的记录</p>
                    <p>• <strong>相关性过滤</strong>: 只保留与当前问题相关的历史</p>
                  </div>
                </div>
              </div>

              <div class="shrink-0 xl:w-[35%]">
                <div class="sticky top-6 rounded-xl border border-gray-200 bg-gradient-to-b from-gray-50 to-white p-4">
                  <h4 class="mb-3 text-[15px] font-bold text-gray-700 text-center">记忆执行流程</h4>
                  <div class="flex flex-col items-center">
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-gray-600 flex items-center justify-center shrink-0">
                        <svg class="w-3.5 h-3.5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
                        </svg>
                      </div>
                      <div class="flex-1 bg-gray-100 rounded-lg px-3 py-2 border border-gray-200">
                        <p class="text-sm font-semibold text-gray-700">用户新问题</p>
                        <p class="text-[13px] leading-5 text-gray-500">进入会话时开始构建记忆上下文</p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <div class="flex items-center gap-2 w-full">
                      <div
                        class="w-7 h-7 rounded-full flex items-center justify-center shrink-0"
                        :class="config.memory_config.enabled ? 'bg-indigo-500' : 'bg-gray-300'"
                      >
                        <span class="text-xs font-bold text-white">1</span>
                      </div>
                      <div
                        class="flex-1 rounded-lg px-3 py-2 border"
                        :class="config.memory_config.enabled
                          ? 'bg-indigo-50 border-indigo-200'
                          : 'bg-gray-50 border-gray-200 opacity-50'"
                      >
                        <p
                          class="text-sm font-semibold"
                          :class="config.memory_config.enabled ? 'text-indigo-700' : 'text-gray-400'"
                        >历史消息加载</p>
                        <p
                          class="text-[13px] leading-5"
                          :class="config.memory_config.enabled ? 'text-indigo-600' : 'text-gray-400'"
                        >
                          <template v-if="config.memory_config.session_history_scan_enabled">
                            全量扫描最近 {{ config.memory_config.session_history_max_messages ?? 2000 }} 条消息
                          </template>
                          <template v-else>
                            窗口模式：按最近 {{ config.memory_config.related_top_n ?? 0 }} 轮提取候选历史
                          </template>
                        </p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <div class="flex items-center gap-2 w-full">
                      <div
                        class="w-7 h-7 rounded-full flex items-center justify-center shrink-0"
                        :class="config.memory_config.denoise_enabled ? 'bg-indigo-500' : 'bg-gray-300'"
                      >
                        <span class="text-xs font-bold text-white">2</span>
                      </div>
                      <div
                        class="flex-1 rounded-lg px-3 py-2 border"
                        :class="config.memory_config.denoise_enabled
                          ? 'bg-indigo-50 border-indigo-200'
                          : 'bg-gray-50 border-gray-200 opacity-50'"
                      >
                        <p
                          class="text-sm font-semibold"
                          :class="config.memory_config.denoise_enabled ? 'text-indigo-700' : 'text-gray-400'"
                        >低价值消息过滤</p>
                        <p
                          class="text-[13px] leading-5"
                          :class="config.memory_config.denoise_enabled ? 'text-indigo-600' : 'text-gray-400'"
                        >去掉寒暄、确认、口头反馈等噪声轮次</p>
                      </div>
                      <span
                        v-if="!config.memory_config.denoise_enabled"
                        class="rounded-full border border-gray-200 bg-gray-100 px-2 py-0.5 text-[11px] text-gray-500 whitespace-nowrap"
                      >可选</span>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-indigo-500 flex items-center justify-center shrink-0">
                        <span class="text-xs font-bold text-white">3</span>
                      </div>
                      <div class="flex-1 bg-indigo-50 rounded-lg px-3 py-2 border border-indigo-200">
                        <p class="text-sm font-semibold text-indigo-700">相似去重</p>
                        <p class="text-[13px] leading-5 text-indigo-600">高于 {{ config.memory_config.dedup_threshold?.toFixed(2) }} 的重复历史只保留最新记录</p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-indigo-500 flex items-center justify-center shrink-0">
                        <span class="text-xs font-bold text-white">4</span>
                      </div>
                      <div class="flex-1 bg-indigo-50 rounded-lg px-3 py-2 border border-indigo-200">
                        <p class="text-sm font-semibold text-indigo-700">相关性过滤</p>
                        <p class="text-[13px] leading-5 text-indigo-600">低于 {{ config.memory_config.relevance_min_score?.toFixed(2) }} 的历史轮次不参与注入</p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-blue-500 flex items-center justify-center shrink-0">
                        <svg class="w-3.5 h-3.5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
                        </svg>
                      </div>
                      <div class="flex-1 bg-blue-50 rounded-lg px-3 py-2 border border-blue-200">
                        <p class="text-sm font-semibold text-blue-700">记忆上下文输出</p>
                        <p class="text-[13px] leading-5 text-blue-600">整理后的历史信息送入后续回答生成</p>
                      </div>
                    </div>
                  </div>

                  <div class="mt-4 pt-3 border-t border-gray-200">
                    <p class="text-[13px] leading-6 text-gray-500">
                      <span class="font-semibold text-gray-600">执行顺序：</span>
                      历史消息加载（窗口/全量扫描）→ 低价值过滤（可选）→ 相似去重 → 相关性过滤 → 输出。<br>
                      <span class="font-semibold text-gray-600">全量扫描</span> 使用词重叠 Dice 系数，突破窗口限制；<br>
                      <span class="font-semibold text-gray-600">相似去重</span> 负责压缩重复历史；<br>
                      <span class="font-semibold text-gray-600">相关性过滤</span> 负责确保注入内容贴近当前问题。
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </section>

          <!-- 流程编排 -->
          <section v-show="activeTab === 'flow'" class="rounded-xl border border-gray-200 bg-white p-6 shadow-sm">
            <div class="flex items-center justify-between mb-4">
              <div>
                <h3 class="text-lg font-bold text-blue-600 flex items-center gap-2">
                  <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 17V7m0 10a2 2 0 01-2 2H5a2 2 0 01-2-2V7a2 2 0 012-2h2a2 2 0 012 2m0 10a2 2 0 002 2h2a2 2 0 002-2M9 7a2 2 0 012-2h2a2 2 0 012 2m0 10V7" />
                  </svg>
                  RAG 流程编排
                </h3>
                <p class="mt-1 text-sm leading-6 text-gray-500">
                  以下流程图由后端 LangGraph 定义自动生成，反映当前代码的实际执行行为。
                </p>
              </div>
            </div>

            <div class="flex justify-center p-4 bg-gradient-to-b from-gray-50 to-white rounded-xl border border-gray-200">
              <RagFlowChart />
            </div>

            <div class="mt-4 p-4 bg-blue-50 rounded-lg border border-blue-200">
              <p class="text-sm text-blue-700 leading-6">
                <strong>说明：</strong>此图由后端
                <code class="px-1 py-0.5 bg-blue-100 rounded text-xs">api/src/services/graph/graph.py</code>
                中的 LangGraph 定义驱动。当后端代码中的节点或边发生变化时，刷新页面即可看到更新后的流程图。
              </p>
            </div>
          </section>

          <!-- 快速 LLM 配置 -->
          <section v-show="activeTab === 'fast-llm'" class="rounded-xl border border-gray-200 bg-white p-6 shadow-sm">
              <div class="flex items-center justify-between mb-4">
                <div>
                  <h3 class="text-lg font-bold text-teal-600 flex items-center gap-2">
                    <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 10h8M8 14h6M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
                    </svg>
                    快速 LLM 配置
                  </h3>
                  <p class="text-xs text-gray-500 mt-1">用于摘要、查询重写等低成本场景</p>
                </div>
              </div>

              <div class="space-y-3">
                <div class="flex flex-wrap items-center gap-3">
                  <label class="text-sm font-medium text-gray-700">选择快速模型</label>
                  <select
                    v-model.number="config.fast_llm_config.llm_config_id"
                    class="w-72 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-teal-500 focus:border-teal-500 text-sm"
                    :disabled="loadingLLMs"
                  >
                    <option :value="undefined">{{ loadingLLMs ? '加载中...' : '请选择快速模型' }}</option>
                    <option
                      v-for="llm in availableLLMs"
                      :key="llm.id"
                      :value="llm.id"
                    >
                      {{ llm.provider_display_name }} - {{ llm.model_display_name }}
                    </option>
                  </select>
                  <span v-if="selectedSummaryLLM?.description" class="text-xs text-gray-500">
                    {{ selectedSummaryLLM.description }}
                  </span>
                </div>

                <div v-if="selectedSummaryLLM" class="p-4 bg-gray-50 rounded-lg border border-gray-200">
                  <h4 class="text-sm font-semibold text-gray-700 mb-3">模型参数配置</h4>
                  <div class="grid grid-cols-1 md:grid-cols-3 xl:grid-cols-6 gap-4">
                    <div v-for="param in summaryDisplayParams" :key="param.name" class="space-y-1">
                      <label class="text-xs text-gray-600 flex items-center gap-1">
                        {{ param.label || param.name }}
                        <span
                          v-if="param.description"
                          class="tooltip-icon"
                          :title="param.description"
                        >
                          <svg class="w-3 h-3 text-gray-400" viewBox="0 0 20 20" fill="none">
                            <circle cx="10" cy="10" r="8" fill="currentColor" fill-opacity="0.1"/>
                            <circle cx="10" cy="10" r="8" stroke="currentColor" stroke-width="1.5"/>
                            <path d="M10 7V10M10 13H10.01" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
                          </svg>
                        </span>
                      </label>
                      <div v-if="param.widget === 'slider'" class="flex items-center gap-2">
                        <input
                          v-model.number="summaryLlmParameters[param.name]"
                          type="range"
                          :min="param.min"
                          :max="param.max"
                          :step="param.step || 0.01"
                          class="!w-[10.5rem] shrink-0 h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-teal-600"
                          :style="getRangeStyle(summaryLlmParameters[param.name], param.min, param.max, '#0d9488')"
                        >
                        <span class="text-sm w-12 text-right font-medium">{{ formatParamValue(summaryLlmParameters[param.name], param) }}</span>
                      </div>
                      <label
                        v-else-if="param.type === 'boolean' || param.widget === 'switch'"
                        class="inline-flex items-center gap-2 cursor-pointer h-10"
                      >
                        <div class="relative">
                          <input
                            v-model="summaryLlmParameters[param.name]"
                            type="checkbox"
                            class="sr-only peer"
                          >
                          <div class="w-10 h-5 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-teal-300 rounded-full peer peer-checked:bg-teal-500"></div>
                          <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-4 w-4 transition-all peer-checked:translate-x-5 peer-checked:border-white"></div>
                        </div>
                        <span class="text-xs text-gray-700">开启</span>
                      </label>
                      <input
                        v-else-if="param.type === 'number'"
                        v-model.number="summaryLlmParameters[param.name]"
                        type="number"
                        :min="param.min"
                        :max="param.max"
                        :step="param.step || 1"
                        class="w-full max-w-xs px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-teal-500 focus:border-teal-500"
                      >
                      <select
                        v-else-if="param.type === 'string' && param.widget === 'select'"
                        v-model="summaryLlmParameters[param.name]"
                        class="w-full max-w-xs px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-teal-500 focus:border-teal-500"
                      >
                        <option
                          v-for="opt in param.options || []"
                          :key="String((opt as any)?.value ?? opt)"
                          :value="(opt as any)?.value ?? opt"
                        >
                          {{ (opt as any)?.label || opt }}
                        </option>
                      </select>
                      <input
                        v-else
                        v-model="summaryLlmParameters[param.name]"
                        type="text"
                        class="w-full max-w-xs px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-teal-500 focus:border-teal-500"
                      >
                    </div>
                  </div>
                </div>

                <div v-else class="p-4 bg-gray-50 rounded-lg border border-dashed border-gray-300 text-center text-sm text-gray-500">
                  请选择快速模型
                </div>

                <div class="p-4 bg-gray-50 rounded-lg border border-gray-200 space-y-4 mt-3">
                  <div>
                    <h4 class="text-sm font-semibold text-teal-600 flex items-center gap-2">
                      <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 6v6l4 2M4 6h2m12 0h2M5 10h14M5 14h14M5 18h14" />
                      </svg>
                      快速场景绑定
                    </h4>
                    <p class="text-xs text-gray-500 mt-1">选择场景并绑定对应提示词模板</p>
                  </div>
                  <div class="grid grid-cols-1 md:grid-cols-3 xl:grid-cols-4 gap-3">
                    <div v-for="scene in FAST_SCENES" :key="scene.id" class="rounded-lg border border-gray-200 bg-white p-2 space-y-2">
                      <label class="inline-flex items-center gap-2 cursor-pointer">
                        <div class="relative">
                          <input
                            type="checkbox"
                            class="sr-only peer"
                            :checked="isFastSceneEnabled(scene.id)"
                            @change="toggleFastScene(scene.id, ($event.target as HTMLInputElement).checked)"
                          >
                          <div class="w-11 h-6 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-teal-300 rounded-full peer peer-checked:bg-teal-500"></div>
                          <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-white"></div>
                        </div>
                        <span class="text-sm font-medium text-gray-700">启用 {{ scene.label }}</span>
                      </label>
                      <div v-if="isFastSceneEnabled(scene.id)" class="flex flex-wrap items-center gap-3">
                        <select
                          v-model.number="getFastSceneBinding(scene.id)!.prompt_template_id"
                          class="w-72 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-teal-500 focus:border-teal-500 text-sm"
                          :disabled="loadingTemplates"
                        >
                          <option :value="undefined">{{ loadingTemplates ? '加载中...' : '请选择提示词模板' }}</option>
                          <option
                            v-for="template in availableTemplates"
                            :key="template.id"
                            :value="template.id"
                          >
                            {{ template.template_name }}
                          </option>
                        </select>
                        <span v-if="getFastSceneBinding(scene.id)?.prompt_template_id" class="text-xs text-gray-500">
                          模式: system
                        </span>
                      </div>
                      <div v-if="scene.id === 1 && isFastSceneEnabled(scene.id)" class="space-y-2">
                        <div class="flex flex-wrap items-center gap-3">
                          <label class="text-sm font-medium text-gray-700">摘要最大 Tokens</label>
                          <input
                            v-model.number="getFastSceneBinding(scene.id)!.summary_max_tokens"
                            type="number"
                            min="0"
                            class="w-28 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-teal-500 focus:border-teal-500 text-sm"
                          >
                          <span class="text-xs text-gray-500">与快速 LLM 的 max_tokens 取更小值</span>
                        </div>
                        <div class="flex flex-wrap items-center gap-3">
                          <label class="text-sm font-medium text-gray-700">摘要更新策略</label>
                          <select
                            v-model="getFastSceneBinding(scene.id)!.summary_update"
                            class="w-40 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-teal-500 focus:border-teal-500 text-sm"
                          >
                            <option value="on_overflow">超过窗口再更新</option>
                            <option value="every_turn">每轮更新</option>
                          </select>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </section>

          <!-- 应答 LLM 配置 -->
          <section v-show="activeTab === 'answer-llm'" class="rounded-xl border border-gray-200 bg-white p-6 shadow-sm">
              <div class="flex items-center justify-between mb-4">
                <div>
                  <h3 class="text-lg font-bold text-orange-600 flex items-center gap-2">
                    <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
                    </svg>
                    应答 LLM 配置
                  </h3>
                  <p class="text-xs text-gray-500 mt-1">用于最终回答生成的高质量模型</p>
                </div>
              </div>

              <div class="space-y-3">
                <div class="flex flex-wrap items-center gap-3">
                  <label class="text-sm font-medium text-gray-700">选择应答模型</label>
                  <select
                    v-model.number="config.answer_llm_config.llm_config_id"
                    class="w-72 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-orange-500 focus:border-orange-500 text-sm"
                    :disabled="loadingLLMs"
                  >
                    <option :value="undefined">{{ loadingLLMs ? '加载中...' : '请选择应答模型' }}</option>
                    <option
                      v-for="llm in availableLLMs"
                      :key="llm.id"
                      :value="llm.id"
                    >
                      {{ llm.provider_display_name }} - {{ llm.model_display_name }}
                    </option>
                  </select>
                  <span v-if="selectedLLM?.description" class="text-xs text-gray-500">
                    {{ selectedLLM.description }}
                  </span>
                </div>
                <!-- LLM 参数配置 -->
                <div v-if="selectedLLM" class="p-4 bg-gray-50 rounded-lg border border-gray-200">
                  <h4 class="text-sm font-semibold text-gray-700 mb-3">模型参数配置</h4>

                  <div class="grid grid-cols-1 md:grid-cols-3 xl:grid-cols-6 gap-4">
                    <div v-for="param in displayParams" :key="param.name" class="space-y-1">
                      <label class="text-xs text-gray-600 flex items-center gap-1">
                        {{ param.label || param.name }}
                        <span
                          v-if="param.description"
                          class="tooltip-icon"
                          :title="param.description"
                        >
                          <svg class="w-3 h-3 text-gray-400" viewBox="0 0 20 20" fill="none">
                            <circle cx="10" cy="10" r="8" fill="currentColor" fill-opacity="0.1"/>
                            <circle cx="10" cy="10" r="8" stroke="currentColor" stroke-width="1.5"/>
                            <path d="M10 7V10M10 13H10.01" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
                          </svg>
                        </span>
                      </label>

                      <!-- 滑块类型 -->
                      <div v-if="param.widget === 'slider'" class="flex items-center gap-2">
                        <input
                          v-model.number="llmParameters[param.name]"
                          type="range"
                          :min="param.min"
                          :max="param.max"
                          :step="param.step || 0.01"
                          class="!w-[10.5rem] shrink-0 h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-orange-600"
                          :style="getRangeStyle(llmParameters[param.name], param.min, param.max, '#ea580c')"
                        >
                        <span class="text-sm w-12 text-right font-medium">{{ formatParamValue(llmParameters[param.name], param) }}</span>
                      </div>
                      <label
                        v-else-if="param.type === 'boolean' || param.widget === 'switch'"
                        class="inline-flex items-center gap-2 cursor-pointer h-10"
                      >
                        <div class="relative">
                          <input
                            v-model="llmParameters[param.name]"
                            type="checkbox"
                            class="sr-only peer"
                          >
                          <div class="w-10 h-5 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-orange-300 rounded-full peer peer-checked:bg-orange-500"></div>
                          <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-4 w-4 transition-all peer-checked:translate-x-5 peer-checked:border-white"></div>
                        </div>
                        <span class="text-xs text-gray-700">开启</span>
                      </label>
                      <!-- 数字输入 -->
                      <input
                        v-else-if="param.type === 'number'"
                        v-model.number="llmParameters[param.name]"
                        type="number"
                        :min="param.min"
                        :max="param.max"
                        :step="param.step || 1"
                        class="w-full max-w-xs px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-orange-500 focus:border-orange-500"
                      >

                      <!-- 下拉选择 -->
                      <select
                        v-else-if="param.widget === 'select'"
                        v-model="llmParameters[param.name]"
                        class="w-full max-w-xs px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-orange-500 focus:border-orange-500"
                      >
                        <option
                          v-for="option in param.options"
                          :key="String(option?.value ?? option)"
                          :value="option?.value ?? option"
                        >
                          {{ option?.label || option }}
                        </option>
                      </select>

                      <!-- 文本输入 -->
                      <input
                        v-else
                        v-model="llmParameters[param.name]"
                        type="text"
                        class="w-full max-w-xs px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-orange-500 focus:border-orange-500"
                      >
                    </div>
                  </div>
                </div>

                <div v-else class="p-4 bg-gray-50 rounded-lg border border-dashed border-gray-300 text-center text-sm text-gray-500">
                  请选择应答模型
                </div>
              </div>

              <div class="p-4 bg-gray-50 rounded-lg border border-gray-200 space-y-4 mt-3">
                <div>
                  <h4 class="text-sm font-semibold text-orange-600 flex items-center gap-2">
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
                    </svg>
                    应答场景绑定
                  </h4>
                  <p class="text-xs text-gray-500 mt-1">应答模型默认使用的提示词模板</p>
                </div>
                <div class="grid grid-cols-1 md:grid-cols-3 xl:grid-cols-4 gap-3">
                  <div class="rounded-lg border border-gray-200 bg-white p-2 space-y-2">
                    <span class="text-sm font-medium text-gray-700">默认应答</span>
                    <div class="flex flex-wrap items-center gap-3">
                      <select
                        v-model.number="config.answer_llm_config.prompt_template_id"
                        class="w-72 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-orange-500 focus:border-orange-500 text-sm"
                        :disabled="loadingTemplates"
                      >
                        <option :value="undefined">{{ loadingTemplates ? '加载中...' : '请选择提示词模板' }}</option>
                        <option
                          v-for="template in availableTemplates"
                          :key="template.id"
                          :value="template.id"
                        >
                          {{ template.template_name }}
                        </option>
                      </select>
                      <span v-if="selectedTemplate" class="text-xs text-gray-500">
                        类型: {{ selectedTemplate.template_type_name || '未知类型' }}
                      </span>
                    </div>
                  </div>
                </div>
              </div>
            </section>

          <!-- 评估 LLM 配置 -->
          <section v-show="activeTab === 'evaluation-llm'" class="rounded-xl border border-gray-200 bg-white p-6 shadow-sm">
              <div class="flex items-center justify-between mb-4">
                <div>
                  <h3 class="text-lg font-bold text-rose-600 flex items-center gap-2">
                    <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
                    </svg>
                    评估 LLM 配置
                  </h3>
                  <p class="text-xs text-gray-500 mt-1">仅用于评估任务答案生成，不影响正常知识问答</p>
                </div>
              </div>

              <div class="space-y-3">
                <div class="flex flex-wrap items-center gap-3">
                  <label class="text-sm font-medium text-gray-700">选择评估模型</label>
                  <select
                    v-model.number="config.evaluation_llm_config.llm_config_id"
                    class="w-72 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-rose-500 focus:border-rose-500 text-sm"
                    :disabled="loadingLLMs"
                  >
                    <option :value="undefined">{{ loadingLLMs ? '加载中...' : '请选择评估模型' }}</option>
                    <option
                      v-for="llm in availableLLMs"
                      :key="llm.id"
                      :value="llm.id"
                    >
                      {{ llm.provider_display_name }} - {{ llm.model_display_name }}
                    </option>
                  </select>
                  <span v-if="selectedEvaluationLLM?.description" class="text-xs text-gray-500">
                    {{ selectedEvaluationLLM.description }}
                  </span>
                </div>

                <div v-if="selectedEvaluationLLM" class="p-4 bg-gray-50 rounded-lg border border-gray-200">
                  <h4 class="text-sm font-semibold text-gray-700 mb-3">模型参数配置</h4>

                  <div class="grid grid-cols-1 md:grid-cols-3 xl:grid-cols-6 gap-4">
                    <div v-for="param in evaluationDisplayParams" :key="param.name" class="space-y-1">
                      <label class="text-xs text-gray-600 flex items-center gap-1">
                        {{ param.label || param.name }}
                        <span
                          v-if="param.description"
                          class="tooltip-icon"
                          :title="param.description"
                        >
                          <svg class="w-3 h-3 text-gray-400" viewBox="0 0 20 20" fill="none">
                            <circle cx="10" cy="10" r="8" fill="currentColor" fill-opacity="0.1"/>
                            <circle cx="10" cy="10" r="8" stroke="currentColor" stroke-width="1.5"/>
                            <path d="M10 7V10M10 13H10.01" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
                          </svg>
                        </span>
                      </label>

                      <div v-if="param.widget === 'slider'" class="flex items-center gap-2">
                        <input
                          v-model.number="evaluationLlmParameters[param.name]"
                          type="range"
                          :min="param.min"
                          :max="param.max"
                          :step="param.step || 0.01"
                          class="!w-[10.5rem] shrink-0 h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-rose-600"
                          :style="getRangeStyle(evaluationLlmParameters[param.name], param.min, param.max, '#e11d48')"
                        >
                        <span class="text-sm w-12 text-right font-medium">{{ formatParamValue(evaluationLlmParameters[param.name], param) }}</span>
                      </div>
                      <label
                        v-else-if="param.type === 'boolean' || param.widget === 'switch'"
                        class="inline-flex items-center gap-2 cursor-pointer h-10"
                      >
                        <div class="relative">
                          <input
                            v-model="evaluationLlmParameters[param.name]"
                            type="checkbox"
                            class="sr-only peer"
                          >
                          <div class="w-10 h-5 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-rose-300 rounded-full peer peer-checked:bg-rose-500"></div>
                          <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-4 w-4 transition-all peer-checked:translate-x-5 peer-checked:border-white"></div>
                        </div>
                        <span class="text-xs text-gray-700">开启</span>
                      </label>
                      <input
                        v-else-if="param.type === 'number'"
                        v-model.number="evaluationLlmParameters[param.name]"
                        type="number"
                        :min="param.min"
                        :max="param.max"
                        :step="param.step || 1"
                        class="w-full max-w-xs px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-rose-500 focus:border-rose-500"
                      >
                      <select
                        v-else-if="param.widget === 'select'"
                        v-model="evaluationLlmParameters[param.name]"
                        class="w-full max-w-xs px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-rose-500 focus:border-rose-500"
                      >
                        <option
                          v-for="option in param.options"
                          :key="String(option?.value ?? option)"
                          :value="option?.value ?? option"
                        >
                          {{ option?.label || option }}
                        </option>
                      </select>
                      <input
                        v-else
                        v-model="evaluationLlmParameters[param.name]"
                        type="text"
                        class="w-full max-w-xs px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-rose-500 focus:border-rose-500"
                      >
                    </div>
                  </div>
                </div>

                <div v-else class="p-4 bg-gray-50 rounded-lg border border-dashed border-gray-300 text-center text-sm text-gray-500">
                  请选择评估模型
                </div>
              </div>

              <div class="p-4 bg-gray-50 rounded-lg border border-gray-200 space-y-4 mt-3">
                <div>
                  <h4 class="text-sm font-semibold text-rose-600 flex items-center gap-2">
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
                    </svg>
                    评估场景绑定
                  </h4>
                  <p class="text-xs text-gray-500 mt-1">评估任务默认使用的提示词模板</p>
                </div>
                <div class="grid grid-cols-1 md:grid-cols-3 xl:grid-cols-4 gap-3">
                  <div class="rounded-lg border border-gray-200 bg-white p-2 space-y-2">
                    <span class="text-sm font-medium text-gray-700">默认评估应答</span>
                    <div class="flex flex-wrap items-center gap-3">
                      <select
                        v-model.number="config.evaluation_llm_config.prompt_template_id"
                        class="w-72 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-rose-500 focus:border-rose-500 text-sm"
                        :disabled="loadingTemplates"
                      >
                        <option :value="undefined">{{ loadingTemplates ? '加载中...' : '请选择提示词模板' }}</option>
                        <option
                          v-for="template in availableTemplates"
                          :key="template.id"
                          :value="template.id"
                        >
                          {{ template.template_name }}
                        </option>
                      </select>
                      <span v-if="selectedEvaluationTemplate" class="text-xs text-gray-500">
                        类型: {{ selectedEvaluationTemplate.template_type_name || '未知类型' }}
                      </span>
                    </div>
                  </div>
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
                <p class="mt-1 text-sm leading-6 text-gray-500">向量检索、BM25 混合与 Rerank 的基础参数</p>
              </div>
            </div>

            <div class="flex gap-6">
              <!-- 左侧：配置控件 -->
              <div class="w-[65%] min-w-0 space-y-4">
                <!-- 查询扩展配置 -->
                <div>
                  <h4 class="mb-3 flex items-center gap-2 text-base font-semibold text-cyan-500">
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 12h8m-8 6h16" />
                    </svg>
                    查询扩展
                  </h4>
                  <div class="flex flex-nowrap items-center gap-3 overflow-x-auto">
                    <label class="inline-flex items-center gap-2 cursor-pointer">
                      <div class="relative">
                        <input
                          v-model="config.retrieval_config.query_expansion_enabled"
                          type="checkbox"
                          class="sr-only peer"
                        >
                        <div class="w-11 h-6 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-cyan-300 rounded-full peer peer-checked:bg-cyan-500"></div>
                        <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-white"></div>
                      </div>
                      <span class="text-sm font-medium text-gray-700">启用查询扩展（fast LLM 生成变体，RRF 融合）</span>
                    </label>
                    <label class="text-sm font-medium text-gray-700">变体数</label>
                    <input
                      v-model.number="config.retrieval_config.query_expansion_count"
                      type="number"
                      min="1"
                      max="4"
                      class="w-20 px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-cyan-500 focus:border-cyan-500"
                      :disabled="!config.retrieval_config.query_expansion_enabled"
                    >
                    <span v-if="config.retrieval_config.query_expansion_enabled" class="text-sm leading-6 text-cyan-500">
                      生成 {{ config.retrieval_config.query_expansion_count ?? 2 }} 个查询变体并行检索后 RRF 融合
                    </span>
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

                  <div class="flex flex-nowrap items-center gap-3 overflow-x-auto">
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
                  <h4 class="mb-3 flex items-center gap-2 text-base font-semibold text-purple-600">
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                    </svg>
                    BM25 混合检索
                  </h4>
                  <div class="flex flex-wrap items-center gap-3">
                    <label class="inline-flex items-center gap-2 cursor-pointer">
                      <div class="relative">
                        <input
                          v-model="config.retrieval_config.enable_bm25"
                          type="checkbox"
                          class="sr-only peer"
                        >
                        <div class="w-11 h-6 bg-gray-300 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-purple-300 rounded-full peer peer-checked:bg-purple-500"></div>
                        <div class="absolute top-0.5 left-0.5 bg-white border-2 border-gray-300 rounded-full h-5 w-5 transition-all peer-checked:translate-x-5 peer-checked:border-white"></div>
                      </div>
                      <span class="text-sm font-medium text-gray-700">启用 BM25 关键词检索（RRF 融合）</span>
                    </label>
                    <span v-if="config.retrieval_config.enable_bm25" class="text-sm leading-6 text-purple-500">
                      向量召回结果将与 BM25 关键词分数通过 RRF 融合重排
                    </span>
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

                  <div class="flex flex-nowrap items-center gap-3 overflow-x-auto">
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
                        {{ model.model_display_name }}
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

                <!-- 配置说明 -->
                <div class="rounded-lg border border-blue-200 bg-blue-50 p-4 text-sm text-blue-800">
                  <p class="mb-2 text-sm font-semibold">配置说明</p>
                  <div class="grid grid-cols-2 gap-x-4 gap-y-2 text-sm leading-6 text-blue-700">
                    <p>• <strong>查询扩展</strong>: 生成语义变体，多路检索后 RRF 融合</p>
                    <p>• <strong>N</strong>: 向量检索候选数，建议 100</p>
                    <p>• <strong>K</strong>: 最终返回数量，≤ N</p>
                    <p>• <strong>相似度阈值</strong>: 0 = 不过滤</p>
                    <p>• <strong>BM25</strong>: 关键词精确匹配增强，无额外延迟</p>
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

                    <!-- Step 2: 查询扩展 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full flex items-center justify-center shrink-0"
                        :class="config.retrieval_config.query_expansion_enabled ? 'bg-cyan-400' : 'bg-gray-300'"
                      >
                        <span class="text-xs font-bold text-white">1</span>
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

                    <!-- Step 3: 向量检索 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-cyan-500 flex items-center justify-center shrink-0">
                        <span class="text-xs font-bold text-white">2</span>
                      </div>
                      <div class="flex-1 bg-cyan-50 rounded-lg px-3 py-2 border border-cyan-200">
                        <p class="text-sm font-semibold text-cyan-700">向量检索</p>
                        <p class="text-[13px] leading-5 text-cyan-600">从向量库召回 Top-N 候选文档</p>
                      </div>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- Step 4: BM25 混合 -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full bg-purple-500 flex items-center justify-center shrink-0">
                        <span class="text-xs font-bold text-white">3</span>
                      </div>
                      <div class="flex-1 rounded-lg px-3 py-2 border"
                        :class="config.retrieval_config.enable_bm25
                          ? 'bg-purple-50 border-purple-200'
                          : 'bg-gray-50 border-gray-200 opacity-50'"
                      >
                        <p class="text-sm font-semibold"
                          :class="config.retrieval_config.enable_bm25 ? 'text-purple-700' : 'text-gray-400'"
                        >BM25 + RRF 融合</p>
                        <p class="text-[13px] leading-5"
                          :class="config.retrieval_config.enable_bm25 ? 'text-purple-600' : 'text-gray-400'"
                        >关键词分数与向量排名融合重排</p>
                      </div>
                      <span v-if="!config.retrieval_config.enable_bm25"
                        class="rounded-full border border-gray-200 bg-gray-100 px-2 py-0.5 text-[11px] text-gray-500 whitespace-nowrap"
                      >可选</span>
                    </div>
                    <svg class="w-4 h-5 text-gray-400 my-0.5" fill="none" stroke="currentColor" viewBox="0 0 16 20"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 4v12m0 0l-3-3m3 3l3-3"/></svg>

                    <!-- Step 5: Rerank -->
                    <div class="flex items-center gap-2 w-full">
                      <div class="w-7 h-7 rounded-full flex items-center justify-center shrink-0"
                        :class="enableRerank ? 'bg-green-500' : 'bg-gray-300'"
                      >
                        <span class="text-xs font-bold text-white">4</span>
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
                      查询扩展（可选）→ 向量检索 → BM25 融合（可选）→ Rerank（可选）→ 输出。<br>
                      <span class="font-semibold text-gray-600">查询扩展</span> 调用 fast LLM 生成变体，多路检索后 RRF 融合；<br>
                      <span class="font-semibold text-gray-600">BM25</span> 为本地计算，无额外延迟；<br>
                      <span class="font-semibold text-gray-600">Rerank</span> 调用模型推理，会增加少量延迟。
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </div>
          </section>
        </div>

        <!-- 成功提示 -->
        <div v-if="successMessage" class="mt-4 p-3 bg-green-50 border border-green-200 rounded-lg text-green-700 text-sm flex items-center gap-2">
          <svg class="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
            <path fill-rule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clip-rule="evenodd"/>
          </svg>
          {{ successMessage }}
        </div>

        <!-- 错误提示 -->
        <div v-if="error" class="mt-4 p-3 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">
          {{ error }}
        </div>
      </div>
    </div>

    <!-- 刷新确认对话框 -->
    <div v-if="showRefreshDialog" class="fixed inset-0 z-50 flex items-center justify-center">
      <!-- 遮罩层 -->
      <div class="absolute inset-0 bg-black/50" @click="showRefreshDialog = false"></div>
      <!-- 对话框 -->
      <div class="relative bg-white rounded-lg shadow-xl max-w-md w-full mx-4 p-6">
        <h3 class="text-lg font-semibold text-gray-900 mb-2">刷新配置</h3>
        <p class="text-sm text-gray-600 mb-6">
          确定要放弃当前未保存的修改并重新加载已保存配置吗？
        </p>
        <div class="flex justify-end gap-3">
          <button
            @click="showRefreshDialog = false"
            class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
          >
            取消
          </button>
          <button
            @click="handleRefresh"
            class="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-lg hover:bg-blue-700 transition-colors"
          >
            确认刷新
          </button>
        </div>
      </div>
    </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { getLLMConfigs, type LLMConfig } from '@/services/configuration/llmConfigApi'
import { getPromptTemplates, type PromptTemplate } from '@/services/configuration/promptTemplateApi'
import { getQAConfigDefaults, updateQAConfigDefaults } from '@/services/configuration/qaConfigApi'
import PageHead from '@/components/ui/PageHead.vue'
import RagFlowChart from '@/components/workflow/RagFlowChart.vue'
import { computed, onMounted, ref, watch } from 'vue'

// Tab 定义
const tabs = [
  { key: 'retrieval', label: '检索配置' },
  { key: 'memory', label: '记忆配置' },
  { key: 'flow', label: '流程编排' },
  { key: 'fast-llm', label: '快速LLM配置' },
  { key: 'answer-llm', label: '应答LLM配置' },
  { key: 'evaluation-llm', label: '评估LLM配置' }
]

const activeTab = ref('retrieval')
const activeTabDescription = computed(() => {
  const descriptions: Record<string, string> = {
    retrieval: '配置向量检索、BM25 混合与 Rerank 的核心参数。',
    memory: '配置记忆注入与相关历史数量。',
    flow: '当前 RAG 完整流程编排图，与后端 LangGraph 代码自动同步。',
    'fast-llm': '用于摘要与查询重写的低成本模型配置。',
    'answer-llm': '主应答模型与提示词模板配置。',
    'evaluation-llm': '仅用于评估任务答案生成，不影响正常知识问答。'
  }
  return descriptions[activeTab.value] || ''
})

// 配置数据（JSONB 分区）
const createEmptyConfig = () => ({
  answer_llm_config: {
    llm_config_id: undefined as number | undefined,
    llm_parameters: {} as Record<string, any>,
    prompt_template_mode: undefined as string | undefined,
    prompt_template_id: undefined as number | undefined
  },
  evaluation_llm_config: {
    llm_config_id: undefined as number | undefined,
    llm_parameters: {} as Record<string, any>,
    prompt_template_mode: undefined as string | undefined,
    prompt_template_id: undefined as number | undefined
  },
  fast_llm_config: {
    llm_config_id: undefined as number | undefined,
    llm_parameters: {} as Record<string, any>,
    prompt_template_config: [] as Array<{
      category: number
      enabled?: boolean
      summary_max_tokens?: number
      summary_update?: string
      prompt_template_id?: number
      prompt_template_mode?: string
    }>
  },
  retrieval_config: {
    retrieve_n: undefined as number | undefined,
    top_k: undefined as number | undefined,
    similarity_threshold: undefined as number | undefined,
    enable_rerank: undefined as boolean | undefined,
    rerank_model_id: undefined as number | undefined,
    rerank_top_n: undefined as number | undefined,
    rerank_threshold: undefined as number | undefined,
    enable_bm25: undefined as boolean | undefined,
    query_expansion_enabled: undefined as boolean | undefined,
    query_expansion_count: undefined as number | undefined,
  },
  memory_config: {
    enabled: undefined as boolean | undefined,
    related_top_n: undefined as number | undefined,
    denoise_enabled: undefined as boolean | undefined,
    dedup_threshold: undefined as number | undefined,
    relevance_min_score: undefined as number | undefined,
    session_history_scan_enabled: undefined as boolean | undefined,
    session_history_max_messages: undefined as number | undefined,
  }
})
const config = ref(createEmptyConfig())

// Rerank 开关状态
const enableRerank = ref(false)

interface ParameterDefinition {
  name: string;
  label?: string;
  type?: string;
  description?: string;
  widget?: string;
  min?: number;
  max?: number;
  step?: number;
  default?: any;
  options?: any[];
}

const llmParameters = ref<Record<string, any>>({})
const evaluationLlmParameters = ref<Record<string, any>>({})
const summaryLlmParameters = ref<Record<string, any>>({})

// 原始配置（用于比较是否有变化）
const originalConfig = ref<any>({})

// 可用数据
const availableTemplates = ref<PromptTemplate[]>([])
const availableLLMs = ref<LLMConfig[]>([])
const availableRerankModels = ref<any[]>([])

// 加载状态
const initialLoading = ref(true)
const loadingTemplates = ref(false)
const loadingLLMs = ref(false)
const loadingRerankModels = ref(false)
const loading = ref(false)

// UI 状态
const successMessage = ref('')
const error = ref('')
const showRefreshDialog = ref(false)

// 计算属性：当前选中的模板
const selectedTemplate = computed(() =>
  availableTemplates.value.find(t => t.id === config.value.answer_llm_config.prompt_template_id)
)

const selectedEvaluationTemplate = computed(() =>
  availableTemplates.value.find(t => t.id === config.value.evaluation_llm_config.prompt_template_id)
)

// 计算属性：当前选中的 LLM
const selectedLLM = computed(() =>
  availableLLMs.value.find(l => l.id === config.value.answer_llm_config.llm_config_id)
)

const selectedEvaluationLLM = computed(() =>
  availableLLMs.value.find(l => l.id === config.value.evaluation_llm_config.llm_config_id)
)

const selectedSummaryLLM = computed(() =>
  availableLLMs.value.find(l => l.id === config.value.fast_llm_config.llm_config_id)
)

const FAST_SCENES = [
  { id: 1, label: '生成摘要' },
  { id: 2, label: '查询重写' }
]

const getFastSceneBinding = (category: number) =>
  (config.value.fast_llm_config.prompt_template_config || []).find(b => b.category === category)

const isFastSceneEnabled = (category: number) => Boolean(getFastSceneBinding(category)?.enabled)

const toggleFastScene = (category: number, enabled: boolean) => {
  const bindings = [...(config.value.fast_llm_config.prompt_template_config || [])]
  const index = bindings.findIndex(b => b.category === category)
  if (enabled) {
    if (index === -1) {
      bindings.push({
        category,
        enabled: true,
        summary_max_tokens: category === 1 ? 600 : undefined,
        summary_update: category === 1 ? 'on_overflow' : undefined,
        prompt_template_mode: 'system',
        prompt_template_id: undefined
      })
    } else {
      bindings[index].enabled = true
      if (category === 1) {
        bindings[index].summary_max_tokens = bindings[index].summary_max_tokens ?? 600
        bindings[index].summary_update = bindings[index].summary_update ?? 'on_overflow'
      }
    }
  } else if (index >= 0) {
    bindings[index].enabled = false
  }
  config.value.fast_llm_config.prompt_template_config = bindings
}

// 计算属性：显示参数（优先显示常用参数）
const buildDisplayParams = (llm?: LLMConfig) => {
  if (!llm) return []
  const priorityParams = ['temperature', 'top_p', 'max_tokens', 'frequency_penalty', 'presence_penalty']
  const params = [...llm.parameters] as unknown as ParameterDefinition[]
  params.sort((a, b) => {
    const aIndex = priorityParams.indexOf(a.name)
    const bIndex = priorityParams.indexOf(b.name)
    if (aIndex !== -1 && bIndex !== -1) return aIndex - bIndex
    if (aIndex !== -1) return -1
    if (bIndex !== -1) return 1
    return 0
  })
  return params.map(param => ({
    ...param,
    options: Array.isArray(param.options) ? param.options : []
  }))
}

const displayParams = computed(() => buildDisplayParams(selectedLLM.value))
const evaluationDisplayParams = computed(() => buildDisplayParams(selectedEvaluationLLM.value))
const summaryDisplayParams = computed(() => buildDisplayParams(selectedSummaryLLM.value))

const buildCurrentSnapshot = () => ({
  ...config.value,
  answer_llm_config: {
    ...config.value.answer_llm_config,
    llm_parameters: { ...llmParameters.value }
  },
  evaluation_llm_config: {
    ...config.value.evaluation_llm_config,
    llm_parameters: { ...evaluationLlmParameters.value }
  },
  fast_llm_config: {
    ...config.value.fast_llm_config,
    llm_parameters: { ...summaryLlmParameters.value },
    prompt_template_config: [...(config.value.fast_llm_config.prompt_template_config || [])]
  }
})

// 计算属性：是否有变化
const hasChanges = computed(() => {
  return JSON.stringify(buildCurrentSnapshot()) !== JSON.stringify(originalConfig.value || {})
})

// 格式化参数值
const formatParamValue = (value: any, param: any) => {
  if (typeof value === 'number') {
    if (param.step && param.step < 1) {
      return value.toFixed(2)
    }
    return value.toString()
  }
  return String(value)
}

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

// 加载提示词模板（仅加载 RAG 查询类型的模板 template_type=1）
const loadTemplates = async () => {
  loadingTemplates.value = true
  try {
    const res = await getPromptTemplates(1, 100, { is_enabled: true })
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
      const data = res.data
      const answer = data.answer_llm_config || {}
      const evaluation = data.evaluation_llm_config || answer
      const summary = data.fast_llm_config || {}
      const retrieval = data.retrieval_config || {}
      const memory = data.memory_config || {}

      config.value = {
        answer_llm_config: {
          llm_config_id: answer.llm_config_id,
          llm_parameters: { ...(answer.llm_parameters || {}) },
          prompt_template_mode: answer.prompt_template_mode,
          prompt_template_id: answer.prompt_template_id
        },
        evaluation_llm_config: {
          llm_config_id: evaluation.llm_config_id,
          llm_parameters: { ...(evaluation.llm_parameters || {}) },
          prompt_template_mode: evaluation.prompt_template_mode,
          prompt_template_id: evaluation.prompt_template_id
        },
        fast_llm_config: {
          llm_config_id: summary.llm_config_id,
          llm_parameters: { ...(summary.llm_parameters || {}) },
          prompt_template_config: (summary.prompt_template_config || []).map((item: any) => ({
            category: item.category,
            enabled: item.enabled,
            summary_max_tokens: item.summary_max_tokens,
            summary_update: item.summary_update,
            prompt_template_id: item.prompt_template_id,
            prompt_template_mode: item.prompt_template_mode
          }))
        },
        retrieval_config: {
          retrieve_n: retrieval.retrieve_n,
          top_k: retrieval.top_k,
          similarity_threshold: retrieval.similarity_threshold,
          enable_rerank: retrieval.enable_rerank,
          rerank_model_id: retrieval.rerank_model_id ?? undefined,
          rerank_top_n: retrieval.rerank_top_n,
          rerank_threshold: retrieval.rerank_threshold,
          enable_bm25: retrieval.enable_bm25,
          query_expansion_enabled: retrieval.query_expansion_enabled,
          query_expansion_count: retrieval.query_expansion_count,
        },
        memory_config: {
          enabled: memory.enabled,
          related_top_n: memory.related_top_n,
          denoise_enabled: memory.denoise_enabled,
          dedup_threshold: memory.dedup_threshold,
          relevance_min_score: memory.relevance_min_score,
          session_history_scan_enabled: memory.session_history_scan_enabled,
          session_history_max_messages: memory.session_history_max_messages,
        }
      }
      enableRerank.value = config.value.retrieval_config.enable_rerank ?? false
      llmParameters.value = { ...(answer.llm_parameters || {}) }
      evaluationLlmParameters.value = { ...(evaluation.llm_parameters || {}) }
      summaryLlmParameters.value = { ...(summary.llm_parameters || {}) }
      originalConfig.value = JSON.parse(JSON.stringify(buildCurrentSnapshot()))
    } else {
      config.value = createEmptyConfig()
      enableRerank.value = false
      llmParameters.value = {}
      evaluationLlmParameters.value = {}
      summaryLlmParameters.value = {}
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
  successMessage.value = ''

  // 验证配置（按 Tab 分区）
  if (activeTab.value === 'retrieval') {
    if (
      config.value.retrieval_config.top_k &&
      config.value.retrieval_config.retrieve_n &&
      config.value.retrieval_config.top_k > config.value.retrieval_config.retrieve_n
    ) {
      error.value = '召回数量 K 不得超过向量检索候选数 N'
      loading.value = false
      return
    }

    if (
      config.value.retrieval_config.rerank_top_n &&
      config.value.retrieval_config.top_k &&
      config.value.retrieval_config.rerank_top_n > config.value.retrieval_config.top_k
    ) {
      error.value = 'Rerank 返回数不得超过召回数量 K'
      loading.value = false
      return
    }

    if (
      config.value.retrieval_config.similarity_threshold &&
      config.value.retrieval_config.rerank_threshold &&
      config.value.retrieval_config.rerank_threshold < config.value.retrieval_config.similarity_threshold
    ) {
      error.value = 'Rerank 阈值不得低于相似度阈值'
      loading.value = false
      return
    }
  }

  if (activeTab.value === 'answer-llm') {
    if (!config.value.answer_llm_config.llm_config_id) {
      error.value = '必须选择应答 LLM 模型'
      loading.value = false
      return
    }
    if (config.value.answer_llm_config.prompt_template_mode !== 'system') {
      error.value = '应答提示词模式仅支持 system'
      loading.value = false
      return
    }
    if (!config.value.answer_llm_config.prompt_template_id) {
      error.value = '必须选择提示词模板'
      loading.value = false
      return
    }
  }

  if (activeTab.value === 'evaluation-llm') {
    if (!config.value.evaluation_llm_config.llm_config_id) {
      error.value = '必须选择评估 LLM 模型'
      loading.value = false
      return
    }
    if (config.value.evaluation_llm_config.prompt_template_mode !== 'system') {
      error.value = '评估提示词模式仅支持 system'
      loading.value = false
      return
    }
    if (!config.value.evaluation_llm_config.prompt_template_id) {
      error.value = '必须选择评估提示词模板'
      loading.value = false
      return
    }
  }

  if (activeTab.value === 'fast-llm') {
    if (!config.value.fast_llm_config.llm_config_id) {
      error.value = '必须选择快速 LLM 模型'
      loading.value = false
      return
    }
    const fastBindings = config.value.fast_llm_config.prompt_template_config || []
    for (const binding of fastBindings) {
      if (binding.enabled && !binding.prompt_template_id) {
        error.value = '快速 LLM 已选场景必须绑定提示词模板'
        loading.value = false
        return
      }
      if (binding.enabled && binding.prompt_template_mode !== 'system') {
        error.value = '快速 LLM 场景仅支持 system 模式'
        loading.value = false
        return
      }
    }
  }

  try {
    const payload: any = {}
    if (activeTab.value === 'answer-llm') {
      payload.answer_llm_config = {
        llm_config_id: config.value.answer_llm_config.llm_config_id,
        llm_parameters: {
          ...(config.value.answer_llm_config.llm_parameters || {}),
          ...llmParameters.value
        },
        prompt_template_mode: config.value.answer_llm_config.prompt_template_mode,
        prompt_template_id: config.value.answer_llm_config.prompt_template_id
      }
    } else if (activeTab.value === 'evaluation-llm') {
      payload.evaluation_llm_config = {
        llm_config_id: config.value.evaluation_llm_config.llm_config_id,
        llm_parameters: {
          ...(config.value.evaluation_llm_config.llm_parameters || {}),
          ...evaluationLlmParameters.value
        },
        prompt_template_mode: config.value.evaluation_llm_config.prompt_template_mode,
        prompt_template_id: config.value.evaluation_llm_config.prompt_template_id
      }
    } else if (activeTab.value === 'fast-llm') {
      payload.fast_llm_config = {
        llm_config_id: config.value.fast_llm_config.llm_config_id,
        llm_parameters: {
          ...(config.value.fast_llm_config.llm_parameters || {}),
          ...summaryLlmParameters.value
        },
        prompt_template_config: [...(config.value.fast_llm_config.prompt_template_config || [])]
      }
    } else if (activeTab.value === 'retrieval') {
      payload.retrieval_config = { ...config.value.retrieval_config }
    } else if (activeTab.value === 'memory') {
      payload.memory_config = { ...config.value.memory_config }
    }

    const res = await updateQAConfigDefaults(payload)

    if (res.success) {
      successMessage.value = '配置保存成功'
      // 重新加载配置以确保前后端数据一致
      await loadCurrentConfig()
      setTimeout(() => {
        successMessage.value = ''
      }, 3000)
    } else {
      error.value = res.message || '保存失败'
    }
  } catch (err: any) {
    error.value = err.response?.data?.detail || err.response?.data?.message || '保存失败，请稍后重试'
  } finally {
    loading.value = false
  }
}

// 确认刷新
const confirmRefresh = () => {
  showRefreshDialog.value = true
}

// 刷新配置
const handleRefresh = async () => {
  showRefreshDialog.value = false
  loading.value = true
  error.value = ''
  successMessage.value = ''

  try {
    await loadCurrentConfig()
    successMessage.value = '配置已刷新'
    setTimeout(() => {
      successMessage.value = ''
    }, 3000)
  } catch (err: any) {
    error.value = err.response?.data?.detail || err.response?.data?.message || '刷新失败，请稍后重试'
  } finally {
    loading.value = false
  }
}

// 监听回答 LLM 选择变化，初始化参数
watch(() => config.value.answer_llm_config.llm_config_id, (newId, oldId) => {
  // 只在用户主动改变时才重置参数，加载配置时保持已有参数
  if (newId !== oldId && !isLoadingConfig.value) {
    const llm = availableLLMs.value.find(l => l.id === newId)
    if (llm) {
      llmParameters.value = {}
      for (const param of llm.parameters) {
        const defaultValue = param.default !== undefined ? param.default : param.min
        llmParameters.value[param.name as string] = defaultValue
      }
    }
  }
})

watch(() => config.value.evaluation_llm_config.llm_config_id, (newId, oldId) => {
  if (newId !== oldId && !isLoadingConfig.value) {
    const llm = availableLLMs.value.find(l => l.id === newId)
    if (llm) {
      evaluationLlmParameters.value = {}
      for (const param of llm.parameters) {
        const defaultValue = param.default !== undefined ? param.default : param.min
        evaluationLlmParameters.value[param.name as string] = defaultValue
      }
    }
  }
})

// 监听快速 LLM 选择变化，初始化参数
watch(() => config.value.fast_llm_config.llm_config_id, (newId, oldId) => {
  if (newId !== oldId && !isLoadingConfig.value) {
    const llm = availableLLMs.value.find(l => l.id === newId)
    if (llm) {
      summaryLlmParameters.value = {}
      for (const param of llm.parameters) {
        const defaultValue = param.default !== undefined ? param.default : param.min
        summaryLlmParameters.value[param.name as string] = defaultValue
      }
    }
  }
})

// 监听 Rerank 开关状态，同步到 config
watch(() => enableRerank.value, (newValue) => {
  config.value.retrieval_config.enable_rerank = newValue
  // 关闭 Rerank 时清空相关配置
  if (!newValue) {
    config.value.retrieval_config.rerank_model_id = undefined
  }
})

onMounted(async () => {
  await Promise.all([
    loadTemplates(),
    loadLLMs(),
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
